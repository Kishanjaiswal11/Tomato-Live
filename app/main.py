from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from fastapi import FastAPI

from app.auth_routes import router as auth_router
from app.config import Settings
from app.db import Connections
from app.errors import install_handlers
from app.orders import router as orders_router
from app.payments import router as payments_router
from app.riders import router as riders_router
from app.routes import router
from app.support import router as support_router
from app.tracking import router as tracking_router


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncIterator[None]:
    app.state.settings = Settings()
    connections = Connections(app.state.settings)
    app.state.connections = connections
    try:
        yield
    finally:
        connections.close()


app = FastAPI(title="Tomato Live", version="0.1.0", lifespan=lifespan)
install_handlers(app)
app.include_router(router)
app.include_router(auth_router)
app.include_router(orders_router)
app.include_router(payments_router)
app.include_router(riders_router)
app.include_router(tracking_router)
app.include_router(support_router)
