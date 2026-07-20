"""학생 개인 알림함 — 지금까지 없던 '학생별' 알림.

기존 notices/game_notices는 전체·센터 브로드캐스트라 개인 순위 변동을 알릴 수 없다.
이 테이블은 학생 1인에게 가는 개인 알림(광장 순위 상승·메인 진입 등).
새 테이블 접두사 `student_game_*`. 기존 공유 테이블 무수정.
"""
from __future__ import annotations

from datetime import datetime
from typing import Optional

from sqlalchemy import (
    BigInteger,
    Boolean,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    String,
    func,
)
from sqlalchemy.orm import Mapped, mapped_column

from app.core.db import Base


# 알림 종류 — 확장 가능.
NOTIFICATION_KINDS = (
    "plaza_featured",   # 이번 주의 메이커 메인 진입
    "plaza_rank_up",    # 광장 순위 상승
    "plaza_best",       # 개인 최고 순위 갱신
    "like_received",    # 내 작품이 응원(좋아요) 받음
    "referral_signup",  # 내 소개로 친구가 가입
    "referral_enroll",  # 소개한 친구가 정식 등록
    "share_reward",     # 공유한 리포트를 누군가 열어봐서 포인트 획득
    "share_prompt",     # 리포트 완성 → 공유하면 포인트 안내
)


class StudentGameNotification(Base):
    """학생 1인에게 가는 개인 알림 — 1행=1건. '좋은 소식' 위주."""
    __tablename__ = "student_game_notification"

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    user_id: Mapped[int] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), index=True, nullable=False,
    )
    kind: Mapped[str] = mapped_column(
        String(40), nullable=False,
        comment="NOTIFICATION_KINDS — plaza_featured | plaza_rank_up | plaza_best | ...",
    )
    title: Mapped[str] = mapped_column(String(120), nullable=False)
    body: Mapped[Optional[str]] = mapped_column(String(300), nullable=True)
    link_url: Mapped[Optional[str]] = mapped_column(
        String(200), nullable=True, comment="탭 시 이동할 앱 내 경로 (예: plaza.html)",
    )
    is_read: Mapped[bool] = mapped_column(
        Boolean, server_default="false", nullable=False,
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(),
        index=True, nullable=False,
    )

    __table_args__ = (
        # 학생별 안읽음 빠른 조회
        Index("ix_sgn_user_read_created", "user_id", "is_read", "created_at"),
    )

    def __repr__(self) -> str:
        return f"<StudentGameNotification user={self.user_id} kind={self.kind} read={self.is_read}>"
