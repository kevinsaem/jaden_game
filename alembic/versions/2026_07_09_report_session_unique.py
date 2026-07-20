"""student_game_mission_report 유니크 제약 확장 — 회차별 리포트 허용

버그: 하루 N회 수업일 때 두 번째 리포트 저장이 IntegrityError로 실패.
원인: 유니크 제약이 (user_id, report_date) 라 학생당 하루 1건만 허용.
수정: (user_id, report_date, session_id) 로 확장 — 회차마다 1건씩 공존 가능.

★ 멱등 마이그레이션. 기존 데이터 삭제/변경 없음 (제약을 느슨하게만 변경).

Revision ID: c4d9e6f1
Revises: b3c8d5e0
Create Date: 2026-07-09 10:00:00+09:00
"""
from __future__ import annotations

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op


revision: str = "c4d9e6f1"
down_revision: Union[str, None] = "b3c8d5e0"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

TABLE = "student_game_mission_report"
OLD_UQ = "uq_sgmr_user_date"
NEW_UQ = "uq_sgmr_user_date_session"


def _has_table(name: str) -> bool:
    insp = sa.inspect(op.get_bind())
    return name in insp.get_table_names()


def _uniq_names(table: str) -> set[str]:
    insp = sa.inspect(op.get_bind())
    return {uc["name"] for uc in insp.get_unique_constraints(table)}


def upgrade() -> None:
    if not _has_table(TABLE):
        return
    names = _uniq_names(TABLE)
    if OLD_UQ in names:
        op.drop_constraint(OLD_UQ, TABLE, type_="unique")
    if NEW_UQ not in names:
        op.create_unique_constraint(
            NEW_UQ, TABLE, ["user_id", "report_date", "session_id"]
        )


def downgrade() -> None:
    if not _has_table(TABLE):
        return
    names = _uniq_names(TABLE)
    if NEW_UQ in names:
        op.drop_constraint(NEW_UQ, TABLE, type_="unique")
    # 되돌리기: 하루 1건 제약 복원 (회차별 중복 데이터가 있으면 실패할 수 있음)
    if OLD_UQ not in names:
        op.create_unique_constraint(
            OLD_UQ, TABLE, ["user_id", "report_date"]
        )
