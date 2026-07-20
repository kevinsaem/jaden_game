"""student_game_point_rule 에 소개(추천) 보상 규칙 2건 추가

referral_signup(+10) / referral_enroll(+300). 이미 있으면 건너뜀(멱등).

★ 데이터만 추가. 스키마 변경 없음. unified 운영 DB 안전.

Revision ID: e4f5a6b7
Revises: d3e4f5a6
Create Date: 2026-07-15 10:00:00+09:00
"""
from __future__ import annotations

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op


revision: str = "e4f5a6b7"
down_revision: Union[str, None] = "d3e4f5a6"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


_NEW_RULES = [
    ("referral_signup", "내 소개로 친구 가입",   10,  None, 17),
    ("referral_enroll", "소개한 친구 정식 등록", 300, None, 18),
]


def _has_table(name: str) -> bool:
    bind = op.get_bind()
    insp = sa.inspect(bind)
    return name in insp.get_table_names()


def upgrade() -> None:
    if not _has_table("student_game_point_rule"):
        return
    for key, label, delta, lim, order in _NEW_RULES:
        op.execute(
            sa.text(
                "INSERT INTO student_game_point_rule "
                "(key, label, delta, limit_per_day, sort_order, is_active) "
                "VALUES (:k, :l, :d, :lim, :o, true) "
                "ON CONFLICT (key) DO NOTHING"
            ).bindparams(k=key, l=label, d=delta, lim=lim, o=order)
        )


def downgrade() -> None:
    if not _has_table("student_game_point_rule"):
        return
    op.execute(
        "DELETE FROM student_game_point_rule "
        "WHERE key IN ('referral_signup', 'referral_enroll')"
    )
