"""내 작업실 — 조립 로봇 버디(Companion) 모델.

학생당 1:1 로봇 버디. 저장하는 건 **로봇 이름·종류·생성시각뿐**.
- stage(조립 단계)·mood(기분)·작업실 오브제는 **저장하지 않고** 전부 기존
  데이터(point_log·work_submission·mission_log)에서 실시간 파생한다.
- 이름을 짓기 전(행 없음)에는 로봇이 아직 태어나지 않은 상태로 취급.

새 테이블 접두사 `student_game_*` — unified 공유 테이블 무수정.
"""
from __future__ import annotations

from datetime import datetime

from sqlalchemy import (
    DateTime,
    ForeignKey,
    SmallInteger,
    String,
    func,
)
from sqlalchemy.orm import Mapped, mapped_column

from app.core.db import Base


class StudentGameCompanion(Base):
    """학생당 1:1 조립 로봇 버디 — 이름·종류·생성시각만 저장."""
    __tablename__ = "student_game_companion"

    user_id: Mapped[int] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), primary_key=True,
        comment="로봇 주인 학생 user_id (1:1)",
    )
    name: Mapped[str] = mapped_column(
        String(12), nullable=False, comment="로봇 이름 (1~12자)",
    )
    robot_kind: Mapped[int] = mapped_column(
        SmallInteger, nullable=False, server_default="1",
        comment="로봇 종류 (프론트 프리셋 인덱스)",
    )
    born_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False,
        comment="로봇 탄생(최초 작명) 시각",
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(),
        onupdate=func.now(), nullable=False,
    )

    def __repr__(self) -> str:
        return f"<StudentGameCompanion user={self.user_id} name={self.name!r}>"
