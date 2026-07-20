"""학생 피드백 게시판 — 오류·개선 제안·질문·기타."""
from __future__ import annotations

from datetime import datetime
from typing import Optional

from sqlalchemy import (
    BigInteger, DateTime, ForeignKey, String, Text, func,
)
from sqlalchemy.orm import Mapped, mapped_column

from app.core.db import Base


# 카테고리 enum-like (DB는 String, 검증은 라우터에서)
FEEDBACK_KINDS = ("bug", "suggestion", "question", "other")
FEEDBACK_STATUSES = ("open", "answered", "closed")


class StudentGameFeedback(Base):
    """학생이 작성한 1개 피드백 글."""
    __tablename__ = "student_game_feedback"

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    user_id: Mapped[int] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True,
    )
    kind: Mapped[str] = mapped_column(String(20), nullable=False)
    title: Mapped[str] = mapped_column(String(120), nullable=False)
    body: Mapped[str] = mapped_column(Text, nullable=False)
    page_url: Mapped[Optional[str]] = mapped_column(String(300), nullable=True)
    user_agent: Mapped[Optional[str]] = mapped_column(String(300), nullable=True)
    status: Mapped[str] = mapped_column(String(20), nullable=False, server_default="open")
    admin_reply: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    admin_replied_by: Mapped[Optional[int]] = mapped_column(BigInteger, nullable=True)
    admin_replied_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(),
        nullable=False, index=True,
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(),
        onupdate=func.now(), nullable=False,
    )
