from secrets import token_hex

import pytest
from pydantic import ValidationError
from redis import Redis

from app.config import WorkerSettings


def test_private_key_value(monkeypatch):
    monkeypatch.delenv("REDIS_PASSWORD", raising=False)
    settings = WorkerSettings(
        _env_file=None,
        postgres_user="test",
        postgres_db="test",
        postgres_password=token_hex(),
        render_redis_url="redis://queue:6379/",
    )
    assert settings.redis_url(0) == "redis://queue:6379/0"
    assert settings.redis_url(1) == "redis://queue:6379/1"


def test_local_redis_credentials(monkeypatch):
    monkeypatch.delenv("RENDER_REDIS_URL", raising=False)
    password = token_hex() + ":/?@#%"
    settings = WorkerSettings(redis_password=password)
    client = Redis.from_url(settings.redis_url(0))
    assert client.connection_pool.connection_kwargs["password"] == password
    with pytest.raises(ValidationError, match="REDIS_PASSWORD is required"):
        WorkerSettings(redis_password=None)
