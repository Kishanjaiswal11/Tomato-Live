import logging

from redis import BlockingConnectionPool, Redis
from redis.backoff import NoBackoff
from redis.exceptions import RedisError
from redis.retry import Retry
from sqlalchemy import URL, create_engine, text
from sqlalchemy.exc import SQLAlchemyError

from app.config import WorkerSettings

logger = logging.getLogger("uvicorn.error")


def database_url(settings: WorkerSettings) -> URL:
    return URL.create(
        "postgresql+psycopg",
        username=settings.postgres_user,
        password=settings.postgres_password.get_secret_value(),
        host=settings.postgres_host,
        port=settings.postgres_port,
        database=settings.postgres_db,
    )


class Connections:
    def __init__(self, settings: WorkerSettings) -> None:
        self.engine = create_engine(
            database_url(settings),
            pool_size=settings.postgres_pool_size,
            max_overflow=2,
            pool_timeout=2,
            pool_pre_ping=True,
            hide_parameters=True,
            connect_args={"connect_timeout": 3, "options": "-c statement_timeout=3000"},
        )
        # Briefly queue bursts of rider pings instead of immediately failing at the pool limit.
        pool = BlockingConnectionPool.from_url(
            settings.redis_url(0),
            timeout=2,
            socket_timeout=2,
            socket_connect_timeout=2,
            retry=Retry(NoBackoff(), 0),
            max_connections=10,
        )
        self.redis = Redis.from_pool(pool)

    def check(self) -> dict[str, bool]:
        checks = {"postgres": False, "redis": False}
        try:
            with self.engine.connect() as connection:
                checks["postgres"] = connection.scalar(text("SELECT 1")) == 1
        except SQLAlchemyError as exc:
            logger.warning("PostgreSQL check failed (%s)", type(exc).__name__)
        try:
            checks["redis"] = bool(self.redis.ping())
        except RedisError as exc:
            logger.warning("Redis check failed (%s)", type(exc).__name__)
        return checks

    def close(self) -> None:
        self.redis.close()
        self.engine.dispose()
