from datetime import UTC, datetime, timedelta
from uuid import UUID

import jwt
from pwdlib import PasswordHash

from app.config import Settings
from app.errors import unauthorized
from app.models import Role, User

passwords = PasswordHash.recommended()
ISSUER = "tomato-live"
AUDIENCE = "tomato-live-api"


def issue_token(user: User, settings: Settings) -> str:
    now = datetime.now(UTC)
    return jwt.encode(
        {
            "sub": str(user.id),
            "role": user.role.value,
            "iss": ISSUER,
            "aud": AUDIENCE,
            "iat": now,
            "exp": now + timedelta(minutes=settings.jwt_ttl_minutes),
        },
        settings.jwt_secret.get_secret_value(),
        algorithm="HS256",
    )


def read_token(token: str, settings: Settings) -> tuple[UUID, Role]:
    try:
        claims = jwt.decode(
            token,
            settings.jwt_secret.get_secret_value(),
            algorithms=["HS256"],
            issuer=ISSUER,
            audience=AUDIENCE,
            options={"require": ["sub", "role", "exp", "iat"]},
        )
        return UUID(claims["sub"]), Role(claims["role"])
    except (jwt.InvalidTokenError, ValueError, TypeError, AttributeError) as exc:
        raise unauthorized() from exc
