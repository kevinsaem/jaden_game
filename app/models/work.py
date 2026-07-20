"""작품 출품·심사 모델 — Phase 1.

학생이 자신의 작품을 출품하고, 멘토가 심사해서 광장에 게재하는 흐름.
Phase 2에서 외부 SDK 연동(`game_work_visit_session` 등)이 추가될 예정.
"""
from __future__ import annotations

from datetime import datetime
from typing import Optional

from sqlalchemy import (
    BigInteger,
    DateTime,
    ForeignKey,
    Integer,
    String,
    Text,
    UniqueConstraint,
    func,
)
from sqlalchemy.dialects.postgresql import ARRAY, JSONB
from sqlalchemy.orm import Mapped, mapped_column

from app.core.db import Base


# 상태 enum (문자열 컬럼으로 관리, 별도 enum 타입 X — 마이그레이션 단순화)
WORK_STATUSES = (
    "draft",          # 학생이 만들고 있는 중 (미제출)
    "submitted",      # 심사 제출 (대기열 진입)
    "under_review",   # 심사 중 (멘토가 열어본 상태)
    "approved",       # 승인 → 광장 게재 가능
    "rejected",       # 반려 (학생이 수정 후 재출품 가능)
    "published",      # 광장에 실제 게재 중
    "retired",        # 학생/관리자가 회수
)


class StudentGameWorkSubmission(Base):
    """학생이 출품한 작품 마스터.

    한 학생이 여러 작품을 동시에 가질 수 있다.
    status로 라이프사이클 표현 (draft → submitted → approved → published).
    """
    __tablename__ = "student_game_work_submission"

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    user_id: Mapped[int] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"),
        nullable=False, index=True,
        comment="출품한 학생 user_id",
    )
    title: Mapped[str] = mapped_column(String(120), nullable=False)
    slug: Mapped[Optional[str]] = mapped_column(
        String(80), unique=True, nullable=True,
        comment="공개 URL용 (자동 생성). 게재 후 변경 X",
    )
    summary: Mapped[Optional[str]] = mapped_column(
        String(200),
        comment="광장 카드에 보이는 한 줄 소개",
    )
    description: Mapped[Optional[str]] = mapped_column(
        Text,
        comment="상세 설명 (작품 페이지에 보임)",
    )
    external_url: Mapped[Optional[str]] = mapped_column(
        String(500),
        comment="작품 접속 URL (Replit, Vercel, GH Pages 등)",
    )
    thumbnail_url: Mapped[Optional[str]] = mapped_column(
        String(500),
        comment="썸네일 이미지 (/uploads/works/... 또는 외부 URL)",
    )
    category: Mapped[Optional[str]] = mapped_column(
        String(20),
        comment="game / web / app / code (광장 카테고리)",
    )
    stack_tags: Mapped[Optional[list[str]]] = mapped_column(
        ARRAY(String(40)),
        comment="사용 스택 배열 (Python, Three.js 등)",
    )
    status: Mapped[str] = mapped_column(
        String(20), nullable=False, server_default="draft", index=True,
        comment="WORK_STATUSES 중 하나",
    )
    submitted_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True))
    approved_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True))
    rejected_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True))
    rejection_reason: Mapped[Optional[str]] = mapped_column(Text)
    published_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True))
    # Phase 2에 SDK 연동 후 채워질 통계 (Phase 1 시점엔 0)
    view_count: Mapped[int] = mapped_column(Integer, nullable=False, server_default="0")
    visit_count: Mapped[int] = mapped_column(Integer, nullable=False, server_default="0")
    total_active_seconds: Mapped[int] = mapped_column(
        BigInteger, nullable=False, server_default="0",
        comment="누적 방문자 활동 초 (Phase 2 SDK heartbeat 합)",
    )
    likes_count: Mapped[int] = mapped_column(Integer, nullable=False, server_default="0")
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False,
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(),
        onupdate=func.now(), nullable=False,
    )


class StudentGameWorkReview(Base):
    """심사 이력 — 한 작품에 여러 심사 결과가 누적될 수 있음.

    예: submitted → rejected → (학생 수정) → submitted → approved
    """
    __tablename__ = "student_game_work_review"

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    submission_id: Mapped[int] = mapped_column(
        ForeignKey("student_game_work_submission.id", ondelete="CASCADE"),
        nullable=False, index=True,
    )
    reviewer_id: Mapped[int] = mapped_column(
        ForeignKey("users.id", ondelete="RESTRICT"),
        nullable=False,
        comment="심사한 멘토/관리자 user_id",
    )
    decision: Mapped[str] = mapped_column(
        String(20), nullable=False,
        comment="approved / rejected / requested_changes",
    )
    comment: Mapped[Optional[str]] = mapped_column(Text)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False,
    )
