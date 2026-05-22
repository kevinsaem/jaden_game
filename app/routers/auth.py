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
    """이름 + 4자리 인증번호(PIN).

    동명이인이 있을 수 있어 PIN까지 함께 사용해 유일하게 식별한다.
    매칭이 2명 이상이면 (= 동명이인이 우연히 같은 PIN을 쓰는 경우) 관리자 문의로 안내.
    """
    INVALID_MSG = "이름 또는 인증번호가 올바르지 않습니다"

    candidates = db.execute(
        select(User).where(User.name == payload.name)
    ).scalars().all()
    candidates = [u for u in candidates if u.pin_hash]
    if not candidates:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, INVALID_MSG)

    now = datetime.now(timezone.utc)
    unlocked = [
        u for u in candidates
        if not (u.pin_locked_until and u.pin_locked_until > now)
    ]
    if not unlocked:
        # 후보 전원 잠긴 상태 → 가장 빨리 풀리는 시각으로 안내
        earliest = min(u.pin_locked_until for u in candidates)  # type: ignore[type-var]
        mins = int((earliest - now).total_seconds() / 60) + 1
        raise HTTPException(
            status.HTTP_429_TOO_MANY_REQUESTS,
            f"인증번호 잠금 상태입니다. {mins}분 후 다시 시도해 주세요.",
        )

    matched = [u for u in unlocked if verify_pin(payload.pin, u.pin_hash)]

    if not matched:
        # 실패 카운트는 해당 이름의 잠금 안 된 user 전원에게 누적
        for u in unlocked:
            u.pin_fail_count = (u.pin_fail_count or 0) + 1
            if u.pin_fail_count >= settings.pin_fail_limit:
                u.pin_locked_until = now + timedelta(minutes=settings.pin_lock_minutes)
                u.pin_fail_count = 0
        db.commit()
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, INVALID_MSG)

    if len(matched) > 1:
        raise HTTPException(
            status.HTTP_409_CONFLICT,
            "동명이인이 같은 인증번호를 사용 중입니다. 관리자에게 문의해 주세요.",
        )

    user = matched[0]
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
