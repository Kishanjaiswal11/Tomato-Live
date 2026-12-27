from uuid import UUID

from fastapi import APIRouter

from app.dependencies import Cache, CurrentUser, Database
from app.order_schemas import OrderView
from app.schemas import Coordinates
from app.services import dispatch, locations

router = APIRouter(prefix="/api/riders", tags=["Riders"])


@router.post("/{id}/location")
def update_location(
    id: UUID, body: Coordinates, user: CurrentUser, redis: Cache
) -> dict[str, bool]:
    locations.owner(user, id)
    locations.ping(redis, id, body)
    return {"online": True}


@router.get("/{id}/offers")
def offers(id: UUID, user: CurrentUser, db: Database) -> dict:
    locations.owner(user, id)
    return dispatch.list_offers(db, id)


@router.post("/{id}/offers/{offerId}/accept")
def accept(id: UUID, offerId: UUID, user: CurrentUser, db: Database, redis: Cache) -> OrderView:
    locations.owner(user, id)
    return OrderView.model_validate(dispatch.accept(db, redis, id, offerId))
