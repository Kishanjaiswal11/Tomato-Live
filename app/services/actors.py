from random import uniform

from sqlalchemy.orm import Session

from app.config import Settings
from app.errors import ServiceError
from app.models import Role, User
from app.schemas import Actor, ActorRequest, ActorResponse, RiderActor
from app.security import issue_token


def create_actors(db: Session, data: ActorRequest, settings: Settings) -> ActorResponse:
    if abs(data.near.lat) > 85.05112878:
        raise ServiceError(422, "outside_geo", "Latitude outside Redis GEO range")
    result = ActorResponse(riders=[], restaurants=[], customers=[])
    users = []
    for role, count in (
        (Role.rider, data.riders),
        (Role.restaurant, data.restaurants),
        (Role.customer, data.customers),
    ):
        for _ in range(count):
            users.append(
                User(
                    role=role,
                    lat=max(-85.05112878, min(85.05112878, data.near.lat + uniform(-0.001, 0.001))),
                    lng=max(-180, min(180, data.near.lng + uniform(-0.001, 0.001))),
                    capacity=data.rider_capacity if role == Role.rider else None,
                )
            )

    with db.begin():
        db.add_all(users)
        db.flush()
        for user in users:
            token = issue_token(user, settings)
            if user.role == Role.rider:
                result.riders.append(
                    RiderActor(id=user.id, token=token, capacity=data.rider_capacity)
                )
            elif user.role == Role.restaurant:
                result.restaurants.append(Actor(id=user.id, token=token))
            else:
                result.customers.append(Actor(id=user.id, token=token))
    return result
