"""material_ledger — 학생 재료비 충전·차감 통합 거래 로그

ASP `ek_Meterial`(충전) + `ek_board`(사용 완료, mstate=2) → 한 테이블로 통합.
잔액 검증: SUM(charge) - SUM(spend) ≈ users.material_balance

★ 멱등 마이그레이션. unified 운영 DB에 안전 적용.
booking/admin과 공유 가능한 이름(접두사 없이 material_ledger).

Revision ID: e8f0c5b3
Revises: d6f8b2a4
Create Date: 2026-06-09 13:30:00+09:00
"""
from __future__ import annotations

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op


revision: str = "e8f0c5b3"
down_revision: Union[str, None] = "d6f8b2a4"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def _has_table(name: str) -> bool:
    bind = op.get_bind()
    insp = sa.inspect(bind)
    return name in insp.get_table_names()


def upgrade() -> None:
    if _has_table("material_ledger"):
        return

    op.create_table(
        "material_ledger",
        sa.Column("id", sa.BigInteger(), primary_key=True, autoincrement=True),
        sa.Column(
            "student_id", sa.Integer(),
            sa.ForeignKey("users.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column(
            "direction", sa.String(8), nullable=False,
            comment="charge=충전, spend=사용",
        ),
        sa.Column(
            "amount", sa.Integer(), nullable=False,
            comment="원 단위, 양수",
        ),
        sa.Column(
            "title", sa.String(120), nullable=True,
            comment="ASP ek_board.board_title 또는 충전 라벨",
        ),
        sa.Column(
            "detail", sa.Text(), nullable=True,
            comment="ASP ek_board.board_content 또는 메모",
        ),
        sa.Column(
            "ref_request_id", sa.Integer(), nullable=True,
            comment="material_requests.id (있으면 연결)",
        ),
        sa.Column(
            "occurred_at", sa.DateTime(timezone=True),
            server_default=sa.func.now(), nullable=False,
            comment="실제 충전·차감 일자 (ASP w_date / board_Wdate)",
        ),
        sa.Column(
            "created_at", sa.DateTime(timezone=True),
            server_default=sa.func.now(), nullable=False,
        ),
        sa.Column(
            "created_by", sa.Integer(),
            sa.ForeignKey("users.id"),
            nullable=True,
            comment="입력한 관리자 user_id (있으면)",
        ),
        sa.CheckConstraint(
            "direction IN ('charge','spend')",
            name="ck_material_ledger_direction",
        ),
        sa.CheckConstraint(
            "amount >= 0",
            name="ck_material_ledger_amount_nonneg",
        ),
    )

    # 학생별 최근 내역 조회용 복합 인덱스
    op.execute(
        "CREATE INDEX IF NOT EXISTS ix_material_ledger_student_occurred "
        "ON material_ledger (student_id, occurred_at DESC)"
    )


def downgrade() -> None:
    if _has_table("material_ledger"):
        op.execute("DROP INDEX IF EXISTS ix_material_ledger_student_occurred")
        op.drop_table("material_ledger")
