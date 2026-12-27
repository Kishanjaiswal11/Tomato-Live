from typing import Annotated
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, SecretStr, StringConstraints

from app.models import Role


class Input(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)


class Credentials(Input):
    username: Annotated[
        str,
        StringConstraints(
            strip_whitespace=True, min_length=3, max_length=64, pattern=r"^[a-zA-Z0-9_.-]+$"
        ),
    ]
    password: SecretStr = Field(min_length=12, max_length=128)


class Identity(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: UUID
    role: Role
    username: str | None


class Token(BaseModel):
    access_token: str
    token_type: str = "bearer"


class Coordinates(Input):
    lat: float = Field(ge=-90, le=90, allow_inf_nan=False)
    lng: float = Field(ge=-180, le=180, allow_inf_nan=False)


Count = Annotated[int, Field(ge=0, le=1000)]


class ActorRequest(Input):
    riders: Count
    restaurants: Count
    customers: Count
    near: Coordinates
    rider_capacity: int = Field(gt=0, le=2147483647)


class Actor(BaseModel):
    id: UUID
    token: str


class RiderActor(Actor):
    capacity: int


class ActorResponse(BaseModel):
    riders: list[RiderActor]
    restaurants: list[Actor]
    customers: list[Actor]
