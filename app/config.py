from pathlib import Path

from pydantic import Field, SecretStr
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
    redis_host: str = "127.0.0.1"
    redis_port: int = Field(6380, ge=1, le=65535)
    redis_password: SecretStr = Field(min_length=1)
    dispatch_radius_km: float = Field(5, gt=0, le=100)


class Settings(WorkerSettings):
    jwt_secret: SecretStr = Field(min_length=32)
    jwt_ttl_minutes: int = Field(60, ge=1, le=1440)
    enable_eval_actors: bool = False
    webhook_secret: SecretStr = Field(min_length=16)
    eta_speed_kmh: float = Field(20, gt=0, le=150)
    delay_stage_minutes: int = Field(15, gt=0)
    support_per_minute: int = Field(20, ge=1)
