"""메이커 광장 참여(engagement) 모델 — 좋아요·조회·신고.

작품 마스터는 `app/models/work.py:StudentGameWorkSubmission`. 여기에서는 학생이
작품과 상호작용한 흔적만 따로 관리해서, work_submission 자체는 가볍게 유지.

- StudentGameWorkLike: 좋아요 1인1작품 토글 (UNIQUE)
- StudentGameWorkView: 조회 UPSERT (학생당 1행 + view_count 누적)
- StudentGameWorkReport: 신고 (학생당 작품당 1행, UPSERT, 5건 도달 시 자동 under_review)
"""
from __future__ import annotations

from datetime import datetime
from typing import Optional

from sqlalchemy import (
    BigInteger,
    CheckConstraint,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    String,
    Text,
    UniqueConstraint,
    func,
)
from sqlalchemy.orm import Mapped, mapped_column

from app.core.db import Base


# 신고 사유 코드 (사장님 확정 5종 — 학생용 친근 문구는 프런트에서)
WORK_REPORT_REASON_CODES = (
    "inappropriate",     # 부적절한 내용
    "copycat",           # 다른 사람 따라 했어요
    "broken_link",       # 사이트가 안 열려요
    "external_changed",  # 외부 사이트 내용이 이상해요
    "other",             # 기타
)

# 신고 처리 상태 (관리자 심사용)
WORK_REPORT_STATUSES = (
    "open",       # 접수됨, 아직 검토 전
    "reviewed",   # 검토했고 별 문제 없음
    "dismissed",  # 기각
    "acted",      # 작품에 조치(비공개·수정 요구 등) 완료
)


class StudentGameWorkLike(Base):
    """좋아요 — 학생당 작품당 1행. INSERT/DELETE 토글로 사용."""
    __tablename__ = "student_game_work_like"

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    work_id: Mapped[int] = mapped_column(
        BigInteger,
        ForeignKey("student_game_work_submission.id", ondelete="CASCADE"),
        nullable=False,
    )
    user_id: Mapped[int] = mapped_column(
        BigInteger,
        ForeignKey("users.id", ondelete="CASCADE"),
        nullable=False,
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False,
    )

    __table_args__ = (
        UniqueConstraint("work_id", "user_id", name="uq_sgwl_work_user"),
        Index("ix_sgwl_work", "work_id"),
        Index("ix_sgwl_user_created", "user_id", "created_at"),
    )

    def __repr__(self) -> str:
        return f"<StudentGameWorkLike work={self.work_id} user={self.user_id}>"


class StudentGameWorkPublicLike(Base):
    """지인(비로그인) 좋아요 — SNS 공유로 들어온 방문자용.

    로그인 없이 device(쿠키) + IP/UA 해시로 식별. 같은 device 또는 같은
    IP+UA는 3일(쿨다운) 안에 같은 작품에 다시 좋아요를 못 누른다. 학생
    좋아요(StudentGameWorkLike)와 별개 테이블이며, 둘 다 work.likes_count 를 올린다.
    """
    __tablename__ = "student_game_work_public_like"

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    work_id: Mapped[int] = mapped_column(
        BigInteger,
        ForeignKey("student_game_work_submission.id", ondelete="CASCADE"),
        nullable=False,
    )
    device_id: Mapped[str] = mapped_column(String(64), nullable=False)
    ip_hash: Mapped[Optional[str]] = mapped_column(String(64), nullable=True)
    ua_hash: Mapped[Optional[str]] = mapped_column(String(64), nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False,
    )

    __table_args__ = (
        Index("ix_sgwpl_work_device_created", "work_id", "device_id", "created_at"),
        Index("ix_sgwpl_work_ip_created", "work_id", "ip_hash", "created_at"),
    )

    def __repr__(self) -> str:
        return f"<StudentGameWorkPublicLike work={self.work_id} device={self.device_id[:8]}>"


class StudentGameWorkView(Base):
    """조회 — 학생당 작품당 1행. UPSERT로 last_viewed_at·view_count 누적."""
    __tablename__ = "student_game_work_view"

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    work_id: Mapped[int] = mapped_column(
        BigInteger,
        ForeignKey("student_game_work_submission.id", ondelete="CASCADE"),
        nullable=False,
    )
    user_id: Mapped[int] = mapped_column(
        BigInteger,
        ForeignKey("users.id", ondelete="CASCADE"),
        nullable=False,
    )
    first_viewed_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False,
    )
    last_viewed_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False,
    )
    view_count: Mapped[int] = mapped_column(
        Integer, server_default="1", nullable=False,
    )

    __table_args__ = (
        UniqueConstraint("work_id", "user_id", name="uq_sgwv_work_user"),
        Index("ix_sgwv_work_last", "work_id", "last_viewed_at"),
    )

    def __repr__(self) -> str:
        return (
            f"<StudentGameWorkView work={self.work_id} user={self.user_id} "
            f"count={self.view_count}>"
        )


class StudentGameWorkReport(Base):
    """신고 — 학생당 작품당 1행(UPSERT). open 5건 도달 시 작품 자동 under_review.

    reporter_user_id는 RESTRICT(학생 삭제 시 신고 보존 — 학원 운영 책임 이력).
    """
    __tablename__ = "student_game_work_report"

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    work_id: Mapped[int] = mapped_column(
        BigInteger,
        ForeignKey("student_game_work_submission.id", ondelete="CASCADE"),
        nullable=False,
    )
    reporter_user_id: Mapped[int] = mapped_column(
        BigInteger,
        ForeignKey("users.id", ondelete="RESTRICT"),
        nullable=False,
    )
    reason_code: Mapped[str] = mapped_column(
        String(40), nullable=False,
        comment="inappropriate | copycat | broken_link | external_changed | other",
    )
    reason_text: Mapped[Optional[str]] = mapped_column(
        Text, comment="학생 자유 입력 (Pydantic 200자 제한)",
    )
    status: Mapped[str] = mapped_column(
        String(20), nullable=False, server_default="open",
        comment="open | reviewed | dismissed | acted",
    )
    reviewed_by: Mapped[Optional[int]] = mapped_column(
        BigInteger, ForeignKey("users.id"), nullable=True,
    )
    reviewed_at: Mapped[Optional[datetime]] = mapped_column(
        DateTime(timezone=True), nullable=True,
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False,
    )

    __table_args__ = (
        UniqueConstraint(
            "work_id", "reporter_user_id", name="uq_sgwr_work_reporter",
        ),
        CheckConstraint(
            "reason_code IN ('inappropriate','copycat','broken_link',"
            "'external_changed','other')",
            name="ck_sgwr_reason_code",
        ),
        CheckConstraint(
            "status IN ('open','reviewed','dismissed','acted')",
            name="ck_sgwr_status",
        ),
        Index("ix_sgwr_work", "work_id"),
        Index("ix_sgwr_status_created", "status", "created_at"),
    )

    def __repr__(self) -> str:
        return (
            f"<StudentGameWorkReport work={self.work_id} "
            f"reporter={self.reporter_user_id} status={self.status}>"
        )


# 피드백 종류 (학생용 친근 문구는 프런트에서)
WORK_FEEDBACK_KINDS = ("praise", "bug", "idea")


class StudentGameWorkFeedback(Base):
    """작품 피드백 — 수강생끼리 칭찬·오류 제보·기능 아이디어를 남긴다.

    좋아요(1비트)보다 한 단계 깊은 참여. 작품 주인에게 개인 알림이 가고,
    주인은 피드백을 반영해 작품을 다듬는다. 같은 학생이 같은 작품에
    하루 3건까지 (스팸 방지 — 라우터에서 체크).
    """
    __tablename__ = "student_game_work_feedback"

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    work_id: Mapped[int] = mapped_column(
        BigInteger,
        ForeignKey("student_game_work_submission.id", ondelete="CASCADE"),
        nullable=False,
    )
    author_id: Mapped[int] = mapped_column(
        BigInteger,
        ForeignKey("users.id", ondelete="CASCADE"),
        nullable=False,
    )
    kind: Mapped[str] = mapped_column(
        String(10), nullable=False, comment="praise | bug | idea",
    )
    body: Mapped[str] = mapped_column(Text, nullable=False)
    reply: Mapped[Optional[str]] = mapped_column(
        Text, nullable=True, comment="작품 주인이 이 피드백에 남긴 답글",
    )
    replied_at: Mapped[Optional[datetime]] = mapped_column(
        DateTime(timezone=True), nullable=True,
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False,
    )

    __table_args__ = (
        CheckConstraint(
            "kind IN ('praise','bug','idea')", name="ck_sgwf_kind",
        ),
        Index("ix_sgwf_work_created", "work_id", "created_at"),
        Index("ix_sgwf_author_created", "author_id", "created_at"),
    )

    def __repr__(self) -> str:
        return (
            f"<StudentGameWorkFeedback work={self.work_id} "
            f"author={self.author_id} kind={self.kind}>"
        )


# 빠른 반응 종류 (한 번 탭 · 글 없이 응원)
WORK_REACTION_KINDS = ("cool", "wow", "help")


class StudentGameWorkReaction(Base):
    """빠른 반응 — 학생당 작품당 반응종류당 1행. INSERT/DELETE 토글.

    좋아요(하트)보다 결이 다양한 원탭 응원: cool(멋져요)·wow(신기해요)·help(도움됐어요).
    """
    __tablename__ = "student_game_work_reaction"

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    work_id: Mapped[int] = mapped_column(
        BigInteger,
        ForeignKey("student_game_work_submission.id", ondelete="CASCADE"),
        nullable=False,
    )
    user_id: Mapped[int] = mapped_column(
        BigInteger,
        ForeignKey("users.id", ondelete="CASCADE"),
        nullable=False,
    )
    kind: Mapped[str] = mapped_column(
        String(10), nullable=False, comment="cool | wow | help",
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False,
    )

    __table_args__ = (
        UniqueConstraint("work_id", "user_id", "kind", name="uq_sgwrx_work_user_kind"),
        CheckConstraint("kind IN ('cool','wow','help')", name="ck_sgwrx_kind"),
        Index("ix_sgwrx_work", "work_id"),
    )

    def __repr__(self) -> str:
        return (
            f"<StudentGameWorkReaction work={self.work_id} "
            f"user={self.user_id} kind={self.kind}>"
        )
