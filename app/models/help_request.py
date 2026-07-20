"""help_requests — '도와줘요 케빈!' 학생 도움 요청 (unified 공유 테이블).

★★★ 이 테이블은 unified(관리자 사이트)가 소유·마이그레이션한다 ★★★
게임웹은 같은 DB의 기존 `help_requests` 테이블에 줄을 INSERT/조회만 한다.
- 새 테이블 생성 X, ALTER/DROP X
- alembic/env.py의 include_object 필터가 game_/student_game_ 접두사만 관리하므로
  이 테이블은 게임 마이그레이션 대상에서 자동 제외된다.

원본 스키마: /Users/kevin/project/kevinsaem_unified/app/models/help_request.py
FK(users/centers/class_sessions)는 ORM 관계용 메타데이터일 뿐이라
게임웹에서는 stub 의존을 피하려고 plain 컬럼으로만 매핑한다(읽기·쓰기에 충분).
"""
from __future__ import annotations

from datetime import datetime
from typing import Optional

from sqlalchemy import Boolean, DateTime, Integer, String, Text, func
from sqlalchemy.orm import Mapped, mapped_column

from app.core.db import Base


class HelpRequest(Base):
    __tablename__ = "help_requests"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    student_id: Mapped[int] = mapped_column(Integer, nullable=False, index=True)
    center_id: Mapped[Optional[int]] = mapped_column(Integer, nullable=True, index=True)
    session_id: Mapped[Optional[int]] = mapped_column(Integer, nullable=True, index=True)
    content: Mapped[str] = mapped_column(Text, nullable=False)
    status: Mapped[str] = mapped_column(
        String(20), nullable=False, server_default="pending",
        comment="pending(대기) | resolved(완료) | rejected(거절)",
    )
    answer: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    resolver_id: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)
    sound_played: Mapped[bool] = mapped_column(
        Boolean, nullable=False, server_default="false",
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False,
    )
    resolved_at: Mapped[Optional[datetime]] = mapped_column(
        DateTime(timezone=True), nullable=True,
    )

    def __repr__(self) -> str:
        return f"<HelpRequest id={self.id} student_id={self.student_id} status={self.status!r}>"
