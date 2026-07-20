"""student_lab_channel — 대문 이미지 업로드 컬럼 5개 추가 (Phase 2a)

본인은 즉시 반영, 공개 페이지는 학원 승인 후에만 노출.

★ 멱등 마이그레이션. unified 운영 DB에 안전 적용.

Revision ID: b4d6e8a1
Revises: a3c5e7d9
Create Date: 2026-06-06 09:00:00+09:00
"""
from __future__ import annotations

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op


revision: str = "b4d6e8a1"
down_revision: Union[str, None] = "a3c5e7d9"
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


def _has_constraint(table: str, name: str) -> bool:
    bind = op.get_bind()
    insp = sa.inspect(bind)
    if table not in insp.get_table_names():
        return False
    cks = insp.get_check_constraints(table)
    return any(c.get("name") == name for c in cks)


TABLE = "student_lab_channel"


def upgrade() -> None:
    # 테이블 자체가 없으면 (a3c5e7d9가 안 돌아간 상황) 그대로 끝냄
    if not _has_table(TABLE):
        return

    if not _has_column(TABLE, "custom_cover_url"):
        op.add_column(
            TABLE,
            sa.Column("custom_cover_url", sa.Text(), nullable=True),
        )

    if not _has_column(TABLE, "custom_cover_status"):
        op.add_column(
            TABLE,
            sa.Column("custom_cover_status", sa.String(length=16), nullable=True),
        )

    if not _has_column(TABLE, "custom_cover_uploaded_at"):
        op.add_column(
            TABLE,
            sa.Column(
                "custom_cover_uploaded_at",
                sa.DateTime(timezone=True),
                nullable=True,
            ),
        )

    if not _has_column(TABLE, "custom_cover_reviewed_at"):
        op.add_column(
            TABLE,
            sa.Column(
                "custom_cover_reviewed_at",
                sa.DateTime(timezone=True),
                nullable=True,
            ),
        )

    if not _has_column(TABLE, "custom_cover_rejected_reason"):
        op.add_column(
            TABLE,
            sa.Column(
                "custom_cover_rejected_reason",
                sa.String(length=120),
                nullable=True,
            ),
        )

    # status enum CHECK 제약 — 멱등
    if not _has_constraint(TABLE, "ck_slc_custom_cover_status"):
        op.create_check_constraint(
            "ck_slc_custom_cover_status",
            TABLE,
            "custom_cover_status IN ('pending','approved','rejected') "
            "OR custom_cover_status IS NULL",
        )

    # 승인 상태 빠른 조회용 부분 인덱스 (admin이 pending 큐 조회 시 유용)
    op.execute(
        "CREATE INDEX IF NOT EXISTS ix_student_lab_channel_cover_status "
        "ON student_lab_channel (custom_cover_status) "
        "WHERE custom_cover_status IS NOT NULL"
    )


def downgrade() -> None:
    if not _has_table(TABLE):
        return

    op.execute("DROP INDEX IF EXISTS ix_student_lab_channel_cover_status")

    if _has_constraint(TABLE, "ck_slc_custom_cover_status"):
        op.drop_constraint("ck_slc_custom_cover_status", TABLE, type_="check")

    for col in (
        "custom_cover_rejected_reason",
        "custom_cover_reviewed_at",
        "custom_cover_uploaded_at",
        "custom_cover_status",
        "custom_cover_url",
    ):
        if _has_column(TABLE, col):
            op.drop_column(TABLE, col)
