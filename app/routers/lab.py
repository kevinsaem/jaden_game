"""나의 연구실 채널 — 4개 API.

GET    /api/lab/me            — 로그인 필수. 채널 없으면 자동 생성.
PATCH  /api/lab/me            — 로그인 필수. 슬러그·이름·소개·대문·캐릭터·공개여부.
POST   /api/lab/me/check-slug — 슬러그 사전 검증.
GET    /api/lab/public/{slug} — 비공개면 404. view_count +1.
"""
from __future__ import annotations

import logging
import os
import tempfile
import uuid
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Optional

from fastapi import (
    APIRouter,
    Depends,
    File,
    HTTPException,
    Request,
    Response,
    UploadFile,
    status,
)
import hashlib
import secrets
import string

from sqlalchemy import and_, func, or_, select, text
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.db import get_db
from app.core.dependencies import get_current_student
from app.core.lab_blocklist import is_forbidden
from app.core.lab_cover_mask import apply_mask, validate_image
from app.core.point_award import award_point
from app.core.notify import notify_like_received
from app.models.game import StudentGameProfile
from app.models.lab import StudentLabChannel
from app.models.plaza_engagement import StudentGameWorkPublicLike
from app.models.user import User
from app.models.work import StudentGameWorkSubmission
from app.routers.game import _PLAZA_VISIBLE_STATUSES
from app.schemas.lab import (
    LabChannelMe,
    LabChannelPatch,
    LabChannelPublic,
    PublicLikeResponse,
    PublicWorkItem,
    PublicWorksResponse,
    SLUG_PATTERN,
    SlugCheckRequest,
    SlugCheckResponse,
    contains_contact_info,
    grade_to_band,
)


logger = logging.getLogger(__name__)

# 업로드 디렉토리 — main.py와 동일 구조 (ROOT_DIR/uploads/lab-covers)
_ROOT_DIR = Path(__file__).resolve().parents[2]
UPLOADS_DIR = _ROOT_DIR / "uploads"
LAB_COVERS_DIR = UPLOADS_DIR / "lab-covers"
LAB_COVERS_URL_PREFIX = "/uploads/lab-covers"

MAX_UPLOAD_BYTES = 5 * 1024 * 1024  # 5MB


router = APIRouter()

_settings = get_settings()

# ── 지인(비로그인) 좋아요 정책 ────────────────────────────
# 한 device(쿠키) 또는 같은 IP+UA는 같은 작품에 3일에 한 번만 좋아요 가능.
PUBLIC_LIKE_COOLDOWN_DAYS = 3
DEVICE_COOKIE_NAME = "kv_device"
DEVICE_COOKIE_MAX_AGE = 60 * 60 * 24 * 730  # 2년


def _sha(value: str) -> str:
    """secret_key 소금 친 sha256 (원본 IP·UA를 그대로 저장하지 않기 위함)."""
    return hashlib.sha256(
        f"{value}|{_settings.secret_key}".encode("utf-8")
    ).hexdigest()[:64]


def _client_ip(request: Request) -> str:
    """nginx 프록시 뒤 실제 방문자 IP (X-Forwarded-For 우선)."""
    xff = request.headers.get("x-forwarded-for")
    if xff:
        return xff.split(",")[0].strip()
    return request.client.host if request.client else ""


def _device_signature(request: Request) -> tuple[str, str | None, str | None]:
    """(device_id, ip_hash, ua_hash). device_id는 쿠키 우선, 없으면 새로 발급."""
    device_id = request.cookies.get(DEVICE_COOKIE_NAME) or uuid.uuid4().hex
    ip = _client_ip(request)
    ua = request.headers.get("user-agent", "")
    return device_id, (_sha(ip) if ip else None), (_sha(ua) if ua else None)


def _recent_public_like(
    db: Session,
    work_id: int,
    device_id: str,
    ip_hash: str | None,
    ua_hash: str | None,
) -> StudentGameWorkPublicLike | None:
    """쿨다운(3일) 안의 같은 device 또는 같은 IP+UA 좋아요 1건. 없으면 None."""
    cutoff = datetime.now(timezone.utc) - timedelta(days=PUBLIC_LIKE_COOLDOWN_DAYS)
    conds = [StudentGameWorkPublicLike.device_id == device_id]
    if ip_hash and ua_hash:
        conds.append(
            and_(
                StudentGameWorkPublicLike.ip_hash == ip_hash,
                StudentGameWorkPublicLike.ua_hash == ua_hash,
            )
        )
    return db.execute(
        select(StudentGameWorkPublicLike)
        .where(
            StudentGameWorkPublicLike.work_id == work_id,
            StudentGameWorkPublicLike.created_at >= cutoff,
            or_(*conds),
        )
        .order_by(StudentGameWorkPublicLike.created_at.desc())
        .limit(1)
    ).scalar_one_or_none()


def _set_device_cookie(response: Response, device_id: str) -> None:
    response.set_cookie(
        key=DEVICE_COOKIE_NAME,
        value=device_id,
        max_age=DEVICE_COOKIE_MAX_AGE,
        httponly=True,
        samesite="lax",
        secure=_settings.is_prod,
        path="/",
    )


# ── 내부 헬퍼 ─────────────────────────────────────────────

def _ensure_channel(db: Session, student: User) -> StudentLabChannel:
    """채널 행이 없으면 자동 생성 후 반환."""
    channel = db.get(StudentLabChannel, student.id)
    if channel is not None:
        return channel

    default_name = (student.nickname or student.name or "메이커").strip()[:40]
    channel = StudentLabChannel(
        user_id=student.id,
        display_name=default_name,
        cover_preset=1,
        is_public=False,
        view_count=0,
    )
    db.add(channel)
    db.commit()
    db.refresh(channel)
    return channel


def _fallback_url(user_id: int) -> str:
    return f"/lab/u/{user_id}"


def _to_me_response(db: Session, channel: StudentLabChannel, student: User) -> LabChannelMe:
    joined_year = student.created_at.year if student.created_at else None
    joined_month = student.created_at.month if student.created_at else None
    # 게임에서 고른 캐릭터(1~9) — 연구실 아바타 이미지용
    profile = db.get(StudentGameProfile, student.id)
    character_id = profile.character_id if profile else None
    return LabChannelMe(
        channel_slug=channel.channel_slug,
        display_name=channel.display_name,
        intro_text=channel.intro_text,
        cover_preset=channel.cover_preset,
        avatar_character=channel.avatar_character,
        character_id=character_id,
        is_public=channel.is_public,
        view_count=channel.view_count,
        user_name=student.name,
        nickname=student.nickname,
        grade=student.grade,
        joined_year=joined_year,
        joined_month=joined_month,
        fallback_url=_fallback_url(student.id),
        # 본인은 status 상관없이 즉시 미리보기 (프론트가 라벨 띄움)
        custom_cover_url=channel.custom_cover_url,
        custom_cover_status=channel.custom_cover_status,
        custom_cover_uploaded_at=channel.custom_cover_uploaded_at,
        custom_cover_reviewed_at=channel.custom_cover_reviewed_at,
        custom_cover_rejected_reason=channel.custom_cover_rejected_reason,
    )


def _delete_prev_cover(prev_url: Optional[str]) -> None:
    """이전 custom_cover 파일을 디스크에서 안전 삭제.

    URL이 우리 prefix가 아니거나 traversal 시도가 있으면 무시.
    """
    if not prev_url:
        return
    if not prev_url.startswith(LAB_COVERS_URL_PREFIX + "/"):
        return
    rel = prev_url[len(LAB_COVERS_URL_PREFIX) + 1:]
    # 안전: 파일명 부분만 사용. 경로 분리자 차단.
    if not rel or "/" in rel or "\\" in rel or ".." in rel:
        return
    target = LAB_COVERS_DIR / rel
    try:
        if target.is_file():
            target.unlink()
    except OSError as exc:
        logger.warning("prev cover delete fail: %s (%s)", target, exc)


def _slug_taken_by_other(db: Session, slug: str, user_id: int) -> bool:
    row = db.execute(
        select(StudentLabChannel.user_id).where(
            StudentLabChannel.channel_slug == slug
        )
    ).first()
    if row is None:
        return False
    return row[0] != user_id


def _auto_slug(db: Session, user_id: int) -> str:
    """슬러그 없이 공개하려는 학생용 자동 슬러그 생성 (모바일 원탭 공개 지원).

    형식 `maker-xxxxx` (소문자+숫자 5자리). 유일할 때까지 재시도.
    """
    alphabet = string.ascii_lowercase + string.digits
    for _ in range(12):
        cand = "maker-" + "".join(secrets.choice(alphabet) for _ in range(5))
        if not _slug_taken_by_other(db, cand, user_id):
            return cand
    return "maker-" + secrets.token_hex(4)


# ── GET /api/lab/me ───────────────────────────────────────

@router.get("/me", response_model=LabChannelMe)
def get_my_channel(
    db: Session = Depends(get_db),
    student: User = Depends(get_current_student),
) -> LabChannelMe:
    """본인 채널. 첫 진입 시 자동 생성."""
    channel = _ensure_channel(db, student)
    return _to_me_response(db, channel, student)


# ── PATCH /api/lab/me ─────────────────────────────────────

@router.patch("/me", response_model=LabChannelMe)
def update_my_channel(
    payload: LabChannelPatch,
    db: Session = Depends(get_db),
    student: User = Depends(get_current_student),
) -> LabChannelMe:
    """채널 수정. 슬러그·소개 글에 위험어 차단."""
    channel = _ensure_channel(db, student)

    # 명시적으로 보낸 필드만 변경
    data = payload.model_dump(exclude_unset=True)

    # 슬러그 검증 (정규식은 Pydantic이 통과시킨 상태)
    if "channel_slug" in data:
        new_slug: Optional[str] = data["channel_slug"]
        if new_slug is not None:
            if is_forbidden(new_slug):
                raise HTTPException(
                    status_code=status.HTTP_400_BAD_REQUEST,
                    detail="이 슬러그는 사용할 수 없어요",
                )
            if _slug_taken_by_other(db, new_slug, student.id):
                raise HTTPException(
                    status_code=status.HTTP_409_CONFLICT,
                    detail="이미 사용 중인 슬러그예요",
                )
        channel.channel_slug = new_slug

    # 소개글 — 연락처 차단
    if "intro_text" in data:
        intro = data["intro_text"]
        if intro is not None and intro.strip() != "":
            if contains_contact_info(intro):
                raise HTTPException(
                    status_code=status.HTTP_400_BAD_REQUEST,
                    detail="연락처는 적을 수 없어요",
                )
            channel.intro_text = intro.strip()
        else:
            channel.intro_text = None

    if "display_name" in data and data["display_name"] is not None:
        channel.display_name = data["display_name"]

    if "cover_preset" in data and data["cover_preset"] is not None:
        channel.cover_preset = data["cover_preset"]

    if "avatar_character" in data:
        channel.avatar_character = data["avatar_character"]  # None 허용

    if "is_public" in data and data["is_public"] is not None:
        # 공개로 전환할 때 슬러그 없으면 자동 생성 (모바일 원탭 공개)
        if data["is_public"] and not channel.channel_slug:
            channel.channel_slug = _auto_slug(db, student.id)
        channel.is_public = data["is_public"]

    db.commit()
    db.refresh(channel)
    return _to_me_response(db, channel, student)


# ── POST /api/lab/me/check-slug ──────────────────────────

@router.post("/me/check-slug", response_model=SlugCheckResponse)
def check_slug(
    payload: SlugCheckRequest,
    db: Session = Depends(get_db),
) -> SlugCheckResponse:
    """슬러그 사용 가능 여부. 폼 실시간 검증용 — 비로그인도 가능."""
    raw = (payload.slug or "").strip().lower()

    if not SLUG_PATTERN.match(raw):
        return SlugCheckResponse(available=False, reason="invalid_format")

    if is_forbidden(raw):
        return SlugCheckResponse(available=False, reason="forbidden_word")

    existing = db.execute(
        select(StudentLabChannel.user_id).where(
            StudentLabChannel.channel_slug == raw
        )
    ).first()
    if existing is not None:
        return SlugCheckResponse(available=False, reason="duplicate")

    return SlugCheckResponse(available=True, reason=None)


# ── GET /api/lab/public/{slug} ────────────────────────────

@router.get("/public/{slug}", response_model=LabChannelPublic)
def get_public_channel(
    slug: str,
    db: Session = Depends(get_db),
) -> LabChannelPublic:
    """공개 채널 1건. 비공개·없음 → 404. view_count +1."""
    raw = (slug or "").strip().lower()
    if not SLUG_PATTERN.match(raw):
        raise HTTPException(status_code=404, detail="채널을 찾을 수 없어요")

    channel = db.execute(
        select(StudentLabChannel).where(StudentLabChannel.channel_slug == raw)
    ).scalar_one_or_none()

    if channel is None or not channel.is_public:
        raise HTTPException(status_code=404, detail="채널을 찾을 수 없어요")

    # 학년대·가입 연도용 user 조회
    owner = db.get(User, channel.user_id)
    grade_band = grade_to_band(owner.grade) if owner else None
    joined_year = (
        owner.created_at.year if owner and owner.created_at else None
    )
    joined_month = (
        owner.created_at.month if owner and owner.created_at else None
    )

    # 조회수 +1
    channel.view_count = (channel.view_count or 0) + 1
    db.commit()

    # 공개 페이지에서는 학원 승인(approved) 받은 커스텀 대문만 노출
    custom_cover_url: Optional[str] = None
    if (
        channel.custom_cover_status == "approved"
        and channel.custom_cover_url
    ):
        custom_cover_url = channel.custom_cover_url

    return LabChannelPublic(
        display_name=channel.display_name,
        intro_text=channel.intro_text,
        cover_preset=channel.cover_preset,
        avatar_character=channel.avatar_character,
        grade_band=grade_band,
        joined_year=joined_year,
        joined_month=joined_month,
        view_count=channel.view_count,
        custom_cover_url=custom_cover_url,
    )


# ── GET /api/lab/public/{slug}/works ─────────────────────

@router.get("/public/{slug}/works", response_model=PublicWorksResponse)
def get_public_channel_works(
    slug: str,
    request: Request,
    db: Session = Depends(get_db),
) -> PublicWorksResponse:
    """공개 채널 주인이 published 한 작품 목록. 비공개 채널이면 404.

    방문자(device/IP)가 각 작품에 3일 안에 이미 좋아요를 눌렀는지 함께 계산해
    프런트가 버튼 상태(눌림/쿨다운)를 바로 그릴 수 있게 한다.
    """
    raw = (slug or "").strip().lower()
    if not SLUG_PATTERN.match(raw):
        raise HTTPException(status_code=404, detail="채널을 찾을 수 없어요")

    channel = db.execute(
        select(StudentLabChannel).where(StudentLabChannel.channel_slug == raw)
    ).scalar_one_or_none()

    if channel is None or not channel.is_public:
        raise HTTPException(status_code=404, detail="채널을 찾을 수 없어요")

    # 광장(plaza)과 동일 가시성 기준: approved + published
    rows = db.execute(
        select(StudentGameWorkSubmission)
        .where(
            StudentGameWorkSubmission.user_id == channel.user_id,
            StudentGameWorkSubmission.status.in_(_PLAZA_VISIBLE_STATUSES),
        )
        .order_by(
            StudentGameWorkSubmission.published_at.desc().nullslast(),
            StudentGameWorkSubmission.approved_at.desc().nullslast(),
        )
    ).scalars().all()

    # 이 방문자가 최근 3일 안에 좋아요 누른 작품 → {work_id: 마지막 좋아요 시각}
    device_id, ip_hash, ua_hash = _device_signature(request)
    liked_map: dict[int, datetime] = {}
    if rows:
        cutoff = datetime.now(timezone.utc) - timedelta(days=PUBLIC_LIKE_COOLDOWN_DAYS)
        conds = [StudentGameWorkPublicLike.device_id == device_id]
        if ip_hash and ua_hash:
            conds.append(
                and_(
                    StudentGameWorkPublicLike.ip_hash == ip_hash,
                    StudentGameWorkPublicLike.ua_hash == ua_hash,
                )
            )
        recent = db.execute(
            select(
                StudentGameWorkPublicLike.work_id,
                func.max(StudentGameWorkPublicLike.created_at),
            )
            .where(
                StudentGameWorkPublicLike.work_id.in_([w.id for w in rows]),
                StudentGameWorkPublicLike.created_at >= cutoff,
                or_(*conds),
            )
            .group_by(StudentGameWorkPublicLike.work_id)
        ).all()
        liked_map = {wid: last for wid, last in recent}

    items = []
    for w in rows:
        last = liked_map.get(w.id)
        items.append(
            PublicWorkItem(
                id=w.id,
                slug=w.slug,
                title=w.title,
                summary=w.summary,
                thumbnail_url=w.thumbnail_url,
                external_url=w.external_url,
                category=w.category,
                stack_tags=w.stack_tags,
                published_at=w.published_at,
                likes_count=w.likes_count or 0,
                view_count=w.view_count or 0,
                liked_by_device=last is not None,
                next_like_at=(
                    last + timedelta(days=PUBLIC_LIKE_COOLDOWN_DAYS)
                    if last is not None else None
                ),
            )
        )
    return PublicWorksResponse(items=items, total=len(items))


@router.post(
    "/public/works/{work_id}/like",
    response_model=PublicLikeResponse,
)
def public_like_work(
    work_id: int,
    request: Request,
    response: Response,
    db: Session = Depends(get_db),
) -> PublicLikeResponse:
    """지인(비로그인) 좋아요. SNS 공유로 들어온 방문자가 로그인 없이 누른다.

    한 device(쿠키) 또는 같은 IP+UA는 같은 작품에 3일에 한 번만 반영된다.
    쿨다운 중이면 429 + 다시 가능 시각을 돌려준다(수치 부풀리기 방지).
    """
    w = db.get(StudentGameWorkSubmission, work_id)
    if w is None or w.status not in _PLAZA_VISIBLE_STATUSES:
        raise HTTPException(status_code=404, detail="작품을 찾을 수 없어요")

    device_id, ip_hash, ua_hash = _device_signature(request)
    # 쿠키 항상 세팅(첫 방문자에게 device_id 심기 + 갱신)
    _set_device_cookie(response, device_id)

    recent = _recent_public_like(db, work_id, device_id, ip_hash, ua_hash)
    if recent is not None:
        next_at = recent.created_at + timedelta(days=PUBLIC_LIKE_COOLDOWN_DAYS)
        cur = int(w.likes_count or 0)
        raise HTTPException(
            status_code=429,
            detail={
                "message": "이미 응원해 주셨어요! 3일 뒤에 다시 좋아요할 수 있어요.",
                "likes_count": cur,
                "next_like_at": next_at.isoformat(),
                "cooldown_days": PUBLIC_LIKE_COOLDOWN_DAYS,
            },
        )

    db.add(StudentGameWorkPublicLike(
        work_id=work_id,
        device_id=device_id,
        ip_hash=ip_hash,
        ua_hash=ua_hash,
    ))
    db.execute(
        text(
            "UPDATE student_game_work_submission "
            "SET likes_count = likes_count + 1 WHERE id = :wid"
        ),
        {"wid": work_id},
    )
    # ── 외부(비로그인) 응원도 작품 주인에게 포인트 + 알림 ──
    # like_received: +2P, 하루 10건 한도(로그인 좋아요와 합산 → 인플레 억제).
    delta = award_point(db, w.user_id, "like_received",
                        note=f"공유 링크에서 «{(w.title or '')[:30]}» 응원 받음 🔗")
    notify_like_received(db, w.user_id, w.title, delta)
    db.commit()
    new_count = db.execute(
        select(StudentGameWorkSubmission.likes_count)
        .where(StudentGameWorkSubmission.id == work_id)
    ).scalar_one() or 0
    return PublicLikeResponse(
        liked=True,
        likes_count=int(new_count),
        cooldown_days=PUBLIC_LIKE_COOLDOWN_DAYS,
        next_like_at=datetime.now(timezone.utc) + timedelta(days=PUBLIC_LIKE_COOLDOWN_DAYS),
    )


# ── POST /api/lab/me/cover-upload ────────────────────────

@router.post("/me/cover-upload", response_model=LabChannelMe)
async def upload_my_cover(
    file: UploadFile = File(...),
    db: Session = Depends(get_db),
    student: User = Depends(get_current_student),
) -> LabChannelMe:
    """본인 대문 이미지 업로드 → 자동 마스크 합성 → pending 상태로 저장.

    본인 페이지는 즉시 반영, 공개 페이지에는 학원이 approved 처리한 뒤에만 노출.
    """
    channel = _ensure_channel(db, student)

    # 디렉토리 보장
    LAB_COVERS_DIR.mkdir(parents=True, exist_ok=True)

    # 1) 임시파일에 스트림 저장 (메모리 폭주 방지)
    suffix = ""
    if file.filename:
        # 신뢰하지 않음 — 확장자 힌트로만 사용
        ext = os.path.splitext(file.filename)[1].lower()
        if ext in {".jpg", ".jpeg", ".png", ".webp"}:
            suffix = ext

    tmp_fd, tmp_path = tempfile.mkstemp(
        prefix="labcover_", suffix=suffix or ".bin"
    )
    final_path: Optional[Path] = None
    try:
        try:
            written = 0
            with os.fdopen(tmp_fd, "wb") as tmp:
                while True:
                    chunk = await file.read(64 * 1024)
                    if not chunk:
                        break
                    written += len(chunk)
                    if written > MAX_UPLOAD_BYTES:
                        raise HTTPException(
                            status_code=status.HTTP_413_REQUEST_ENTITY_TOO_LARGE,
                            detail="5MB 이하만 업로드 가능해요",
                        )
                    tmp.write(chunk)
        finally:
            await file.close()

        # 2) 이미지 검증 (크기·디코드·포맷)
        try:
            validate_image(tmp_path, max_bytes=MAX_UPLOAD_BYTES)
        except ValueError as exc:
            msg = str(exc)
            if "5MB" in msg:
                raise HTTPException(
                    status_code=status.HTTP_413_REQUEST_ENTITY_TOO_LARGE,
                    detail=msg,
                ) from exc
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=msg or "이미지 파일이 아니에요",
            ) from exc

        # 3) uuid 기반 파일명 (사용자 입력 파일명 사용 X → traversal 차단)
        filename = f"u{student.id}_{uuid.uuid4().hex[:12]}.jpg"
        final_path = LAB_COVERS_DIR / filename

        # 4) 자동 마스크 합성
        try:
            apply_mask(tmp_path, str(final_path))
        except Exception as exc:  # 합성 실패는 500
            logger.exception("apply_mask failed for user=%s", student.id)
            # 부분 출력 파일 정리
            try:
                if final_path.exists():
                    final_path.unlink()
            except OSError:
                pass
            raise HTTPException(
                status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
                detail="이미지를 처리하지 못했어요. 다른 파일로 시도해 주세요.",
            ) from exc

        # 5) 이전 파일 삭제 (디스크 정리)
        _delete_prev_cover(channel.custom_cover_url)

        # 6) DB 업데이트
        now = datetime.now(timezone.utc)
        channel.custom_cover_url = f"{LAB_COVERS_URL_PREFIX}/{filename}"
        channel.custom_cover_status = "pending"
        channel.custom_cover_uploaded_at = now
        channel.custom_cover_reviewed_at = None
        channel.custom_cover_rejected_reason = None
        db.commit()
        db.refresh(channel)

        return _to_me_response(db, channel, student)
    finally:
        # 7) 임시파일 정리
        try:
            if os.path.exists(tmp_path):
                os.unlink(tmp_path)
        except OSError:
            pass


# ── DELETE /api/lab/me/cover-upload ──────────────────────

@router.delete("/me/cover-upload", response_model=LabChannelMe)
def delete_my_cover(
    db: Session = Depends(get_db),
    student: User = Depends(get_current_student),
) -> LabChannelMe:
    """본인 커스텀 대문 제거 — 디스크 파일 삭제 + DB 5개 컬럼 NULL."""
    channel = _ensure_channel(db, student)

    _delete_prev_cover(channel.custom_cover_url)

    channel.custom_cover_url = None
    channel.custom_cover_status = None
    channel.custom_cover_uploaded_at = None
    channel.custom_cover_reviewed_at = None
    channel.custom_cover_rejected_reason = None
    db.commit()
    db.refresh(channel)

    return _to_me_response(db, channel, student)
