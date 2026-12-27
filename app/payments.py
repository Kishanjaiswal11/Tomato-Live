from typing import Annotated

from fastapi import APIRouter, Header, Request
from starlette.concurrency import run_in_threadpool

from app.dependencies import Config, Database
from app.errors import ServiceError
from app.services.payments import Event, process, verify

router = APIRouter(tags=["Payments"])


@router.post(
    "/api/payments/webhook",
    openapi_extra={
        "requestBody": {
            "required": True,
            "content": {
                "application/json": {
                    "schema": {
                        "type": "object",
                        "example": {
                            "id": "evt_1",
                            "type": "payment.succeeded",
                            "data": {"order_id": "order UUID", "amount": 300},
                        },
                    }
                }
            },
        }
    },
)
async def webhook(
    request: Request,
    db: Database,
    config: Config,
    signature: Annotated[str, Header(alias="X-Signature")] = "",
) -> dict[str, bool]:
    """Sign timestamp, a period and the original body bytes with HMAC-SHA256."""
    raw = bytearray()
    async for chunk in request.stream():
        if len(raw) + len(chunk) > 65536:
            raise ServiceError(413, "event_too_large", "Payment event exceeds 64 KiB")
        raw.extend(chunk)
    event: Event = verify(bytes(raw), signature, config.webhook_secret.get_secret_value())
    return await run_in_threadpool(process, db, event)
