"""student_game_plaza_rank — 메이커 광장 주간 순위 스냅샷

매주 월요일 '요즘 화제성'(최근 7일 응원) 기준 순위 확정 저장.
메인 featured + 순위 변동 알림 계산의 근거.

★ 멱등 마이그레이션. unified 운영 DB에 안전 적용.

Revision ID: c2d3e4f5
Revises: b1c2d3e4
Create Date: 2026-07-14 12:05:00+09:00
"""
from __future__ import annotations

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op


revision: str = "c2d3e4f5"
down_revision: Union[str, None] = "b1c2d3e4"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def _has_table(name: str) -> bool:
    bind = op.get_bind()
    insp = sa.inspect(bind)
    return name in insp.get_table_names()


def upgrade() -> None:
    if not _has_table("student_game_plaza_rank"):
        op.create_table(
            "student_game_plaza_rank",
            sa.Column("id", sa.BigInteger(), primary_key=True, autoincrement=True),
            sa.Column("period_start", sa.Date(), nullable=False),
            sa.Column(
                "work_id", sa.BigInteger(),
                sa.ForeignKey("student_game_work_submission.id", ondelete="CASCADE"),
                nullable=False,
            ),
            sa.Column(
                "user_id", sa.Integer(),
                sa.ForeignKey("users.id", ondelete="CASCADE"),
                nullable=False,
            ),
            sa.Column("rank", sa.Integer(), nullable=False),
            sa.Column("score", sa.Integer(), nullable=False),
            sa.Column(
                "created_at", sa.DateTime(timezone=True),
                server_default=sa.func.now(), nullable=False,
            ),
            sa.UniqueConstraint("period_start", "work_id", name="uq_sgpr_period_work"),
        )
        op.execute(
            "CREATE INDEX IF NOT EXISTS ix_sgpr_period "
            "ON student_game_plaza_rank (period_start)"
        )
        op.execute(
            "CREATE INDEX IF NOT EXISTS ix_sgpr_user "
            "ON student_game_plaza_rank (user_id)"
        )


def downgrade() -> None:
    if _has_table("student_game_plaza_rank"):
        op.drop_table("student_game_plaza_rank")
