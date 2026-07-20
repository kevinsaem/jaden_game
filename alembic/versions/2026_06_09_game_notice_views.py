"""game_notice_views — 공지 조회 기록 (누가·언제·몇 번 봤는지)

업서트 패턴: (notice_id, user_id) UNIQUE.
첫 조회 시 INSERT, 이후엔 last_viewed_at + view_count 갱신.

★ 멱등 마이그레이션.

Revision ID: f0a2c5d8
Revises: a3b4c5d6
Create Date: 2026-06-09 17:00:00+09:00
"""
from __future__ import annotations

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op


revision: str = "f0a2c5d8"
down_revision: Union[str, None] = "a3b4c5d6"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def _has_table(name: str) -> bool:
    bind = op.get_bind()
    insp = sa.inspect(bind)
    return name in insp.get_table_names()


def upgrade() -> None:
    if _has_table("game_notice_views"):
        return

    op.create_table(
        "game_notice_views",
        sa.Column("id", sa.BigInteger(), primary_key=True, autoincrement=True),
        sa.Column(
            "notice_id", sa.Integer(), nullable=False,
            comment="notices.id (booking/admin 공유 테이블 — FK 없이 INT만)",
        ),
        sa.Column(
            "user_id", sa.Integer(),
            sa.ForeignKey("users.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column(
            "first_viewed_at", sa.DateTime(timezone=True),
            server_default=sa.func.now(), nullable=False,
        ),
        sa.Column(
            "last_viewed_at", sa.DateTime(timezone=True),
            server_default=sa.func.now(), nullable=False,
        ),
        sa.Column(
            "view_count", sa.Integer(),
            server_default=sa.text("1"), nullable=False,
        ),
        sa.UniqueConstraint(
            "notice_id", "user_id",
            name="uq_game_notice_views_notice_user",
        ),
    )

    # 공지별 누가 봤는지 빠르게 조회
    op.execute(
        "CREATE INDEX IF NOT EXISTS ix_game_notice_views_notice "
        "ON game_notice_views (notice_id, last_viewed_at DESC)"
    )


def downgrade() -> None:
    if _has_table("game_notice_views"):
        op.execute("DROP INDEX IF EXISTS ix_game_notice_views_notice")
        op.drop_table("game_notice_views")
