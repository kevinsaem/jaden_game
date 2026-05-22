"""game_initial_tables — student_game_profile + mission_plan + daily_quest 신규

★ 멱등 마이그레이션 — 이미 있는 테이블은 건드리지 않음.
   카페24 운영 DB(unified와 공유)에 안전하게 적용 가능.
   unified 테이블(users, point_transactions, ...)은 절대 변경하지 않음.

Revision ID: 1a2b3c4d5e6f
Revises: (initial)
Create Date: 2026-05-21 18:00:00+09:00
"""
from __future__ import annotations

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op


# revision identifiers
revision: str = "1a2b3c4d5e6f"
down_revision: Union[str, None] = None
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


# ── 헬퍼 (unified와 동일 패턴) ──────────────────────────────

def _has_table(name: str) -> bool:
    bind = op.get_bind()
    insp = sa.inspect(bind)
    return name in insp.get_table_names()


def _has_index(table: str, index: str) -> bool:
    bind = op.get_bind()
    insp = sa.inspect(bind)
    if not _has_table(table):
        return False
    return any(ix["name"] == index for ix in insp.get_indexes(table))


# ── upgrade ──────────────────────────────────────────────

def upgrade() -> None:
    # 1) student_game_profile
    if not _has_table("student_game_profile"):
        op.create_table(
            "student_game_profile",
            sa.Column(
                "user_id", sa.Integer(),
                sa.ForeignKey("users.id", ondelete="CASCADE"),
                primary_key=True,
            ),
            sa.Column("character_id", sa.SmallInteger(), nullable=False),
            sa.Column("starter_skin", sa.String(40), nullable=True),
            sa.Column(
                "onboarded_at",
                sa.DateTime(timezone=True),
                server_default=sa.func.now(),
                nullable=False,
            ),
            sa.Column("last_played_at", sa.DateTime(timezone=True), nullable=True),
            sa.Column(
                "created_at",
                sa.DateTime(timezone=True),
                server_default=sa.func.now(),
                nullable=False,
            ),
            sa.Column(
                "updated_at",
                sa.DateTime(timezone=True),
                server_default=sa.func.now(),
                nullable=False,
            ),
            sa.CheckConstraint(
                "character_id BETWEEN 1 AND 9",
                name="ck_sgp_character_id_range",
            ),
        )

    # 2) student_game_mission_plan
    if not _has_table("student_game_mission_plan"):
        op.create_table(
            "student_game_mission_plan",
            sa.Column("id", sa.BigInteger(), primary_key=True, autoincrement=True),
            sa.Column(
                "user_id", sa.Integer(),
                sa.ForeignKey("users.id", ondelete="CASCADE"),
                nullable=False,
            ),
            sa.Column("plan_date", sa.Date(), nullable=False),
            sa.Column("total_min", sa.SmallInteger(), nullable=False),
            sa.Column("alloc_py", sa.SmallInteger(), nullable=False, server_default="0"),
            sa.Column("alloc_ty", sa.SmallInteger(), nullable=False, server_default="0"),
            sa.Column("alloc_rb", sa.SmallInteger(), nullable=False, server_default="0"),
            sa.Column(
                "picked_tiles",
                sa.ARRAY(sa.String()),
                nullable=False,
                server_default="{}",
            ),
            sa.Column("seat_no", sa.SmallInteger(), nullable=True),
            sa.Column(
                "status", sa.String(20),
                nullable=False, server_default="planned",
            ),
            sa.Column("entered_at", sa.DateTime(timezone=True), nullable=True),
            sa.Column("completed_at", sa.DateTime(timezone=True), nullable=True),
            sa.Column(
                "created_at",
                sa.DateTime(timezone=True),
                server_default=sa.func.now(),
                nullable=False,
            ),
            sa.Column(
                "updated_at",
                sa.DateTime(timezone=True),
                server_default=sa.func.now(),
                nullable=False,
            ),
            sa.UniqueConstraint("user_id", "plan_date", name="uq_sgmp_user_date"),
            sa.CheckConstraint("total_min IN (90, 150)", name="ck_sgmp_total_min"),
        )
        op.create_index(
            "ix_sgmp_user_id", "student_game_mission_plan", ["user_id"]
        )
        op.create_index(
            "ix_sgmp_plan_date", "student_game_mission_plan", ["plan_date"]
        )

    # 3) student_game_daily_quest
    if not _has_table("student_game_daily_quest"):
        op.create_table(
            "student_game_daily_quest",
            sa.Column("id", sa.BigInteger(), primary_key=True, autoincrement=True),
            sa.Column(
                "user_id", sa.Integer(),
                sa.ForeignKey("users.id", ondelete="CASCADE"),
                nullable=False,
            ),
            sa.Column("quest_date", sa.Date(), nullable=False),
            sa.Column("quest_key", sa.String(40), nullable=False),
            sa.Column(
                "done", sa.Boolean(), nullable=False, server_default=sa.text("false")
            ),
            sa.Column("reward_p", sa.Integer(), nullable=False),
            sa.Column("claimed_at", sa.DateTime(timezone=True), nullable=True),
            sa.Column(
                "created_at",
                sa.DateTime(timezone=True),
                server_default=sa.func.now(),
                nullable=False,
            ),
            sa.UniqueConstraint(
                "user_id", "quest_date", "quest_key",
                name="uq_sgdq_user_date_key",
            ),
        )
        op.create_index(
            "ix_sgdq_user_id", "student_game_daily_quest", ["user_id"]
        )


def downgrade() -> None:
    # 신규 게임 테이블만 정확히 제거. unified 테이블은 절대 안 건드림.
    if _has_table("student_game_daily_quest"):
        op.drop_table("student_game_daily_quest")
    if _has_table("student_game_mission_plan"):
        op.drop_table("student_game_mission_plan")
    if _has_table("student_game_profile"):
        op.drop_table("student_game_profile")
