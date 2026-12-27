from datetime import datetime
from enum import StrEnum
from uuid import UUID, uuid4

from sqlalchemy import (
    CheckConstraint,
    DateTime,
    Enum,
    ForeignKey,
    ForeignKeyConstraint,
    Index,
    String,
    UniqueConstraint,
    func,
    text,
)
from sqlalchemy.orm import Mapped, mapped_column

from app.models import Base


class Status(StrEnum):
    PLACED = "PLACED"
    ACCEPTED = "ACCEPTED"
    READY = "READY"
    PICKED_UP = "PICKED_UP"
    DELIVERED = "DELIVERED"
    CANCELLED = "CANCELLED"


def status_type() -> Enum:
    return Enum(Status, native_enum=False, create_constraint=True)


class Order(Base):
    __tablename__ = "orders"
    __table_args__ = (
        UniqueConstraint("customer_id", "request_key", name="customer_request"),
        CheckConstraint("total > 0", name="positive_total"),
        CheckConstraint(
            "status IN ('PLACED','CANCELLED') OR paid_at IS NOT NULL", name="paid_first"
        ),
        CheckConstraint(
            "status NOT IN ('PICKED_UP','DELIVERED') OR rider_id IS NOT NULL", name="assigned_first"
        ),
        CheckConstraint(
            "pickup_lat BETWEEN -90 AND 90 AND pickup_lng BETWEEN -180 AND 180 "
            "AND drop_lat BETWEEN -90 AND 90 AND drop_lng BETWEEN -180 AND 180",
            name="order_coordinates",
        ),
        Index("dispatch_due", "status", "dispatch_at"),
    )

    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)
    customer_id: Mapped[UUID] = mapped_column(ForeignKey("users.id"))
    restaurant_id: Mapped[UUID] = mapped_column(ForeignKey("users.id"))
    rider_id: Mapped[UUID | None] = mapped_column(ForeignKey("users.id"))
    request_key: Mapped[str] = mapped_column(String(128))
    fingerprint: Mapped[str] = mapped_column(String(64))
    total: Mapped[int]
    pickup_lat: Mapped[float]
    pickup_lng: Mapped[float]
    drop_lat: Mapped[float]
    drop_lng: Mapped[float]
    status: Mapped[Status] = mapped_column(status_type(), default=Status.PLACED)
    paid_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    dispatch_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.clock_timestamp()
    )
    changed_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.clock_timestamp()
    )


class Transition(Base):
    __tablename__ = "order_history"
    order_id: Mapped[UUID] = mapped_column(ForeignKey("orders.id"), primary_key=True)
    status: Mapped[Status] = mapped_column(status_type(), primary_key=True)
    actor_id: Mapped[UUID] = mapped_column(ForeignKey("users.id"))
    at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.clock_timestamp()
    )


class Payment(Base):
    __tablename__ = "payments"
    event_id: Mapped[str] = mapped_column(String(255), primary_key=True)
    order_id: Mapped[UUID] = mapped_column(ForeignKey("orders.id"), unique=True)
    amount: Mapped[int] = mapped_column(CheckConstraint("amount > 0", name="positive_payment"))
    received_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.clock_timestamp()
    )


class Offer(Base):
    __tablename__ = "offers"
    __table_args__ = (
        ForeignKeyConstraint(["rider_id", "capacity"], ["users.id", "users.capacity"]),
        CheckConstraint("slot BETWEEN 1 AND capacity", name="slot_within_capacity"),
        CheckConstraint("state IN ('OPEN','ASSIGNED','EXPIRED','DONE')", name="offer_states"),
        Index(
            "one_live_offer",
            "order_id",
            unique=True,
            postgresql_where=text("state IN ('OPEN','ASSIGNED')"),
        ),
        Index(
            "one_live_slot",
            "rider_id",
            "slot",
            unique=True,
            postgresql_where=text("state IN ('OPEN','ASSIGNED')"),
        ),
        Index("offer_history", "order_id", "created_at"),
    )
    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)
    order_id: Mapped[UUID] = mapped_column(ForeignKey("orders.id"))
    rider_id: Mapped[UUID]
    capacity: Mapped[int]
    slot: Mapped[int]
    state: Mapped[str] = mapped_column(String(12), default="OPEN")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
