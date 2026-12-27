from collections.abc import Iterator
from typing import Annotated

from fastapi import Depends, Request
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from redis import Redis
from sqlalchemy.orm import Session

from app.config import Settings
from app.errors import ServiceError, unauthorized
from app.models import User
from app.security import read_token


def settings(request: Request) -> Settings:
    return request.app.state.settings


def session(request: Request) -> Iterator[Session]:
    with Session(request.app.state.connections.engine, expire_on_commit=False) as db:
        yield db


Database = Annotated[Session, Depends(session)]


def cache(request: Request) -> Redis:
    return request.app.state.connections.redis


Cache = Annotated[Redis, Depends(cache)]
Config = Annotated[Settings, Depends(settings)]
Bearer = Annotated[HTTPAuthorizationCredentials | None, Depends(HTTPBearer(auto_error=False))]


def current_user(db: Database, config: Config, credentials: Bearer) -> User:
    if not credentials:
        raise unauthorized()
    user_id, role = read_token(credentials.credentials, config)
    user = db.get(User, user_id)
    if user is None or user.role != role:
        raise unauthorized()
    return user


CurrentUser = Annotated[User, Depends(current_user)]


def require_eval(config: Config) -> None:
    if not config.enable_eval_actors:
        raise ServiceError(404, "http_404", "Not Found")
