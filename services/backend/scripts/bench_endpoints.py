"""
Latency benchmark for the caching analysis (CACHING_REPORT.md).

Runs the API in-process against the LOCAL load databases filled by
scripts/seed_load.py and reads the server-side time from the `Server-Timing`
header written by the timing middleware (app/main.py), so the numbers measure
the application, not the network.

Every endpoint is measured twice in the same process, so machine noise
affects both columns alike:
  - "no cache": the cache is bypassed (what the API did before this change);
  - "cache":    first call after a clear (cold = MISS), then median/p95 of the
                remaining calls (HIT for the cached endpoints).

Usage (from services/backend):
    SUPABASE_DATABASE_URL=sqlite:///./load.db NEXOVA_TINYDB_PATH=./load_tinydb.json \\
        python -m scripts.bench_endpoints
"""

import logging
import statistics
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from fastapi.testclient import TestClient  # noqa: E402

from app.cache import cache  # noqa: E402
from app.config import settings  # noqa: E402
from app.database import incidents_table, records_table  # noqa: E402
from app.main import app  # noqa: E402

ROUNDS = 30
BENCH_USER = {"email": "bench@nexova.local", "password": "bench-pass-123", "name": "Bench Runner"}


def _server_ms(resp) -> float:
    # "app;dur=12.3"
    return float(resp.headers["Server-Timing"].split("dur=")[1])


def _login(client: TestClient) -> dict:
    client.post("/users", json=BENCH_USER)  # 409 if it already exists: fine
    token = client.post(
        "/auth/login", json={"email": BENCH_USER["email"], "password": BENCH_USER["password"]}
    ).json()["access_token"]
    return {"Authorization": f"Bearer {token}"}


def _measure(client: TestClient, url: str, headers: dict) -> tuple[list[float], object, str]:
    times, resp = [], None
    for _ in range(ROUNDS):
        resp = client.get(url, headers=headers)
        assert resp.status_code == 200, (url, resp.status_code, resp.text[:200])
        times.append(_server_ms(resp))
    return times, resp, resp.headers.get("X-Cache", "-")


def _p(values: list[float], q: float) -> float:
    ordered = sorted(values)
    return ordered[max(0, int(len(ordered) * q) - 1)]


def main() -> None:
    logging.disable(logging.INFO)  # keep the table readable
    if not settings.SUPABASE_DATABASE_URL.startswith("sqlite"):
        sys.exit("Refusing to benchmark: point SUPABASE_DATABASE_URL at the local load database.")

    client = TestClient(app)
    headers = _login(client)
    product_id = client.get("/inventory/products", headers=headers).json()[0]["id"]
    record_id = records_table.all()[0]["id"]
    incident_id = incidents_table.all()[0]["id"]

    endpoints = [
        "/health",
        "/auth/me",
        "/inventory/products",
        f"/inventory/products/{product_id}",
        "/inventory/orders",
        f"/inventory/orders?product_id={product_id}",
        "/api/incidents/summary",
        "/api/incidents",
        "/api/incidents?status=open",
        f"/api/incidents/{incident_id}",
        "/records",
        f"/records/{record_id}",
    ]

    print(f"{'endpoint':<46}{'rows':>6} | {'no cache p50':>12}{'p95':>8} | "
          f"{'cold':>7}{'p50':>8}{'p95':>8}  cache")
    real_get = cache.get
    for url in endpoints:
        cache.get = lambda key: None  # bypass: every call recomputes
        cache.clear()
        plain, resp, _ = _measure(client, url, headers)
        cache.get = real_get
        cache.clear()
        cached, _, state = _measure(client, url, headers)
        body = resp.json()
        rows = len(body) if isinstance(body, list) else 1
        warm = cached[1:]
        print(f"{url[:45]:<46}{rows:>6} | {statistics.median(plain):>12.1f}{_p(plain, .95):>8.1f} | "
              f"{cached[0]:>7.1f}{statistics.median(warm):>8.1f}{_p(warm, .95):>8.1f}  {state}")
    print(f"\nrounds per endpoint and mode: {ROUNDS}; times are server-side ms (Server-Timing)")


if __name__ == "__main__":
    main()
