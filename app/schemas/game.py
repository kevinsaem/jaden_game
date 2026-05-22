"""게임 관련 Pydantic 스키마."""
from __future__ import annotations

from datetime import date, datetime
from typing import Optional

from pydantic import BaseModel, Field


# ── 캐릭터 선택 ───────────────────────────────────────────

class CharacterPickRequest(BaseModel):
    character_id: int = Field(..., ge=1, le=9, description="1~9 (MINA=1 ... MOMO=9)")
    starter_skin: Optional[str] = Field(None, max_length=40)


class GameProfileResponse(BaseModel):
    user_id: int
    character_id: int
    starter_skin: Optional[str] = None
    onboarded_at: datetime
    last_played_at: Optional[datetime] = None


# ── 로비 데이터 (다음 응답에서 확장) ─────────────────────────

class LobbyData(BaseModel):
    user_name: str
    nickname: Optional[str]
    grade: Optional[str]
    character_id: Optional[int]
    balance_p: int = 0
    balance_c: int = 0
    balance_w: int = 0
