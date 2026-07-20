"""student_game_mission_report_item.image_urls — 리포트 이미지 첨부

학생이 리포트 작성 시 사진(작품·화면 캡처 등)을 붙일 수 있게 URL 배열 컬럼 추가.
파일 자체는 uploads/report-images/{user_id}/ (rsync 보호 대상).

★ 멱등 마이그레이션 (_has_column 체크). 게임웹 소유 테이블에만 추가.

Revision ID: f5a6b7c8
Revises: e4f5a6b7
Create Date: 2026-07-15 18:00:00+09:00
"""
from __future__ import annotations

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op


revision: str = "f5a6b7c8"
down_revision: Union[str, None] = "e4f5a6b7"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def _has_column(table: str, column: str) -> bool:
    bind = op.get_bind()
    insp = sa.inspect(bind)
    return column in [c["name"] for c in insp.get_columns(table)]


def upgrade() -> None:
    if not _has_column("student_game_mission_report_item", "image_urls"):
        op.add_column(
            "student_game_mission_report_item",
            sa.Column(
                "image_urls",
                sa.ARRAY(sa.String()),
                server_default="{}",
                nullable=False,
            ),
        )


def downgrade() -> None:
    if _has_column("student_game_mission_report_item", "image_urls"):
        op.drop_column("student_game_mission_report_item", "image_urls")
