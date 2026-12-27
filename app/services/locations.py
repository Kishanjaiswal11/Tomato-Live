import math
from uuid import UUID

from redis import Redis

from app.errors import ServiceError, require
from app.models import Role, User
from app.schemas import Coordinates

GEO = "tomato:riders:geo"
SEEN = "tomato:riders:seen"
TTL = 60


def owner(user: User, rider_id: UUID) -> None:
    require(user.role == Role.rider and user.id == rider_id)


def ping(redis: Redis, rider_id: UUID, point: Coordinates) -> None:
    if abs(point.lat) > 85.05112878:
        raise ServiceError(422, "outside_geo", "Latitude outside Redis GEO range")
    # Timestamp in Redis so the position and its freshness share one clock and write order.
    redis.eval(
        """
        local now = redis.call('TIME')
        redis.call('GEOADD', KEYS[1], ARGV[1], ARGV[2], ARGV[3])
        redis.call('ZADD', KEYS[2], now[1] + now[2] / 1000000, ARGV[3])
    """,
        2,
        GEO,
        SEEN,
        point.lng,
        point.lat,
        str(rider_id),
    )


def fresh(score: float | None, now: float) -> bool:
    return score is not None and score > now - TTL


def distance(lat: float, lng: float, target_lat: float, target_lng: float) -> float:
    """Great-circle distance in kilometres, using the Redis GEO Earth radius."""
    a = (
        math.sin(math.radians(target_lat - lat) / 2) ** 2
        + math.cos(math.radians(lat))
        * math.cos(math.radians(target_lat))
        * math.sin(math.radians(target_lng - lng) / 2) ** 2
    )
    return 2 * 6372.797560856 * math.asin(math.sqrt(min(1, a)))


def current(redis: Redis, rider_id: UUID) -> dict[str, float] | None:
    with redis.pipeline() as tx:
        tx.zscore(SEEN, str(rider_id))
        tx.geopos(GEO, str(rider_id))
        tx.time()
        score, positions, (seconds, micros) = tx.execute()
    if not fresh(score, seconds + micros / 1_000_000) or not positions[0]:
        return None
    lng, lat = positions[0]
    return {"lat": lat, "lng": lng, "seen_at": score}


def nearest(redis: Redis, lat: float, lng: float, radius: float) -> list[UUID]:
    members = redis.geosearch(
        GEO, longitude=lng, latitude=lat, radius=radius, unit="km", sort="ASC"
    )
    if not members:
        return []
    with redis.pipeline() as tx:
        tx.zmscore(SEEN, members)
        tx.time()
        scores, (seconds, micros) = tx.execute()
    now = seconds + micros / 1_000_000
    return [
        UUID(member.decode())
        for member, score in zip(members, scores, strict=True)
        if fresh(score, now)
    ]


def prune(redis: Redis) -> None:
    # Atomic comparison and removal avoids dropping a concurrent fresh ping.
    redis.eval(
        """
    local now = redis.call('TIME')
    local cutoff = now[1] + now[2] / 1000000 - ARGV[1]
    local stale = redis.call('ZRANGEBYSCORE', KEYS[1], '-inf', cutoff, 'LIMIT', 0, 500)
    for _, member in ipairs(stale) do
      redis.call('ZREM', KEYS[1], member)
      redis.call('ZREM', KEYS[2], member)
    end
    """,
        2,
        SEEN,
        GEO,
        TTL,
    )
