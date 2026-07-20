"""환경변수 로드 — .env.local / .env.prod / 시스템 환경변수 순으로 우선."""
from __future__ import annotations

from functools import lru_cache
from pathlib import Path
from typing import Literal

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict


ROOT_DIR = Path(__file__).resolve().parents[2]


def _env_file() -> str:
    """APP_ENV에 따라 .env.local / .env.prod 선택. 없으면 .env."""
    import os

    env = os.getenv("APP_ENV", "local").lower()
    candidate = ROOT_DIR / f".env.{env}"
    if candidate.exists():
        return str(candidate)
    fallback = ROOT_DIR / ".env"
    return str(fallback) if fallback.exists() else ""


class Settings(BaseSettings):
    # 환경
    app_env: Literal["local", "prod"] = "local"
    app_debug: bool = True
    app_host: str = "127.0.0.1"
    app_port: int = 8000

    # 보안
    secret_key: str = Field(default="change-me", min_length=8)
    anthropic_api_key: str | None = None     # REPORT DOGFIGHT AI 코파일럿용
    pin_fail_limit: int = 5
    pin_lock_minutes: int = 30

    # DB
    db_host: str = "127.0.0.1"
    db_port: int = 5432
    db_name: str = "kevinsaem_game_local"
    db_user: str = "postgres"
    db_password: str = ""
    database_url: str | None = None  # 명시되면 위 5개보다 우선

    # alembic — unified와 같은 DB 공유 시 충돌 방지
    alembic_version_table: str = "alembic_version_game"

    # CORS
    cors_origins: str = "http://localhost:8765,http://127.0.0.1:8765,http://localhost:8000"

    # 기능
    signup_enabled: bool = True

    model_config = SettingsConfigDict(
        env_file=_env_file() or None,
        env_file_encoding="utf-8",
        case_sensitive=False,
        extra="ignore",
    )

    @property
    def sqlalchemy_url(self) -> str:
        if self.database_url:
            return self.database_url
        return (
            f"postgresql+psycopg2://{self.db_user}:{self.db_password}"
            f"@{self.db_host}:{self.db_port}/{self.db_name}"
        )

    @property
    def cors_origin_list(self) -> list[str]:
        return [o.strip() for o in self.cors_origins.split(",") if o.strip()]

    @property
    def is_prod(self) -> bool:
        return self.app_env == "prod"


@lru_cache
def get_settings() -> Settings:
    """앱 전역 단일 인스턴스. 테스트에서는 .cache_clear() 후 재호출 가능."""
    return Settings()
