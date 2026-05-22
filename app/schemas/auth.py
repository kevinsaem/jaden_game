"""인증 관련 Pydantic 스키마."""
from __future__ import annotations

import re
from typing import Optional

from pydantic import BaseModel, Field, field_validator


# ── 공통 ──────────────────────────────────────────────────

_PHONE_RE = re.compile(r"^01[016-9]\d{7,8}$")  # 한국 휴대폰


def _normalize_phone(v: str) -> str:
    """공백·하이픈 제거. 010-1234-5678 → 01012345678"""
    if not v:
        return v
    cleaned = re.sub(r"[\s\-]", "", v.strip())
    if not _PHONE_RE.match(cleaned):
        raise ValueError("올바른 휴대폰 번호가 아닙니다 (예: 010-1234-5678)")
    return cleaned


_PIN_RE = re.compile(r"^\d{4}$")


def _validate_pin(v: str) -> str:
    v = v.strip()
    if not _PIN_RE.match(v):
        raise ValueError("PIN은 숫자 4자리여야 합니다")
    return v


# ── 회원가입 ─────────────────────────────────────────────

class SignupRequest(BaseModel):
    """학생 자가가입 요청.

    MVP: SMS 인증 없이 직접 PIN 입력. 실제 운영 전 SMS 인증 단계 추가 예정.
    """
    name: str = Field(..., min_length=2, max_length=50, description="실명")
    phone: str = Field(..., description="휴대폰 010-XXXX-XXXX")
    pin: str = Field(..., min_length=4, max_length=4, description="4자리 PIN")
    grade: str = Field(..., description="초1~고3 또는 성인")
    parent_phone: Optional[str] = Field(None, description="학부모 휴대폰")
    school_name: Optional[str] = Field(None, max_length=100)
    nickname: Optional[str] = Field(None, max_length=20, description="게임 닉네임 (미입력 시 name 사용)")

    _norm_phone = field_validator("phone")(lambda cls, v: _normalize_phone(v))
    _norm_parent = field_validator("parent_phone")(
        lambda cls, v: _normalize_phone(v) if v else v
    )
    _norm_pin = field_validator("pin")(lambda cls, v: _validate_pin(v))


# ── 로그인 ───────────────────────────────────────────────

class LoginRequest(BaseModel):
    """로그인: 이름 + 4자리 인증번호(PIN). 전화번호는 사용하지 않음."""
    name: str = Field(..., min_length=2, max_length=50, description="실명")
    pin: str = Field(..., min_length=4, max_length=4, description="4자리 인증번호")

    _norm_pin = field_validator("pin")(lambda cls, v: _validate_pin(v))

    @field_validator("name")
    @classmethod
    def _strip_name(cls, v: str) -> str:
        return v.strip()


# ── 응답 ─────────────────────────────────────────────────

class UserPublic(BaseModel):
    """공개 가능한 user 정보 (비번·잠금 등 노출 X)."""
    id: int
    name: str
    nickname: Optional[str] = None
    grade: Optional[str] = None
    primary_role: str
    enrollment_status: Optional[str] = None
    has_game_profile: bool = False
    character_id: Optional[int] = None


class AuthResponse(BaseModel):
    """로그인·가입 성공 응답."""
    user: UserPublic
    redirect: str = "/lobby.html"
