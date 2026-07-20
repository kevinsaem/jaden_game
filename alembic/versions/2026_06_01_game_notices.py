"""game_notices 테이블 — lobby NOTICES 실데이터 연결

★ 멱등 마이그레이션. unified 운영 DB에 안전 적용.

Revision ID: 7f8e9d0c1b2a
Revises: 1a2b3c4d5e6f
Create Date: 2026-06-01 14:00:00+09:00
"""
from __future__ import annotations

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op


revision: str = "7f8e9d0c1b2a"
down_revision: Union[str, None] = "1a2b3c4d5e6f"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def _has_table(name: str) -> bool:
    bind = op.get_bind()
    insp = sa.inspect(bind)
    return name in insp.get_table_names()


def upgrade() -> None:
    if not _has_table("game_notices"):
        op.create_table(
            "game_notices",
            sa.Column("id", sa.BigInteger(), primary_key=True, autoincrement=True),
            sa.Column("title", sa.Text(), nullable=False),
            sa.Column("body", sa.Text(), nullable=True),
            sa.Column(
                "is_active", sa.Boolean(),
                nullable=False, server_default=sa.text("true"),
            ),
            sa.Column(
                "pinned", sa.Boolean(),
                nullable=False, server_default=sa.text("false"),
            ),
            sa.Column(
                "starts_at", sa.DateTime(timezone=True),
                server_default=sa.func.now(), nullable=False,
            ),
            sa.Column("ends_at", sa.DateTime(timezone=True), nullable=True),
            sa.Column(
                "created_by", sa.Integer(),
                sa.ForeignKey("users.id"), nullable=True,
            ),
            sa.Column(
                "created_at", sa.DateTime(timezone=True),
                server_default=sa.func.now(), nullable=False,
            ),
            sa.Column(
                "updated_at", sa.DateTime(timezone=True),
                server_default=sa.func.now(), nullable=False,
            ),
        )
        # 활성 공지 조회용 인덱스 (pinned, starts_at DESC)
        op.execute(
            "CREATE INDEX IF NOT EXISTS ix_game_notices_active_pinned "
            "ON game_notices (is_active, pinned, starts_at DESC)"
        )


def downgrade() -> None:
    if _has_table("game_notices"):
        op.drop_table("game_notices")
