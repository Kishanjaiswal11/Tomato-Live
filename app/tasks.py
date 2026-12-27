from functools import lru_cache
from urllib.parse import quote

from celery import Celery
from redis.exceptions import RedisError
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from app.config import WorkerSettings
from app.db import Connections
from app.services import locations
from app.services.dispatch import dispatch_one

settings = WorkerSettings()
password = quote(settings.redis_password.get_secret_value(), safe="")
celery = Celery(
    "tomato", broker=f"redis://:{password}@{settings.redis_host}:{settings.redis_port}/1"
)
celery.conf.update(
    task_ignore_result=True,
    worker_prefetch_multiplier=1,
    broker_connection_retry_on_startup=True,
    beat_schedule={
        "dispatch": {"task": "tomato.dispatch", "schedule": 1.0, "options": {"expires": 3}},
    },
)


@lru_cache(maxsize=1)
def connections() -> Connections:
    return Connections(settings)


@celery.task(
    name="tomato.dispatch",
    autoretry_for=(RedisError, SQLAlchemyError),
    retry_backoff=True,
    max_retries=3,
)
def dispatch() -> int:
    resources = connections()
    locations.prune(resources.redis)
    for count in range(50):
        with Session(resources.engine) as db, db.begin():
            if not dispatch_one(db, resources.redis, settings.dispatch_radius_km):
                return count
    return 50
