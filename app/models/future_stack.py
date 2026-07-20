"""FUTURE STACK — 한 판당 1행 적재."""
from __future__ import annotations

from datetime import datetime
from typing import Optional

from sqlalchemy import BigInteger, DateTime, ForeignKey, Integer, String, func
from sqlalchemy.orm import Mapped, mapped_column

from app.core.db import Base


class StudentGameFutureStackRun(Base):
    """FUTURE STACK 게임 한 판 결과.

    4분대 점수 + 칭호 키 + 통계. 학생 도감·통계용.
    """
    __tablename__ = "student_game_future_stack_run"

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    user_id: Mapped[int] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True,
    )
    score_ai: Mapped[int]     = mapped_column(Integer, nullable=False, server_default="0")
    score_cash: Mapped[int]   = mapped_column(Integer, nullable=False, server_default="0")
    score_stack: Mapped[int]  = mapped_column(Integer, nullable=False, server_default="0")
    score_impact: Mapped[int] = mapped_column(Integer, nullable=False, server_default="0")
    title_key: Mapped[Optional[str]] = mapped_column(
        String(40), nullable=True,
        comment="ai+cash / ai+stack / ai+impact / cash+stack / cash+impact / stack+impact / master / null",
    )
    title_name: Mapped[Optional[str]] = mapped_column(String(80), nullable=True)
    duration_sec: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)
    accuracy: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)
    max_combo: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False, index=True,
    )

    def __repr__(self) -> str:
        return (
            f"<StudentGameFutureStackRun user={self.user_id} "
            f"ai={self.score_ai} cash={self.score_cash} stack={self.score_stack} "
            f"impact={self.score_impact} title={self.title_key}>"
        )
