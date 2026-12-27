from collections.abc import Iterator

import pytest
from fastapi.testclient import TestClient
from helpers import auth
from sqlalchemy.orm import Session

from app.dependencies import session
from app.main import app


@pytest.fixture
def context(monkeypatch: pytest.MonkeyPatch) -> Iterator[tuple[TestClient, Session]]:
    monkeypatch.setenv("ENABLE_EVAL_ACTORS", "true")
    with TestClient(app) as client:
        with app.state.connections.engine.connect() as connection:
            transaction = connection.begin()

            def test_session() -> Iterator[Session]:
                with Session(
                    connection, expire_on_commit=False, join_transaction_mode="create_savepoint"
                ) as db:
                    yield db

            app.dependency_overrides[session] = test_session
            try:
                with Session(
                    connection, expire_on_commit=False, join_transaction_mode="create_savepoint"
                ) as db:
                    yield client, db
            finally:
                app.dependency_overrides.pop(session)
                transaction.rollback()


@pytest.fixture
def shop(context):
    client, _ = context
    actors = client.post(
        "/api/eval/actors",
        json={
            "restaurants": 1,
            "customers": 2,
            "riders": 2,
            "near": {"lat": 12.9716, "lng": 77.5946},
            "rider_capacity": 1,
        },
    ).json()
    store = actors["restaurants"][0]
    body = {"restaurant_id": store["id"], "total": 300}
    headers = {**auth(actors["customers"][0]), "Idempotency-Key": "abc"}
    return client, actors, body, headers
