"""작품 출품 — Pydantic 스키마 (Phase 1)."""
from __future__ import annotations

from datetime import datetime
from typing import Literal, Optional

from pydantic import BaseModel, Field, HttpUrl, field_validator


WorkStatus = Literal[
    "draft", "submitted", "under_review",
    "approved", "rejected", "published", "retired",
]
WorkCategory = Literal["game", "web", "app", "code"]


# ── 입력 (학생) ─────────────────────────────────────────

class WorkCreateRequest(BaseModel):
    title: str = Field(..., min_length=2, max_length=120)
    summary: Optional[str] = Field(default=None, max_length=200)
    description: Optional[str] = Field(default=None, max_length=4000)
    external_url: Optional[str] = Field(default=None, max_length=500)
    thumbnail_url: Optional[str] = Field(default=None, max_length=500)
    category: Optional[WorkCategory] = None
    stack_tags: Optional[list[str]] = Field(default=None, max_length=8)

    @field_validator("title", "summary", "description")
    @classmethod
    def _strip(cls, v):
        return v.strip() if isinstance(v, str) else v

    @field_validator("external_url")
    @classmethod
    def _ext_url_validate(cls, v):
        if v is None or v == "":
            return None
        v = v.strip()
        if not (v.startswith("http://") or v.startswith("https://")):
            raise ValueError("URL은 http:// 또는 https:// 로 시작해야 해요")
        return v

    @field_validator("thumbnail_url")
    @classmethod
    def _thumb_url_validate(cls, v):
        if v is None or v == "":
            return None
        v = v.strip()
        # 외부 URL(http/https) 또는 우리 서버 절대경로(/uploads/...) 둘 다 허용
        if not (v.startswith("http://") or v.startswith("https://") or v.startswith("/")):
            raise ValueError("썸네일 URL은 / 또는 http(s):// 로 시작해야 해요")
        return v

    @field_validator("stack_tags")
    @classmethod
    def _tags_clean(cls, v):
        if not v:
            return None
        cleaned = []
        for t in v:
            t = (t or "").strip()
            if t and len(t) <= 40 and t not in cleaned:
                cleaned.append(t)
        return cleaned or None


class WorkPatchRequest(BaseModel):
    """draft·rejected 상태에서만 수정 허용. 부분 업데이트."""
    title: Optional[str] = Field(default=None, min_length=2, max_length=120)
    summary: Optional[str] = Field(default=None, max_length=200)
    description: Optional[str] = Field(default=None, max_length=4000)
    external_url: Optional[str] = Field(default=None, max_length=500)
    thumbnail_url: Optional[str] = Field(default=None, max_length=500)
    category: Optional[WorkCategory] = None
    stack_tags: Optional[list[str]] = Field(default=None, max_length=8)

    @field_validator("external_url")
    @classmethod
    def _ext_url_validate(cls, v):
        if v is None or v == "":
            return None
        v = v.strip()
        if not (v.startswith("http://") or v.startswith("https://")):
            raise ValueError("URL은 http:// 또는 https:// 로 시작해야 해요")
        return v

    @field_validator("thumbnail_url")
    @classmethod
    def _thumb_url_validate(cls, v):
        if v is None or v == "":
            return None
        v = v.strip()
        if not (v.startswith("http://") or v.startswith("https://") or v.startswith("/")):
            raise ValueError("썸네일 URL은 / 또는 http(s):// 로 시작해야 해요")
        return v


# ── 출력 ─────────────────────────────────────────

class WorkItem(BaseModel):
    id: int
    title: str
    slug: Optional[str] = None
    summary: Optional[str] = None
    description: Optional[str] = None
    external_url: Optional[str] = None
    thumbnail_url: Optional[str] = None
    category: Optional[str] = None
    stack_tags: Optional[list[str]] = None
    status: WorkStatus
    submitted_at: Optional[datetime] = None
    approved_at: Optional[datetime] = None
    rejected_at: Optional[datetime] = None
    rejection_reason: Optional[str] = None
    published_at: Optional[datetime] = None
    view_count: int = 0
    visit_count: int = 0
    likes_count: int = 0
    created_at: datetime
    updated_at: datetime


class WorkListResponse(BaseModel):
    items: list[WorkItem]
    counts: dict[str, int]  # status별 개수 (UI 탭 뱃지용)


class WorkReviewItem(BaseModel):
    id: int
    reviewer_id: int
    reviewer_name: Optional[str] = None
    decision: str
    comment: Optional[str] = None
    created_at: datetime
