"""지식 탐험(나만의 미션) — 학습 소요 시간(활동 시간) 측정 컬럼 2개 추가

response.elapsed_ms(INT): 그 문항에 실제 집중한 활동 시간(ms) — 자리 비운 시간 제외
unit.active_ms(INT): 차시 전체에 실제 집중한 활동 시간(ms)

★ 멱등 마이그레이션 (_has_column 체크). 게임웹 소유 테이블에만 추가.

Revision ID: b5c6d7e8
Revises: a4b5c6d7
Create Date: 2026-07-27 18:00:00+09:00
"""
from __future__ import annotations

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op


revision: str = "b5c6d7e8"
down_revision: Union[str, None] = "a4b5c6d7"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

_UNIT = "student_game_explore_unit"
_RESP = "student_game_explore_response"


def _has_column(table: str, col: str) -> bool:
    bind = op.get_bind()
    insp = sa.inspect(bind)
    return col in [c["name"] for c in insp.get_columns(table)]


def upgrade() -> None:
    if not _has_column(_RESP, "elapsed_ms"):
        op.add_column(_RESP, sa.Column("elapsed_ms", sa.Integer(), nullable=True))
    if not _has_column(_UNIT, "active_ms"):
        op.add_column(_UNIT, sa.Column("active_ms", sa.Integer(),
                                       nullable=False, server_default="0"))


def downgrade() -> None:
    if _has_column(_RESP, "elapsed_ms"):
        op.drop_column(_RESP, "elapsed_ms")
    if _has_column(_UNIT, "active_ms"):
        op.drop_column(_UNIT, "active_ms")
