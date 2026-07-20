"""student_game_notification — 학생 개인 알림함

광장 순위 상승·메인 진입 등 '좋은 소식'을 학생 1인에게 전달.
기존 notices/game_notices는 전체 브로드캐스트라 개인 알림 불가.

★ 멱등 마이그레이션. unified 운영 DB에 안전 적용.

Revision ID: b1c2d3e4
Revises: a7f2c9d4
Create Date: 2026-07-14 12:00:00+09:00
"""
from __future__ import annotations

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op


revision: str = "b1c2d3e4"
down_revision: Union[str, None] = "a7f2c9d4"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def _has_table(name: str) -> bool:
    bind = op.get_bind()
    insp = sa.inspect(bind)
    return name in insp.get_table_names()


def upgrade() -> None:
    if not _has_table("student_game_notification"):
        op.create_table(
            "student_game_notification",
            sa.Column("id", sa.BigInteger(), primary_key=True, autoincrement=True),
            sa.Column(
                "user_id", sa.Integer(),
                sa.ForeignKey("users.id", ondelete="CASCADE"),
                nullable=False,
            ),
            sa.Column("kind", sa.String(length=40), nullable=False),
            sa.Column("title", sa.String(length=120), nullable=False),
            sa.Column("body", sa.String(length=300), nullable=True),
            sa.Column("link_url", sa.String(length=200), nullable=True),
            sa.Column(
                "is_read", sa.Boolean(),
                server_default=sa.text("false"), nullable=False,
            ),
            sa.Column(
                "created_at", sa.DateTime(timezone=True),
                server_default=sa.func.now(), nullable=False,
            ),
        )
        op.execute(
            "CREATE INDEX IF NOT EXISTS ix_sgn_user "
            "ON student_game_notification (user_id)"
        )
        op.execute(
            "CREATE INDEX IF NOT EXISTS ix_sgn_created "
            "ON student_game_notification (created_at)"
        )
        op.execute(
            "CREATE INDEX IF NOT EXISTS ix_sgn_user_read_created "
            "ON student_game_notification (user_id, is_read, created_at)"
        )


def downgrade() -> None:
    if _has_table("student_game_notification"):
        op.drop_table("student_game_notification")
