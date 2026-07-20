"""student_lab_channel 테이블 — 나의 연구실 채널형 개편 Phase 1

★ 멱등 마이그레이션. unified 운영 DB에 안전 적용.

Revision ID: a3c5e7d9
Revises: 7f8e9d0c1b2a
Create Date: 2026-06-05 12:00:00+09:00
"""
from __future__ import annotations

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op


revision: str = "a3c5e7d9"
down_revision: Union[str, None] = "7f8e9d0c1b2a"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def _has_table(name: str) -> bool:
    bind = op.get_bind()
    insp = sa.inspect(bind)
    return name in insp.get_table_names()


def _has_column(table: str, column: str) -> bool:
    bind = op.get_bind()
    insp = sa.inspect(bind)
    if table not in insp.get_table_names():
        return False
    return column in {c["name"] for c in insp.get_columns(table)}


def upgrade() -> None:
    if not _has_table("student_lab_channel"):
        op.create_table(
            "student_lab_channel",
            sa.Column(
                "user_id", sa.Integer(),
                sa.ForeignKey("users.id", ondelete="CASCADE"),
                primary_key=True,
            ),
            sa.Column(
                "channel_slug", sa.String(length=40),
                nullable=True,
            ),
            sa.Column(
                "display_name", sa.String(length=40),
                nullable=False,
            ),
            sa.Column(
                "intro_text", sa.String(length=60),
                nullable=True,
            ),
            sa.Column(
                "cover_preset", sa.SmallInteger(),
                nullable=False, server_default=sa.text("1"),
            ),
            sa.Column(
                "avatar_character", sa.SmallInteger(),
                nullable=True,
            ),
            sa.Column(
                "is_public", sa.Boolean(),
                nullable=False, server_default=sa.text("false"),
            ),
            sa.Column(
                "view_count", sa.BigInteger(),
                nullable=False, server_default=sa.text("0"),
            ),
            sa.Column(
                "created_at", sa.DateTime(timezone=True),
                server_default=sa.func.now(), nullable=False,
            ),
            sa.Column(
                "updated_at", sa.DateTime(timezone=True),
                server_default=sa.func.now(), nullable=False,
            ),
            sa.CheckConstraint(
                "cover_preset BETWEEN 1 AND 6",
                name="ck_slc_cover_preset_range",
            ),
            sa.CheckConstraint(
                "avatar_character IS NULL OR avatar_character BETWEEN 1 AND 9",
                name="ck_slc_avatar_character_range",
            ),
        )
        # 슬러그 UNIQUE 인덱스 (NULL은 PG에서 자동으로 다중 허용)
        op.execute(
            "CREATE UNIQUE INDEX IF NOT EXISTS uq_student_lab_channel_slug "
            "ON student_lab_channel (channel_slug)"
        )
        # 공개 채널 빠른 조회용 부분 인덱스
        op.execute(
            "CREATE INDEX IF NOT EXISTS ix_student_lab_channel_public "
            "ON student_lab_channel (is_public) WHERE is_public = true"
        )


def downgrade() -> None:
    if _has_table("student_lab_channel"):
        op.drop_table("student_lab_channel")
