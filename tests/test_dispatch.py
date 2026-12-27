from datetime import timedelta
from uuid import UUID

import pytest
from helpers import auth, pay
from sqlalchemy import func, select

from app.main import app
from app.order_models import Offer, Order
from app.schemas import Coordinates
from app.services import dispatch, locations

pytestmark = pytest.mark.integration


def ready(shop, key):
    client, actors, body, headers = shop
    response = client.post("/api/orders", headers={**headers, "Idempotency-Key": key}, json=body)
    order = response.json()["id"]
    assert pay(client, order, event=key).status_code == 200
    for target in ("ACCEPTED", "READY"):
        assert (
            client.post(
                f"/api/orders/{order}/status",
                headers=auth(actors["restaurants"][0]),
                json={"status": target},
            ).status_code
            == 200
        )
    return order


def test_expiration_rotates_even_after_every_rider_was_tried(shop, context):
    _, actors, _, _ = shop
    _, db = context
    cache = app.state.connections.redis
    order_id = UUID(ready(shop, "rotation"))
    near, far = [UUID(actor["id"]) for actor in actors["riders"]]
    try:
        locations.ping(cache, near, Coordinates(lat=5, lng=-12))
        locations.ping(cache, far, Coordinates(lat=5.01, lng=-12))
        with db.begin():
            order = db.get(Order, order_id, with_for_update=True)
            order.pickup_lat, order.pickup_lng = 5, -12
            for expected in (near, far, near, far):
                dispatch.reserve(db, cache, order, 5)
                live = db.scalars(select(Offer).filter_by(order_id=order_id, state="OPEN")).one()
                assert live.rider_id == expected
                live.expires_at = db.scalar(select(func.clock_timestamp())) - timedelta(seconds=1)
                db.flush()
    finally:
        for key in (locations.GEO, locations.SEEN):
            cache.zrem(key, str(near), str(far))


def test_rider_moves_during_lookup(shop, context, monkeypatch):
    _, actors, _, _ = shop
    _, db = context
    cache = app.state.connections.redis
    rider_id = UUID(actors["riders"][0]["id"])
    order_id = UUID(ready(shop, "moving"))
    original = locations.nearest

    def move_before_reservation(*args):
        candidates = original(*args)
        assert rider_id in candidates
        locations.ping(cache, rider_id, Coordinates(lat=-10, lng=40))
        return candidates

    try:
        locations.ping(cache, rider_id, Coordinates(lat=-11, lng=40))
        monkeypatch.setattr(locations, "nearest", move_before_reservation)
        with db.begin():
            order = db.get(Order, order_id, with_for_update=True)
            order.pickup_lat, order.pickup_lng = -11, 40
            dispatch.reserve(db, cache, order, 5)
            assert db.scalar(select(Offer).filter_by(order_id=order_id)) is None
            assert order.dispatch_at is not None
    finally:
        for key in (locations.GEO, locations.SEEN):
            cache.zrem(key, str(rider_id))


def test_timeout_capacity_and_completion(shop, context):
    client, actors, _, _ = shop
    _, db = context
    redis = app.state.connections.redis
    near, far = actors["riders"]

    def url(r):
        return f"/api/riders/{r['id']}/offers"

    def offers(r):
        return client.get(url(r), headers=auth(r)).json()["offers"]

    def accept(r, oid):
        return client.post(url(r) + f"/{oid}/accept", headers=auth(r))

    def run(order):
        with db.begin():
            row = db.get(Order, UUID(order), with_for_update=True, populate_existing=True)
            dispatch.reserve(db, redis, row, 5)

    first = ready(shop, "one")
    try:
        for rider, lat in [(near, -33.0), (far, -33.01)]:
            client.post(
                f"/api/riders/{rider['id']}/location",
                headers=auth(rider),
                json={"lat": lat, "lng": 18.4},
            ).raise_for_status()
        with db.begin():
            row = db.get(Order, UUID(first))
            row.pickup_lat, row.pickup_lng = -33, 18.4
        assert offers(near) == []
        run(first)
        pending = offers(near)[0]
        assert set(pending) == {"offer_id", "order_id"}
        assert pending["order_id"] == first and not offers(far)
        assert client.get(url(far), headers=auth(near)).status_code == 403
        with db.begin():
            item = db.get(Offer, UUID(pending["offer_id"]))
            assert item.expires_at - item.created_at == timedelta(seconds=30)
            item.expires_at = db.scalar(select(func.clock_timestamp())) - timedelta(seconds=1)
        assert accept(near, pending["offer_id"]).status_code == 409
        run(first)
        active = offers(far)[0]
        assert not offers(near)
        assert accept(near, active["offer_id"]).status_code == 404
        redis.zrem(locations.SEEN, far["id"])
        assert accept(far, active["offer_id"]).json()["error"]["code"] == "rider_offline"
        client.post(
            url(far).replace("/offers", "/location"),
            headers=auth(far),
            json={"lat": -33.01, "lng": 18.4},
        ).raise_for_status()
        assert accept(far, active["offer_id"]).json()["rider_id"] == far["id"]
        assert accept(far, active["offer_id"]).status_code == 200
        assert accept(near, pending["offer_id"]).status_code == 409
        second = ready(shop, "two")
        redis.zrem(locations.SEEN, near["id"])
        with db.begin():
            row = db.get(Order, UUID(second))
            row.pickup_lat, row.pickup_lng = -33, 18.4
        run(second)
        assert not offers(far)
        for target in ("PICKED_UP", "DELIVERED"):
            assert (
                client.post(
                    f"/api/orders/{first}/status", headers=auth(far), json={"status": target}
                ).status_code
                == 200
            )
        run(second)
        assert offers(far)[0]["order_id"] == second
    finally:
        for key in (locations.GEO, locations.SEEN):
            redis.zrem(key, near["id"], far["id"])
