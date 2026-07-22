"""작품 피드백 작성 포인트 룰 — feedback_write (3P, 하루 5건)

★ 데이터만 추가(student_game_point_rule 1행). 스키마 변경 없음. 멱등.
  지급량·한도 변경은 DB UPDATE만 하면 됨 (재배포 불필요).

Revision ID: c8d9e0f1
Revises: b7c8d9e0
Create Date: 2026-07-22 21:00:00+09:00
"""
from __future__ import annotations

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op


revision: str = "c8d9e0f1"
down_revision: Union[str, None] = "b7c8d9e0"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def _has_table(name: str) -> bool:
    bind = op.get_bind()
    insp = sa.inspect(bind)
    return name in insp.get_table_names()


def upgrade() -> None:
    if not _has_table("student_game_point_rule"):
        return
    op.execute(
        sa.text(
            "INSERT INTO student_game_point_rule "
            "(key, label, delta, limit_per_day, sort_order, is_active) "
            "VALUES (:k, :l, :d, :lim, :o, true) "
            "ON CONFLICT (key) DO NOTHING"
        ).bindparams(
            k="feedback_write", l="친구 작품에 피드백 작성",
            d=3, lim=5, o=33,
        )
    )


def downgrade() -> None:
    if _has_table("student_game_point_rule"):
        op.execute(
            sa.text(
                "DELETE FROM student_game_point_rule WHERE key = :k"
            ).bindparams(k="feedback_write")
        )
