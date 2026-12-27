"""Local assessment traffic. Run only against a dedicated test deployment."""

import argparse
import asyncio
import hmac
import json
import math
import time
from uuid import uuid4

import httpx

from app.config import Settings


def auth(actor: dict) -> dict:
    return {"Authorization": "Bearer " + actor["token"]}


async def simulate(base: str, count: int, duration: float) -> None:
    secret = Settings().webhook_secret.get_secret_value().encode()
    gate = asyncio.Semaphore(12)
    created, ready, accepted, delivered = set(), set(), {}, set()
    batch = uuid4().hex
    longitude = 50 + (int(batch[:8], 16) % 80000) / 1000
    print(f"batch={batch}", flush=True)
    complete = asyncio.Event()
    async with httpx.AsyncClient(base_url=base + "/api/", timeout=20, trust_env=False) as api:

        async def call(path: str, actor=None, body=None, **kwargs) -> dict:
            async with gate:
                headers = kwargs.pop("headers", {})
                if actor:
                    headers.update(auth(actor))
                method = "GET" if body is None and "content" not in kwargs else "POST"
                response = await api.request(method, path, json=body, headers=headers, **kwargs)
                if response.is_error:
                    raise RuntimeError(
                        f"{method} {path} returned {response.status_code} {response.text[:150]}"
                    )
                return response.json()

        actors = await call(
            "eval/actors",
            body={
                "riders": 100,
                "customers": count,
                "restaurants": 5,
                "near": {"lat": 12.97, "lng": longitude},
                "rider_capacity": 2,
            },
        )

        async def ping(rider: dict, i: int, tick: int) -> None:
            angle = (i + tick / 5) * math.tau / 100
            await call(
                f"riders/{rider['id']}/location",
                rider,
                {
                    "lat": 12.97 + 0.003 * math.sin(angle),
                    "lng": longitude + 0.003 * math.cos(angle),
                },
            )

        async def move() -> None:
            tick = 1
            while not complete.is_set():
                await asyncio.sleep(max(0, start + 5 * tick - time.monotonic()))
                if complete.is_set():
                    return
                await asyncio.gather(*(ping(r, i, tick) for i, r in enumerate(actors["riders"])))
                tick += 1

        async def make(i: int, customer: dict) -> None:
            await asyncio.sleep(max(0, start + duration * i / count - time.monotonic()))
            store = actors["restaurants"][i % 5]
            key = f"{batch}-{i}"
            data = await call(
                "orders",
                customer,
                {"restaurant_id": store["id"], "total": 500},
                headers={"Idempotency-Key": key},
            )
            oid = data["id"]
            created.add(oid)
            raw = json.dumps(
                {"id": key, "type": "payment.succeeded", "data": {"order_id": oid, "amount": 500}}
            ).encode()
            stamp = str(int(time.time()))
            sig = hmac.digest(secret, stamp.encode() + b"." + raw, "sha256").hex()
            await call(
                "payments/webhook", content=raw, headers={"X-Signature": f"t={stamp},v1={sig}"}
            )
            for stage in ("ACCEPTED", "READY"):
                await call(f"orders/{oid}/status", store, {"status": stage})
            ready.add(oid)
            if len(ready) % 50 == 0:
                print(
                    f"{time.monotonic() - start:.1f}s created={len(created)} ready={len(ready)} "
                    f"delivered={len(delivered)}",
                    flush=True,
                )

        async def handle(rider: dict, offer: dict) -> None:
            oid = offer["order_id"]
            result = await call(
                f"riders/{rider['id']}/offers/{offer['offer_id']}/accept", rider, {}
            )
            if oid in accepted or result["rider_id"] != rider["id"]:
                raise AssertionError("Duplicate or wrong assignment")
            accepted[oid] = rider["id"]
            for stage in ("PICKED_UP", "DELIVERED"):
                await call(f"orders/{oid}/status", rider, {"status": stage})
            delivered.add(oid)

        async def work(rider: dict, offset: float) -> None:
            await asyncio.sleep(offset)
            path = f"riders/{rider['id']}/offers"
            while not complete.is_set():
                items = (await call(path, rider))["offers"]
                if len(items) > rider["capacity"]:
                    raise AssertionError("Offer capacity exceeded")
                for offer in items:
                    await handle(rider, offer)
                if len(delivered) == count:
                    complete.set()
                await asyncio.sleep(2.5)

        await asyncio.gather(*(ping(r, i, 0) for i, r in enumerate(actors["riders"])))
        start = time.monotonic()
        try:
            async with asyncio.timeout(duration + 120):
                await asyncio.gather(
                    move(),
                    *(work(r, i / 40) for i, r in enumerate(actors["riders"])),
                    *(make(i, c) for i, c in enumerate(actors["customers"])),
                )
        finally:
            print(
                f"{time.monotonic() - start:.1f}s created={len(created)} ready={len(ready)} "
                f"unique_assignments={len(accepted)}",
                flush=True,
            )
        assert created == ready == set(accepted) == delivered and len(created) == count
        print("All deliveries verified")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--base", default="http://127.0.0.1:8000")
    parser.add_argument("--orders", type=int, default=200)
    parser.add_argument("--seconds", type=float, default=90)
    args = parser.parse_args()
    if not 1 <= args.orders <= 1000 or args.seconds <= 0:
        parser.error("Use 1–1000 orders and a positive duration")
    asyncio.run(simulate(args.base, args.orders, args.seconds))
