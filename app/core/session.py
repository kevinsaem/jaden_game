"""세션 쿠키 — itsdangerous로 서명된 user_id 저장.

unified의 JWT 시스템과 별개. 추후 unified와 통합할 때 양쪽 호환되게 가능.
"""
from __future__ import annotations

from itsdangerous import BadSignature, SignatureExpired, URLSafeTimedSerializer

from app.core.config import get_settings


SESSION_COOKIE_NAME = "kg_session"
SESSION_MAX_AGE_SEC = 60 * 60 * 24 * 30  # 30일

_settings = get_settings()
_serializer = URLSafeTimedSerializer(_settings.secret_key, salt="kg-session-v1")


def issue_session(user_id: int) -> str:
    """user_id를 서명된 토큰으로 직렬화. 쿠키 value로 사용."""
    return _serializer.dumps({"uid": user_id})


def read_session(token: str | None) -> int | None:
    """쿠키 토큰에서 user_id 복원. 위조·만료 시 None."""
    if not token:
        return None
    try:
        data = _serializer.loads(token, max_age=SESSION_MAX_AGE_SEC)
        return int(data.get("uid"))
    except (BadSignature, SignatureExpired, ValueError, TypeError):
        return None
