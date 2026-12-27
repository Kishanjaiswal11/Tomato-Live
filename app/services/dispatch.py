from datetime import timedelta
from uuid import UUID

from redis import Redis
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.errors import ServiceError, require
from app.models import User
from app.order_models import Offer, Order, Status
from app.services import locations
from app.services.orders import find


def reserve(db: Session, redis: Redis, order: Order, radius: float) -> None:
    """Caller holds the order lock. Lock each candidate before reading occupied slots."""
    if order.status != Status.READY or order.rider_id is not None:
        return
    now = db.scalar(select(func.clock_timestamp()))
    previous = db.scalars(
        select(Offer).filter_by(order_id=order.id).order_by(Offer.created_at.desc()).limit(100)
    ).all()
    if previous and previous[0].state == "OPEN":
        last = previous[0]
        if last.expires_at > now:
            order.dispatch_at = last.expires_at
            return
        last.state = "EXPIRED"
        db.flush()
    candidates = locations.nearest(redis, order.pickup_lat, order.pickup_lng, radius)
    # Rotate through eligible riders before retrying a previously timed-out rider.
    last_attempt = {}
    for item in previous:
        last_attempt.setdefault(item.rider_id, item.created_at.timestamp())
    if candidates:
        occupied = dict(
            db.execute(
                select(Offer.rider_id, func.count())
                .where(Offer.rider_id.in_(candidates), Offer.state.in_(("OPEN", "ASSIGNED")))
                .group_by(Offer.rider_id)
            ).all()
        )
        capacities = dict(
            db.execute(select(User.id, User.capacity).where(User.id.in_(candidates))).all()
        )
        for rider_id in sorted(candidates, key=lambda rid: last_attempt.get(rid, 0)):
            if occupied.get(rider_id, 0) >= (capacities.get(rider_id) or 0):
                continue
            rider = db.scalar(select(User).filter_by(id=rider_id).with_for_update(skip_locked=True))
            if rider is None:
                continue
            used = set(
                db.scalars(
                    select(Offer.slot).where(
                        Offer.rider_id == rider_id, Offer.state.in_(("OPEN", "ASSIGNED"))
                    )
                )
            )
            if len(used) >= rider.capacity:
                continue
            position = locations.current(redis, rider_id)
            if (
                not position
                or locations.distance(
                    order.pickup_lat, order.pickup_lng, position["lat"], position["lng"]
                )
                > radius
            ):
                continue
            slot = next(i for i in range(1, len(used) + 2) if i not in used)
            start = db.scalar(select(func.clock_timestamp()))
            order.dispatch_at = start + timedelta(seconds=30)
            db.add(
                Offer(
                    order_id=order.id,
                    rider_id=rider_id,
                    capacity=rider.capacity,
                    slot=slot,
                    created_at=start,
                    expires_at=order.dispatch_at,
                )
            )
            return
    order.dispatch_at = now + timedelta(seconds=2)


def dispatch_one(db: Session, redis: Redis, radius: float) -> bool:
    order = db.scalar(
        select(Order)
        .where(
            Order.status == Status.READY, Order.rider_id.is_(None), Order.dispatch_at <= func.now()
        )
        .order_by(Order.dispatch_at)
        .limit(1)
        .with_for_update(skip_locked=True)
    )
    if not order:
        return False
    reserve(db, redis, order, radius)
    return True


def list_offers(db: Session, rider_id: UUID) -> dict:
    rows = db.execute(
        select(Offer.id, Offer.order_id).where(
            Offer.rider_id == rider_id,
            Offer.state == "OPEN",
            Offer.expires_at > func.clock_timestamp(),
        )
    )
    return {"offers": [{"offer_id": oid, "order_id": order_id} for oid, order_id in rows]}


def accept(db: Session, redis: Redis, rider_id: UUID, offer_id: UUID) -> Order:
    order_id = db.scalar(select(Offer.order_id).filter_by(id=offer_id, rider_id=rider_id))
    if not order_id:
        raise ServiceError(404, "missing_offer", "Offer not found")
    order = find(db, order_id, lock=True)
    offer = db.get(Offer, offer_id, with_for_update=True, populate_existing=True)
    require(offer.rider_id == rider_id)
    if offer.state in ("ASSIGNED", "DONE") and order.rider_id == rider_id:
        return order
    if offer.state != "OPEN" or order.status != Status.READY or order.rider_id:
        raise ServiceError(409, "invalid_offer", "Offer expired or unavailable")
    position = locations.current(redis, rider_id)
    if offer.expires_at <= db.scalar(select(func.clock_timestamp())):
        raise ServiceError(409, "invalid_offer", "Offer expired or unavailable")
    if not position:
        raise ServiceError(409, "rider_offline", "Send a fresh location before accepting")
    offer.state = "ASSIGNED"
    order.rider_id = rider_id
    order.dispatch_at = None
    db.commit()
    return order
