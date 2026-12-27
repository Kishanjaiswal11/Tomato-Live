"""Committed concurrency checks scoped to a dedicated disposable PostgreSQL database."""

import os
from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, datetime, timedelta
from threading import Barrier
from uuid import uuid4

import pytest
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.config import Settings
from app.db import Connections
from app.models import Role, User
from app.order_models import Offer, Order, Status
from app.schemas import Coordinates
from app.services import dispatch, locations

pytestmark = [
    pytest.mark.integration,
    pytest.mark.skipif(
        not os.getenv("TOMATO_LIVE_TEST_URL"), reason="Requires disposable test database and Redis"
    ),
]


def test_worker_contention() -> None:
    resources = Connections(Settings())
    rider = User(id=uuid4(), role=Role.rider, capacity=1)
    store = User(id=uuid4(), role=Role.restaurant)
    customer = User(id=uuid4(), role=Role.customer)
    now = datetime.now(UTC)
    ids = [uuid4(), uuid4()]
    with Session(resources.engine, expire_on_commit=False) as db, db.begin():
        db.add_all([rider, store, customer])
        db.flush()
        for oid in ids:
            db.add(
                Order(
                    id=oid,
                    customer_id=customer.id,
                    restaurant_id=store.id,
                    pickup_lat=-40,
                    pickup_lng=155,
                    drop_lat=-40.01,
                    drop_lng=155,
                    request_key=uuid4().hex,
                    fingerprint="parallel",
                    total=100,
                    status=Status.READY,
                    dispatch_at=now + timedelta(hours=1),
                    paid_at=now,
                )
            )
    locations.ping(resources.redis, rider.id, Coordinates(lat=-40, lng=155))
    barrier = Barrier(4)

    def run(oid):
        with Session(resources.engine) as db, db.begin():
            db.connection()
            barrier.wait(timeout=15)
            row = db.get(Order, oid, with_for_update=True)
            dispatch.reserve(db, resources.redis, row, 5)

    try:
        with ThreadPoolExecutor(4) as pool:
            list(pool.map(run, ids * 2))
        with Session(resources.engine) as db:
            assert (
                db.scalar(
                    select(func.count())
                    .select_from(Offer)
                    .where(Offer.order_id.in_(ids), Offer.state == "OPEN")
                )
                == 1
            )
    finally:
        for key in (locations.GEO, locations.SEEN):
            resources.redis.zrem(key, str(rider.id))
        with Session(resources.engine) as db, db.begin():
            db.query(Offer).filter(Offer.order_id.in_(ids)).delete()
            db.query(Order).filter(Order.id.in_(ids)).delete()
            db.query(User).filter(User.id.in_([customer.id, store.id, rider.id])).delete()
        resources.close()
