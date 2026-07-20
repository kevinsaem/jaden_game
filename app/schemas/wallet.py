"""지갑(Wallet) Pydantic 스키마 — P · C · W 응답 모델."""
from __future__ import annotations

from datetime import datetime
from typing import Optional

from pydantic import BaseModel, Field


# ── 활동 포인트(P) ───────────────────────────────────────────

class PointRule(BaseModel):
    """활동 포인트 적립 기준 1줄 (POINT_RULES 노출용)."""
    key: str
    label: str
    delta: int
    limit_per_day: Optional[int] = None


class PointLogItem(BaseModel):
    """포인트 적립·사용 내역 1건."""
    id: int
    activity_key: str
    activity_label: str             # POINT_RULES에서 매핑된 한글 라벨
    delta_p: int                    # 양수=적립, 음수=사용
    note: Optional[str] = None
    occurred_at: datetime


class WalletPointsResponse(BaseModel):
    balance_p: int                  # student_game_point_log SUM(delta_p)
    rules: list[PointRule] = Field(default_factory=list)
    items: list[PointLogItem] = Field(default_factory=list)  # 최근 50건
    total_count: int = 0            # 전체 내역 수


# ── 재료비(C) ────────────────────────────────────────────────

class MaterialLogItem(BaseModel):
    """재료비 충전·차감 내역 1건."""
    id: int
    kind: str                       # 'charge'(충전) | 'use'(사용) — 프런트 표시용
    amount: int                     # 원, 양수
    note: Optional[str] = None      # title (+ detail) 결합
    occurred_at: datetime


class WalletMaterialsResponse(BaseModel):
    balance_c: int                  # users.material_balance 그대로
    items: list[MaterialLogItem] = Field(default_factory=list)  # Phase 2까지 빈 list
    placeholder_note: str = ""      # 안내 문구


# ── 캐시(W) — P→W 전환 + 마켓 ────────────────────────────────

class CashLogItem(BaseModel):
    """W 증감 1건."""
    id: int
    kind: str                       # convert | purchase | refund | bonus
    delta_w: int
    note: Optional[str] = None
    occurred_at: datetime


class WalletCashResponse(BaseModel):
    balance_w: int
    balance_p: int                  # 전환 폼에서 함께 보여야 함
    rate_p_to_w: int = 10           # 10 P = 1 W
    daily_convert_limit_w: int = 200
    today_converted_w: int = 0      # 오늘 누적 전환량
    items: list[CashLogItem] = Field(default_factory=list)
    total_count: int = 0


class ConvertRequest(BaseModel):
    """P → W 전환 요청. amount_p 는 환율의 배수여야 함."""
    amount_p: int = Field(..., gt=0, le=10000)


class ConvertResponse(BaseModel):
    converted_p: int                # 차감된 P
    received_w: int                 # 적립된 W
    balance_p: int                  # 잔액
    balance_w: int
    today_converted_w: int
