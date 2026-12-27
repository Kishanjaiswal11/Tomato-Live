from uuid import UUID

import pytest
from helpers import auth

from app.main import app
from app.services import locations as loc

pytestmark = pytest.mark.integration


def test_ping_boundary_and_ownership(shop):
    client, actors, _, _ = shop
    rider, other = actors["riders"]
    who = UUID(rider["id"])
    url = f"/api/riders/{who}/location"
    point = {"lat": 12.97, "lng": 77.59}
    redis = app.state.connections.redis
    assert client.post(url, headers=auth(other), json=point).status_code == 403
    assert client.post(url, headers=auth(rider), json={**point, "lat": 90}).status_code == 422
    try:
        assert client.post(url, headers=auth(rider), json=point).status_code == 200
        assert who in loc.nearest(redis, **point, radius=1)
        assert loc.current(redis, who)["lat"] == pytest.approx(point["lat"], abs=1e-5)
        assert [loc.fresh(100, 100 + n) for n in (59, 60, 61)] == [True, False, False]
        redis.zadd(loc.SEEN, {str(who): redis.time()[0] - 60})
        assert not loc.current(redis, who)
        assert who not in loc.nearest(redis, **point, radius=1)
        assert (
            client.post(url, headers=auth(rider), json={**point, "lng": 77.75}).status_code == 200
        )
        assert who not in loc.nearest(redis, **point, radius=1)
        assert loc.current(redis, who)
    finally:
        redis.zrem(loc.GEO, str(who))
        redis.zrem(loc.SEEN, str(who))
