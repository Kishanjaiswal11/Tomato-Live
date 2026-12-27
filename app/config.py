from pathlib import Path
from typing import Self
from urllib.parse import quote, urlsplit

from pydantic import Field, SecretStr, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class WorkerSettings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=Path(__file__).resolve().parents[1] / ".env",
        env_file_encoding="utf-8",
        extra="ignore",
        hide_input_in_errors=True,
    )

    postgres_host: str = "127.0.0.1"
    postgres_port: int = Field(5433, ge=1, le=65535)
    postgres_user: str = Field(min_length=1)
    postgres_db: str = Field(min_length=1)
    postgres_password: SecretStr = Field(min_length=1)
    postgres_pool_size: int = Field(4, ge=1, le=30)
    redis_host: str = "127.0.0.1"
    redis_port: int = Field(6380, ge=1, le=65535)
    redis_password: SecretStr | None = Field(default=None, min_length=1)
    render_redis_url: SecretStr | None = None
    dispatch_radius_km: float = Field(5, gt=0, le=100)

    @model_validator(mode="after")
    def check_redis(self) -> Self:
        if self.render_redis_url is not None:
            url = urlsplit(self.render_redis_url.get_secret_value())
            if (
                url.scheme != "redis"
                or not url.hostname
                or url.path not in ("", "/")
                or url.query
                or url.fragment
            ):
                raise ValueError("Expected an internal Render Key Value URL without a database")
        elif self.redis_password is None:
            raise ValueError("REDIS_PASSWORD is required for local Redis")
        return self

    def redis_url(self, database: int) -> str:
        if self.render_redis_url is not None:
            base = self.render_redis_url.get_secret_value().rstrip("/")
        else:
            assert self.redis_password is not None  # Validated above.
            password = quote(self.redis_password.get_secret_value(), safe="")
            base = f"redis://:{password}@{self.redis_host}:{self.redis_port}"
        return f"{base}/{database}"


class Settings(WorkerSettings):
    jwt_secret: SecretStr = Field(min_length=32)
    jwt_ttl_minutes: int = Field(60, ge=1, le=1440)
    enable_eval_actors: bool = False
    webhook_secret: SecretStr = Field(min_length=16)
    eta_speed_kmh: float = Field(20, gt=0, le=150)
    delay_stage_minutes: int = Field(15, gt=0)
    support_per_minute: int = Field(20, ge=1)
