"""
Serialization contract tests (docs/serialization-audit.md).

They check the exact set of fields each response exposes, that input schemas
reject unknown fields, and that every route declares its response model.
"""

import pytest
from fastapi.routing import APIRoute
from sqlalchemy.pool import StaticPool
from sqlmodel import Session, SQLModel, create_engine

from app.database import get_db, notes_table, records_table
from app.main import app

SENSITIVE = {"password", "hashed_password", "user_uuid", "user_id"}


@pytest.fixture(autouse=True)
def _clean_records():
    yield
    records_table.truncate()
    notes_table.truncate()


@pytest.fixture()
def inventory_db():
    """In-memory SQLite in place of Supabase for the inventory routes."""
    engine = create_engine(
        "sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool
    )
    SQLModel.metadata.create_all(engine)

    def override():
        with Session(engine) as session:
            yield session

    app.dependency_overrides[get_db] = override
    yield
    app.dependency_overrides.pop(get_db, None)


def _new_record(client, headers):
    resp = client.post(
        "/records",
        headers=headers,
        json={
            "full_name": "Lucía Fernández",
            "email": "lucia@example.com",
            "phone": "+34 600 000 001",
            "position": "Account Manager",
            "experience_years": 6,
        },
    )
    assert resp.status_code == 201, resp.text
    return resp.json()


# ── Every route declares its response contract ─────────────────────

def test_every_route_declares_response_model():
    """No route may fall back to an implicit (unserialized) response."""
    no_body = {"DELETE"}  # 204 routes declare response_model=None explicitly
    missing = []
    for route in app.routes:
        if not isinstance(route, APIRoute):
            continue
        if route.response_model is not None:
            continue
        if route.status_code == 204 and route.methods <= no_body:
            continue
        if route.path == "/api/incidents/results/export":  # CSV download
            continue
        missing.append(f"{sorted(route.methods)} {route.path}")
    assert missing == []


def test_no_response_schema_exposes_credentials():
    schema = app.openapi()["components"]["schemas"]
    output_schemas = [name for name in schema if name.endswith(("Out", "Item"))]
    for name in output_schemas:
        fields = set(schema[name].get("properties", {}))
        assert not fields & {"password", "hashed_password", "user_uuid"}, name


# ── Auth ───────────────────────────────────────────────────────────

def test_auth_me_shape(client, auth_headers):
    body = client.get("/auth/me", headers=auth_headers).json()
    assert set(body) == {
        "id", "email", "role", "name", "phone", "address", "created_at", "updated_at",
    }


def test_login_returns_only_token(client, registered_user):
    body = client.post(
        "/auth/login", json={"email": "alice@example.com", "password": "secret123"}
    ).json()
    assert set(body) == {"access_token", "token_type"}


def test_login_rejects_unknown_fields(client, registered_user):
    resp = client.post(
        "/auth/login",
        json={"email": "alice@example.com", "password": "secret123", "remember": True},
    )
    assert resp.status_code == 400


def test_users_list_is_slim(client, auth_headers):
    body = client.get("/users", headers=auth_headers).json()
    assert set(body[0]) == {"id", "email", "role", "is_active"}


def test_profile_hides_internal_ids(client, auth_headers):
    body = client.put("/profiles/me", headers=auth_headers, json={"phone": "+1"}).json()
    assert set(body) == {"name", "phone", "address", "updated_at"}


# ── Records and notes ──────────────────────────────────────────────

def test_record_list_vs_detail(client, auth_headers):
    created = _new_record(client, auth_headers)
    assert not SENSITIVE & set(created)

    items = client.get("/records", headers=auth_headers).json()
    assert set(items[0]) == {
        "id", "full_name", "email", "position", "experience_years",
        "status", "stage", "notes_count",
    }

    detail = client.get(f"/records/{created['id']}", headers=auth_headers).json()
    assert {"phone", "linkedin_url", "cv_url", "applied_at", "updated_at"} <= set(detail)
    assert "user_uuid" not in detail


def test_record_create_rejects_server_fields(client, auth_headers):
    resp = client.post(
        "/records",
        headers=auth_headers,
        json={
            "full_name": "X", "email": "x@example.com", "phone": "1",
            "position": "Y", "notes_count": 99,
        },
    )
    assert resp.status_code == 400


def test_notes_contract(client, auth_headers):
    record = _new_record(client, auth_headers)
    url = f"/records/{record['id']}/notes"

    created = client.post(url, headers=auth_headers, json={"content": "  Buena entrevista  "})
    assert created.status_code == 201
    assert set(created.json()) == {"id", "content", "created_at"}
    assert created.json()["content"] == "Buena entrevista"

    listed = client.get(url, headers=auth_headers).json()
    assert set(listed[0]) == {"id", "content", "created_at"}

    assert client.post(url, headers=auth_headers, json={"content": "   "}).status_code == 400
    assert client.post(url, headers=auth_headers, json={}).status_code == 400
    assert client.post(
        url, headers=auth_headers, json={"content": "ok", "record_id": "other"}
    ).status_code == 400


# ── Inventory ──────────────────────────────────────────────────────

def test_inventory_contract(client, auth_headers, inventory_db):
    product = client.post(
        "/inventory/products",
        headers=auth_headers,
        json={"name": "Liderazgo", "sku": "LID-01", "price": 100},
    )
    assert product.status_code == 201, product.text
    product_id = product.json()["id"]

    # Stock is only changed through orders: current_stock is not writable.
    assert client.post(
        "/inventory/products",
        headers=auth_headers,
        json={"name": "Otro", "sku": "OTR-01", "current_stock": 50},
    ).status_code == 400

    items = client.get("/inventory/products", headers=auth_headers).json()
    assert "created_at" not in items[0]

    inbound = client.post(
        "/inventory/orders/inbound",
        headers=auth_headers,
        json={"product_id": product_id, "quantity": 5},
    ).json()
    assert set(inbound) == {"id", "product_id", "quantity", "created_at", "notes"}

    orders = client.get("/inventory/orders", headers=auth_headers).json()
    assert orders[0]["created_by"] == "Alice Test"
    assert orders[0]["product_name"] == "Liderazgo"
    assert "user_uuid" not in orders[0]


def test_health_shape(client):
    assert client.get("/health").json() == {"status": "ok", "service": "nexova-api"}
