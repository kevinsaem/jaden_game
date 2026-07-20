"""재료 신청 게시판 (학생용).

- POST   /api/materials/requests               — 학생 새 신청 등록 (슬랙 알림)
- GET    /api/materials/requests/me            — 본인 신청 목록 (최신순)
- POST   /api/materials/requests/{id}/files    — 신청에 파일 업로드 (다중)
- DELETE /api/materials/requests/{id}/files/{fid} — 첨부 파일 삭제 (대기 상태에서만)
"""
from __future__ import annotations

import os
import uuid
from datetime import datetime
from pathlib import Path
from typing import Optional

from fastapi import APIRouter, Depends, File, HTTPException, Response, UploadFile, status
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.db import get_db
from app.core.dependencies import get_current_student
from app.models.material_request import (
    StudentGameMaterialRequest,
    StudentGameMaterialRequestFile,
)
from app.models.user import User


router = APIRouter()


# ── 업로드 정책 ─────────────────────────────────────────
# 3D 출력(STL/OBJ/3MF/STEP), 문서, 이미지, 압축파일 허용.
# STL은 보통 수십 MB — 파일당 30MB, 신청당 10개까지.
MAX_FILE_SIZE = 30 * 1024 * 1024
MAX_FILES_PER_REQUEST = 10
ALLOWED_EXTS = {
    "stl", "obj", "3mf", "step", "stp",         # 3D
    "pdf", "hwp", "docx", "xlsx", "pptx", "txt",  # 문서
    "jpg", "jpeg", "png", "gif", "webp", "bmp", "svg",  # 이미지
    "zip",  # 압축
}
UPLOADS_ROOT = Path(__file__).resolve().parent.parent.parent / "uploads"
MATERIAL_UPLOAD_SUBDIR = "material-requests"


class MaterialRequestCreate(BaseModel):
    title: str = Field(..., min_length=1, max_length=200)
    content: str = Field(..., min_length=1, max_length=4000)
    shop_url: Optional[str] = Field(None, max_length=500)
    qty: Optional[int] = Field(None, ge=1, le=99999)


class MaterialRequestFileItem(BaseModel):
    id: int
    original_name: str
    url: str
    size_bytes: int
    mime_type: Optional[str] = None
    created_at: datetime


class MaterialRequestItem(BaseModel):
    id: int
    title: str
    content: str
    shop_url: Optional[str] = None
    qty: Optional[int] = None
    unit_price: Optional[int] = None
    total_price: Optional[int] = None
    status: str
    admin_note: Optional[str] = None
    files: list[MaterialRequestFileItem] = Field(default_factory=list)
    created_at: datetime
    updated_at: datetime


class MaterialRequestListResponse(BaseModel):
    items: list[MaterialRequestItem]
    total: int


_SLACK_WEBHOOK = (
    "https://hooks.slack.com/services/"
    "T078Z2AQNTG/B0B2UQE6257/hEi4yAAsaoDBmZL91BbEWprF"
)


def _notify_slack(student: User, mr: StudentGameMaterialRequest) -> None:
    try:
        import requests
        who = (student.nickname or student.name or f"#{student.id}")[:30]
        grade = student.grade or "-"
        body_preview = (mr.content or "").strip().replace("\n", " ")[:200]
        url_line = f"\n• 링크: {mr.shop_url}" if mr.shop_url else ""
        qty_line = f"\n• 수량: {mr.qty}" if mr.qty else ""
        text = (
            f"🧾 재료 신청 — 새 요청\n"
            f"• {who} ({grade}) · user_id={student.id}\n"
            f"• 제목: {mr.title}\n"
            f"• 요청: {body_preview}"
            f"{qty_line}{url_line}\n"
            f"• admin에서 상태 변경 필요"
        )
        requests.post(_SLACK_WEBHOOK, json={"text": text}, timeout=3)
    except Exception:
        pass


def _file_to_item(f: StudentGameMaterialRequestFile) -> MaterialRequestFileItem:
    return MaterialRequestFileItem(
        id=f.id,
        original_name=f.original_name,
        url=f"/uploads/{f.stored_path}",
        size_bytes=f.size_bytes,
        mime_type=f.mime_type,
        created_at=f.created_at,
    )


def _to_item(mr: StudentGameMaterialRequest) -> MaterialRequestItem:
    return MaterialRequestItem(
        id=mr.id,
        title=mr.title,
        content=mr.content,
        shop_url=mr.shop_url,
        qty=mr.qty,
        unit_price=mr.unit_price,
        total_price=mr.total_price,
        status=mr.status,
        admin_note=mr.admin_note,
        files=[_file_to_item(f) for f in (mr.files or [])],
        created_at=mr.created_at,
        updated_at=mr.updated_at,
    )


@router.post(
    "/requests",
    response_model=MaterialRequestItem,
    status_code=status.HTTP_201_CREATED,
)
def create_material_request(
    payload: MaterialRequestCreate,
    db: Session = Depends(get_db),
    student: User = Depends(get_current_student),
) -> MaterialRequestItem:
    mr = StudentGameMaterialRequest(
        user_id=student.id,
        title=payload.title.strip(),
        content=payload.content.strip(),
        shop_url=(payload.shop_url or "").strip()[:500] or None,
        qty=payload.qty,
        status="pending",
    )
    db.add(mr)
    db.commit()
    db.refresh(mr)
    _notify_slack(student, mr)
    return _to_item(mr)


@router.get("/requests/me", response_model=MaterialRequestListResponse)
def my_material_requests(
    db: Session = Depends(get_db),
    student: User = Depends(get_current_student),
) -> MaterialRequestListResponse:
    rows = db.execute(
        select(StudentGameMaterialRequest)
        .where(StudentGameMaterialRequest.user_id == student.id)
        .order_by(StudentGameMaterialRequest.created_at.desc())
        .limit(100)
    ).scalars().all()
    return MaterialRequestListResponse(
        items=[_to_item(r) for r in rows],
        total=len(rows),
    )


def _safe_ext(filename: str) -> str:
    """확장자 추출 + 소문자화. path traversal 방지."""
    name = os.path.basename(filename or "")
    _, dot, ext = name.rpartition(".")
    if not dot:
        return ""
    return ext.lower().strip()


@router.post(
    "/requests/{req_id}/files",
    response_model=list[MaterialRequestFileItem],
    status_code=status.HTTP_201_CREATED,
)
async def upload_material_files(
    req_id: int,
    files: list[UploadFile] = File(...),
    db: Session = Depends(get_db),
    student: User = Depends(get_current_student),
) -> list[MaterialRequestFileItem]:
    """신청에 첨부 파일 업로드 (다중). 본인 신청만 허용."""
    mr = db.get(StudentGameMaterialRequest, req_id)
    if mr is None or mr.user_id != student.id:
        raise HTTPException(status_code=404, detail="신청을 찾을 수 없어요")
    if not files:
        raise HTTPException(status_code=400, detail="파일이 없어요")

    existing = len(mr.files or [])
    if existing + len(files) > MAX_FILES_PER_REQUEST:
        raise HTTPException(
            status_code=400,
            detail=f"신청당 최대 {MAX_FILES_PER_REQUEST}개까지 업로드 가능합니다.",
        )

    target_dir = UPLOADS_ROOT / MATERIAL_UPLOAD_SUBDIR / str(mr.id)
    target_dir.mkdir(parents=True, exist_ok=True)

    saved: list[StudentGameMaterialRequestFile] = []
    try:
        for f in files:
            original = f.filename or "file"
            ext = _safe_ext(original)
            if ext and ext not in ALLOWED_EXTS:
                raise HTTPException(
                    status_code=400,
                    detail=f"허용되지 않는 파일 형식: .{ext}",
                )

            # 실제 저장 파일명: uuid.ext (충돌·traversal 방지)
            stored_name = f"{uuid.uuid4().hex}{('.' + ext) if ext else ''}"
            dest = target_dir / stored_name

            # 크기 제한 스트리밍 저장
            size = 0
            with dest.open("wb") as out:
                while True:
                    chunk = await f.read(1024 * 256)
                    if not chunk:
                        break
                    size += len(chunk)
                    if size > MAX_FILE_SIZE:
                        out.close()
                        dest.unlink(missing_ok=True)
                        raise HTTPException(
                            status_code=413,
                            detail=f"파일이 너무 커요 (최대 {MAX_FILE_SIZE // (1024*1024)}MB): {original}",
                        )
                    out.write(chunk)

            rel_path = f"{MATERIAL_UPLOAD_SUBDIR}/{mr.id}/{stored_name}"
            row = StudentGameMaterialRequestFile(
                request_id=mr.id,
                original_name=original[:300],
                stored_path=rel_path,
                size_bytes=size,
                mime_type=(f.content_type or "")[:120] or None,
            )
            db.add(row)
            saved.append(row)

        db.commit()
        for row in saved:
            db.refresh(row)
        return [_file_to_item(r) for r in saved]
    except HTTPException:
        # 롤백 + 이번 요청에서 저장한 파일들 정리
        db.rollback()
        for row in saved:
            try:
                (UPLOADS_ROOT / row.stored_path).unlink(missing_ok=True)
            except Exception:
                pass
        raise


@router.delete("/requests/{req_id}/files/{file_id}")
def delete_material_file(
    req_id: int,
    file_id: int,
    db: Session = Depends(get_db),
    student: User = Depends(get_current_student),
) -> Response:
    """대기(pending) 상태에서만 본인 파일 삭제 가능."""
    mr = db.get(StudentGameMaterialRequest, req_id)
    if mr is None or mr.user_id != student.id:
        raise HTTPException(status_code=404, detail="신청을 찾을 수 없어요")
    if mr.status != "pending":
        raise HTTPException(status_code=400, detail="처리 시작된 신청은 파일 삭제 불가")
    f = db.get(StudentGameMaterialRequestFile, file_id)
    if f is None or f.request_id != mr.id:
        raise HTTPException(status_code=404, detail="파일을 찾을 수 없어요")
    try:
        (UPLOADS_ROOT / f.stored_path).unlink(missing_ok=True)
    except Exception:
        pass
    db.delete(f)
    db.commit()
    return Response(status_code=204)
