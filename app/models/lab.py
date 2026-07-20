"""나의 연구실 채널 — 학생 1명당 1행. 공개 채널 메타데이터.

기존 booking/admin 공유 테이블 무수정.
새 테이블 접두사 `student_lab_*`.
"""
from __future__ import annotations

from datetime import datetime
from typing import Optional

from sqlalchemy import (
    BigInteger,
    Boolean,
    CheckConstraint,
    DateTime,
    ForeignKey,
    SmallInteger,
    String,
    Text,
    func,
)
from sqlalchemy.orm import Mapped, mapped_column

from app.core.db import Base


class StudentLabChannel(Base):
    """학생 채널 — '나의 연구실' 공개 페이지의 메타데이터."""
    __tablename__ = "student_lab_channel"

    user_id: Mapped[int] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), primary_key=True
    )
    channel_slug: Mapped[Optional[str]] = mapped_column(
        String(40), unique=True, nullable=True,
        comment="공개 URL용 영문 슬러그 (NULL = 공개 안 함)",
    )
    display_name: Mapped[str] = mapped_column(
        String(40), nullable=False,
        comment="채널 표시명 (닉네임과 다를 수 있음)",
    )
    intro_text: Mapped[Optional[str]] = mapped_column(
        String(60), nullable=True, comment="한 줄 소개",
    )
    cover_preset: Mapped[int] = mapped_column(
        SmallInteger, nullable=False, server_default="1", default=1,
        comment="대문 프리셋 1~9",
    )
    avatar_character: Mapped[Optional[int]] = mapped_column(
        SmallInteger, nullable=True,
        comment="캐릭터 9종 ID (1~9). NULL = 미선택",
    )
    is_public: Mapped[bool] = mapped_column(
        Boolean, nullable=False, server_default="false", default=False,
        comment="공개 여부 (기본 비공개)",
    )
    view_count: Mapped[int] = mapped_column(
        BigInteger, nullable=False, server_default="0", default=0,
        comment="공개 페이지 누적 조회수",
    )

    # ── 대문 이미지 업로드 (Phase 2a) ─────────────────────
    custom_cover_url: Mapped[Optional[str]] = mapped_column(
        Text, nullable=True,
        comment="합성된 정적 URL (/uploads/lab-covers/...jpg). 본인은 즉시, 공개는 approved일 때만",
    )
    custom_cover_status: Mapped[Optional[str]] = mapped_column(
        String(16), nullable=True,
        comment="NULL=커스텀 없음 / pending / approved / rejected",
    )
    custom_cover_uploaded_at: Mapped[Optional[datetime]] = mapped_column(
        DateTime(timezone=True), nullable=True,
    )
    custom_cover_reviewed_at: Mapped[Optional[datetime]] = mapped_column(
        DateTime(timezone=True), nullable=True,
        comment="admin이 채울 예정",
    )
    custom_cover_rejected_reason: Mapped[Optional[str]] = mapped_column(
        String(120), nullable=True,
        comment="admin이 채울 예정",
    )

    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False,
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(), onupdate=func.now(), nullable=False,
    )

    __table_args__ = (
        CheckConstraint(
            "cover_preset BETWEEN 1 AND 9", name="ck_slc_cover_preset_range",
        ),
        CheckConstraint(
            "avatar_character IS NULL OR avatar_character BETWEEN 1 AND 9",
            name="ck_slc_avatar_character_range",
        ),
        CheckConstraint(
            "custom_cover_status IN ('pending','approved','rejected') "
            "OR custom_cover_status IS NULL",
            name="ck_slc_custom_cover_status",
        ),
    )

    def __repr__(self) -> str:
        return (
            f"<StudentLabChannel user={self.user_id} slug={self.channel_slug!r} "
            f"public={self.is_public}>"
        )
