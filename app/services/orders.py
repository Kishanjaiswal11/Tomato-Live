from hashlib import sha256
from uuid import UUID

from sqlalchemy import func, select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.orm import Session

from app.errors import ServiceError, require
from app.models import Role, User
from app.order_models import Offer, Order, Status, Transition
from app.order_schemas import NewOrder

NEXT = {
    Status.PLACED: {Status.ACCEPTED, Status.CANCELLED},
    Status.ACCEPTED: {Status.READY, Status.CANCELLED},
    Status.READY: {Status.PICKED_UP},
    Status.PICKED_UP: {Status.DELIVERED},
}


def create(db: Session, user: User, body: NewOrder, key: str) -> Order:
    require(user.role == Role.customer)
    restaurant = db.get(User, body.restaurant_id)
    if not restaurant or restaurant.role != Role.restaurant:
        raise ServiceError(404, "restaurant_missing", "Restaurant not found")
    destination = body.delivery or user
    if destination.lat is None or restaurant.lat is None:
        raise ServiceError(
            422, "coordinates_required", "Provide delivery and restaurant coordinates"
        )
    digest = sha256(body.model_dump_json().encode()).hexdigest()
    statement = (
        insert(Order)
        .values(
            customer_id=user.id,
            restaurant_id=body.restaurant_id,
            total=body.total,
            pickup_lat=restaurant.lat,
            pickup_lng=restaurant.lng,
            drop_lat=destination.lat,
            drop_lng=destination.lng,
            request_key=key,
            fingerprint=digest,
        )
        .on_conflict_do_nothing(constraint="customer_request")
        .returning(Order)
    )
    order = db.scalar(statement)
    if order is None:
        order = db.scalars(select(Order).filter_by(customer_id=user.id, request_key=key)).one()
        if order.fingerprint != digest:
            raise ServiceError(
                409, "key_reused", "Idempotency key already used with different data"
            )
    else:
        db.add(Transition(order_id=order.id, status=order.status, actor_id=user.id))
    db.commit()
    return order


def find(db: Session, order_id: UUID, *, lock: bool = False) -> Order:
    order = db.get(Order, order_id, with_for_update=lock, populate_existing=lock)
    if order is None:
        raise ServiceError(404, "order_missing", "Order not found")
    return order


def visible(db: Session, user: User, order_id: UUID) -> Order:
    order = find(db, order_id)
    require(
        user.role == Role.admin
        or user.id in (order.customer_id, order.restaurant_id, order.rider_id)
    )
    return order


def change(db: Session, user: User, order_id: UUID, target: Status) -> Order:
    order = find(db, order_id, lock=True)
    if target == Status.CANCELLED:
        require(user.id in (order.customer_id, order.restaurant_id) or user.role == Role.admin)
    elif target in (Status.PICKED_UP, Status.DELIVERED):
        require(user.role == Role.rider and user.id == order.rider_id)
    else:
        require(user.role == Role.restaurant and user.id == order.restaurant_id)
    if target == Status.PLACED:
        raise ServiceError(409, "invalid_transition", "PLACED is only valid at creation")
    if order.status == target:
        return order
    if target not in NEXT.get(order.status, set()):
        raise ServiceError(409, "invalid_transition", "Illegal order status change")
    if target == Status.ACCEPTED and not order.paid_at:
        raise ServiceError(409, "unpaid", "Payment required before acceptance")
    order.status = target
    order.changed_at = db.scalar(select(func.clock_timestamp()))
    if target == Status.READY:
        order.dispatch_at = order.changed_at
    if target == Status.DELIVERED:
        assignment = db.scalars(select(Offer).filter_by(order_id=order.id, state="ASSIGNED")).one()
        assignment.state = "DONE"
    db.add(Transition(order_id=order.id, status=target, actor_id=user.id))
    db.commit()
    return order
