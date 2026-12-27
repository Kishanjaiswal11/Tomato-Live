from uuid import uuid4

import pytest
from fastapi.testclient import TestClient

from app.main import app


def test_metadata_and_openapi() -> None:
    with TestClient(app) as client:
        assert client.get("/").json() == {
            "name": "Tomato Live",
            "version": "0.1.0",
            "status": "running",
        }
        assert client.get("/health").json() == {"status": "ok"}
        docs = client.get("/docs")
        assert docs.status_code == 200
        assert "SwaggerUIBundle" in docs.text
        schema = client.get("/openapi.json").json()
        assert schema["info"]["title"] == "Tomato Live"
        assert "503" in schema["paths"]["/health/ready"]["get"]["responses"]
        paths = schema["paths"]
        for method, path in (
            ("post", "/api/orders"),
            ("get", "/api/orders/{id}"),
            ("post", "/api/orders/{id}/status"),
            ("get", "/api/orders/{id}/track"),
            ("post", "/api/riders/{id}/location"),
            ("get", "/api/riders/{id}/offers"),
            ("post", "/api/riders/{id}/offers/{offerId}/accept"),
            ("post", "/api/eval/actors"),
            ("post", "/api/payments/webhook"),
            ("post", "/api/support/ask"),
        ):
            assert method in paths[path]
        assert any(
            p["name"] == "Idempotency-Key" for p in paths["/api/orders"]["post"]["parameters"]
        )
        assert any(
            p["name"] == "X-Signature" for p in paths["/api/payments/webhook"]["post"]["parameters"]
        )


@pytest.mark.integration
def test_live_dependencies() -> None:
    with TestClient(app) as client:
        result = client.get("/health/ready")
        assert result.status_code == 200
        assert result.json() == {"postgres": True, "redis": True}


@pytest.mark.integration
@pytest.mark.parametrize("service", ["postgres", "redis"])
def test_bad_credentials_isolate_failure(service: str, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv(f"{service.upper()}_PASSWORD", uuid4().hex)
    with TestClient(app) as client:
        result = client.get("/health/ready")
        assert result.status_code == 503
        assert result.json() == {"postgres": service != "postgres", "redis": service != "redis"}
        assert client.get("/health").status_code == 200


@pytest.mark.integration
def test_redis_geo() -> None:
    with TestClient(app):
        redis = app.state.connections.redis
        key = f"test:geo:{uuid4().hex}"
        try:
            redis.geoadd(key, [77.59, 12.97, "near", 77.61, 12.97, "far"])
            redis.expire(key, 60)
            assert redis.geosearch(
                key, longitude=77.59, latitude=12.97, radius=5, unit="km", sort="ASC"
            ) == [b"near", b"far"]
        finally:
            redis.delete(key)
