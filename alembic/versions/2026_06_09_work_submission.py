"""student_game_work_submission, student_game_work_review (작품 출품 Phase 1)

★ 멱등 마이그레이션. 운영 DB에서 안전하게 적용.

Revision ID: f1a2b3c4
Revises: e8f0c5b3
Create Date: 2026-06-09 17:30:00+09:00
"""
from __future__ import annotations

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects.postgresql import ARRAY


revision: str = "f1a2b3c4"
down_revision: Union[str, None] = "e8f0c5b3"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def _has_table(name: str) -> bool:
    bind = op.get_bind()
    insp = sa.inspect(bind)
    return name in insp.get_table_names()


def upgrade() -> None:
    if not _has_table("student_game_work_submission"):
        op.create_table(
            "student_game_work_submission",
            sa.Column("id", sa.BigInteger(), primary_key=True, autoincrement=True),
            sa.Column(
                "user_id", sa.BigInteger(),
                sa.ForeignKey("users.id", ondelete="CASCADE"),
                nullable=False, index=True,
            ),
            sa.Column("title", sa.String(120), nullable=False),
            sa.Column("slug", sa.String(80), nullable=True, unique=True),
            sa.Column("summary", sa.String(200), nullable=True),
            sa.Column("description", sa.Text(), nullable=True),
            sa.Column("external_url", sa.String(500), nullable=True),
            sa.Column("thumbnail_url", sa.String(500), nullable=True),
            sa.Column("category", sa.String(20), nullable=True),
            sa.Column("stack_tags", ARRAY(sa.String(40)), nullable=True),
            sa.Column(
                "status", sa.String(20),
                nullable=False, server_default="draft",
                comment="draft/submitted/under_review/approved/rejected/published/retired",
            ),
            sa.Column("submitted_at", sa.DateTime(timezone=True), nullable=True),
            sa.Column("approved_at", sa.DateTime(timezone=True), nullable=True),
            sa.Column("rejected_at", sa.DateTime(timezone=True), nullable=True),
            sa.Column("rejection_reason", sa.Text(), nullable=True),
            sa.Column("published_at", sa.DateTime(timezone=True), nullable=True),
            sa.Column("view_count", sa.Integer(), nullable=False, server_default="0"),
            sa.Column("visit_count", sa.Integer(), nullable=False, server_default="0"),
            sa.Column(
                "total_active_seconds", sa.BigInteger(),
                nullable=False, server_default="0",
            ),
            sa.Column("likes_count", sa.Integer(), nullable=False, server_default="0"),
            sa.Column(
                "created_at", sa.DateTime(timezone=True),
                server_default=sa.text("now()"), nullable=False,
            ),
            sa.Column(
                "updated_at", sa.DateTime(timezone=True),
                server_default=sa.text("now()"), nullable=False,
            ),
        )
        # 보조 인덱스 (광장 정렬·필터링용)
        op.create_index(
            "ix_student_game_work_submission_status_published_at",
            "student_game_work_submission",
            ["status", sa.text("published_at DESC")],
        )

    if not _has_table("student_game_work_review"):
        op.create_table(
            "student_game_work_review",
            sa.Column("id", sa.BigInteger(), primary_key=True, autoincrement=True),
            sa.Column(
                "submission_id", sa.BigInteger(),
                sa.ForeignKey(
                    "student_game_work_submission.id",
                    ondelete="CASCADE",
                ),
                nullable=False, index=True,
            ),
            sa.Column(
                "reviewer_id", sa.BigInteger(),
                sa.ForeignKey("users.id", ondelete="RESTRICT"),
                nullable=False,
            ),
            sa.Column(
                "decision", sa.String(20), nullable=False,
                comment="approved / rejected / requested_changes",
            ),
            sa.Column("comment", sa.Text(), nullable=True),
            sa.Column(
                "created_at", sa.DateTime(timezone=True),
                server_default=sa.text("now()"), nullable=False,
            ),
        )


def downgrade() -> None:
    if _has_table("student_game_work_review"):
        op.drop_table("student_game_work_review")
    if _has_table("student_game_work_submission"):
        op.drop_index(
            "ix_student_game_work_submission_status_published_at",
            table_name="student_game_work_submission",
        )
        op.drop_table("student_game_work_submission")
