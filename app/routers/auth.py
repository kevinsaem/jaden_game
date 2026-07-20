"""인증 라우터 — 회원가입·로그인·로그아웃·현재 사용자."""
from __future__ import annotations

from typing import Optional

from fastapi import APIRouter, Cookie, Depends, HTTPException, Response, status
from sqlalchemy import select, text
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.db import get_db
from app.core.dependencies import get_current_user
from app.core.referral import (
    attribute_signup,
    award_pending_enrollments,
    clear_ref_cookie,
)
from app.core.point_award import (
    award_point,
    consecutive_login_days,
    maybe_award_weekly_bonus,
)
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
    """User → UserPublic 응답 변환 (캐릭터 + 소속 캠퍼스 포함)."""
    profile = db.get(StudentGameProfile, user.id)
    # 소속 캠퍼스명 — centers 테이블은 공유라 ORM 모델 없이 raw SELECT
    center_name: str | None = None
    if user.center_id is not None:
        row = db.execute(
            text("SELECT name FROM centers WHERE id = :cid"),
            {"cid": user.center_id},
        ).fetchone()
        if row:
            center_name = row[0]
    return UserPublic(
        id=user.id,
        name=user.name,
        nickname=user.nickname,
        grade=user.grade,
        primary_role=user.primary_role,
        enrollment_status=user.enrollment_status,
        has_game_profile=profile is not None,
        character_id=profile.character_id if profile else None,
        center_id=user.center_id,
        center_name=center_name,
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


# ── 캠퍼스 목록 (회원가입 첫 화면용) ─────────────────────

@router.get("/centers")
def list_centers(db: Session = Depends(get_db)) -> list[dict]:
    """가입 시 선택할 수 있는 활성 캠퍼스 목록. 비로그인 접근 가능."""
    rows = db.execute(
        text("SELECT id, name FROM centers WHERE status = 'active' ORDER BY id")
    ).fetchall()
    return [{"id": r.id, "name": r.name} for r in rows]


# ── 회원가입 ─────────────────────────────────────────────

@router.post("/signup", response_model=AuthResponse, status_code=status.HTTP_201_CREATED)
def signup(
    payload: SignupRequest,
    response: Response,
    kv_ref: Optional[str] = Cookie(default=None, alias="kv_ref"),
    db: Session = Depends(get_db),
) -> AuthResponse:
    """학생 자가가입.

    MVP: SMS 인증 생략, PIN 직접 입력. 실제 운영 전 SMS 인증 단계 추가 예정.
    이미 같은 phone으로 가입된 user 있으면 409.
    """
    if not settings.signup_enabled:
        raise HTTPException(status.HTTP_403_FORBIDDEN, "회원가입이 일시 중단되었습니다")

    # 소속 캠퍼스 유효성 — 가입 첫 화면에서 고른 center_id가 실제 활성 캠퍼스여야 함
    center_ok = db.execute(
        text("SELECT 1 FROM centers WHERE id = :cid AND status = 'active'"),
        {"cid": payload.center_id},
    ).first()
    if not center_ok:
        raise HTTPException(
            status.HTTP_400_BAD_REQUEST,
            "소속 캠퍼스를 다시 선택해 주세요.",
        )

    # 중복 가입 체크 — 같은 "학생"이 이미 있으면 막는다.
    # ⚠ 공유 users 테이블은 한 휴대폰이 여러 행에 걸릴 수 있다
    #   (학부모 계정 + 학생 계정, 형제가 부모 번호 공유 등).
    #   따라서 phone 단독으로 판단하면 안 되고, .scalar_one_or_none()는
    #   행이 2개 이상이면 MultipleResultsFound(500)로 터진다.
    #   → primary_role='student' 이면서 이름+휴대폰이 모두 같은 경우에만
    #     "이미 가입한 본인"으로 보고 409. (.first()로 다중 행도 안전 처리)
    existing = db.execute(
        select(User).where(
            User.phone == payload.phone,
            User.name == payload.name,
            User.primary_role == "student",
        )
    ).scalars().first()
    if existing:
        raise HTTPException(
            status.HTTP_409_CONFLICT,
            "이미 가입된 이름·휴대폰이에요. 로그인해 주세요.",
        )

    # users INSERT
    user = User(
        name=payload.name,
        nickname=payload.nickname or payload.name,
        phone=payload.phone,
        pin_hash=hash_pin(payload.pin),
        primary_role="student",
        is_active=True,
        center_id=payload.center_id,  # 가입 첫 화면에서 선택한 소속 캠퍼스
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

    # ── 소개(추천) 가입 귀속 — kv_ref 쿠키 있으면 recommended_by_id 기록 + 소개자 +10P ──
    attributed = attribute_signup(db, user, kv_ref)

    db.commit()
    db.refresh(user)

    _set_session_cookie(response, user.id)
    # 소비한 소개 쿠키는 정리 (재사용 방지)
    if attributed:
        clear_ref_cookie(response)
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

    # ── 활동 포인트(P) 적립 — 학생만, 멘토·관리자 제외 ──
    # daily_login 1P → 적립됐으면 연속일수 계산 → 7/30일 보너스 → 지난 주 보너스 체크
    if user.primary_role == "student":
        login_award = award_point(db, user.id, "daily_login")
        if login_award > 0:
            streak = consecutive_login_days(db, user.id)
            if streak == 7:
                award_point(db, user.id, "streak_7",
                            note="7일 연속 로그인 달성 🔥")
            elif streak == 30:
                award_point(db, user.id, "streak_30",
                            note="30일 연속 로그인 달성 🔥🔥")
            # 지난주 누적 100P 달성 보너스 — 다음 주 첫 로그인 때 자동 지급
            maybe_award_weekly_bonus(db, user.id)
            db.commit()
        # 소개한 친구가 정식 등록(active)됐으면 referral_enroll(+300P) 지급 (멱등)
        award_pending_enrollments(db, user.id)

    return AuthResponse(user=_user_public(db, user), redirect=redirect)


# ── 로그아웃 ─────────────────────────────────────────────

@router.post("/logout")
def logout() -> Response:
    # 세션은 쿠키에만 저장(stateless) → 로그아웃 = 브라우저 쿠키 삭제.
    # 삭제 Set-Cookie는 발급 때와 같은 속성(path·samesite·secure)이어야 브라우저가 실제로 지운다.
    resp = Response(status_code=status.HTTP_200_OK)
    resp.delete_cookie(
        SESSION_COOKIE_NAME,
        path="/",
        samesite="lax",
        secure=settings.is_prod,
        httponly=True,
    )
    return resp


# ── 현재 사용자 ───────────────────────────────────────────

@router.get("/me", response_model=UserPublic)
def me(
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
) -> UserPublic:
    return _user_public(db, user)
