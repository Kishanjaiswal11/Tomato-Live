from datetime import UTC, datetime, timedelta
from secrets import token_hex
from uuid import UUID, uuid4

import jwt
import pytest
from fastapi.testclient import TestClient
from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError

from app.main import app
from app.models import Role, User
from app.schemas import Credentials
from app.services.accounts import create_account

pytestmark = pytest.mark.integration
ACTORS = {
    "riders": 2,
    "customers": 1,
    "restaurants": 1,
    "near": {"lat": 12.9716, "lng": 77.5946},
    "rider_capacity": 2,
}


def bearer(token: str) -> dict[str, str]:
    return {"Authorization": f"Bearer {token}"}


def test_registration_and_login(context) -> None:
    client, db = context
    creds = {"username": uuid4().hex, "password": token_hex(16)}
    response = client.post("/api/auth/register", json=creds)
    assert response.status_code == 201
    identity = response.json()
    assert set(identity) == {"id", "role", "username"}
    assert identity["role"] == "customer"
    stored = db.get(User, UUID(identity["id"]))
    assert stored.password_hash.startswith("$argon2id$")
    assert creds["password"] not in stored.password_hash
    duplicate = client.post(
        "/api/auth/register", json={**creds, "username": creds["username"].upper()}
    )
    assert duplicate.status_code == 409
    assert duplicate.json()["error"]["code"] == "username_taken"
    wrong = client.post("/api/auth/login", json={**creds, "password": token_hex(16)})
    assert wrong.status_code == 401
    authenticated = client.post("/api/auth/login", json=creds)
    assert authenticated.status_code == 200
    assert authenticated.headers["cache-control"] == "no-store"
    headers = bearer(authenticated.json()["access_token"])
    assert client.get("/api/auth/me", headers=headers).json() == identity
    assert client.get("/api/users/" + identity["id"], headers=headers).json() == identity
    assert client.get(f"/api/users/{uuid4()}", headers=headers).status_code == 403
    assert client.get("/api/users/not-a-uuid", headers=headers).status_code == 422


def test_errors(context) -> None:
    client, _ = context
    creds = {"username": uuid4().hex, "password": token_hex(16)}
    cases = [
        (client.post("/api/auth/register", json={**creds, "role": "admin"}), 422),
        (client.post("/api/auth/register", json={**creds, "password": "short"}), 422),
        (client.post("/api/auth/login", json=creds), 401),
        (client.get("/api/auth/me"), 401),
        (client.get("/api/auth/me", headers=bearer("invalid")), 401),
        (client.get("/missing"), 404),
        (client.get("/api/auth/login"), 405),
    ]
    for response, expected in cases:
        assert response.status_code == expected
        assert set(response.json()) == {"error"}
        assert set(response.json()["error"]) == {"code", "message"}
        assert creds["password"] not in response.text


def test_local_admin_login_and_permissions(context) -> None:
    client, db = context
    creds = {"username": uuid4().hex, "password": token_hex(16)}
    create_account(db, Credentials(**creds), Role.admin)
    login = client.post("/api/auth/login", json=creds)
    headers = bearer(login.json()["access_token"])
    assert client.get("/api/auth/me", headers=headers).json()["role"] == "admin"
    customer = client.post("/api/eval/actors", json=ACTORS).json()["customers"][0]
    assert client.get("/api/users/" + customer["id"], headers=headers).json()["role"] == "customer"
    assert client.get(f"/api/users/{uuid4()}", headers=headers).status_code == 404


def test_eval_disabled(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("ENABLE_EVAL_ACTORS", "false")
    with TestClient(app) as client:
        assert client.post("/api/eval/actors", json=ACTORS).status_code == 404


def test_eval_contract_and_ownership(context) -> None:
    client, db = context
    response = client.post("/api/eval/actors", json=ACTORS)
    assert response.status_code == 200
    actors = response.json()
    assert response.headers["cache-control"] == "no-store"
    assert set(actors) == {"customers", "restaurants", "riders"}
    ids = set()
    for group, members in actors.items():
        assert len(members) == ACTORS[group]
        for actor in members:
            assert set(actor) == (
                {"id", "token", "capacity"} if group == "riders" else {"id", "token"}
            )
            headers = bearer(actor["token"])
            me = client.get("/api/auth/me", headers=headers)
            assert me.json() == {"id": actor["id"], "role": group[:-1], "username": None}
            assert client.get(f"/api/users/{uuid4()}", headers=headers).status_code == 403
            record = db.get(User, UUID(actor["id"]))
            assert abs(record.lat - ACTORS["near"]["lat"]) <= 0.00101
            assert abs(record.lng - ACTORS["near"]["lng"]) <= 0.00101
            if group == "riders":
                assert record.capacity == actor["capacity"] == 2
            ids.add(record.id)
    assert len(ids) == 4


def test_invalid_seed_requests_are_atomic(context) -> None:
    client, db = context
    count = select(func.count()).select_from(User)
    before = db.scalar(count)
    for change in (
        {"near": {"lat": 91, "lng": 0}},
        {"riders": -1},
        {"customers": True},
        {"rider_capacity": 0},
        {"admins": 1},
    ):
        assert client.post("/api/eval/actors", json={**ACTORS, **change}).status_code == 422
    assert db.scalar(count) == before


def test_expiry_signature_and_stale_role(context) -> None:
    client, _ = context
    actor = client.post("/api/eval/actors", json=ACTORS).json()["customers"][0]
    key = app.state.settings.jwt_secret.get_secret_value()
    claims = jwt.decode(actor["token"], key, algorithms=["HS256"], audience="tomato-live-api")
    expired = datetime.now(UTC) - timedelta(minutes=5)
    for values, signing_key in [
        ({**claims, "exp": expired}, key),
        (claims, token_hex(32)),
        ({**claims, "role": "admin"}, key),
        ({**claims, "sub": str(uuid4())}, key),
    ]:
        token = jwt.encode(values, signing_key, algorithm="HS256")
        assert client.get("/api/auth/me", headers=bearer(token)).status_code == 401


@pytest.mark.parametrize("role,capacity", [(Role.rider, 0), (Role.rider, None), (Role.customer, 1)])
def test_capacity_constraint(context, role: Role, capacity: int | None) -> None:
    _, db = context
    with pytest.raises(IntegrityError), db.begin():
        db.add(User(role=role, capacity=capacity))


def test_evaluator_batch(context) -> None:
    client, _ = context
    request = {**ACTORS, "riders": 100, "customers": 300, "restaurants": 5}
    response = client.post("/api/eval/actors", json=request)
    assert response.status_code == 200
    assert {k: len(v) for k, v in response.json().items()} == {
        "riders": 100,
        "customers": 300,
        "restaurants": 5,
    }
