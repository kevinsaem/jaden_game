"""인증 라우터 — 회원가입·로그인·로그아웃·현재 사용자."""
from __future__ import annotations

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
    """이름 + 4자리 PIN. 동명이인은 PIN으로 자동 구분."""
    candidates = db.execute(
        select(User).where(
            User.name == payload.name,
            User.primary_role == "student",
        )
    ).scalars().all()

    if not candidates:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "이름 또는 PIN이 올바르지 않습니다")

    # PIN 매치 찾기 — bcrypt 비교 (동명이인 N명이면 최대 N번 검증)
    user = next(
        (u for u in candidates if u.pin_hash and verify_pin(payload.pin, u.pin_hash)),
        None,
    )

    if user is None:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "이름 또는 PIN이 올바르지 않습니다")

    if not user.is_active:
        raise HTTPException(status.HTTP_403_FORBIDDEN, "비활성 계정입니다")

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
