"""student_game_mission_report — REPORT DOGFIGHT 리포트 저장

★ 멱등 마이그레이션.

Revision ID: b4c5d6e7f8a9
Revises: a3b4c5d6e7f8
Create Date: 2026-06-08 13:00:00+09:00
"""
from __future__ import annotations

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op


revision: str = "b4c5d6e7f8a9"
down_revision: Union[str, None] = "a3b4c5d6e7f8"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def _has_table(name: str) -> bool:
    bind = op.get_bind()
    insp = sa.inspect(bind)
    return name in insp.get_table_names()


def upgrade() -> None:
    if not _has_table("student_game_mission_report"):
        op.create_table(
            "student_game_mission_report",
            sa.Column("id", sa.BigInteger(), primary_key=True, autoincrement=True),
            sa.Column("user_id", sa.Integer(),
                      sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False),
            sa.Column("session_id", sa.Integer(), nullable=True),
            sa.Column("report_date", sa.Date(), nullable=False),
            sa.Column("shot_words", sa.ARRAY(sa.String()),
                      nullable=False, server_default="{}"),
            sa.Column("ai_draft", sa.Text(), nullable=True),
            sa.Column("body", sa.Text(), nullable=True),
            sa.Column("reward_claimed", sa.Boolean(),
                      nullable=False, server_default=sa.text("false")),
            sa.Column("ai_calls_today", sa.SmallInteger(),
                      nullable=False, server_default="0"),
            sa.Column("created_at", sa.DateTime(timezone=True),
                      server_default=sa.func.now(), nullable=False),
            sa.Column("updated_at", sa.DateTime(timezone=True),
                      server_default=sa.func.now(), nullable=False),
            sa.UniqueConstraint("user_id", "report_date",
                                name="uq_sgmr_user_date"),
        )
        op.execute(
            "CREATE INDEX IF NOT EXISTS ix_sgmr_user_date "
            "ON student_game_mission_report (user_id, report_date DESC)"
        )


def downgrade() -> None:
    if _has_table("student_game_mission_report"):
        op.drop_table("student_game_mission_report")
