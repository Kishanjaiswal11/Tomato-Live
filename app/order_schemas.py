from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, PositiveInt

from app.order_models import Status
from app.schemas import Coordinates


class NewOrder(BaseModel):
    model_config = ConfigDict(extra="forbid")
    restaurant_id: UUID
    total: PositiveInt = Field(strict=True, le=2147483647)
    delivery: Coordinates | None = None


class StatusChange(BaseModel):
    model_config = ConfigDict(extra="forbid")
    status: Status


class OrderView(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: UUID
    customer_id: UUID
    restaurant_id: UUID
    rider_id: UUID | None
    status: Status
    total: int
