"""FastAPI 의존성 — 세션 쿠키에서 현재 학생 추출."""
from __future__ import annotations

from fastapi import Cookie, Depends, HTTPException, status
from sqlalchemy.orm import Session

from app.core.db import get_db
from app.core.session import SESSION_COOKIE_NAME, read_session
from app.models.user import User


def get_current_user(
    session_cookie: str | None = Cookie(default=None, alias=SESSION_COOKIE_NAME),
    db: Session = Depends(get_db),
) -> User:
    """쿠키 → user_id → User 객체. 미인증 시 401."""
    uid = read_session(session_cookie)
    if uid is None:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="로그인이 필요합니다",
        )
    user = db.get(User, uid)
    if user is None or not user.is_active:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="유효하지 않은 세션입니다",
        )
    return user


def get_current_student(
    user: User = Depends(get_current_user),
) -> User:
    """학생 역할 필수. 다른 역할이면 403."""
    if not user.is_student:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="학생만 접근 가능합니다",
        )
    return user


def get_current_reviewer(
    user: User = Depends(get_current_user),
) -> User:
    """작품 심사 권한자만 (멘토·시니어멘토·관리자)."""
    if not user.is_reviewer:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="심사 권한이 없습니다",
        )
    return user
