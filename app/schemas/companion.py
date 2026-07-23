"""내 작업실 — 로봇 버디 API 스키마.

로봇 상태(stage·mood)와 작업실 오브제는 전부 서버가 실데이터에서 파생해
내려준다. 프론트는 저장 없이 이 응답만 렌더링한다.
"""
from __future__ import annotations

from datetime import datetime
from typing import Optional

from pydantic import BaseModel, Field


class RobotOut(BaseModel):
    """조립 로봇 현재 상태 — 이름/탄생시각은 작명 전 null."""
    name: Optional[str] = None
    born_at: Optional[datetime] = None
    stage_index: int          # 0~5 (조립 단계)
    stage_key: str            # 티어 key (seed~diamond)
    stage_label: str          # 조립 단계 한글 라벨 (예: "헤드 장착")
    stage_min_p: int          # 현재 단계 진입 최소 누적P (진행바 하한)
    parts_on: list[str]       # 켜진 부품 누적 리스트
    mood: str                 # excited | normal | sleepy
    mood_label: str           # 신남 | 보통 | 쿨쿨
    last_active_days: Optional[int] = None  # 마지막 활동 후 경과일 (기록 없으면 null)


class NextStageOut(BaseModel):
    """다음 조립 단계 안내 — 다이아(최종)면 null."""
    stage_key: str
    label: str
    min_p: int
    to_next_p: int            # 다음 단계까지 남은 누적P


class SpaceObjectOut(BaseModel):
    """작업실 오브제 1종 — 실데이터 카운트로 해금 여부 파생."""
    key: str
    label: str
    icon: str
    unlocked: bool
    count: int
    threshold: int
    desc: str                 # 빈 상태 안내문


class SpaceOut(BaseModel):
    objects: list[SpaceObjectOut]
    unlocked_count: int
    total_count: int


class CompanionOut(BaseModel):
    """GET /api/game/companion 응답."""
    robot: RobotOut
    next_stage: Optional[NextStageOut] = None
    lifetime_p: int
    space: SpaceOut


class NameRequest(BaseModel):
    name: str = Field(..., description="로봇 이름 (1~12자, 공백만 불가, 금칙어 불가)")


class NameResponse(BaseModel):
    name: str
    born_at: datetime
