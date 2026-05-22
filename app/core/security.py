"""인증·보안 유틸 — unified의 app/core/security.py와 동일 규칙 (학생 PIN bcrypt).

★ 동기 정책: unified의 hash/verify 결과가 이 모듈로 그대로 검증되어야 함.
   passlib bcrypt를 같은 옵션으로 사용. unified 코드를 자유롭게 수정하지 말 것.
"""
from __future__ import annotations

import logging

from passlib.context import CryptContext


# passlib + bcrypt 4.x 호환 경고 억제
logging.getLogger("passlib.handlers.bcrypt").setLevel(logging.ERROR)

pwd_context = CryptContext(schemes=["bcrypt"], deprecated="auto")


# ── PIN (학생·학부모용 4자리) ──

def hash_pin(pin: str) -> str:
    """4자리 PIN → bcrypt 해시. unified와 동일."""
    return pwd_context.hash(pin)


def verify_pin(pin: str, hashed: str) -> bool:
    """unified가 만든 pin_hash도 그대로 검증됨 (같은 bcrypt 라이브러리)."""
    return pwd_context.verify(pin, hashed)


# ── 비밀번호 (관리자·멘토용) — 게임 사이트는 학생만 쓰니 잘 안 쓰지만 호환용 ──

def hash_password(plain: str) -> str:
    return pwd_context.hash(plain)


def verify_password(plain: str, hashed: str) -> bool:
    return pwd_context.verify(plain, hashed)
