"""Textbook 모델 — booking/admin 시스템과 공유되는 운영 테이블.

★★★ READ-ONLY · 자유 수정 금지 ★★★
이 파일은 같은 카페24 DB의 `textbooks` 테이블 매핑.
컬럼 추가/변경은 booking 측에서 결정·마이그레이션. game은 조회만.

출처: /Users/kevin/project/kevinsaem_unified/자료실/student-textbooks-api.md
"""
from __future__ import annotations

from datetime import datetime
from typing import Optional

from sqlalchemy import (
    Boolean,
    DateTime,
    ForeignKey,
    Integer,
    String,
    Text,
    func,
)
from sqlalchemy.orm import Mapped, mapped_column

from app.core.db import Base


class Textbook(Base):
    """교재 — booking이 관리, game은 read-only로 조회."""
    __tablename__ = "textbooks"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    title: Mapped[str] = mapped_column(String(200), nullable=False)
    summary: Mapped[Optional[str]] = mapped_column(Text)
    thumbnail_url: Mapped[Optional[str]] = mapped_column(String(500))
    online_url: Mapped[Optional[str]] = mapped_column(String(500))
    level: Mapped[Optional[str]] = mapped_column(
        String(20), comment="basic | intermediate | advanced | NULL"
    )
    target_age: Mapped[Optional[str]] = mapped_column(String(30))
    center_id: Mapped[Optional[int]] = mapped_column(
        Integer, ForeignKey("centers.id"),
        comment="NULL = 전체 공통, 숫자 = 그 센터 전용",
    )
    is_published: Mapped[bool] = mapped_column(Boolean, default=True)
    display_order: Mapped[int] = mapped_column(Integer, default=0)
    created_by: Mapped[Optional[int]] = mapped_column(
        Integer, ForeignKey("users.id")
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now()
    )
    legacy_wb_level_idx: Mapped[Optional[int]] = mapped_column(
        Integer, unique=True, comment="레거시 ek_wbLevel (game에선 무시)"
    )

    def __repr__(self) -> str:
        return f"<Textbook id={self.id} title={self.title!r} level={self.level}>"


class TextbookAdoption(Base):
    """센터별 교재 채택 — booking/admin이 관리, game은 read-only로 조회.

    한 교재를 여러 센터가 채택할 수 있는 N:M 매핑.
    status: 'active'(센터에서 사용 중) | 'paused'(잠시 중단)
    """
    __tablename__ = "textbook_adoptions"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    textbook_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("textbooks.id", ondelete="CASCADE"),
        index=True, nullable=False,
    )
    center_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("centers.id", ondelete="CASCADE"),
        index=True, nullable=False,
    )
    status: Mapped[str] = mapped_column(
        String(20), nullable=False, default="active",
        comment="active | paused",
    )
    adopted_by: Mapped[Optional[int]] = mapped_column(
        Integer, ForeignKey("users.id"),
    )
    adopted_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False,
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(),
        onupdate=func.now(), nullable=False,
    )

    def __repr__(self) -> str:
        return f"<TextbookAdoption tb={self.textbook_id} center={self.center_id} status={self.status!r}>"
