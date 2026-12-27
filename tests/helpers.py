import hmac
import json
import time

from app.main import app


def auth(actor):
    return {"Authorization": "Bearer " + actor["token"]}


def pay(client, order, amount=300, age=0, suffix=b"", event="event-1"):
    raw = json.dumps(
        {"id": event, "type": "payment.succeeded", "data": {"order_id": order, "amount": amount}}
    ).encode()
    secret = app.state.settings.webhook_secret.get_secret_value()
    ts = str(int(time.time()) - age)
    sig = hmac.digest(secret.encode(), ts.encode() + b"." + raw, "sha256").hex()
    return client.post(
        "/api/payments/webhook", content=raw + suffix, headers={"X-Signature": f"t={ts},v1={sig}"}
    )
