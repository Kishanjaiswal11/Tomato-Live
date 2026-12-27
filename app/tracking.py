import asyncio
import json
import time
from collections.abc import AsyncIterator
from uuid import UUID

from fastapi import APIRouter, Request
from fastapi.responses import StreamingResponse
from starlette.concurrency import run_in_threadpool

from app.dependencies import Bearer, Config, CurrentUser, Database
from app.errors import ServiceError, require
from app.models import Role
from app.security import read_token
from app.services.orders import find
from app.services.tracking import read_snapshot, snapshot

router = APIRouter(tags=["Tracking"])


@router.get(
    "/api/orders/{id}/track",
    response_class=StreamingResponse,
    responses={200: {"content": {"text/event-stream": {}}}},
)
def track(
    id: UUID, request: Request, db: Database, user: CurrentUser, credentials: Bearer, config: Config
) -> StreamingResponse:
    """Bearer-authenticated SSE. Reconnect for a current order snapshot."""
    order = find(db, id)
    require(user.role == Role.customer and user.id == order.customer_id)
    customer_id = user.id
    resources = request.app.state.connections
    initial = snapshot(order, resources.redis, config.eta_speed_kmh)
    db.close()  # Never pin a database connection to the lifetime of an SSE stream.

    async def stream() -> AsyncIterator[str]:
        previous = None
        event = initial
        heartbeat = time.monotonic()
        while True:
            if event != previous:
                yield "event: order\ndata: " + json.dumps(event) + "\n\n"
                previous = event
                heartbeat = time.monotonic()
            elif time.monotonic() - heartbeat >= 15:
                yield ": keep-alive\n\n"
                heartbeat = time.monotonic()
            if event["status"] in {"DELIVERED", "CANCELLED"}:
                return
            await asyncio.sleep(1)
            if await request.is_disconnected():
                return
            try:
                read_token(credentials.credentials, config)
                event = await run_in_threadpool(
                    read_snapshot, resources, id, customer_id, config.eta_speed_kmh
                )
            except ServiceError:
                return

    return StreamingResponse(
        stream(),
        media_type="text/event-stream",
        headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"},
    )
