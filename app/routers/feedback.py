"""학생 피드백 게시판 라우터.

- POST /api/feedback         — 학생 새 글 작성 (슬랙 즉시 알림)
- GET  /api/feedback/me      — 본인 글 목록 + 사장님 답변
- GET  /api/feedback/me/{id} — 본인 글 1건 상세
"""
from __future__ import annotations

from datetime import datetime
from typing import Literal, Optional

from fastapi import APIRouter, Depends, HTTPException, Request, status
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.db import get_db
from app.core.dependencies import get_current_student
from app.models.feedback import StudentGameFeedback, FEEDBACK_KINDS
from app.models.user import User


router = APIRouter()


# ── 스키마 ──────────────────────────────────────────────

FeedbackKind = Literal["bug", "suggestion", "question", "other"]
FeedbackStatus = Literal["open", "answered", "closed"]


class FeedbackCreate(BaseModel):
    kind: FeedbackKind
    title: str = Field(..., min_length=2, max_length=120)
    body: str = Field(..., min_length=5, max_length=2000)
    page_url: Optional[str] = Field(None, max_length=300)


class FeedbackItem(BaseModel):
    id: int
    kind: str
    title: str
    body: str
    page_url: Optional[str] = None
    status: str
    admin_reply: Optional[str] = None
    admin_replied_at: Optional[datetime] = None
    created_at: datetime


class FeedbackListResponse(BaseModel):
    items: list[FeedbackItem]
    total: int


# ── 슬랙 알림 ───────────────────────────────────────────
_SLACK_WEBHOOK = (
    "https://hooks.slack.com/services/"
    "T078Z2AQNTG/B0B2UQE6257/hEi4yAAsaoDBmZL91BbEWprF"
)
_KIND_LABEL = {
    "bug":        "🐛 오류 신고",
    "suggestion": "💡 개선 제안",
    "question":   "❓ 질문",
    "other":      "📌 기타",
}


def _notify_slack(student: User, fb: StudentGameFeedback) -> None:
    """새 글 등록 시 사장님 슬랙 알림. 실패해도 무시 (학생 저장은 성공)."""
    try:
        import requests
        kind_label = _KIND_LABEL.get(fb.kind, fb.kind)
        who = (student.nickname or student.name or f"#{student.id}")[:30]
        grade = student.grade or "-"
        body_preview = (fb.body or "").strip().replace("\n", " ")[:200]
        page_line = f"\n• 페이지: {fb.page_url}" if fb.page_url else ""
        text = (
            f"📮 학생 게시판 — 새 글\n"
            f"• {kind_label}  ·  {who} ({grade})  ·  user_id={student.id}\n"
            f"• 제목: {fb.title}\n"
            f"• 본문: {body_preview}"
            f"{page_line}\n"
            f"• admin에서 답변 또는 카톡 응답"
        )
        requests.post(_SLACK_WEBHOOK, json={"text": text}, timeout=3)
    except Exception:
        pass


# ── 엔드포인트 ─────────────────────────────────────────

@router.post("", response_model=FeedbackItem, status_code=status.HTTP_201_CREATED)
def create_feedback(
    payload: FeedbackCreate,
    request: Request,
    db: Session = Depends(get_db),
    student: User = Depends(get_current_student),
) -> FeedbackItem:
    """학생 새 글 작성. 즉시 사장님 슬랙 알림."""
    if payload.kind not in FEEDBACK_KINDS:
        raise HTTPException(status_code=400, detail="잘못된 카테고리")
    ua = (request.headers.get("user-agent") or "")[:300]
    fb = StudentGameFeedback(
        user_id=student.id,
        kind=payload.kind,
        title=payload.title.strip(),
        body=payload.body.strip(),
        page_url=(payload.page_url or "").strip()[:300] or None,
        user_agent=ua,
        status="open",
    )
    db.add(fb)
    db.commit()
    db.refresh(fb)
    _notify_slack(student, fb)
    return _to_item(fb)


@router.get("/me", response_model=FeedbackListResponse)
def my_feedback(
    db: Session = Depends(get_db),
    student: User = Depends(get_current_student),
) -> FeedbackListResponse:
    """본인 글 목록 (사장님 답변 포함). 최신순."""
    rows = db.execute(
        select(StudentGameFeedback)
        .where(StudentGameFeedback.user_id == student.id)
        .order_by(StudentGameFeedback.created_at.desc())
        .limit(100)
    ).scalars().all()
    return FeedbackListResponse(items=[_to_item(r) for r in rows], total=len(rows))


@router.get("/me/{fid}", response_model=FeedbackItem)
def my_feedback_detail(
    fid: int,
    db: Session = Depends(get_db),
    student: User = Depends(get_current_student),
) -> FeedbackItem:
    fb = db.get(StudentGameFeedback, fid)
    if fb is None or fb.user_id != student.id:
        raise HTTPException(status_code=404, detail="글을 찾을 수 없어요")
    return _to_item(fb)


def _to_item(fb: StudentGameFeedback) -> FeedbackItem:
    return FeedbackItem(
        id=fb.id, kind=fb.kind, title=fb.title, body=fb.body,
        page_url=fb.page_url, status=fb.status,
        admin_reply=fb.admin_reply, admin_replied_at=fb.admin_replied_at,
        created_at=fb.created_at,
    )
