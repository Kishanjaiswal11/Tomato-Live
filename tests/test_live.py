"""Opt-in tests for a dedicated API, worker, scheduler and databases."""

import hmac
import json
import os
import time
from concurrent.futures import ThreadPoolExecutor
from uuid import uuid4

import httpx
import pytest

from app.config import Settings

BASE = os.getenv("TOMATO_LIVE_TEST_URL")
pytestmark = [
    pytest.mark.integration,
    pytest.mark.skipif(not BASE, reason="Requires disposable live stack"),
]


def test_live_races_and_stream():
    # A previous run's still-online riders must not compete for this run's orders.
    lat = 30 + (uuid4().int % 20000) / 1000
    lng = -160 + (uuid4().int % 100000) / 1000
    with httpx.Client(base_url=f"{BASE}/api/", timeout=18, trust_env=False) as client:
        actors = (
            client.post(
                "eval/actors",
                json={
                    "riders": 1,
                    "customers": 2,
                    "restaurants": 1,
                    "near": {"lat": lat, "lng": lng},
                    "rider_capacity": 1,
                },
            )
            .raise_for_status()
            .json()
        )
        customer, other = actors["customers"]
        rider, store = actors["riders"][0], actors["restaurants"][0]

        def headers(a):
            return {"Authorization": "Bearer " + a["token"]}

        rider_path = f"riders/{rider['id']}"

        def race(fn):
            with ThreadPoolExecutor(5) as pool:
                return list(pool.map(lambda _: fn(), range(5)))

        def ping(lat):
            client.post(
                rider_path + "/location", headers=headers(rider), json={"lat": lat, "lng": lng}
            ).raise_for_status()

        def transition(oid, status, actor):
            return client.post(
                f"orders/{oid}/status", headers=headers(actor), json={"status": status}
            )

        def prepare():
            key = uuid4().hex
            orders = race(
                lambda: (
                    client.post(
                        "orders",
                        headers={**headers(customer), "Idempotency-Key": key},
                        json={
                            "restaurant_id": store["id"],
                            "total": 250,
                            "delivery": {"lat": lat + 0.05, "lng": lng},
                        },
                    )
                    .raise_for_status()
                    .json()["id"]
                )
            )
            assert len(set(orders)) == 1
            oid = orders[0]
            raw = json.dumps(
                {"id": key, "type": "payment.succeeded", "data": {"order_id": oid, "amount": 250}}
            ).encode()
            stamp = str(int(time.time()))
            secret = Settings().webhook_secret.get_secret_value().encode()
            signature = hmac.digest(secret, stamp.encode() + b"." + raw, "sha256").hex()
            payments = race(
                lambda: (
                    client.post(
                        "payments/webhook",
                        content=raw,
                        headers={"X-Signature": f"t={stamp},v1={signature}"},
                    ).status_code
                )
            )
            assert sorted(payments) == [200, 409, 409, 409, 409]
            transition(oid, "ACCEPTED", store).raise_for_status()
            transition(oid, "READY", store).raise_for_status()
            return oid

        def await_offer():
            for _ in range(60):
                items = (
                    client.get(rider_path + "/offers", headers=headers(rider))
                    .raise_for_status()
                    .json()["offers"]
                )
                if items:
                    assert len(items) == 1
                    return items[0]
                time.sleep(0.2)
            pytest.fail("No offer within 12 seconds")

        orders = {prepare(), prepare()}
        ping(lat)
        for _ in range(2):
            offer = await_offer()
            oid = offer["order_id"]
            orders.remove(oid)
            path = f"{rider_path}/offers/{offer['offer_id']}/accept"
            accepted = race(
                lambda path=path: (
                    client.post(path, headers=headers(rider)).raise_for_status().json()
                )
            )
            assert all(o["rider_id"] == rider["id"] and o["id"] == oid for o in accepted)
            assert not client.get(rider_path + "/offers", headers=headers(rider)).json()["offers"]
            assert client.get(f"orders/{oid}/track", headers=headers(other)).status_code == 403
            with client.stream("GET", f"orders/{oid}/track", headers=headers(customer)) as response:
                response.raise_for_status()
                events = (
                    json.loads(line[6:])
                    for line in response.iter_lines()
                    if line.startswith("data: ")
                )
                assert next(events)["status"] == "READY"
                transition(oid, "PICKED_UP", rider).raise_for_status()
                picked = next(events)
                assert picked["status"] == "PICKED_UP"
                ping(lat + 0.02)
                moved = next(events)
                assert moved["eta_seconds"] < picked["eta_seconds"]
                transition(oid, "DELIVERED", rider).raise_for_status()
                assert next(events)["status"] == "DELIVERED"
            ping(lat)
        assert not orders


def test_live_support_limit():
    with httpx.Client(base_url=f"{BASE}/api/", timeout=10, trust_env=False) as client:
        actors = (
            client.post(
                "eval/actors",
                json={
                    "riders": 0,
                    "restaurants": 1,
                    "customers": 1,
                    "near": {"lat": 35, "lng": 40},
                    "rider_capacity": 2,
                },
            )
            .raise_for_status()
            .json()
        )
        headers = {"Authorization": "Bearer " + actors["customers"][0]["token"]}
        data = client.post(
            "orders",
            headers={**headers, "Idempotency-Key": uuid4().hex},
            json={"restaurant_id": actors["restaurants"][0]["id"], "total": 50},
        )
        oid = data.raise_for_status().json()["id"]
        for _ in range(Settings().support_per_minute):
            res = client.post(
                "support/ask",
                headers=headers,
                json={"question": "Where is my order?", "order_id": oid},
            )
            assert res.raise_for_status().json()["facts"]["status"] == "PLACED"
        res = client.post(
            "support/ask", headers=headers, json={"question": "Where is my order?", "order_id": oid}
        )
        assert res.status_code == 429 and int(res.headers["retry-after"]) > 0
        client.post(
            f"orders/{oid}/status", headers=headers, json={"status": "CANCELLED"}
        ).raise_for_status()
