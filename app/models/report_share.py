"""리포트 바이럴 공유 — 응원/공유/조회 원장 모델.

테이블 스키마는 alembic 2026_07_20_report_share (rev a6b7c8d9) 이 관리.
- StudentGameReportCheer : 부모 응원메시지 (관리자 앱이 주로 씀)
- StudentGameReportShare : 공유 토큰 + 비식별 스냅샷
- StudentGameShareView   : 외부 조회 이벤트 = 디바이스 지급 원장 (게임웹 전용)
"""
from __future__ import annotations

from datetime import date, datetime
from typing import Any, Optional

from sqlalchemy import (
    BigInteger, Boolean, Date, DateTime, ForeignKey, Integer, String, func,
)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from app.core.db import Base


class StudentGameReportCheer(Base):
    __tablename__ = "student_game_report_cheer"

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    class_session_id: Mapped[int] = mapped_column(Integer, nullable=False)
    student_id: Mapped[int] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), nullable=False)
    short_code: Mapped[Optional[str]] = mapped_column(String(16), nullable=True)
    author_role: Mapped[str] = mapped_column(String(16), server_default="parent", nullable=False)
    author_user_id: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)
    message: Mapped[str] = mapped_column(String(500), nullable=False)
    is_ai_assisted: Mapped[bool] = mapped_column(Boolean, server_default="false", nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now(), nullable=False)


class StudentGameReportShare(Base):
    __tablename__ = "student_game_report_share"

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    share_token: Mapped[str] = mapped_column(String(24), unique=True, nullable=False)
    class_session_id: Mapped[int] = mapped_column(Integer, nullable=False)
    student_id: Mapped[int] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), nullable=False)
    cheer_id: Mapped[Optional[int]] = mapped_column(
        ForeignKey("student_game_report_cheer.id", ondelete="SET NULL"), nullable=True)
    created_by_role: Mapped[str] = mapped_column(String(16), server_default="parent", nullable=False)
    public_snapshot: Mapped[dict[str, Any]] = mapped_column(JSONB, nullable=False)
    og_image_url: Mapped[Optional[str]] = mapped_column(String(300), nullable=True)
    is_active: Mapped[bool] = mapped_column(Boolean, server_default="true", nullable=False)
    total_view_count: Mapped[int] = mapped_column(Integer, server_default="0", nullable=False)
    unique_reward_count: Mapped[int] = mapped_column(Integer, server_default="0", nullable=False)
    expires_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
    last_viewed_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False)


class StudentGameShareView(Base):
    __tablename__ = "student_game_share_view"

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    share_id: Mapped[int] = mapped_column(
        ForeignKey("student_game_report_share.id", ondelete="CASCADE"), nullable=False)
    student_id: Mapped[int] = mapped_column(Integer, nullable=False)  # 보상 수령 학생(denorm)
    device_id: Mapped[str] = mapped_column(String(64), nullable=False)
    ip_hash: Mapped[Optional[str]] = mapped_column(String(64), nullable=True)
    ua_hash: Mapped[Optional[str]] = mapped_column(String(64), nullable=True)
    is_mobile: Mapped[bool] = mapped_column(Boolean, server_default="false", nullable=False)
    is_bot: Mapped[bool] = mapped_column(Boolean, server_default="false", nullable=False)
    rewarded: Mapped[bool] = mapped_column(Boolean, server_default="false", nullable=False)
    reward_point: Mapped[int] = mapped_column(Integer, server_default="0", nullable=False)
    skip_reason: Mapped[Optional[str]] = mapped_column(String(30), nullable=True)
    point_log_id: Mapped[Optional[int]] = mapped_column(BigInteger, nullable=True)
    week_start: Mapped[date] = mapped_column(Date, nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False)
