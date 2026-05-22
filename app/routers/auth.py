"""인증 라우터 — 회원가입·로그인·로그아웃·현재 사용자."""
from __future__ import annotations

from datetime import datetime, timedelta, timezone

from fastapi import APIRouter, Depends, HTTPException, Response, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.db import get_db
from app.core.dependencies import get_current_user
from app.core.security import hash_pin, verify_pin
from app.core.session import SESSION_COOKIE_NAME, SESSION_MAX_AGE_SEC, issue_session
from app.models.game import StudentGameProfile
from app.models.user import User, UserRole
from app.schemas.auth import (
    AuthResponse,
    LoginRequest,
    SignupRequest,
    UserPublic,
)


router = APIRouter()
settings = get_settings()


# ── 헬퍼 ─────────────────────────────────────────────────

def _user_public(db: Session, user: User) -> UserPublic:
    """User → UserPublic 응답 변환 (캐릭터 정보 포함)."""
    profile = db.get(StudentGameProfile, user.id)
    return UserPublic(
        id=user.id,
        name=user.name,
        nickname=user.nickname,
        grade=user.grade,
        primary_role=user.primary_role,
        enrollment_status=user.enrollment_status,
        has_game_profile=profile is not None,
        character_id=profile.character_id if profile else None,
    )


def _set_session_cookie(response: Response, user_id: int) -> None:
    """세션 쿠키 발급. 로컬은 HTTP, prod는 HTTPS only."""
    response.set_cookie(
        key=SESSION_COOKIE_NAME,
        value=issue_session(user_id),
        max_age=SESSION_MAX_AGE_SEC,
        httponly=True,
        samesite="lax",
        secure=settings.is_prod,  # prod에서만 HTTPS only
        path="/",
    )


# ── 회원가입 ─────────────────────────────────────────────

@router.post("/signup", response_model=AuthResponse, status_code=status.HTTP_201_CREATED)
def signup(
    payload: SignupRequest,
    response: Response,
    db: Session = Depends(get_db),
) -> AuthResponse:
    """학생 자가가입.

    MVP: SMS 인증 생략, PIN 직접 입력. 실제 운영 전 SMS 인증 단계 추가 예정.
    이미 같은 phone으로 가입된 user 있으면 409.
    """
    if not settings.signup_enabled:
        raise HTTPException(status.HTTP_403_FORBIDDEN, "회원가입이 일시 중단되었습니다")

    # phone 중복 체크
    existing = db.execute(
        select(User).where(User.phone == payload.phone)
    ).scalar_one_or_none()
    if existing:
        raise HTTPException(
            status.HTTP_409_CONFLICT,
            "이미 등록된 휴대폰 번호입니다. 로그인해 주세요.",
        )

    # users INSERT
    user = User(
        name=payload.name,
        nickname=payload.nickname or payload.name,
        phone=payload.phone,
        pin_hash=hash_pin(payload.pin),
        primary_role="student",
        is_active=True,
        grade=payload.grade,
        parent_phone=payload.parent_phone,
        school_name=payload.school_name,
        enrollment_status="waiting",  # 관리자가 결제 확인 후 'active'
        material_balance=0,
    )
    db.add(user)
    db.flush()  # user.id 확보

    # user_roles INSERT
    db.add(UserRole(user_id=user.id, role="student", is_active=True))

    db.commit()
    db.refresh(user)

    _set_session_cookie(response, user.id)
    return AuthResponse(user=_user_public(db, user), redirect="/lobby.html")


# ── 로그인 ───────────────────────────────────────────────

@router.post("/login", response_model=AuthResponse)
def login(
    payload: LoginRequest,
    response: Response,
    db: Session = Depends(get_db),
) -> AuthResponse:
    """phone + 4자리 PIN."""
    user = db.execute(
        select(User).where(User.phone == payload.phone)
    ).scalar_one_or_none()
    if user is None or not user.pin_hash:
        # 사용자가 존재 여부를 추측하지 못하도록 통일 메시지
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "전화번호 또는 PIN이 올바르지 않습니다")

    # 잠금 확인
    now = datetime.now(timezone.utc)
    if user.pin_locked_until and user.pin_locked_until > now:
        mins = int((user.pin_locked_until - now).total_seconds() / 60) + 1
        raise HTTPException(
            status.HTTP_429_TOO_MANY_REQUESTS,
            f"PIN 잠금 상태입니다. {mins}분 후 다시 시도해 주세요.",
        )

    if not verify_pin(payload.pin, user.pin_hash):
        user.pin_fail_count = (user.pin_fail_count or 0) + 1
        if user.pin_fail_count >= settings.pin_fail_limit:
            user.pin_locked_until = now + timedelta(minutes=settings.pin_lock_minutes)
            user.pin_fail_count = 0
            db.commit()
            raise HTTPException(
                status.HTTP_429_TOO_MANY_REQUESTS,
                f"PIN 실패 {settings.pin_fail_limit}회. {settings.pin_lock_minutes}분 잠금.",
            )
        db.commit()
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "전화번호 또는 PIN이 올바르지 않습니다")

    if not user.is_active:
        raise HTTPException(status.HTTP_403_FORBIDDEN, "비활성 계정입니다")

    # 성공
    user.pin_fail_count = 0
    user.pin_locked_until = None
    db.commit()

    # 캐릭터 미선택이면 추후 클라이언트에서 character 페이지로 안내 가능
    profile = db.get(StudentGameProfile, user.id)
    redirect = "/lobby.html" if profile else "/lobby.html"  # 캐릭터 페이지 만들면 분기

    _set_session_cookie(response, user.id)
    return AuthResponse(user=_user_public(db, user), redirect=redirect)


# ── 로그아웃 ─────────────────────────────────────────────

@router.post("/logout", status_code=status.HTTP_204_NO_CONTENT)
def logout(response: Response) -> Response:
    response.delete_cookie(SESSION_COOKIE_NAME, path="/")
    return response


# ── 현재 사용자 ───────────────────────────────────────────

@router.get("/me", response_model=UserPublic)
def me(
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
) -> UserPublic:
    return _user_public(db, user)
