"""지식 탐험(나만의 미션) — 차시 완료 리포트 알림톡용 컬럼 2개

unit.report_token(VARCHAR16): 부모 열람 링크용 unguessable 토큰
unit.report_sent_at(TIMESTAMPTZ): 리포트 알림톡 발송 시각 (중복 방지 = 차시당 1회)

★ 멱등 마이그레이션 (_has_column 체크). 게임웹 소유 테이블에만 추가.

Revision ID: d7e8f9a0
Revises: c6d7e8f9
Create Date: 2026-07-28 15:00:00+09:00
"""
from __future__ import annotations

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op


revision: str = "d7e8f9a0"
down_revision: Union[str, None] = "c6d7e8f9"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

_U = "student_game_explore_unit"


def _has_column(table: str, col: str) -> bool:
    bind = op.get_bind()
    insp = sa.inspect(bind)
    return col in [c["name"] for c in insp.get_columns(table)]


def upgrade() -> None:
    if not _has_column(_U, "report_token"):
        op.add_column(_U, sa.Column("report_token", sa.String(length=16), nullable=True))
        op.create_index("ix_sgeu_report_token", _U, ["report_token"], unique=False)
    if not _has_column(_U, "report_sent_at"):
        op.add_column(_U, sa.Column("report_sent_at", sa.DateTime(timezone=True), nullable=True))


def downgrade() -> None:
    if _has_column(_U, "report_sent_at"):
        op.drop_column(_U, "report_sent_at")
    if _has_column(_U, "report_token"):
        op.drop_index("ix_sgeu_report_token", table_name=_U)
        op.drop_column(_U, "report_token")
