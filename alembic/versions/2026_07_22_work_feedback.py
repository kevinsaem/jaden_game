"""메이커 광장 작품 피드백 — student_game_work_feedback 테이블 1개

수강생끼리 작품에 칭찬(praise)·오류 제보(bug)·기능 아이디어(idea)를 남긴다.
작품 주인에게 개인 알림(student_game_notification, 기존 테이블) 발송.

★ 신규 테이블(student_game_* 접두사)만 추가.
  unified 소유 테이블 스키마 변경 없음 → 운영 DB 안전. 멱등 패턴.

Revision ID: b7c8d9e0
Revises: a6b7c8d9
Create Date: 2026-07-22 10:00:00+09:00
"""
from __future__ import annotations

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op


revision: str = "b7c8d9e0"
down_revision: Union[str, None] = "a6b7c8d9"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def _has_table(name: str) -> bool:
    bind = op.get_bind()
    insp = sa.inspect(bind)
    return name in insp.get_table_names()


def upgrade() -> None:
    if _has_table("student_game_work_feedback"):
        return
    op.create_table(
        "student_game_work_feedback",
        sa.Column("id", sa.BigInteger(), autoincrement=True, primary_key=True),
        sa.Column(
            "work_id", sa.BigInteger(),
            sa.ForeignKey("student_game_work_submission.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column(
            "author_id", sa.BigInteger(),
            sa.ForeignKey("users.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("kind", sa.String(10), nullable=False),
        sa.Column("body", sa.Text(), nullable=False),
        sa.Column(
            "created_at", sa.DateTime(timezone=True),
            server_default=sa.func.now(), nullable=False,
        ),
        sa.CheckConstraint("kind IN ('praise','bug','idea')", name="ck_sgwf_kind"),
    )
    op.create_index(
        "ix_sgwf_work_created", "student_game_work_feedback",
        ["work_id", "created_at"],
    )
    op.create_index(
        "ix_sgwf_author_created", "student_game_work_feedback",
        ["author_id", "created_at"],
    )


def downgrade() -> None:
    if _has_table("student_game_work_feedback"):
        op.drop_table("student_game_work_feedback")
