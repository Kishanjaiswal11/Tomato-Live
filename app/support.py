from uuid import UUID

from fastapi import APIRouter
from pydantic import BaseModel, ConfigDict, Field

from app.dependencies import Cache, Config, CurrentUser, Database
from app.errors import require
from app.models import Role
from app.services import orders, support

router = APIRouter(tags=["Support"])


class Question(BaseModel):
    model_config = ConfigDict(extra="forbid")
    order_id: UUID
    question: str = Field(min_length=1, max_length=500)


@router.post("/api/support/ask")
def ask(body: Question, db: Database, user: CurrentUser, redis: Cache, config: Config) -> dict:
    return support.ask(db, redis, config, user, body.order_id, body.question)


@router.get("/api/ops/orders/{id}/delay")
def delay(id: UUID, db: Database, user: CurrentUser, config: Config) -> dict:
    require(user.role == Role.admin)
    return {
        "order_id": id,
        "delay_class": support.classify(orders.find(db, id), config.delay_stage_minutes),
    }
