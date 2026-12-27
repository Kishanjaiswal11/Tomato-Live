import math
from uuid import UUID

from redis import Redis
from sqlalchemy.orm import Session

from app.db import Connections
from app.errors import require
from app.models import Role, User
from app.order_models import Order, Status
from app.services.locations import current, distance
from app.services.orders import find


def snapshot(order: Order, redis: Redis, speed: float) -> dict:
    location = None
    eta = 0 if order.status == Status.DELIVERED else None
    if order.rider_id and order.status in (Status.READY, Status.PICKED_UP):
        location = current(redis, order.rider_id)
        if location:
            lat, lng = location["lat"], location["lng"]
            km = 0
            if order.status == Status.READY:
                km = distance(lat, lng, order.pickup_lat, order.pickup_lng)
                lat, lng = order.pickup_lat, order.pickup_lng
            km += distance(lat, lng, order.drop_lat, order.drop_lng)
            eta = math.ceil(km * 3600 / speed)
    return {
        "order_id": str(order.id),
        "status": order.status.value,
        "rider_id": str(order.rider_id) if order.rider_id else None,
        "location": location,
        "eta_seconds": eta,
    }


def read_snapshot(resources: Connections, order_id: UUID, customer_id: UUID, speed: float) -> dict:
    with Session(resources.engine) as db:
        order = find(db, order_id)
        customer = db.get(User, customer_id)
        require(
            customer is not None
            and customer.role == Role.customer
            and order.customer_id == customer_id
        )
        return snapshot(order, resources.redis, speed)
