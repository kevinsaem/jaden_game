"""student_game_point_rule — 활동 포인트 지급 규칙 DB화 + seed

기존 하드코딩(point_rules.py) 규칙을 DB로 이관. 값 변경 시 재배포 불필요.
테이블 생성 시 현재 17개 규칙을 seed (멱등: 테이블 이미 있으면 건너뜀).

★ 멱등 마이그레이션. unified 운영 DB에 안전 적용(추가 전용).

Revision ID: d3e4f5a6
Revises: c2d3e4f5
Create Date: 2026-07-14 15:30:00+09:00
"""
from __future__ import annotations

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op


revision: str = "d3e4f5a6"
down_revision: Union[str, None] = "c2d3e4f5"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


# seed = 이관 시점(2026-07-14)의 하드코딩 값. (key, label, delta, limit_per_day)
_SEED = [
    ("daily_login",   "매일 첫 로그인",               1,   1),
    ("class_attend",  "학원 수업 출석",               20,  1),
    ("mission_card",  "오늘의 미션 카드 1개 완료",    5,   12),
    ("note_write",    "연구노트 작성",                10,  5),
    ("work_upload",   "작품 업로드",                  50,  3),
    ("work_approved", "작품 승인 (메이커 광장 노출)", 100, None),
    ("like_friend",   "친구 작품 좋아요",             1,   5),
    ("streak_7",      "7일 연속 출석 보너스",         50,  None),
    ("streak_30",     "30일 연속 출석 보너스",        300, None),
    ("first_work",    "첫 작품 업로드 보너스",        30,  1),
    ("first_note",    "첫 연구노트 작성 보너스",      20,  1),
    ("first_like",    "첫 친구 작품 좋아요 보너스",   10,  1),
    ("like_received", "내 작품이 좋아요 받음",        2,   10),
    ("weekly_bonus",  "주간 100P 달성 보너스",        50,  None),
    ("fs_run",        "미래 스택 게임 한 판 완주",    5,   5),
    ("fs_new_title",  "새 미래 칭호 첫 발견",         10,  None),
    ("fs_master",     "마스터 파운더 첫 도달",        50,  None),
]


def _has_table(name: str) -> bool:
    bind = op.get_bind()
    insp = sa.inspect(bind)
    return name in insp.get_table_names()


def upgrade() -> None:
    if _has_table("student_game_point_rule"):
        return

    tbl = op.create_table(
        "student_game_point_rule",
        sa.Column("id", sa.BigInteger(), primary_key=True, autoincrement=True),
        sa.Column("key", sa.String(length=40), nullable=False),
        sa.Column("label", sa.String(length=80), nullable=False),
        sa.Column("delta", sa.Integer(), nullable=False),
        sa.Column("limit_per_day", sa.Integer(), nullable=True),
        sa.Column("sort_order", sa.Integer(), server_default="0", nullable=False),
        sa.Column("is_active", sa.Boolean(), server_default=sa.text("true"), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.UniqueConstraint("key", name="uq_sgpr_key"),
    )
    op.execute(
        "CREATE INDEX IF NOT EXISTS ix_sgprule_key "
        "ON student_game_point_rule (key)"
    )

    # seed
    op.bulk_insert(
        tbl,
        [
            {
                "key": k, "label": lbl, "delta": d,
                "limit_per_day": lim, "sort_order": i, "is_active": True,
            }
            for i, (k, lbl, d, lim) in enumerate(_SEED)
        ],
    )


def downgrade() -> None:
    if _has_table("student_game_point_rule"):
        op.drop_table("student_game_point_rule")
