"""student_game_mission_report_item — 미션별 리포트 본문

★ 멱등 마이그레이션.

Revision ID: c5d6e7f8a9b0
Revises: b4c5d6e7f8a9
Create Date: 2026-06-08 14:00:00+09:00
"""
from __future__ import annotations

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op


revision: str = "c5d6e7f8a9b0"
down_revision: Union[str, None] = "b4c5d6e7f8a9"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def _has_table(name: str) -> bool:
    bind = op.get_bind()
    insp = sa.inspect(bind)
    return name in insp.get_table_names()


def upgrade() -> None:
    if not _has_table("student_game_mission_report_item"):
        op.create_table(
            "student_game_mission_report_item",
            sa.Column("id", sa.BigInteger(), primary_key=True, autoincrement=True),
            sa.Column("report_id", sa.BigInteger(),
                      sa.ForeignKey("student_game_mission_report.id", ondelete="CASCADE"),
                      nullable=False),
            sa.Column("mission_ref", sa.String(length=80), nullable=False),
            sa.Column("mission_name", sa.String(length=120), nullable=True),
            sa.Column("mission_cat", sa.String(length=20), nullable=True),
            sa.Column("shot_words", sa.ARRAY(sa.String()),
                      nullable=False, server_default="{}"),
            sa.Column("ai_draft", sa.Text(), nullable=True),
            sa.Column("body", sa.Text(), nullable=True),
            sa.Column("ai_calls", sa.SmallInteger(),
                      nullable=False, server_default="0"),
            sa.Column("seq", sa.SmallInteger(),
                      nullable=False, server_default="0"),
            sa.Column("created_at", sa.DateTime(timezone=True),
                      server_default=sa.func.now(), nullable=False),
            sa.Column("updated_at", sa.DateTime(timezone=True),
                      server_default=sa.func.now(), nullable=False),
            sa.UniqueConstraint("report_id", "mission_ref",
                                name="uq_sgmri_report_mission"),
        )
        op.execute(
            "CREATE INDEX IF NOT EXISTS ix_sgmri_report_seq "
            "ON student_game_mission_report_item (report_id, seq)"
        )


def downgrade() -> None:
    if _has_table("student_game_mission_report_item"):
        op.drop_table("student_game_mission_report_item")
