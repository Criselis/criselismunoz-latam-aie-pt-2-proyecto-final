"""
Caching tests (CACHING_REPORT.md).

- TTLCache unit behaviour: HIT/MISS, expiry with a fake clock, prefix invalidation.
- Cached endpoints: MISS then HIT, invalidation on every write that changes
  the cached body, auth still enforced on a warm cache, no shared caching
  outside the API (Cache-Control: private, no-store).
"""

import pytest
from sqlalchemy.pool import StaticPool
from sqlmodel import Session, SQLModel, create_engine

from app.cache import TTLCache, cache
from app.database import get_db, incidents_table
from app.main import app


# ── TTLCache unit tests ────────────────────────────────────────────

class FakeClock:
    def __init__(self) -> None:
        self.now = 1000.0

    def __call__(self) -> float:
        return self.now


def test_miss_then_hit_runs_factory_once():
    store = TTLCache(clock=FakeClock())
    calls = []

    def factory():
        calls.append(1)
        return b"value"

    assert store.get_or_set("k", 10, factory) == (b"value", False)
    assert store.get_or_set("k", 10, factory) == (b"value", True)
    assert len(calls) == 1
    assert (store.hits, store.misses) == (1, 1)


def test_entry_expires_after_ttl():
    clock = FakeClock()
    store = TTLCache(clock=clock)
    store.set("k", b"old", ttl=30)

    clock.now += 29.9
    assert store.get("k") == b"old"

    clock.now += 0.1  # exactly at the TTL: expired
    assert store.get("k") is None
    assert store.get_or_set("k", 30, lambda: b"new") == (b"new", False)


def test_invalidate_by_prefix_only_drops_that_family():
    store = TTLCache(clock=FakeClock())
    for key in ("inventory:products", "inventory:orders:all", "incidents:summary"):
        store.set(key, b"x", ttl=60)

    assert store.invalidate("inventory:") == 2
    assert store.get("inventory:products") is None
    assert store.get("inventory:orders:all") is None
    assert store.get("incidents:summary") == b"x"


# ── Endpoint tests ─────────────────────────────────────────────────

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


@pytest.fixture(autouse=True)
def _clean():
    cache.clear()
    yield
    cache.clear()
    incidents_table.truncate()


def _product(client, headers, sku="LID-01"):
    resp = client.post(
        "/inventory/products", headers=headers, json={"name": "Liderazgo", "sku": sku, "price": 100}
    )
    assert resp.status_code == 201, resp.text
    return resp.json()["id"]


def test_products_miss_hit_and_invalidated_by_orders(client, auth_headers, inventory_db):
    product_id = _product(client, auth_headers)

    first = client.get("/inventory/products", headers=auth_headers)
    second = client.get("/inventory/products", headers=auth_headers)
    assert first.headers["X-Cache"] == "MISS"
    assert second.headers["X-Cache"] == "HIT"
    assert first.json() == second.json()
    assert first.json()[0]["current_stock"] == 0

    # Inbound order: stock changes -> the next read must be fresh.
    client.post("/inventory/orders/inbound", headers=auth_headers,
                json={"product_id": product_id, "quantity": 8})
    after_in = client.get("/inventory/products", headers=auth_headers)
    assert after_in.headers["X-Cache"] == "MISS"
    assert after_in.json()[0]["current_stock"] == 8

    # Outbound order: same.
    client.post("/inventory/orders/outbound", headers=auth_headers,
                json={"product_id": product_id, "quantity": 3, "reason": "Cliente"})
    after_out = client.get("/inventory/products", headers=auth_headers)
    assert after_out.headers["X-Cache"] == "MISS"
    assert after_out.json()[0]["current_stock"] == 5


def test_new_product_invalidates_catalogue(client, auth_headers, inventory_db):
    _product(client, auth_headers, sku="A-1")
    assert len(client.get("/inventory/products", headers=auth_headers).json()) == 1
    _product(client, auth_headers, sku="B-2")
    resp = client.get("/inventory/products", headers=auth_headers)
    assert resp.headers["X-Cache"] == "MISS"
    assert len(resp.json()) == 2


def test_outbound_stock_check_never_uses_the_cache(client, auth_headers, inventory_db):
    """The stock rule reads the database, so a stale cached stock can't allow a negative stock."""
    product_id = _product(client, auth_headers)
    client.post("/inventory/orders/inbound", headers=auth_headers,
                json={"product_id": product_id, "quantity": 2})
    client.get("/inventory/products", headers=auth_headers)  # warm the cache
    resp = client.post("/inventory/orders/outbound", headers=auth_headers,
                       json={"product_id": product_id, "quantity": 3, "reason": "x"})
    assert resp.status_code == 400


def test_orders_cached_per_filter(client, auth_headers, inventory_db):
    a = _product(client, auth_headers, sku="A-1")
    b = _product(client, auth_headers, sku="B-2")
    for pid in (a, b):
        client.post("/inventory/orders/inbound", headers=auth_headers,
                    json={"product_id": pid, "quantity": 1})

    all_orders = client.get("/inventory/orders", headers=auth_headers)
    only_a = client.get(f"/inventory/orders?product_id={a}", headers=auth_headers)
    assert all_orders.headers["X-Cache"] == only_a.headers["X-Cache"] == "MISS"
    assert len(all_orders.json()) == 2
    assert [o["product_id"] for o in only_a.json()] == [a]
    assert client.get(f"/inventory/orders?product_id={a}", headers=auth_headers).headers["X-Cache"] == "HIT"


def test_profile_name_change_refreshes_order_author(client, auth_headers, inventory_db):
    pid = _product(client, auth_headers)
    client.post("/inventory/orders/inbound", headers=auth_headers,
                json={"product_id": pid, "quantity": 1})
    assert client.get("/inventory/orders", headers=auth_headers).json()[0]["created_by"] == "Alice Test"

    client.put("/profiles/me", headers=auth_headers, json={"name": "Alice Renamed"})
    resp = client.get("/inventory/orders", headers=auth_headers)
    assert resp.headers["X-Cache"] == "MISS"
    assert resp.json()[0]["created_by"] == "Alice Renamed"


def test_warm_cache_still_requires_auth(client, auth_headers, inventory_db):
    _product(client, auth_headers)
    client.get("/inventory/products", headers=auth_headers)  # warm
    assert client.get("/inventory/products").status_code == 401
    assert client.get(
        "/inventory/products", headers={"Authorization": "Bearer not-a-token"}
    ).status_code == 401


def test_cached_responses_are_not_stored_by_browsers_or_proxies(client, auth_headers, inventory_db):
    resp = client.get("/inventory/products", headers=auth_headers)
    assert resp.headers["Cache-Control"] == "private, no-store"
    assert resp.headers["content-type"] == "application/json"


INCIDENT = {
    "title": "Caída del portal",
    "description": "No carga",
    "category": "technology_infrastructure",
    "origin": "internal",
    "branch": "central",
}


def test_incidents_summary_invalidated_by_every_write(client, auth_headers):
    url = "/api/incidents/summary"
    assert client.get(url, headers=auth_headers).json()["total"] == 0
    assert client.get(url, headers=auth_headers).headers["X-Cache"] == "HIT"

    created = client.post("/api/incidents", headers=auth_headers, json=INCIDENT).json()
    resp = client.get(url, headers=auth_headers)
    assert resp.headers["X-Cache"] == "MISS"
    assert resp.json()["total"] == 1
    assert resp.json()["by_status"]["open"] == 1

    client.patch(f"/api/incidents/{created['id']}/status", headers=auth_headers,
                 json={"status": "in_progress"})
    resp = client.get(url, headers=auth_headers)
    assert resp.headers["X-Cache"] == "MISS"
    assert resp.json()["by_status"]["in_progress"] == 1

    client.patch(f"/api/incidents/{created['id']}", headers=auth_headers,
                 json={"branch": "miami"})
    resp = client.get(url, headers=auth_headers)
    assert resp.headers["X-Cache"] == "MISS"
    assert resp.json()["by_branch"]["miami"] == 1

    client.delete(f"/api/incidents/{created['id']}", headers=auth_headers)
    resp = client.get(url, headers=auth_headers)
    assert resp.headers["X-Cache"] == "MISS"
    assert resp.json()["total"] == 0


def test_failed_write_does_not_invalidate(client, auth_headers):
    client.get("/api/incidents/summary", headers=auth_headers)  # warm
    assert client.delete("/api/incidents/does-not-exist", headers=auth_headers).status_code == 404
    assert client.get("/api/incidents/summary", headers=auth_headers).headers["X-Cache"] == "HIT"
