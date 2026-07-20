"""나의 연구실 채널 슬러그 차단어.

- EXACT_BLOCK: 정확히 같으면 차단 (시스템 예약어, 단어가 짧아 포함 검사하면 너무 광범위한 것)
- CONTAINS_BLOCK: 부분 문자열로 포함되면 차단 (욕설/성인/혐오 어근)

사장님이 admin에서 추가 운영 가능하도록 단순 파이썬 리스트로 유지.
"""
from __future__ import annotations


# 시스템 예약어 + 학원 보호 키워드 (정확 일치)
EXACT_BLOCK: set[str] = {
    # 시스템/플랫폼 예약
    "admin", "administrator", "root", "system", "api", "auth",
    "login", "logout", "signup", "signin", "register", "me",
    "lab", "labs", "public", "private", "static", "assets",
    "lobby", "mission", "plaza", "index", "home", "main",
    "help", "support", "about", "contact", "settings", "setting",
    "user", "users", "account", "profile", "search", "test",
    # 학원/브랜드 보호
    "kevin", "kevinsaem", "kevin-saem", "kevinsam",
    "official", "staff", "teacher", "mentor", "owner",
    "ceo", "boss", "manager", "operator",
}


# 부분 포함 차단 (욕설 음역/성인/혐오 어근 + 권한 위장)
# 한국어 욕설 영문 표기 + 영어 욕설 + 성인/혐오
CONTAINS_BLOCK: tuple[str, ...] = (
    # 권한·시스템 위장 (xxxadminxxx 같은 우회 차단)
    "admin", "kevinsaem", "kevinsam", "kevin-saem",
    # 한국 욕설 음역
    "ssibal", "shibal", "sibal", "ssipal",
    "gaesaeki", "gaesaekki", "gaesekki", "gesekki",
    "byeongsin", "byungsin", "byeongshin",
    "jiral", "jirral",
    "mibchin", "michin",
    "jonna", "joneun", "jotne",
    "ddong", "ttong",
    # 영어 욕설
    "fuck", "fck", "shit", "sht", "bitch", "btch",
    "asshole", "bastard", "dick", "cunt", "pussy",
    # 성인/포르노
    "porn", "porno", "sex", "sexy", "xxx", "nude",
    "naked", "hentai", "boobs", "penis", "vagina",
    # 혐오/차별
    "nigger", "nigga", "fag", "retard",
    # 정치/극단
    "nazi", "hitler",
)


def is_forbidden(slug: str) -> bool:
    """차단어 여부.

    - EXACT_BLOCK: 슬러그 전체와 정확히 일치
    - CONTAINS_BLOCK: 슬러그 안에 어근이 포함

    호출자가 슬러그 정규식 검증(소문자/길이)을 먼저 통과시킨 뒤 호출한다고 가정.
    """
    s = (slug or "").lower().strip()
    if not s:
        return False
    if s in EXACT_BLOCK:
        return True
    for word in CONTAINS_BLOCK:
        if word in s:
            return True
    return False


def block_count() -> int:
    """현재 등록된 차단어 총 개수 (운영/디버그용)."""
    return len(EXACT_BLOCK) + len(CONTAINS_BLOCK)
