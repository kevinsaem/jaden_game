"""student_game_point_log — 활동 포인트(P) 적립·사용 로그

지갑(Wallet) Phase 1: 잔액·내역 표시용 테이블.
적립 트리거 wire-up은 Phase 3.

★ 멱등 마이그레이션. unified 운영 DB에 안전 적용.

Revision ID: d6f8b2a4
Revises: c5d6e7f8a9b0
Create Date: 2026-06-09 12:00:00+09:00
"""
from __future__ import annotations

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op


revision: str = "d6f8b2a4"
down_revision: Union[str, None] = "c5d6e7f8a9b0"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def _has_table(name: str) -> bool:
    bind = op.get_bind()
    insp = sa.inspect(bind)
    return name in insp.get_table_names()


def upgrade() -> None:
    if not _has_table("student_game_point_log"):
        op.create_table(
            "student_game_point_log",
            sa.Column("id", sa.BigInteger(), primary_key=True, autoincrement=True),
            sa.Column(
                "user_id", sa.Integer(),
                sa.ForeignKey("users.id", ondelete="CASCADE"),
                nullable=False,
            ),
            sa.Column("activity_key", sa.String(length=40), nullable=False),
            sa.Column("delta_p", sa.Integer(), nullable=False),
            sa.Column("note", sa.String(length=120), nullable=True),
            sa.Column(
                "occurred_at", sa.DateTime(timezone=True),
                server_default=sa.func.now(), nullable=False,
            ),
            sa.Column(
                "created_at", sa.DateTime(timezone=True),
                server_default=sa.func.now(), nullable=False,
            ),
        )
        # 학생별 내역 빠른 조회 — (user_id, occurred_at DESC) 복합 인덱스
        op.execute(
            "CREATE INDEX IF NOT EXISTS ix_sgpl_user_occurred "
            "ON student_game_point_log (user_id, occurred_at DESC)"
        )
        # 단독 user_id 인덱스 (집계용 — SUM(delta_p) WHERE user_id=?)
        op.execute(
            "CREATE INDEX IF NOT EXISTS ix_sgpl_user "
            "ON student_game_point_log (user_id)"
        )


def downgrade() -> None:
    if _has_table("student_game_point_log"):
        op.drop_table("student_game_point_log")
