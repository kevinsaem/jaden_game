"""메이커 광장 피드백 보강 — 빠른 반응 테이블 + 피드백 답글 컬럼

- student_game_work_reaction: 원탭 빠른 반응(cool/wow/help), 학생당 작품당 종류당 1행
- student_game_work_feedback.reply / replied_at: 작품 주인이 피드백에 다는 답글

★ 멱등 마이그레이션 (_has_table / _has_column 체크). 게임웹 소유 테이블에만.

Revision ID: f9a0b1c2
Revises: e8f9a0b1
Create Date: 2026-07-29 18:00:00+09:00
"""
from __future__ import annotations

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op


revision: str = "f9a0b1c2"
down_revision: Union[str, None] = "e8f9a0b1"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

_FB = "student_game_work_feedback"
_RX = "student_game_work_reaction"


def _has_table(table: str) -> bool:
    bind = op.get_bind()
    return sa.inspect(bind).has_table(table)


def _has_column(table: str, col: str) -> bool:
    bind = op.get_bind()
    insp = sa.inspect(bind)
    if not insp.has_table(table):
        return False
    return col in [c["name"] for c in insp.get_columns(table)]


def upgrade() -> None:
    # 1) 피드백 답글 컬럼
    if not _has_column(_FB, "reply"):
        op.add_column(_FB, sa.Column("reply", sa.Text(), nullable=True))
    if not _has_column(_FB, "replied_at"):
        op.add_column(_FB, sa.Column("replied_at", sa.DateTime(timezone=True), nullable=True))

    # 2) 빠른 반응 테이블
    if not _has_table(_RX):
        op.create_table(
            _RX,
            sa.Column("id", sa.BigInteger(), primary_key=True, autoincrement=True),
            sa.Column("work_id", sa.BigInteger(),
                      sa.ForeignKey("student_game_work_submission.id", ondelete="CASCADE"),
                      nullable=False),
            sa.Column("user_id", sa.BigInteger(),
                      sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False),
            sa.Column("kind", sa.String(length=10), nullable=False),
            sa.Column("created_at", sa.DateTime(timezone=True),
                      server_default=sa.func.now(), nullable=False),
            sa.UniqueConstraint("work_id", "user_id", "kind", name="uq_sgwrx_work_user_kind"),
            sa.CheckConstraint("kind IN ('cool','wow','help')", name="ck_sgwrx_kind"),
        )
        op.create_index("ix_sgwrx_work", _RX, ["work_id"])


def downgrade() -> None:
    if _has_table(_RX):
        op.drop_index("ix_sgwrx_work", table_name=_RX)
        op.drop_table(_RX)
    if _has_column(_FB, "replied_at"):
        op.drop_column(_FB, "replied_at")
    if _has_column(_FB, "reply"):
        op.drop_column(_FB, "reply")
