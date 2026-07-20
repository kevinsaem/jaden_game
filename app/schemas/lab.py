"""나의 연구실 채널 — Pydantic 스키마."""
from __future__ import annotations

import re
from datetime import datetime
from typing import Literal, Optional

from pydantic import BaseModel, Field, field_validator


CoverStatus = Literal["pending", "approved", "rejected"]


# ── 슬러그 정규식 ─────────────────────────────────────────
SLUG_PATTERN = re.compile(r"^[a-z0-9-]{3,30}$")

# 연락처/카톡 등 위험 패턴 (intro_text 차단용)
_PHONE_RE = re.compile(r"\d{2,3}[-.\s]?\d{3,4}[-.\s]?\d{4}")
_KAKAO_RE = re.compile(r"(kakao|카톡|카카오|kakaotalk)[^\s]*[:：=\s]*[a-z0-9_\-.]{2,}", re.IGNORECASE)
_RAW_010_RE = re.compile(r"\b01[016789]\d{7,8}\b")


def contains_contact_info(text: str) -> bool:
    """전화번호/카톡 ID/카톡 등 연락처 패턴 포함 여부."""
    if not text:
        return False
    if _PHONE_RE.search(text):
        return True
    if _RAW_010_RE.search(text):
        return True
    if _KAKAO_RE.search(text):
        return True
    return False


# ── 학년 → 학년대 매핑 ─────────────────────────────────────
GradeBand = Literal["초등", "중등", "고등", "성인"]


def grade_to_band(grade: Optional[str]) -> Optional[GradeBand]:
    """user.grade ("초1"~"고3"|"성인") → "초등"|"중등"|"고등"|"성인"|None."""
    if not grade:
        return None
    g = grade.strip()
    if g == "성인":
        return "성인"
    if g.startswith("초"):
        return "초등"
    if g.startswith("중"):
        return "중등"
    if g.startswith("고"):
        return "고등"
    return None


# ── 응답: 본인 채널 (GET /api/lab/me) ──────────────────────

class LabChannelMe(BaseModel):
    """본인 채널 + user 메타 정보."""
    channel_slug: Optional[str] = None
    display_name: str
    intro_text: Optional[str] = None
    cover_preset: int = 1
    avatar_character: Optional[int] = None
    # 학생이 게임에서 고른 캐릭터(1~9) — 연구실 아바타 이미지 표시용
    character_id: Optional[int] = None
    is_public: bool = False
    view_count: int = 0

    # user 메타 (편집 화면 표시용)
    user_name: str
    nickname: Optional[str] = None
    grade: Optional[str] = None
    joined_year: Optional[int] = None
    joined_month: Optional[int] = None

    # 슬러그 없을 때의 폴백 공유 URL
    fallback_url: str

    # ── 대문 업로드 (Phase 2a) ────────────────────────
    # 본인은 status 관계없이 즉시 미리보기 가능 → 프론트가 status 라벨 띄움
    custom_cover_url: Optional[str] = None
    custom_cover_status: Optional[CoverStatus] = None
    custom_cover_uploaded_at: Optional[datetime] = None
    custom_cover_reviewed_at: Optional[datetime] = None
    custom_cover_rejected_reason: Optional[str] = None


# ── 요청: 본인 채널 수정 (PATCH /api/lab/me) ───────────────

class LabChannelPatch(BaseModel):
    """채널 수정 요청. 보낸 필드만 변경."""
    channel_slug: Optional[str] = Field(None, max_length=40)
    display_name: Optional[str] = Field(None, min_length=1, max_length=40)
    intro_text: Optional[str] = Field(None, max_length=60)
    cover_preset: Optional[int] = Field(None, ge=1, le=9)
    avatar_character: Optional[int] = Field(None, ge=1, le=9)
    is_public: Optional[bool] = None

    @field_validator("channel_slug")
    @classmethod
    def validate_slug_format(cls, v: Optional[str]) -> Optional[str]:
        # None은 슬러그 미설정으로 허용 (공개 안 함 상태로 되돌리기)
        if v is None:
            return None
        v = v.strip().lower()
        if v == "":
            return None
        if not SLUG_PATTERN.match(v):
            raise ValueError(
                "슬러그는 영문 소문자·숫자·하이픈만, 3~30자여야 합니다"
            )
        return v

    @field_validator("display_name")
    @classmethod
    def validate_display_name(cls, v: Optional[str]) -> Optional[str]:
        if v is None:
            return None
        v = v.strip()
        if not v:
            raise ValueError("채널 이름은 비울 수 없어요")
        return v


# ── 응답: 공개 채널 (GET /api/lab/public/{slug}) ──────────

class LabChannelPublic(BaseModel):
    """공개 채널 정보. 본명·정확 학년 등 민감 정보 노출 X."""
    display_name: str
    intro_text: Optional[str] = None
    cover_preset: int = 1
    avatar_character: Optional[int] = None
    grade_band: Optional[GradeBand] = None
    joined_year: Optional[int] = None
    joined_month: Optional[int] = None
    view_count: int = 0
    # approved 상태이고 URL이 있을 때만 채움. 아니면 null → 프리셋 사용
    custom_cover_url: Optional[str] = None


# ── 슬러그 사전 검증 ─────────────────────────────────────

SlugReason = Literal["duplicate", "invalid_format", "forbidden_word"]


class SlugCheckRequest(BaseModel):
    slug: str = Field(..., min_length=1, max_length=40)


class SlugCheckResponse(BaseModel):
    available: bool
    reason: Optional[SlugReason] = None


# ── 응답: 공개 채널의 작품 목록 (GET /api/lab/public/{slug}/works) ─

class PublicWorkItem(BaseModel):
    """공개 페이지에 노출되는 작품 카드 1건. 학생 본인 식별 정보는 포함 X."""
    id: int
    slug: Optional[str] = None
    title: str
    summary: Optional[str] = None
    thumbnail_url: Optional[str] = None
    external_url: Optional[str] = None
    category: Optional[str] = None
    stack_tags: Optional[list[str]] = None
    published_at: Optional[datetime] = None
    likes_count: int = 0
    view_count: int = 0
    # 이 방문자(device/IP)가 3일 안에 이미 좋아요를 눌렀나 → 버튼 상태용
    liked_by_device: bool = False
    # 다시 누를 수 있게 되는 시각 (쿨다운 중일 때만)
    next_like_at: Optional[datetime] = None


class PublicWorksResponse(BaseModel):
    items: list[PublicWorkItem]
    total: int


# ── 지인(비로그인) 좋아요 응답 ────────────────────────────

class PublicLikeResponse(BaseModel):
    liked: bool                 # 이번에 좋아요가 반영됐나
    likes_count: int            # 갱신된 총 좋아요 수
    cooldown_days: int = 3
    next_like_at: Optional[datetime] = None  # 쿨다운 중이면 다시 가능 시각
