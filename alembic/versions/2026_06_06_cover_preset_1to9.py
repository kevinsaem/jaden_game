"""student_lab_channel.cover_preset 범위 확장: 1~6 → 1~9 (대문 프리셋 9종)

사장님이 AI 이미지 9장을 받아 와서 프리셋을 6 → 9로 확장.
PostgreSQL CHECK 제약 변경 (drop + add).

★ 멱등 마이그레이션. unified 운영 DB에 안전 적용.

Revision ID: c5e7f9a3
Revises: b4d6e8a1
Create Date: 2026-06-06 14:00:00+09:00
"""
from __future__ import annotations

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op


revision: str = "c5e7f9a3"
down_revision: Union[str, None] = "b4d6e8a1"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


TABLE = "student_lab_channel"
OLD_NAME = "ck_slc_cover_preset_range"
NEW_NAME = "ck_student_lab_channel_cover_preset_1_9"


def _has_table(name: str) -> bool:
    bind = op.get_bind()
    insp = sa.inspect(bind)
    return name in insp.get_table_names()


def _has_constraint(table: str, name: str) -> bool:
    bind = op.get_bind()
    insp = sa.inspect(bind)
    if table not in insp.get_table_names():
        return False
    cks = insp.get_check_constraints(table)
    return any(c.get("name") == name for c in cks)


def upgrade() -> None:
    # 테이블이 없으면 종료 (a3c5e7d9가 안 돌아간 상황)
    if not _has_table(TABLE):
        return

    # 기존 1~6 제약 (이름이 OLD_NAME 또는 NEW_NAME)을 모두 정리 후 재생성 (멱등)
    if _has_constraint(TABLE, OLD_NAME):
        op.drop_constraint(OLD_NAME, TABLE, type_="check")
    if _has_constraint(TABLE, NEW_NAME):
        op.drop_constraint(NEW_NAME, TABLE, type_="check")

    op.create_check_constraint(
        NEW_NAME,
        TABLE,
        "cover_preset BETWEEN 1 AND 9",
    )


def downgrade() -> None:
    if not _has_table(TABLE):
        return

    # 1~9 제약 제거 → 1~6 제약 복귀 (원래 이름 OLD_NAME)
    if _has_constraint(TABLE, NEW_NAME):
        op.drop_constraint(NEW_NAME, TABLE, type_="check")
    if _has_constraint(TABLE, OLD_NAME):
        op.drop_constraint(OLD_NAME, TABLE, type_="check")

    op.create_check_constraint(
        OLD_NAME,
        TABLE,
        "cover_preset BETWEEN 1 AND 6",
    )
