"""Print a signature and body for one local test payment. No network requests."""

import argparse
import hmac
import json
from time import time
from uuid import UUID, uuid4

from app.config import Settings

parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument("order_id", type=UUID)
parser.add_argument("amount", type=int)
args = parser.parse_args()
body = json.dumps(
    {
        "id": uuid4().hex,
        "type": "payment.succeeded",
        "data": {"order_id": str(args.order_id), "amount": args.amount},
    }
)
timestamp = str(int(time()))
digest = hmac.digest(
    Settings().webhook_secret.get_secret_value().encode(), f"{timestamp}.{body}".encode(), "sha256"
)
print(f"X-Signature: t={timestamp},v1={digest.hex()}")
print(body)
