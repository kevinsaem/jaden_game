"""student_game_mission_log + student_game_session_stats — MISSION DOGFIGHT 게임 저장

★ 멱등 마이그레이션. unified 운영 DB에 안전 적용.

Revision ID: a3b4c5d6e7f8
Revises: 7f8e9d0c1b2a
Create Date: 2026-06-08 12:00:00+09:00
"""
from __future__ import annotations

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op


revision: str = "a3b4c5d6e7f8"
down_revision: Union[str, None] = "c5e7f9a3"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def _has_table(name: str) -> bool:
    bind = op.get_bind()
    insp = sa.inspect(bind)
    return name in insp.get_table_names()


def upgrade() -> None:
    # ── student_game_mission_log ──
    if not _has_table("student_game_mission_log"):
        op.create_table(
            "student_game_mission_log",
            sa.Column("id", sa.BigInteger(), primary_key=True, autoincrement=True),
            sa.Column("user_id", sa.Integer(),
                      sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False),
            sa.Column("session_id", sa.Integer(),
                      sa.ForeignKey("class_sessions.id"), nullable=True),
            sa.Column("mission_kind", sa.String(length=20), nullable=False),
            sa.Column("mission_ref", sa.String(length=80), nullable=False),
            sa.Column("minutes", sa.SmallInteger(), nullable=True),
            sa.Column("created_at", sa.DateTime(timezone=True),
                      server_default=sa.func.now(), nullable=False),
            sa.CheckConstraint(
                "mission_kind IN ('activity','textbook','plaza','auto')",
                name="ck_sgml_kind",
            ),
        )
        op.execute(
            "CREATE INDEX IF NOT EXISTS ix_sgml_user_created "
            "ON student_game_mission_log (user_id, created_at DESC)"
        )
        op.execute(
            "CREATE INDEX IF NOT EXISTS ix_sgml_session "
            "ON student_game_mission_log (session_id) "
            "WHERE session_id IS NOT NULL"
        )

    # ── student_game_session_stats ──
    if not _has_table("student_game_session_stats"):
        op.create_table(
            "student_game_session_stats",
            sa.Column("id", sa.BigInteger(), primary_key=True, autoincrement=True),
            sa.Column("user_id", sa.Integer(),
                      sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False),
            sa.Column("session_id", sa.Integer(),
                      sa.ForeignKey("class_sessions.id"), nullable=True),
            sa.Column("mode", sa.String(length=10), nullable=False),
            sa.Column("total_shots", sa.Integer(), nullable=False, server_default="0"),
            sa.Column("hits", sa.Integer(), nullable=False, server_default="0"),
            sa.Column("accuracy", sa.Numeric(precision=5, scale=2), nullable=True),
            sa.Column("max_combo", sa.Integer(), nullable=False, server_default="0"),
            sa.Column("duration_sec", sa.Integer(), nullable=True),
            sa.Column("played_at", sa.DateTime(timezone=True),
                      server_default=sa.func.now(), nullable=False),
            sa.CheckConstraint("mode IN ('regular','free')", name="ck_sgss_mode"),
        )
        op.execute(
            "CREATE INDEX IF NOT EXISTS ix_sgss_user_played "
            "ON student_game_session_stats (user_id, played_at DESC)"
        )


def downgrade() -> None:
    if _has_table("student_game_session_stats"):
        op.drop_table("student_game_session_stats")
    if _has_table("student_game_mission_log"):
        op.drop_table("student_game_mission_log")
