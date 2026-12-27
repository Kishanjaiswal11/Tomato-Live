import pytest
from helpers import auth, pay

pytestmark = pytest.mark.integration


def test_webhook_input_limits(context):
    client, _ = context
    url = "/api/payments/webhook"
    assert client.post(url, content=b"x" * 65537).status_code == 413
    for signature in ("malformed", "t=123,v1=wrong"):
        response = client.post(url, headers={"X-Signature": signature}, content=b"{}")
        assert response.status_code == 401
        assert response.json()["error"]["code"] == "invalid_signature"


def test_webhook(shop):
    client, actors, body, headers = shop
    order = client.post("/api/orders", headers=headers, json=body).json()["id"]
    assert client.post("/api/payments/webhook", content=b"{}").status_code == 401
    assert pay(client, order, suffix=b" ").status_code == 401
    assert pay(client, order, age=301).status_code == 401
    assert pay(client, order, amount=5).status_code == 409
    assert pay(client, order).status_code == 200
    assert pay(client, order).status_code == 409
    second = client.post(
        "/api/orders", headers={**headers, "Idempotency-Key": "two"}, json=body
    ).json()["id"]
    assert pay(client, second).status_code == 409
    for status in ("ACCEPTED", "READY"):
        response = client.post(
            f"/api/orders/{order}/status",
            json={"status": status},
            headers=auth(actors["restaurants"][0]),
        )
        assert response.json()["status"] == status
    assert (
        client.post(
            f"/api/orders/{order}/status", json={"status": "CANCELLED"}, headers=headers
        ).status_code
        == 409
    )


def test_cancel_after_acceptance(shop):
    client, actors, body, headers = shop
    order = client.post("/api/orders", headers=headers, json=body).json()["id"]
    path = f"/api/orders/{order}/status"
    restaurant = auth(actors["restaurants"][0])
    assert pay(client, order).status_code == 200
    assert client.post(path, headers=restaurant, json={"status": "ACCEPTED"}).status_code == 200
    assert client.post(path, headers=headers, json={"status": "CANCELLED"}).status_code == 200
    assert client.post(path, headers=restaurant, json={"status": "READY"}).status_code == 409
    assert pay(client, order, event="late").status_code == 409
