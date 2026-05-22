"""Alembic 마이그레이션 환경.

unified와 같은 DB에서 동작하므로:
- version_table을 별도로 사용 (alembic_version_game) → revision 충돌 회피
- include_object로 game 전용 테이블만 마이그레이션 (unified 테이블은 건드리지 않음)
"""
from __future__ import annotations

import sys
from logging.config import fileConfig
from pathlib import Path

from alembic import context
from sqlalchemy import engine_from_config, pool


# app 패키지 import 가능하도록
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.core.config import get_settings  # noqa: E402
from app.core.db import Base  # noqa: E402
import app.models  # noqa: F401,E402 — 모든 모델 로드 (Base.metadata 채움)


config = context.config

# sqlalchemy.url을 .env에서 동적으로 채움
settings = get_settings()
config.set_main_option("sqlalchemy.url", settings.sqlalchemy_url)

if config.config_file_name is not None:
    fileConfig(config.config_file_name)

target_metadata = Base.metadata


# ── unified 테이블 보호 ───────────────────────────────────────
# game 프로젝트는 student_game_* 접두사 테이블만 마이그레이션한다.
# users, point_transactions 등은 unified가 관리하므로 무시.
GAME_TABLE_PREFIXES = ("student_game_", "game_")


def include_object(obj, name, type_, reflected, compare_to):
    """game 전용 객체만 통과."""
    if type_ == "table":
        return any(name.startswith(p) for p in GAME_TABLE_PREFIXES)
    if type_ in ("index", "unique_constraint", "foreign_key_constraint", "check_constraint"):
        # 부모 테이블이 게임 테이블이면 허용
        parent = getattr(obj, "table", None)
        parent_name = getattr(parent, "name", "") if parent is not None else ""
        return any(parent_name.startswith(p) for p in GAME_TABLE_PREFIXES)
    if type_ == "column":
        parent_name = getattr(obj.table, "name", "") if obj.table is not None else ""
        return any(parent_name.startswith(p) for p in GAME_TABLE_PREFIXES)
    return True


def run_migrations_offline() -> None:
    context.configure(
        url=config.get_main_option("sqlalchemy.url"),
        target_metadata=target_metadata,
        literal_binds=True,
        dialect_opts={"paramstyle": "named"},
        compare_type=True,
        version_table=settings.alembic_version_table,
        include_object=include_object,
    )
    with context.begin_transaction():
        context.run_migrations()


def run_migrations_online() -> None:
    connectable = engine_from_config(
        config.get_section(config.config_ini_section, {}),
        prefix="sqlalchemy.",
        poolclass=pool.NullPool,
    )
    with connectable.connect() as connection:
        context.configure(
            connection=connection,
            target_metadata=target_metadata,
            compare_type=True,
            include_schemas=False,
            version_table=settings.alembic_version_table,
            include_object=include_object,
        )
        with context.begin_transaction():
            context.run_migrations()


if context.is_offline_mode():
    run_migrations_offline()
else:
    run_migrations_online()
