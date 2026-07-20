"""작품 출품 라우터 — Phase 1 (학생 CRUD + 심사 제출).

심사 대시보드(멘토)는 Step 1C, 광장 갱신은 Step 1D에서 추가됨.
"""
from __future__ import annotations

import os
import re
import tempfile
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import Optional

from fastapi import APIRouter, Depends, File, HTTPException, Response, UploadFile, status
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from PIL import Image, ImageOps

from pydantic import BaseModel, Field

from app.core.db import get_db
from app.core.dependencies import get_current_reviewer, get_current_student
from app.core.point_award import award_point, has_ever_awarded
from app.models.user import User
from app.models.work import StudentGameWorkSubmission, StudentGameWorkReview
from app.schemas.work import (
    WorkCreateRequest,
    WorkItem,
    WorkListResponse,
    WorkPatchRequest,
    WorkReviewItem,
)


# 썸네일 업로드 정책
MAX_THUMB_BYTES = 5 * 1024 * 1024  # 5MB
ALLOWED_IMAGE_FORMATS = {"JPEG", "PNG", "WEBP", "GIF"}
THUMB_TARGET_W = 800
THUMB_TARGET_H = 500  # 16:10
_ROOT = Path(__file__).resolve().parents[2]
WORK_THUMBS_DIR = _ROOT / "uploads" / "work-thumbs"
WORK_THUMBS_URL_PREFIX = "/uploads/work-thumbs"


router = APIRouter()

# 학생당 동시에 가질 수 있는 draft 작품 최대 (사장님 B1 결정: 5개)
MAX_DRAFTS_PER_STUDENT = 5

# 수정 가능 상태 (사장님 정책: draft·rejected만 수정. 다른 상태는 회수 후 새로 출품)
_EDITABLE_STATUSES = {"draft", "rejected", "retired"}


def _slugify(title: str) -> str:
    """간단한 slug — 한글/특수문자는 빈 슬러그로 두고 백엔드가 id로 폴백."""
    s = title.lower().strip()
    s = re.sub(r"[^a-z0-9가-힣\s-]", "", s)
    s = re.sub(r"\s+", "-", s)
    return s[:60] or ""


def _unique_slug(db: Session, base: str) -> Optional[str]:
    """slug 중복이면 -2, -3 suffix. base가 비어 있으면 None."""
    if not base:
        return None
    candidate = base
    i = 2
    while db.execute(
        select(StudentGameWorkSubmission.id).where(
            StudentGameWorkSubmission.slug == candidate
        )
    ).scalar_one_or_none() is not None:
        candidate = f"{base}-{i}"
        i += 1
        if i > 50:
            return None
    return candidate


def _to_item(w: StudentGameWorkSubmission) -> WorkItem:
    return WorkItem(
        id=w.id, title=w.title, slug=w.slug,
        summary=w.summary, description=w.description,
        external_url=w.external_url, thumbnail_url=w.thumbnail_url,
        category=w.category, stack_tags=w.stack_tags,
        status=w.status,
        submitted_at=w.submitted_at, approved_at=w.approved_at,
        rejected_at=w.rejected_at, rejection_reason=w.rejection_reason,
        published_at=w.published_at,
        view_count=w.view_count, visit_count=w.visit_count,
        likes_count=w.likes_count,
        created_at=w.created_at, updated_at=w.updated_at,
    )


# ── POST /api/lab/works/upload-thumbnail — 썸네일 파일 업로드 ──

@router.post("/upload-thumbnail")
async def upload_thumbnail(
    file: UploadFile = File(...),
    student: User = Depends(get_current_student),
) -> dict:
    """학생이 작품 썸네일 이미지 파일을 업로드.

    저장 후 URL을 반환 → 프론트가 workForm.thumbnail_url 에 넣고 작품 저장.
    """
    WORK_THUMBS_DIR.mkdir(parents=True, exist_ok=True)

    # 확장자 힌트 (검증 후 무시되고 .jpg로 통일 저장)
    suffix = ""
    if file.filename:
        ext = os.path.splitext(file.filename)[1].lower()
        if ext in {".jpg", ".jpeg", ".png", ".webp", ".gif"}:
            suffix = ext

    tmp_fd, tmp_path = tempfile.mkstemp(prefix="workthumb_", suffix=suffix or ".bin")
    try:
        try:
            written = 0
            with os.fdopen(tmp_fd, "wb") as tmp:
                while True:
                    chunk = await file.read(64 * 1024)
                    if not chunk:
                        break
                    written += len(chunk)
                    if written > MAX_THUMB_BYTES:
                        raise HTTPException(
                            status_code=413,
                            detail="5MB 이하 이미지만 가능해요",
                        )
                    tmp.write(chunk)
        finally:
            await file.close()

        # 이미지 검증 + 리사이즈 (cover crop → 16:10)
        try:
            with Image.open(tmp_path) as im:
                if im.format not in ALLOWED_IMAGE_FORMATS:
                    raise HTTPException(
                        status_code=400,
                        detail="JPG·PNG·WEBP·GIF만 가능해요",
                    )
                im = ImageOps.exif_transpose(im)
                # cover crop 후 리사이즈
                im = ImageOps.fit(
                    im.convert("RGB"),
                    (THUMB_TARGET_W, THUMB_TARGET_H),
                    method=Image.Resampling.LANCZOS,
                    centering=(0.5, 0.5),
                )
                filename = f"u{student.id}_{uuid.uuid4().hex[:12]}.jpg"
                final_path = WORK_THUMBS_DIR / filename
                im.save(str(final_path), format="JPEG", quality=85, optimize=True)
        except HTTPException:
            raise
        except Exception:
            raise HTTPException(
                status_code=400,
                detail="이미지 파일이 아니거나 손상되었어요",
            )

        return {
            "url": f"{WORK_THUMBS_URL_PREFIX}/{filename}",
            "width": THUMB_TARGET_W,
            "height": THUMB_TARGET_H,
        }
    finally:
        try:
            if os.path.exists(tmp_path):
                os.remove(tmp_path)
        except OSError:
            pass


# ── GET /api/lab/works — 내 출품 목록 ──────────────────────

@router.get("", response_model=WorkListResponse)
def list_my_works(
    db: Session = Depends(get_db),
    student: User = Depends(get_current_student),
) -> WorkListResponse:
    """내가 출품한 모든 작품 (모든 상태)."""
    # 회수된 작품도 포함 — 학생이 수정·재출품할 수 있어야 함
    rows = db.execute(
        select(StudentGameWorkSubmission)
        .where(StudentGameWorkSubmission.user_id == student.id)
        .order_by(StudentGameWorkSubmission.created_at.desc())
    ).scalars().all()

    counts: dict[str, int] = {}
    for r in rows:
        counts[r.status] = counts.get(r.status, 0) + 1

    return WorkListResponse(
        items=[_to_item(w) for w in rows],
        counts=counts,
    )


# ── POST /api/lab/works — 새 작품 출품 ──────────────────────

@router.post("", response_model=WorkItem, status_code=status.HTTP_201_CREATED)
def create_work(
    payload: WorkCreateRequest,
    db: Session = Depends(get_db),
    student: User = Depends(get_current_student),
) -> WorkItem:
    """새 작품 등록 (draft 상태로 시작)."""
    # draft 5개 제한
    draft_count = db.execute(
        select(func.count(StudentGameWorkSubmission.id)).where(
            StudentGameWorkSubmission.user_id == student.id,
            StudentGameWorkSubmission.status == "draft",
        )
    ).scalar_one() or 0
    if draft_count >= MAX_DRAFTS_PER_STUDENT:
        raise HTTPException(
            status_code=429,
            detail=f"동시에 작업 중인 작품은 최대 {MAX_DRAFTS_PER_STUDENT}개까지 가능해요. "
                   "기존 초안을 마무리하거나 회수한 뒤 다시 등록해 주세요.",
        )

    work = StudentGameWorkSubmission(
        user_id=student.id,
        title=payload.title,
        slug=_unique_slug(db, _slugify(payload.title)),
        summary=payload.summary,
        description=payload.description,
        external_url=payload.external_url,
        thumbnail_url=payload.thumbnail_url,
        category=payload.category,
        stack_tags=payload.stack_tags,
        status="draft",
    )
    db.add(work)
    db.commit()
    db.refresh(work)

    # ── 활동 포인트 적립 ────────────────────────────
    # work_upload 50P (일 3건 한도). 첫 작품이면 first_work 30P 보너스.
    awarded_now = award_point(db, student.id, "work_upload",
                              note=f"작품 등록: {(payload.title or '')[:40]}")
    if awarded_now > 0 and not has_ever_awarded(db, student.id, "first_work"):
        award_point(db, student.id, "first_work",
                    note="첫 작품 업로드 축하 💎")
    db.commit()

    return _to_item(work)


# ── PATCH /api/lab/works/{id} — 수정 (draft·rejected만) ──────

@router.patch("/{work_id}", response_model=WorkItem)
def patch_work(
    work_id: int,
    payload: WorkPatchRequest,
    db: Session = Depends(get_db),
    student: User = Depends(get_current_student),
) -> WorkItem:
    """본인 작품의 일부 필드 수정 — draft/rejected 상태만 허용."""
    work = db.get(StudentGameWorkSubmission, work_id)
    if work is None or work.user_id != student.id:
        raise HTTPException(status_code=404, detail="작품을 찾을 수 없어요")
    if work.status not in _EDITABLE_STATUSES:
        raise HTTPException(
            status_code=409,
            detail=f"현재 상태({work.status})에서는 수정할 수 없어요. "
                   "심사 후엔 회수하고 새로 출품해 주세요.",
        )
    for k, v in payload.model_dump(exclude_unset=True).items():
        setattr(work, k, v)
    # 제목 바뀌면 slug 재생성 (단, 이미 published면 변경 안 함)
    if "title" in payload.model_dump(exclude_unset=True) and work.status != "published":
        work.slug = _unique_slug(db, _slugify(work.title))
    db.commit()
    db.refresh(work)
    return _to_item(work)


# ── DELETE /api/lab/works/{id} — 회수 ────────────────────────

@router.delete("/{work_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_work(
    work_id: int,
    db: Session = Depends(get_db),
    student: User = Depends(get_current_student),
) -> Response:
    """작품 회수. draft는 완전 삭제, 그 외는 status=retired."""
    work = db.get(StudentGameWorkSubmission, work_id)
    if work is None or work.user_id != student.id:
        raise HTTPException(status_code=404, detail="작품을 찾을 수 없어요")
    if work.status == "draft":
        db.delete(work)
    else:
        work.status = "retired"
        work.published_at = None
    db.commit()
    return Response(status_code=204)


# ── POST /api/lab/works/{id}/submit — 심사 제출 ──────────────

@router.post("/{work_id}/submit", response_model=WorkItem)
def submit_work(
    work_id: int,
    db: Session = Depends(get_db),
    student: User = Depends(get_current_student),
) -> WorkItem:
    """심사 큐에 올림. draft·rejected → submitted."""
    work = db.get(StudentGameWorkSubmission, work_id)
    if work is None or work.user_id != student.id:
        raise HTTPException(status_code=404, detail="작품을 찾을 수 없어요")
    if work.status not in _EDITABLE_STATUSES:
        raise HTTPException(
            status_code=409,
            detail=f"현재 상태({work.status})에서는 심사 제출할 수 없어요.",
        )
    # 최소 등록 조건
    missing = []
    if not work.title or len(work.title.strip()) < 2:
        missing.append("제목")
    if not work.external_url:
        missing.append("접속 URL")
    if missing:
        raise HTTPException(
            status_code=400,
            detail=f"심사 제출 전 다음 항목을 채워 주세요: {', '.join(missing)}",
        )

    work.status = "submitted"
    work.submitted_at = datetime.now(timezone.utc)
    work.rejection_reason = None  # 재출품이면 이전 사유 지움
    db.commit()
    db.refresh(work)
    return _to_item(work)


# ─────────────────────────────────────────────────────────
# 멘토·관리자 — 심사
# ─────────────────────────────────────────────────────────

class ReviewActionRequest(BaseModel):
    comment: Optional[str] = Field(default=None, max_length=2000)


class RejectRequest(BaseModel):
    reason: str = Field(..., min_length=2, max_length=2000)


@router.get("/pending", response_model=WorkListResponse)
def list_pending_works(
    db: Session = Depends(get_db),
    reviewer: User = Depends(get_current_reviewer),
) -> WorkListResponse:
    """심사 대기 큐 — submitted + under_review 모두 노출, 오래된 것부터."""
    rows = db.execute(
        select(StudentGameWorkSubmission)
        .where(StudentGameWorkSubmission.status.in_(["submitted", "under_review"]))
        .order_by(StudentGameWorkSubmission.submitted_at.asc().nullslast())
    ).scalars().all()
    counts: dict[str, int] = {}
    for r in rows:
        counts[r.status] = counts.get(r.status, 0) + 1
    return WorkListResponse(
        items=[_to_item(w) for w in rows],
        counts=counts,
    )


@router.get("/{work_id}/admin", response_model=WorkItem)
def get_work_admin(
    work_id: int,
    db: Session = Depends(get_db),
    reviewer: User = Depends(get_current_reviewer),
) -> WorkItem:
    """심사자용 단일 작품 조회 (모든 상태 접근). under_review로 마킹."""
    work = db.get(StudentGameWorkSubmission, work_id)
    if work is None:
        raise HTTPException(status_code=404, detail="작품을 찾을 수 없어요")
    if work.status == "submitted":
        work.status = "under_review"
        db.commit()
        db.refresh(work)
    return _to_item(work)


@router.post("/{work_id}/approve", response_model=WorkItem)
def approve_work(
    work_id: int,
    payload: ReviewActionRequest,
    db: Session = Depends(get_db),
    reviewer: User = Depends(get_current_reviewer),
) -> WorkItem:
    """심사 통과 → published. 출품자에게 보너스 P 적립."""
    work = db.get(StudentGameWorkSubmission, work_id)
    if work is None:
        raise HTTPException(status_code=404, detail="작품을 찾을 수 없어요")
    if work.status not in {"submitted", "under_review", "rejected"}:
        raise HTTPException(
            status_code=409,
            detail=f"현재 상태({work.status})에서는 승인할 수 없어요.",
        )

    now = datetime.now(timezone.utc)
    work.status = "published"
    work.approved_at = now
    work.published_at = now
    work.rejection_reason = None

    db.add(StudentGameWorkReview(
        submission_id=work.id,
        reviewer_id=reviewer.id,
        decision="approved",
        comment=payload.comment,
    ))

    # 사장님 A1: 심사 통과 보너스 — point_award 헬퍼 일원화 (룰 = 100P)
    award_point(db, work.user_id, "work_approved",
                note=f"작품 승인: {(work.title or '')[:50]}")
    db.commit()
    db.refresh(work)
    return _to_item(work)


@router.post("/{work_id}/reject", response_model=WorkItem)
def reject_work(
    work_id: int,
    payload: RejectRequest,
    db: Session = Depends(get_db),
    reviewer: User = Depends(get_current_reviewer),
) -> WorkItem:
    """심사 반려 → rejected. 학생이 수정 후 재출품 가능."""
    work = db.get(StudentGameWorkSubmission, work_id)
    if work is None:
        raise HTTPException(status_code=404, detail="작품을 찾을 수 없어요")
    if work.status not in {"submitted", "under_review"}:
        raise HTTPException(
            status_code=409,
            detail=f"현재 상태({work.status})에서는 반려할 수 없어요.",
        )

    work.status = "rejected"
    work.rejected_at = datetime.now(timezone.utc)
    work.rejection_reason = payload.reason.strip()

    db.add(StudentGameWorkReview(
        submission_id=work.id,
        reviewer_id=reviewer.id,
        decision="rejected",
        comment=payload.reason.strip(),
    ))
    db.commit()
    db.refresh(work)
    return _to_item(work)


@router.get("/{work_id}/reviews", response_model=list[WorkReviewItem])
def list_reviews(
    work_id: int,
    db: Session = Depends(get_db),
    reviewer: User = Depends(get_current_reviewer),
) -> list[WorkReviewItem]:
    """작품의 심사 이력 (오래된 순)."""
    rows = db.execute(
        select(StudentGameWorkReview, User.name)
        .join(User, User.id == StudentGameWorkReview.reviewer_id)
        .where(StudentGameWorkReview.submission_id == work_id)
        .order_by(StudentGameWorkReview.created_at.asc())
    ).all()
    return [
        WorkReviewItem(
            id=r.id, reviewer_id=r.reviewer_id, reviewer_name=name,
            decision=r.decision, comment=r.comment, created_at=r.created_at,
        )
        for (r, name) in rows
    ]
