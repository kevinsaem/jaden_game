"""지식 탐험 (P0) — 여정·유닛·응답 3 모델.

여정(journey) = 학생이 시작한 탐험 1개 (예: 초6 수학 비와 비율 복습).
유닛(unit)   = AI가 생성한 차시 1개 (진단 or 수업). 생성 비용·시간 실측 기록.
응답(response) = 문항 풀이·힌트 사용·궁금해 질문 기록.
"""
from __future__ import annotations

from datetime import datetime
from typing import Any, Optional

from sqlalchemy import (
    BigInteger, Boolean, DateTime, ForeignKey, Index, Integer, Numeric,
    String, Text, func,
)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from app.core.db import Base


class StudentGameExploreJourney(Base):
    __tablename__ = "student_game_explore_journey"

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    user_id: Mapped[int] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True,
    )
    title: Mapped[str] = mapped_column(String(120), nullable=False)
    subject: Mapped[str] = mapped_column(String(30), nullable=False, comment="math | ...")
    grade_band: Mapped[str] = mapped_column(String(20), nullable=False, comment="초5 | 초6 | ...")
    language: Mapped[str] = mapped_column(
        String(8), nullable=False, server_default="ko",
        comment="콘텐츠 언어 ko | en | zh | vi (미션 만들 때 선택)",
    )
    tier_override: Mapped[Optional[int]] = mapped_column(
        Integer, nullable=True,
        comment="수준 수동 선택 1~5 (글씨·말투·난이도). NULL이면 학년 기본",
    )
    status: Mapped[str] = mapped_column(
        String(20), nullable=False, server_default="active",
        comment="active | done | paused",
    )
    level_estimate: Mapped[Optional[dict[str, Any]]] = mapped_column(
        JSONB, nullable=True, comment="진단 결과 수준 추정 {level, summary, focus[]}",
    )
    plan: Mapped[Optional[dict[str, Any]]] = mapped_column(
        JSONB, nullable=True, comment="AI 미션 계획 제안 (제목 후보·형식·차시 구성)",
    )
    source_script: Mapped[Optional[str]] = mapped_column(
        Text, nullable=True, comment="수강생이 입력한 원문",
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False,
    )


class StudentGameExploreUnit(Base):
    __tablename__ = "student_game_explore_unit"

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    journey_id: Mapped[int] = mapped_column(
        ForeignKey("student_game_explore_journey.id", ondelete="CASCADE"),
        nullable=False,
    )
    seq: Mapped[int] = mapped_column(Integer, nullable=False, comment="0=진단, 1부터 차시")
    kind: Mapped[str] = mapped_column(String(20), nullable=False, comment="diagnostic | lesson")
    title: Mapped[str] = mapped_column(String(160), nullable=False)
    content: Mapped[dict[str, Any]] = mapped_column(
        JSONB, nullable=False, comment="AI 생성 구조화 교재 (정답 포함 — 서버 전용)",
    )
    model: Mapped[str] = mapped_column(String(40), nullable=False)
    input_tokens: Mapped[int] = mapped_column(Integer, nullable=False, server_default="0")
    output_tokens: Mapped[int] = mapped_column(Integer, nullable=False, server_default="0")
    cost_krw: Mapped[float] = mapped_column(Numeric(10, 2), nullable=False, server_default="0")
    gen_ms: Mapped[int] = mapped_column(Integer, nullable=False, server_default="0")
    status: Mapped[str] = mapped_column(
        String(20), nullable=False, server_default="ready",
        comment="ready | completed",
    )
    active_ms: Mapped[int] = mapped_column(
        Integer, nullable=False, server_default="0",
        comment="차시 전체 활동 시간(ms) — 자리 비운 시간 제외",
    )
    analysis: Mapped[Optional[dict[str, Any]]] = mapped_column(
        JSONB, nullable=True, comment="완료 시 분석 결과",
    )
    report_token: Mapped[Optional[str]] = mapped_column(
        String(16), nullable=True, comment="부모 리포트 열람 토큰",
    )
    report_sent_at: Mapped[Optional[datetime]] = mapped_column(
        DateTime(timezone=True), nullable=True, comment="리포트 알림톡 발송 시각(중복 방지)",
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False,
    )

    __table_args__ = (
        Index("ix_sgeu_journey_seq", "journey_id", "seq"),
    )


class StudentGameExploreResponse(Base):
    __tablename__ = "student_game_explore_response"

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    unit_id: Mapped[int] = mapped_column(
        ForeignKey("student_game_explore_unit.id", ondelete="CASCADE"),
        nullable=False,
    )
    item_index: Mapped[int] = mapped_column(Integer, nullable=False)
    answer: Mapped[Optional[str]] = mapped_column(Text, nullable=True, comment="학생 답 (보기 index or 값)")
    is_correct: Mapped[Optional[bool]] = mapped_column(Boolean, nullable=True)
    hint_level: Mapped[int] = mapped_column(Integer, nullable=False, server_default="0", comment="사용한 최대 힌트 단계 0~3")
    elapsed_ms: Mapped[Optional[int]] = mapped_column(Integer, nullable=True, comment="그 문항 활동 시간(ms) — 자리 비운 시간 제외")
    question: Mapped[Optional[str]] = mapped_column(Text, nullable=True, comment="궁금해 질문")
    question_answer: Mapped[Optional[str]] = mapped_column(Text, nullable=True, comment="AI의 답")
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False,
    )

    __table_args__ = (
        Index("ix_sger_unit", "unit_id"),
    )
