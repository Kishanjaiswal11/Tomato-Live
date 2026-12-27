from uuid import UUID

from fastapi import APIRouter, Depends, Response

from app.dependencies import Config, CurrentUser, Database, require_eval
from app.models import Role
from app.schemas import ActorRequest, ActorResponse, Credentials, Identity, Token
from app.security import issue_token
from app.services.accounts import authenticate, create_account, visible_identity
from app.services.actors import create_actors

router = APIRouter(prefix="/api", tags=["Identity"])


@router.post("/auth/register", status_code=201)
def register(body: Credentials, db: Database) -> Identity:
    """Register a customer. Privileged roles require local provisioning."""
    return Identity.model_validate(create_account(db, body, Role.customer))


@router.post("/auth/login")
def login(body: Credentials, db: Database, config: Config, response: Response) -> Token:
    """Exchange credentials for a bearer token."""
    response.headers["Cache-Control"] = "no-store"
    return Token(access_token=issue_token(authenticate(db, body), config))


@router.get("/auth/me")
def me(viewer: CurrentUser) -> Identity:
    return Identity.model_validate(viewer)


@router.get("/users/{user_id}")
def identity(user_id: UUID, db: Database, viewer: CurrentUser) -> Identity:
    """Read your own identity. Admins can read other identities."""
    return Identity.model_validate(visible_identity(db, viewer, user_id))


@router.post("/eval/actors", dependencies=[Depends(require_eval)], tags=["Evaluation"])
def actors(body: ActorRequest, db: Database, config: Config, response: Response) -> ActorResponse:
    """Create fresh evaluator actors when ENABLE_EVAL_ACTORS is enabled."""
    response.headers["Cache-Control"] = "no-store"
    return create_actors(db, body, config)
