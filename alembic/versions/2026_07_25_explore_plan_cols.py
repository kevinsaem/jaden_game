"""지식 탐험(나만의 미션) — 계획 제안 흐름 컬럼 2개 추가

journey.plan(JSONB): AI가 제안한 미션 계획(제목 후보·형식·차시 구성)
journey.source_script(TEXT): 수강생이 입력한 원문 스크립트

Revision ID: a4b5c6d7
Revises: f2a3b4c5
Create Date: 2026-07-25 16:00:00+09:00
"""
from __future__ import annotations

from typing import Sequence, Union

import sqlalchemy as sa
from sqlalchemy.dialects import postgresql
from alembic import op


revision: str = "a4b5c6d7"
down_revision: Union[str, None] = "f2a3b4c5"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

_T = "student_game_explore_journey"


def _has_column(table: str, col: str) -> bool:
    bind = op.get_bind()
    insp = sa.inspect(bind)
    return col in [c["name"] for c in insp.get_columns(table)]


def upgrade() -> None:
    if not _has_column(_T, "plan"):
        op.add_column(_T, sa.Column("plan", postgresql.JSONB(), nullable=True))
    if not _has_column(_T, "source_script"):
        op.add_column(_T, sa.Column("source_script", sa.Text(), nullable=True))


def downgrade() -> None:
    if _has_column(_T, "plan"):
        op.drop_column(_T, "plan")
    if _has_column(_T, "source_script"):
        op.drop_column(_T, "source_script")
