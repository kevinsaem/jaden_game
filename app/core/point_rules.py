"""활동 포인트(P) 지급 규칙 — DB 관리형 접근 계층.

규칙 저장소는 이제 `student_game_point_rule` 테이블(사장님 결정 2026-07-14).
아래 DEFAULT_POINT_RULES는 (1) 최초 seed 기준, (2) DB 미존재/미이관 시 안전 폴백.

지급량·하루 한도·활성여부를 바꾸려면 DB의 해당 행을 UPDATE → 재배포 불필요.
조회 함수는 db 세션을 받아 항상 최신 값을 읽는다(캐시 없음 → 변경 즉시 반영).
"""
from __future__ import annotations

from typing import Optional

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models.point_rule import StudentGamePointRule


# ── 기본 규칙 (seed·폴백) — 사장님 결정 항목 ─────────────────
DEFAULT_POINT_RULES: list[dict] = [
    # ── 기본 활동 ────────────────────────────────────
    {"key": "daily_login",    "label": "매일 첫 로그인",               "delta": 1,   "limit_per_day": 1},
    {"key": "class_attend",   "label": "학원 수업 출석",               "delta": 20,  "limit_per_day": 1},
    {"key": "mission_card",   "label": "오늘의 미션 카드 1개 완료",    "delta": 5,   "limit_per_day": 12},
    {"key": "note_write",     "label": "연구노트 작성",                "delta": 10,  "limit_per_day": 5},
    {"key": "work_upload",    "label": "작품 업로드",                  "delta": 50,  "limit_per_day": 3},
    {"key": "work_approved",  "label": "작품 승인 (메이커 광장 노출)", "delta": 100, "limit_per_day": None},
    {"key": "like_friend",    "label": "친구 작품 좋아요",             "delta": 1,   "limit_per_day": 5},
    {"key": "feedback_write", "label": "친구 작품에 피드백 작성",      "delta": 3,   "limit_per_day": 5},
    # ── 연속 출석 보너스 ─────────────────────────────
    {"key": "streak_7",       "label": "7일 연속 출석 보너스",         "delta": 50,  "limit_per_day": None},
    {"key": "streak_30",      "label": "30일 연속 출석 보너스",        "delta": 300, "limit_per_day": None},
    # ── 첫 도전 보너스 (1회 한정) ─────────────────────
    {"key": "first_work",     "label": "첫 작품 업로드 보너스",        "delta": 30,  "limit_per_day": 1},
    {"key": "first_note",     "label": "첫 연구노트 작성 보너스",      "delta": 20,  "limit_per_day": 1},
    {"key": "first_like",     "label": "첫 친구 작품 좋아요 보너스",   "delta": 10,  "limit_per_day": 1},
    # ── 양방향 좋아요 ────────────────────────────────
    {"key": "like_received",  "label": "내 작품이 좋아요 받음",        "delta": 2,   "limit_per_day": 10},
    # ── 주간 누적 보너스 ──────────────────────────────
    {"key": "weekly_bonus",   "label": "주간 100P 달성 보너스",        "delta": 50,  "limit_per_day": None},
    # ── 미래 스택 게임 ───────────────────────────────
    {"key": "fs_run",         "label": "미래 스택 게임 한 판 완주",    "delta": 5,   "limit_per_day": 5},
    {"key": "fs_new_title",   "label": "새 미래 칭호 첫 발견",         "delta": 10,  "limit_per_day": None},
    {"key": "fs_master",      "label": "마스터 파운더 첫 도달",        "delta": 50,  "limit_per_day": None},
    # ── 소개(추천) 보상 ──────────────────────────────
    {"key": "referral_signup", "label": "내 소개로 친구 가입",        "delta": 10,  "limit_per_day": None},
    {"key": "referral_enroll", "label": "소개한 친구 정식 등록",      "delta": 300, "limit_per_day": None},
]

# 하위호환 별칭 (기존 import 경로 보존)
POINT_RULES = DEFAULT_POINT_RULES

_DEFAULT_BY_KEY: dict[str, dict] = {r["key"]: r for r in DEFAULT_POINT_RULES}
_DEFAULT_LABELS: dict[str, str] = {r["key"]: r["label"] for r in DEFAULT_POINT_RULES}

# 지급 규칙이 아닌 차감성 활동 키의 표시 라벨 — label_for 폴백에만 쓰인다.
# DEFAULT_POINT_RULES 에 넣으면 "포인트 버는 법" 목록에 노출되므로 여기 분리.
_DEFAULT_LABELS["cash_convert"] = "캐시 전환 (P→W)"


def _row_to_dict(row: StudentGamePointRule) -> dict:
    return {
        "key": row.key,
        "label": row.label,
        "delta": row.delta,
        "limit_per_day": row.limit_per_day,
    }


def list_rules(db: Session) -> list[dict]:
    """활성 규칙 전체 (지갑 표시용). DB 비었으면 기본값 폴백."""
    rows = db.execute(
        select(StudentGamePointRule)
        .where(StudentGamePointRule.is_active.is_(True))
        .order_by(StudentGamePointRule.sort_order.asc(), StudentGamePointRule.id.asc())
    ).scalars().all()
    if rows:
        return [_row_to_dict(r) for r in rows]
    return [dict(r) for r in DEFAULT_POINT_RULES]


def get_rule(db: Session, activity_key: str) -> Optional[dict]:
    """activity_key 규칙 1건. 비활성이면 None(=지급 안 함).

    DB에 없으면 기본값 폴백(마이그레이션 전·코드에만 있는 신규 key 안전).
    """
    row = db.execute(
        select(StudentGamePointRule).where(StudentGamePointRule.key == activity_key)
    ).scalar_one_or_none()
    if row is not None:
        if not row.is_active:
            return None
        return _row_to_dict(row)
    return _DEFAULT_BY_KEY.get(activity_key)


def label_for(db: Session, activity_key: str) -> str:
    """activity_key → 한글 라벨. 매핑 없으면 key 그대로."""
    rule = get_rule(db, activity_key)
    if rule:
        return rule["label"]
    return _DEFAULT_LABELS.get(activity_key, activity_key)
