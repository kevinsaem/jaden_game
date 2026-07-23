"""student_game_companion — 내 작업실 조립 로봇 버디 테이블

학생당 1:1. 저장하는 건 로봇 이름·종류·생성시각뿐.
stage·mood·작업실 오브제는 저장하지 않고 전부 기존 데이터에서 파생한다.

★ 멱등 마이그레이션 (테이블 이미 있으면 건너뜀). unified 운영 DB에 추가 전용 — 안전.

Revision ID: e1c9a4b7
Revises: d9e0f1a2
Create Date: 2026-07-23 10:30:00+09:00
"""
from __future__ import annotations

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op


revision: str = "e1c9a4b7"
down_revision: Union[str, None] = "d9e0f1a2"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def _has_table(name: str) -> bool:
    bind = op.get_bind()
    insp = sa.inspect(bind)
    return name in insp.get_table_names()


def upgrade() -> None:
    if _has_table("student_game_companion"):
        return

    op.create_table(
        "student_game_companion",
        sa.Column(
            "user_id", sa.Integer(),
            sa.ForeignKey("users.id", ondelete="CASCADE"),
            primary_key=True,
        ),
        sa.Column("name", sa.String(length=12), nullable=False),
        sa.Column("robot_kind", sa.SmallInteger(), server_default="1", nullable=False),
        sa.Column(
            "born_at", sa.DateTime(timezone=True),
            server_default=sa.func.now(), nullable=False,
        ),
        sa.Column(
            "updated_at", sa.DateTime(timezone=True),
            server_default=sa.func.now(), nullable=False,
        ),
    )


def downgrade() -> None:
    if _has_table("student_game_companion"):
        op.drop_table("student_game_companion")
