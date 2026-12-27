import hmac
import re
import time
from typing import Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, ValidationError
from sqlalchemy import func, select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.orm import Session

from app.errors import ServiceError
from app.order_models import Payment, Status
from app.services.orders import find


class PaymentData(BaseModel):
    model_config = ConfigDict(extra="forbid")
    order_id: UUID
    amount: int = Field(strict=True, gt=0, le=2147483647)


class Event(BaseModel):
    model_config = ConfigDict(extra="forbid")
    id: str = Field(min_length=1, max_length=255, pattern=r"^\S+$")
    type: Literal["payment.succeeded"]
    data: PaymentData


def verify(raw: bytes, signature: str, secret: str) -> Event:
    fields = re.fullmatch(r"t=(\d{1,12}),\s*v1=([a-fA-F0-9]{64})", signature, flags=re.ASCII)
    if not fields or abs(int(time.time()) - int(fields[1])) > 300:
        raise ServiceError(401, "invalid_signature", "Invalid or expired signature")
    digest = hmac.digest(secret.encode(), fields[1].encode() + b"." + raw, "sha256")
    if not hmac.compare_digest(digest, bytes.fromhex(fields[2])):
        raise ServiceError(401, "invalid_signature", "Invalid or expired signature")
    try:
        return Event.model_validate_json(raw)
    except ValidationError as exc:
        raise ServiceError(422, "invalid_event", "Expected a payment.succeeded event") from exc


def process(db: Session, event: Event) -> dict[str, bool]:
    order = find(db, event.data.order_id, lock=True)
    if (
        order.paid_at is not None
        or order.status != Status.PLACED
        or event.data.amount != order.total
    ):
        raise ServiceError(409, "payment_conflict", "Order cannot receive this payment")
    saved = db.scalar(
        insert(Payment)
        .values(event_id=event.id, amount=event.data.amount, order_id=order.id)
        .on_conflict_do_nothing()
        .returning(Payment.event_id)
    )
    if not saved:
        raise ServiceError(409, "duplicate_event", "Event already processed")
    order.paid_at = db.scalar(select(func.clock_timestamp()))
    db.commit()
    return {"received": True}
