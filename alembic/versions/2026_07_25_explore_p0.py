"""지식 탐험 P0 — 여정·유닛·응답 테이블 3개

★ 신규 테이블(student_game_* 접두사)만 추가. 기존 테이블 변경 없음. 멱등 패턴.

Revision ID: f2a3b4c5
Revises: e1c9a4b7
Create Date: 2026-07-25 12:00:00+09:00
"""
from __future__ import annotations

from typing import Sequence, Union

import sqlalchemy as sa
from sqlalchemy.dialects import postgresql
from alembic import op


revision: str = "f2a3b4c5"
down_revision: Union[str, None] = "e1c9a4b7"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def _has_table(name: str) -> bool:
    bind = op.get_bind()
    insp = sa.inspect(bind)
    return name in insp.get_table_names()


def upgrade() -> None:
    if not _has_table("student_game_explore_journey"):
        op.create_table(
            "student_game_explore_journey",
            sa.Column("id", sa.BigInteger(), autoincrement=True, primary_key=True),
            sa.Column("user_id", sa.BigInteger(),
                      sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False),
            sa.Column("title", sa.String(120), nullable=False),
            sa.Column("subject", sa.String(30), nullable=False),
            sa.Column("grade_band", sa.String(20), nullable=False),
            sa.Column("status", sa.String(20), nullable=False, server_default="active"),
            sa.Column("level_estimate", postgresql.JSONB(), nullable=True),
            sa.Column("created_at", sa.DateTime(timezone=True),
                      server_default=sa.func.now(), nullable=False),
        )
        op.create_index("ix_sgej_user", "student_game_explore_journey", ["user_id"])

    if not _has_table("student_game_explore_unit"):
        op.create_table(
            "student_game_explore_unit",
            sa.Column("id", sa.BigInteger(), autoincrement=True, primary_key=True),
            sa.Column("journey_id", sa.BigInteger(),
                      sa.ForeignKey("student_game_explore_journey.id", ondelete="CASCADE"),
                      nullable=False),
            sa.Column("seq", sa.Integer(), nullable=False),
            sa.Column("kind", sa.String(20), nullable=False),
            sa.Column("title", sa.String(160), nullable=False),
            sa.Column("content", postgresql.JSONB(), nullable=False),
            sa.Column("model", sa.String(40), nullable=False),
            sa.Column("input_tokens", sa.Integer(), nullable=False, server_default="0"),
            sa.Column("output_tokens", sa.Integer(), nullable=False, server_default="0"),
            sa.Column("cost_krw", sa.Numeric(10, 2), nullable=False, server_default="0"),
            sa.Column("gen_ms", sa.Integer(), nullable=False, server_default="0"),
            sa.Column("status", sa.String(20), nullable=False, server_default="ready"),
            sa.Column("analysis", postgresql.JSONB(), nullable=True),
            sa.Column("created_at", sa.DateTime(timezone=True),
                      server_default=sa.func.now(), nullable=False),
        )
        op.create_index("ix_sgeu_journey_seq", "student_game_explore_unit",
                        ["journey_id", "seq"])

    if not _has_table("student_game_explore_response"):
        op.create_table(
            "student_game_explore_response",
            sa.Column("id", sa.BigInteger(), autoincrement=True, primary_key=True),
            sa.Column("unit_id", sa.BigInteger(),
                      sa.ForeignKey("student_game_explore_unit.id", ondelete="CASCADE"),
                      nullable=False),
            sa.Column("item_index", sa.Integer(), nullable=False),
            sa.Column("answer", sa.Text(), nullable=True),
            sa.Column("is_correct", sa.Boolean(), nullable=True),
            sa.Column("hint_level", sa.Integer(), nullable=False, server_default="0"),
            sa.Column("question", sa.Text(), nullable=True),
            sa.Column("question_answer", sa.Text(), nullable=True),
            sa.Column("created_at", sa.DateTime(timezone=True),
                      server_default=sa.func.now(), nullable=False),
        )
        op.create_index("ix_sger_unit", "student_game_explore_response", ["unit_id"])


def downgrade() -> None:
    for t in ("student_game_explore_response", "student_game_explore_unit",
              "student_game_explore_journey"):
        if _has_table(t):
            op.drop_table(t)
