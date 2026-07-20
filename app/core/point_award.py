"""활동 포인트(P) 적립 헬퍼 — 룰 lookup + 일일 한도 자동 체크.

호출 지점은 한 줄로:
    awarded = award_point(db, user.id, "daily_login")
    if awarded > 0:
        ...

`db.commit()`은 호출 측에서. 헬퍼는 `db.add()`만 수행.
"""
from __future__ import annotations

from datetime import date, datetime, timedelta, timezone
from typing import Optional

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.point_rules import get_rule
from app.models.wallet import StudentGamePointLog


def _today_count(db: Session, user_id: int, key: str) -> int:
    return db.execute(
        select(func.count(StudentGamePointLog.id)).where(
            StudentGamePointLog.user_id == user_id,
            StudentGamePointLog.activity_key == key,
            func.date(StudentGamePointLog.occurred_at) == date.today(),
        )
    ).scalar_one() or 0


def award_point(
    db: Session,
    user_id: int,
    key: str,
    *,
    note: Optional[str] = None,
    multiplier: int = 1,
) -> int:
    """POINT_RULES 기준 적립. limit_per_day 자동 체크. 적립한 delta 반환 (0이면 적립 안 됨).

    multiplier: 1건당 지급 배수 (기본 1). 한도 체크는 적립 '횟수' 기준이라
    delta*multiplier 를 한 번에 적립해도 횟수는 1로 세어져 하루 한도는 그대로 유지된다.
    (모바일 2배 등 — 룰 값 자체는 건드리지 않고 코드에서 배수 처리)
    """
    rule = get_rule(db, key)
    if rule is None:
        return 0
    limit = rule.get("limit_per_day")
    if limit is not None:
        if _today_count(db, user_id, key) >= limit:
            return 0
    delta = int(rule["delta"]) * int(multiplier)
    db.add(StudentGamePointLog(
        user_id=user_id,
        activity_key=key,
        delta_p=delta,
        note=(note or None),
    ))
    return delta


def has_ever_awarded(db: Session, user_id: int, key: str) -> bool:
    """이 학생이 이 activity_key로 적립한 적이 한 번이라도 있는지."""
    row = db.execute(
        select(StudentGamePointLog.id).where(
            StudentGamePointLog.user_id == user_id,
            StudentGamePointLog.activity_key == key,
        ).limit(1)
    ).first()
    return row is not None


def consecutive_login_days(db: Session, user_id: int) -> int:
    """오늘 포함 연속 daily_login 일수. 오늘 적립 없으면 0."""
    rows = db.execute(
        select(func.distinct(func.date(StudentGamePointLog.occurred_at))).where(
            StudentGamePointLog.user_id == user_id,
            StudentGamePointLog.activity_key == "daily_login",
        ).order_by(func.date(StudentGamePointLog.occurred_at).desc()).limit(45)
    ).scalars().all()
    if not rows:
        return 0
    streak = 0
    expected = date.today()
    for d in rows:
        if d == expected:
            streak += 1
            expected -= timedelta(days=1)
        else:
            break
    return streak


def today_p_total(db: Session, user_id: int) -> int:
    """오늘 적립한 P 합계 (음수 포함 안 됨, 양수만 - 활동 동기 부여 시각화용)."""
    val = db.execute(
        select(func.coalesce(func.sum(StudentGamePointLog.delta_p), 0)).where(
            StudentGamePointLog.user_id == user_id,
            StudentGamePointLog.delta_p > 0,
            func.date(StudentGamePointLog.occurred_at) == date.today(),
        )
    ).scalar_one() or 0
    return int(val)


def lifetime_earned_p(db: Session, user_id: int) -> int:
    """지금까지 '번' P 총합 — 양수 적립만 합산 (캐시 전환 등 차감은 제외).

    티어(등급) 산정 기준. 잔액(balance_p)과 달리 캐시로 바꿔 써도 줄지 않아,
    한 번 오른 등급이 소비로 강등되지 않는다 (사장님 결정 2026-07-14).
    """
    val = db.execute(
        select(func.coalesce(func.sum(StudentGamePointLog.delta_p), 0)).where(
            StudentGamePointLog.user_id == user_id,
            StudentGamePointLog.delta_p > 0,
        )
    ).scalar_one() or 0
    return int(val)


# ── 주간 보너스 (cron 없이 처리) ──────────────────────────
# 매주 일요일 자정 기준 누적 P가 _WEEKLY_BONUS_THRESHOLD 이상이면
# 그 주의 마지막날(일요일) 기준 1회 weekly_bonus 적립.
# 실제로는 사용자가 다음 로그인 시 "지난 주 보너스 받기" 체크 — 정직성 원칙 유지.
_WEEKLY_BONUS_THRESHOLD = 100  # 한 주 100P 이상 모으면 보너스


def _week_start(d: date) -> date:
    """ISO 주 시작 = 월요일."""
    return d - timedelta(days=d.weekday())


def maybe_award_weekly_bonus(db: Session, user_id: int) -> int:
    """지난 주 누적 P가 임계치 이상이고, 그 주에 대한 weekly_bonus 적립 없으면 1회 적립.
    Returns delta if awarded, else 0.
    """
    today = date.today()
    last_monday = _week_start(today) - timedelta(days=7)
    last_sunday = last_monday + timedelta(days=6)

    # 이미 그 주 보너스 적립했는지
    already = db.execute(
        select(StudentGamePointLog.id).where(
            StudentGamePointLog.user_id == user_id,
            StudentGamePointLog.activity_key == "weekly_bonus",
            func.date(StudentGamePointLog.occurred_at) >= last_monday,
            func.date(StudentGamePointLog.occurred_at) <= last_sunday + timedelta(days=7),
        ).limit(1)
    ).first()
    if already is not None:
        return 0

    # 지난 주 누적 P (양수만)
    sum_p = db.execute(
        select(func.coalesce(func.sum(StudentGamePointLog.delta_p), 0)).where(
            StudentGamePointLog.user_id == user_id,
            StudentGamePointLog.delta_p > 0,
            StudentGamePointLog.activity_key != "weekly_bonus",
            func.date(StudentGamePointLog.occurred_at) >= last_monday,
            func.date(StudentGamePointLog.occurred_at) <= last_sunday,
        )
    ).scalar_one() or 0

    if int(sum_p) < _WEEKLY_BONUS_THRESHOLD:
        return 0

    rule = get_rule(db, "weekly_bonus")
    if rule is None:
        return 0
    db.add(StudentGamePointLog(
        user_id=user_id,
        activity_key="weekly_bonus",
        delta_p=int(rule["delta"]),
        note=f"지난주({last_monday.isoformat()}~{last_sunday.isoformat()}) "
             f"{int(sum_p)}P 달성 🎁",
    ))
    return int(rule["delta"])


# ── 티어 계산 (visual only) ───────────────────────────────
# '평생 번 P'(lifetime_earned_p) 기준으로 씨앗~다이아 6단계.
# 잔액이 아니라 누적 획득 기준이라, 캐시로 바꿔 써도 등급이 내려가지 않는다.
# 학생이 P 모을 동기 — 가벼운 게이미피케이션.
_TIERS = [
    ("seed",     "씨앗",       0,    "씨앗"),
    ("bronze",   "브론즈",     100,  "브론즈"),
    ("silver",   "실버",       500,  "실버"),
    ("gold",     "골드",      1500, "골드"),
    ("platinum", "플래티넘",   3500, "플래티넘"),
    ("diamond",  "다이아",     7000, "다이아"),
]


def tier_for(balance_p: int) -> dict:
    """누적 P → 현재 티어 + 다음 티어까지 남은 P."""
    current = _TIERS[0]
    next_tier = None
    for i, t in enumerate(_TIERS):
        if balance_p >= t[2]:
            current = t
            next_tier = _TIERS[i + 1] if i + 1 < len(_TIERS) else None
    return {
        "key": current[0],
        "label": current[1],
        "name_ko": current[3],
        "min_p": current[2],
        "next_key": next_tier[0] if next_tier else None,
        "next_label": next_tier[1] if next_tier else None,
        "next_min_p": next_tier[2] if next_tier else None,
        "to_next": (next_tier[2] - balance_p) if next_tier else 0,
    }
