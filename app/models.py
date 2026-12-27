from datetime import datetime
from enum import StrEnum
from uuid import UUID, uuid4

from sqlalchemy import CheckConstraint, DateTime, Enum, String, UniqueConstraint, func
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column


class Base(DeclarativeBase):
    pass


class Role(StrEnum):
    customer = "customer"
    restaurant = "restaurant"
    rider = "rider"
    admin = "admin"


class User(Base):
    __tablename__ = "users"
    __table_args__ = (
        UniqueConstraint("id", "capacity", name="rider_capacity_key"),
        CheckConstraint(
            "(role = 'rider' AND capacity IS NOT NULL AND capacity > 0) OR "
            "(role <> 'rider' AND capacity IS NULL)",
            name="capacity_for_riders",
        ),
        CheckConstraint(
            "(lat IS NULL) = (lng IS NULL) AND lat BETWEEN -90 AND 90 AND lng BETWEEN -180 AND 180",
            name="valid_coordinates",
        ),
        CheckConstraint(
            "(username IS NOT NULL AND password_hash IS NOT NULL) OR "
            "(username IS NULL AND password_hash IS NULL AND role <> 'admin')",
            name="login_or_eval_actor",
        ),
    )

    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)
    role: Mapped[Role] = mapped_column(Enum(Role, native_enum=False, create_constraint=True))
    username: Mapped[str | None] = mapped_column(String(64), unique=True)
    password_hash: Mapped[str | None]
    capacity: Mapped[int | None]
    # Initial actor coordinates are separate from live rider pings.
    lat: Mapped[float | None]
    lng: Mapped[float | None]
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
