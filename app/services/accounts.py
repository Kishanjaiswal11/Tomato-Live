from secrets import token_hex
from threading import BoundedSemaphore
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.errors import ServiceError, require, unauthorized
from app.models import Role, User
from app.schemas import Coordinates, Credentials
from app.security import passwords

# Keep a missing username on the same password verification path.
_dummy_hash = passwords.hash(token_hex(32))
# Bound concurrent Argon2 memory use on the local 8 GB machine.
_password_slots = BoundedSemaphore(2)


def create_account(
    db: Session,
    credentials: Credentials,
    role: Role,
    capacity: int | None = None,
    location: Coordinates | None = None,
) -> User:
    with _password_slots:
        digest = passwords.hash(credentials.password.get_secret_value())
    user = User(
        username=credentials.username.lower(),
        password_hash=digest,
        role=role,
        capacity=capacity,
        lat=location.lat if location else None,
        lng=location.lng if location else None,
    )
    try:
        with db.begin():
            db.add(user)
            db.flush()
    except IntegrityError as exc:
        if getattr(exc.orig, "sqlstate", None) == "23505":
            raise ServiceError(409, "username_taken", "Username already registered") from exc
        raise
    return user


def authenticate(db: Session, credentials: Credentials) -> User:
    user = db.scalar(select(User).where(User.username == credentials.username.lower()))
    digest = user.password_hash if user else _dummy_hash
    with _password_slots:
        valid = passwords.verify(credentials.password.get_secret_value(), digest)
    if not valid or user is None:
        raise unauthorized()
    return user


def visible_identity(db: Session, viewer: User, user_id: UUID) -> User:
    require(viewer.id == user_id or viewer.role == Role.admin)
    user = db.get(User, user_id)
    if user is None:
        raise ServiceError(404, "user_not_found", "User not found")
    return user
