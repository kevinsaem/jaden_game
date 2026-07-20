"""student_game_work_like / view / report (메이커 광장 참여)

★ 멱등 마이그레이션. _has_table 체크로 prod 안전.

Revision ID: b1d3f5a7
Revises: f0a2c5d8
Create Date: 2026-06-10 10:00:00+09:00
"""
from __future__ import annotations

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op


revision: str = "b1d3f5a7"
down_revision: Union[str, None] = "f0a2c5d8"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def _has_table(name: str) -> bool:
    bind = op.get_bind()
    insp = sa.inspect(bind)
    return name in insp.get_table_names()


def upgrade() -> None:
    # ── 1) 좋아요 ─────────────────────────────────────
    if not _has_table("student_game_work_like"):
        op.create_table(
            "student_game_work_like",
            sa.Column("id", sa.BigInteger(), primary_key=True, autoincrement=True),
            sa.Column(
                "work_id", sa.BigInteger(),
                sa.ForeignKey(
                    "student_game_work_submission.id", ondelete="CASCADE",
                ),
                nullable=False,
            ),
            sa.Column(
                "user_id", sa.BigInteger(),
                sa.ForeignKey("users.id", ondelete="CASCADE"),
                nullable=False,
            ),
            sa.Column(
                "created_at", sa.DateTime(timezone=True),
                server_default=sa.text("now()"), nullable=False,
            ),
            sa.UniqueConstraint(
                "work_id", "user_id", name="uq_sgwl_work_user",
            ),
        )
        op.create_index(
            "ix_sgwl_work", "student_game_work_like", ["work_id"],
        )
        op.create_index(
            "ix_sgwl_user_created", "student_game_work_like",
            ["user_id", "created_at"],
        )

    # ── 2) 조회 ───────────────────────────────────────
    if not _has_table("student_game_work_view"):
        op.create_table(
            "student_game_work_view",
            sa.Column("id", sa.BigInteger(), primary_key=True, autoincrement=True),
            sa.Column(
                "work_id", sa.BigInteger(),
                sa.ForeignKey(
                    "student_game_work_submission.id", ondelete="CASCADE",
                ),
                nullable=False,
            ),
            sa.Column(
                "user_id", sa.BigInteger(),
                sa.ForeignKey("users.id", ondelete="CASCADE"),
                nullable=False,
            ),
            sa.Column(
                "first_viewed_at", sa.DateTime(timezone=True),
                server_default=sa.text("now()"), nullable=False,
            ),
            sa.Column(
                "last_viewed_at", sa.DateTime(timezone=True),
                server_default=sa.text("now()"), nullable=False,
            ),
            sa.Column(
                "view_count", sa.Integer(),
                server_default="1", nullable=False,
            ),
            sa.UniqueConstraint(
                "work_id", "user_id", name="uq_sgwv_work_user",
            ),
        )
        op.create_index(
            "ix_sgwv_work_last", "student_game_work_view",
            ["work_id", "last_viewed_at"],
        )

    # ── 3) 신고 ───────────────────────────────────────
    if not _has_table("student_game_work_report"):
        op.create_table(
            "student_game_work_report",
            sa.Column("id", sa.BigInteger(), primary_key=True, autoincrement=True),
            sa.Column(
                "work_id", sa.BigInteger(),
                sa.ForeignKey(
                    "student_game_work_submission.id", ondelete="CASCADE",
                ),
                nullable=False,
            ),
            sa.Column(
                "reporter_user_id", sa.BigInteger(),
                sa.ForeignKey("users.id", ondelete="RESTRICT"),
                nullable=False,
            ),
            sa.Column("reason_code", sa.String(40), nullable=False),
            sa.Column("reason_text", sa.Text(), nullable=True),
            sa.Column(
                "status", sa.String(20),
                nullable=False, server_default="open",
            ),
            sa.Column(
                "reviewed_by", sa.BigInteger(),
                sa.ForeignKey("users.id"), nullable=True,
            ),
            sa.Column("reviewed_at", sa.DateTime(timezone=True), nullable=True),
            sa.Column(
                "created_at", sa.DateTime(timezone=True),
                server_default=sa.text("now()"), nullable=False,
            ),
            sa.UniqueConstraint(
                "work_id", "reporter_user_id", name="uq_sgwr_work_reporter",
            ),
            sa.CheckConstraint(
                "reason_code IN ('inappropriate','copycat','broken_link',"
                "'external_changed','other')",
                name="ck_sgwr_reason_code",
            ),
            sa.CheckConstraint(
                "status IN ('open','reviewed','dismissed','acted')",
                name="ck_sgwr_status",
            ),
        )
        op.create_index(
            "ix_sgwr_work", "student_game_work_report", ["work_id"],
        )
        op.create_index(
            "ix_sgwr_status_created", "student_game_work_report",
            ["status", "created_at"],
        )


def downgrade() -> None:
    if _has_table("student_game_work_report"):
        op.drop_index("ix_sgwr_status_created", table_name="student_game_work_report")
        op.drop_index("ix_sgwr_work", table_name="student_game_work_report")
        op.drop_table("student_game_work_report")
    if _has_table("student_game_work_view"):
        op.drop_index("ix_sgwv_work_last", table_name="student_game_work_view")
        op.drop_table("student_game_work_view")
    if _has_table("student_game_work_like"):
        op.drop_index("ix_sgwl_user_created", table_name="student_game_work_like")
        op.drop_index("ix_sgwl_work", table_name="student_game_work_like")
        op.drop_table("student_game_work_like")
