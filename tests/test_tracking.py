from uuid import UUID

import pytest
from helpers import auth

from app.main import app
from app.order_models import Order, Status
from app.schemas import Coordinates
from app.services import locations
from app.services.tracking import snapshot

pytestmark = pytest.mark.integration


def test_private_stream(shop):
    client, actors, body, headers = shop
    order = client.post("/api/orders", headers=headers, json=body).json()
    path = "/api/orders/" + order["id"]
    assert client.get(path + "/track", headers=auth(actors["customers"][1])).status_code == 403
    client.post(path + "/status", headers=headers, json={"status": "CANCELLED"}).raise_for_status()
    result = client.get(path + "/track", headers=headers)
    assert result.headers["content-type"].startswith("text/event-stream")
    assert "event: order" in result.text and "CANCELLED" in result.text


def test_movement_changes_eta(shop):
    rider = UUID(shop[1]["riders"][0]["id"])
    redis = app.state.connections.redis
    order = Order(rider_id=rider, status=Status.PICKED_UP, drop_lat=10, drop_lng=20)
    try:
        assert snapshot(order, redis, 20)["eta_seconds"] is None
        locations.ping(redis, rider, Coordinates(lat=10.01, lng=20))
        far = snapshot(order, redis, 20)
        locations.ping(redis, rider, Coordinates(lat=10.005, lng=20))
        near = snapshot(order, redis, 20)
        assert 95 < near["eta_seconds"] < 105 < far["eta_seconds"] < 205
    finally:
        for key in (locations.GEO, locations.SEEN):
            redis.zrem(key, str(rider))
