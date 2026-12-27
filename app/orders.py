from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Header

from app.dependencies import CurrentUser, Database
from app.order_schemas import NewOrder, OrderView, StatusChange
from app.services import orders

router = APIRouter(prefix="/api/orders", tags=["Orders"])


@router.post("", status_code=201)
def create_order(
    body: NewOrder,
    db: Database,
    user: CurrentUser,
    key: Annotated[
        str, Header(alias="Idempotency-Key", min_length=1, max_length=128, pattern=r"^\S+$")
    ],
) -> OrderView:
    return OrderView.model_validate(orders.create(db, user, body, key))


@router.get("/{id}")
def read_order(id: UUID, db: Database, user: CurrentUser) -> OrderView:
    return OrderView.model_validate(orders.visible(db, user, id))


@router.post("/{id}/status")
def change_status(id: UUID, body: StatusChange, db: Database, user: CurrentUser) -> OrderView:
    return OrderView.model_validate(orders.change(db, user, id, body.status))
