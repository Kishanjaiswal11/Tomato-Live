import pytest
from helpers import auth

from app.order_models import Status
from app.services.orders import NEXT

pytestmark = pytest.mark.integration


def test_transition_matrix():
    allowed = {
        ("PLACED", "ACCEPTED"),
        ("PLACED", "CANCELLED"),
        ("ACCEPTED", "READY"),
        ("ACCEPTED", "CANCELLED"),
        ("READY", "PICKED_UP"),
        ("PICKED_UP", "DELIVERED"),
    }
    for source in Status:
        for target in Status:
            assert (target in NEXT.get(source, set())) == ((source.value, target.value) in allowed)


def test_order_creation(shop):
    client, actors, body, headers = shop
    url = "/api/orders"

    def post(h, data):
        return client.post(url, json=data, headers=h)

    assert post(auth(actors["customers"][0]), body).status_code == 422
    assert post({**headers, **auth(actors["riders"][0])}, body).status_code == 403
    order = post(headers, body)
    assert order.status_code == 201
    assert order.json()["status"] == "PLACED"
    assert order.json()["total"] == 300
    assert post(headers, body).json() == order.json()
    assert post(headers, {**body, "total": 301}).status_code == 409
    other = {**headers, **auth(actors["customers"][1])}
    assert post(other, body).json()["id"] != order.json()["id"]
    path = url + "/" + order.json()["id"]
    assert client.get(path, headers=other).status_code == 403
    assert client.get(path, headers=headers).json() == order.json()


def test_order_transitions(shop):
    client, actors, body, headers = shop
    order = client.post("/api/orders", headers=headers, json=body).json()
    restaurant = auth(actors["restaurants"][0])
    url = f"/api/orders/{order['id']}/status"

    def change(h, status):
        return client.post(url, headers=h, json={"status": status})

    assert change(headers, "ACCEPTED").status_code == 403
    assert change(restaurant, "PLACED").status_code == 409
    assert change(restaurant, "ACCEPTED").json()["error"]["code"] == "unpaid"
    assert change(restaurant, "READY").status_code == 409
    assert change(headers, "CANCELLED").status_code == 200
    assert change(headers, "CANCELLED").status_code == 200
    assert change(restaurant, "ACCEPTED").status_code == 409
