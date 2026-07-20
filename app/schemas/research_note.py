"""연구노트 (Research Notes) Pydantic 스키마.

연구노트 1개 = class_sessions 1개 묶음
  · 그 세션의 미션 로그(student_game_mission_log) 여러 건
  · 그 세션의 리포트 1건 (student_game_mission_report) + 항목들
"""
from __future__ import annotations

from datetime import date, datetime
from typing import Optional

from pydantic import BaseModel, Field


# ── 노트 1회분 (상세) ────────────────────────────────────────

class MissionLogRow(BaseModel):
    """그 세션에서 학생이 등록한 미션 1건."""
    mission_kind: str
    mission_ref: str
    mission_name: Optional[str] = None   # 사람이 읽을 수 있는 미션 제목 (textbook title 등)
    minutes: Optional[int] = None
    created_at: datetime
    # 이 미션에 매칭되는 리포트 본문 (mission_report_item.body) — 있으면 카드 안에 펼침
    report_body: Optional[str] = None
    report_ai_draft: Optional[str] = None
    report_shot_words: list[str] = Field(default_factory=list)


class ReportItemRow(BaseModel):
    """리포트 안의 미션별 항목 1개."""
    mission_ref: Optional[str] = None
    mission_name: Optional[str] = None
    mission_cat: Optional[str] = None
    shot_words: list[str] = Field(default_factory=list)
    body: Optional[str] = None
    ai_draft: Optional[str] = None
    seq: Optional[int] = None


class ReportRow(BaseModel):
    """그 세션의 리포트(헤더) + 항목들."""
    id: int
    body: Optional[str] = None
    shot_words: list[str] = Field(default_factory=list)
    ai_draft: Optional[str] = None
    reward_claimed: bool = False
    updated_at: datetime
    items: list[ReportItemRow] = Field(default_factory=list)


class ResearchNoteDetail(BaseModel):
    """연구노트 1회분 상세 — /recent · /by-session/{id} 공통."""
    session_id: int
    session_date: date
    session_number: Optional[int] = None
    start_time: Optional[str] = None
    end_time: Optional[str] = None
    mentor_name: Optional[str] = None
    enrollment_id: Optional[int] = None
    status: str
    mentor_feedback: Optional[str] = None
    missions: list[MissionLogRow] = Field(default_factory=list)
    report: Optional[ReportRow] = None


class ResearchNoteRecentResponse(BaseModel):
    """/recent 응답. 노트가 하나도 없으면 note=null."""
    note: Optional[ResearchNoteDetail] = None


# ── 이웃 회차 (페이징) ──────────────────────────────────────

class NeighborInfo(BaseModel):
    session_id: int
    session_date: date
    session_number: Optional[int] = None


class NeighborsResponse(BaseModel):
    prev: Optional[NeighborInfo] = None
    next: Optional[NeighborInfo] = None


# ── 전체 목록 (수강권별 그룹화) ─────────────────────────────

class NoteListItem(BaseModel):
    session_id: int
    session_date: date
    session_number: Optional[int] = None
    mentor_name: Optional[str] = None
    mission_count: int = 0
    has_report: bool = False
    report_excerpt: Optional[str] = None  # body 60자


class NoteListGroup(BaseModel):
    enrollment_id: Optional[int] = None        # NULL = "기타" 그룹
    package_name: Optional[str] = None          # packages 테이블 매핑 (현재 NULL)
    start_date: Optional[date] = None
    end_date: Optional[date] = None
    total_count: int = 0                        # 수강권의 전체 세션 수
    completed_count: int = 0                    # 활성 세션(completed) 수
    items: list[NoteListItem] = Field(default_factory=list)


class NoteListResponse(BaseModel):
    groups: list[NoteListGroup] = Field(default_factory=list)
    total_notes: int = 0
