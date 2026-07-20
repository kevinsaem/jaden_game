"""student_game_work_public_like (지인 비로그인 좋아요 · 3일 쿨다운)

★ 멱등 마이그레이션. _has_table 체크로 prod 안전.
공유받은 지인(비로그인)이 device(쿠키)+IP 기반으로 작품에 좋아요.
같은 device 또는 같은 IP+UA는 3일 안에는 같은 작품에 다시 못 누름.

Revision ID: a7f2c9d4
Revises: c4d9e6f1
Create Date: 2026-07-13 13:30:00+09:00
"""
from __future__ import annotations

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op


revision: str = "a7f2c9d4"
down_revision: Union[str, None] = "c4d9e6f1"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def _has_table(name: str) -> bool:
    bind = op.get_bind()
    insp = sa.inspect(bind)
    return name in insp.get_table_names()


def upgrade() -> None:
    if not _has_table("student_game_work_public_like"):
        op.create_table(
            "student_game_work_public_like",
            sa.Column("id", sa.BigInteger(), primary_key=True, autoincrement=True),
            sa.Column(
                "work_id", sa.BigInteger(),
                sa.ForeignKey(
                    "student_game_work_submission.id", ondelete="CASCADE",
                ),
                nullable=False,
            ),
            # 쿠키로 발급한 디바이스 식별자 (1차 기준)
            sa.Column("device_id", sa.String(64), nullable=False),
            # 쿠키 삭제 우회 방지용 2차 기준 (IP·UA 해시)
            sa.Column("ip_hash", sa.String(64), nullable=True),
            sa.Column("ua_hash", sa.String(64), nullable=True),
            sa.Column(
                "created_at", sa.DateTime(timezone=True),
                server_default=sa.text("now()"), nullable=False,
            ),
        )
        # 쿨다운 조회용 인덱스 — (작품, 디바이스, 시간) / (작품, IP, 시간)
        op.create_index(
            "ix_sgwpl_work_device_created", "student_game_work_public_like",
            ["work_id", "device_id", "created_at"],
        )
        op.create_index(
            "ix_sgwpl_work_ip_created", "student_game_work_public_like",
            ["work_id", "ip_hash", "created_at"],
        )


def downgrade() -> None:
    if _has_table("student_game_work_public_like"):
        op.drop_index(
            "ix_sgwpl_work_ip_created",
            table_name="student_game_work_public_like",
        )
        op.drop_index(
            "ix_sgwpl_work_device_created",
            table_name="student_game_work_public_like",
        )
        op.drop_table("student_game_work_public_like")
