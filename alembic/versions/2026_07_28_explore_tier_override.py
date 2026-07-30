"""지식 탐험(나만의 미션) — 수준 수동선택 컬럼 추가 (1~5단계)

journey.tier_override(INT, NULL): 미션 만들 때 학생이 고른 수준(1~5).
글씨 크기·말투·난이도를 이 단계로 강제. NULL이면 학년 기본값 그대로.

★ 멱등 마이그레이션 (_has_column 체크). 게임웹 소유 테이블에만 추가.

Revision ID: e8f9a0b1
Revises: d7e8f9a0
Create Date: 2026-07-28 16:40:00+09:00
"""
from __future__ import annotations

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op


revision: str = "e8f9a0b1"
down_revision: Union[str, None] = "d7e8f9a0"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

_T = "student_game_explore_journey"


def _has_column(table: str, col: str) -> bool:
    bind = op.get_bind()
    insp = sa.inspect(bind)
    return col in [c["name"] for c in insp.get_columns(table)]


def upgrade() -> None:
    if not _has_column(_T, "tier_override"):
        op.add_column(_T, sa.Column("tier_override", sa.Integer(), nullable=True))


def downgrade() -> None:
    if _has_column(_T, "tier_override"):
        op.drop_column(_T, "tier_override")
