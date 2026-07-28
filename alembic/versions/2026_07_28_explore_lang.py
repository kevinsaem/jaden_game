"""지식 탐험(나만의 미션) — 콘텐츠 언어 컬럼 추가 (한/영/중/베)

journey.language(VARCHAR8): 미션 만들 때 선택한 콘텐츠 언어 (ko|en|zh|vi), 기본 ko

★ 멱등 마이그레이션 (_has_column 체크). 게임웹 소유 테이블에만 추가.

Revision ID: c6d7e8f9
Revises: b5c6d7e8
Create Date: 2026-07-28 10:00:00+09:00
"""
from __future__ import annotations

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op


revision: str = "c6d7e8f9"
down_revision: Union[str, None] = "b5c6d7e8"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

_T = "student_game_explore_journey"


def _has_column(table: str, col: str) -> bool:
    bind = op.get_bind()
    insp = sa.inspect(bind)
    return col in [c["name"] for c in insp.get_columns(table)]


def upgrade() -> None:
    if not _has_column(_T, "language"):
        op.add_column(_T, sa.Column("language", sa.String(length=8),
                                    nullable=False, server_default="ko"))


def downgrade() -> None:
    if _has_column(_T, "language"):
        op.drop_column(_T, "language")
