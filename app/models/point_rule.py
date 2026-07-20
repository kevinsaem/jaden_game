"""활동 포인트(P) 지급 규칙 — DB 관리형.

기존엔 app/core/point_rules.py에 하드코딩. 사장님 결정(2026-07-14)으로 DB 테이블화 →
재배포 없이 값(지급량·하루 한도·활성여부)을 즉시 조정 가능.
새 테이블 접두사 `student_game_*`. DEFAULT_POINT_RULES가 seed·폴백 기준.
"""
from __future__ import annotations

from datetime import datetime
from typing import Optional

from sqlalchemy import BigInteger, Boolean, DateTime, Integer, String, func
from sqlalchemy.orm import Mapped, mapped_column

from app.core.db import Base


class StudentGamePointRule(Base):
    """활동 1건당 지급 규칙 — 1행=1 activity_key."""
    __tablename__ = "student_game_point_rule"

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    key: Mapped[str] = mapped_column(
        String(40), unique=True, index=True, nullable=False,
        comment="activity_key — daily_login | class_attend | like_received | ...",
    )
    label: Mapped[str] = mapped_column(String(80), nullable=False, comment="한글 표시명")
    delta: Mapped[int] = mapped_column(Integer, nullable=False, comment="지급 포인트")
    limit_per_day: Mapped[Optional[int]] = mapped_column(
        Integer, nullable=True, comment="하루 지급 한도(회). NULL=무제한",
    )
    sort_order: Mapped[int] = mapped_column(
        Integer, server_default="0", nullable=False, comment="지갑 목록 정렬 순서",
    )
    is_active: Mapped[bool] = mapped_column(
        Boolean, server_default="true", nullable=False,
        comment="false면 이 활동은 포인트 지급 중단",
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False,
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now(), nullable=False,
    )

    def __repr__(self) -> str:
        return f"<StudentGamePointRule {self.key} +{self.delta} cap={self.limit_per_day} active={self.is_active}>"
