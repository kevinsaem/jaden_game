"""메이커 광장 주간 순위 — 계산·featured·알림.

정책 (사장님 결정 2026-07-14):
- 평가 주기: 주간 (매주 월요일 갱신)
- 순위 기준: '요즘 화제성' = 지난 한 주(월~일)에 받은 응원 수 (실측)
- 알림: '좋은 소식만' — 메인(top N) 진입 · 순위 상승만. 하락은 알리지 않음.

배경 cron 없이, 그 주 첫 접속자가 계산해 저장하는 lazy 패턴
(app/core/point_award.py maybe_award_weekly_bonus 와 동일 철학).
"""
from __future__ import annotations

from datetime import date, datetime, timedelta, timezone

from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.models.notification import StudentGameNotification
from app.models.plaza_engagement import StudentGameWorkLike, StudentGameWorkPublicLike
from app.models.plaza_rank import StudentGamePlazaRank
from app.models.user import User
from app.models.work import StudentGameWorkSubmission


# 광장 노출 상태 (game 라우터와 동일 — 순환 import 피하려 로컬 정의)
_VISIBLE_STATUSES = ("approved", "published")

FEATURED_N = 5          # 메인 '이번 주의 메이커' 노출 개수
RANK_UP_NOTIFY_MAX = 20  # 순위 상승 알림은 top 20 안에서만 (잡음 방지)


def week_start(d: date) -> date:
    """그 날이 속한 주의 월요일 (ISO)."""
    return d - timedelta(days=d.weekday())


def _now() -> datetime:
    return datetime.now(timezone.utc)


def _period_has_snapshot(db: Session, period_start: date) -> bool:
    row = db.execute(
        select(StudentGamePlazaRank.id)
        .where(StudentGamePlazaRank.period_start == period_start)
        .limit(1)
    ).first()
    return row is not None


def _weekly_like_counts(db: Session, since: datetime, until: datetime) -> dict[int, int]:
    """[since, until) 구간에 각 작품이 받은 응원 수 — 로그인+비로그인 합산."""
    counts: dict[int, int] = {}
    # 로그인 좋아요
    for work_id, cnt in db.execute(
        select(StudentGameWorkLike.work_id, func.count(StudentGameWorkLike.id))
        .where(
            StudentGameWorkLike.created_at >= since,
            StudentGameWorkLike.created_at < until,
        )
        .group_by(StudentGameWorkLike.work_id)
    ).all():
        counts[work_id] = counts.get(work_id, 0) + int(cnt)
    # 비로그인(SNS 지인) 좋아요
    for work_id, cnt in db.execute(
        select(StudentGameWorkPublicLike.work_id, func.count(StudentGameWorkPublicLike.id))
        .where(
            StudentGameWorkPublicLike.created_at >= since,
            StudentGameWorkPublicLike.created_at < until,
        )
        .group_by(StudentGameWorkPublicLike.work_id)
    ).all():
        counts[work_id] = counts.get(work_id, 0) + int(cnt)
    return counts


def _prev_ranks(db: Session, prev_period: date) -> dict[int, int]:
    """지난 주 스냅샷 work_id → rank."""
    rows = db.execute(
        select(StudentGamePlazaRank.work_id, StudentGamePlazaRank.rank)
        .where(StudentGamePlazaRank.period_start == prev_period)
    ).all()
    return {r.work_id: r.rank for r in rows}


def _author_names(db: Session, user_ids: list[int]) -> dict[int, str]:
    if not user_ids:
        return {}
    rows = db.execute(
        select(User.id, User.name, User.nickname).where(User.id.in_(user_ids))
    ).all()
    return {r.id: (r.nickname or r.name or "메이커") for r in rows}


def ensure_weekly_ranking(db: Session, today: date | None = None) -> date:
    """이번 주 스냅샷이 없으면 계산·저장하고 '좋은 소식' 알림 생성.

    Returns 이번 주 period_start (월요일). 이미 있으면 계산 없이 반환.
    동시 최초 접속 시 unique(period_start, work_id) 충돌은 무시(먼저 계산한 쪽 승).
    """
    today = today or date.today()
    period_start = week_start(today)

    if _period_has_snapshot(db, period_start):
        return period_start

    # 순위 기준 구간 = 지난 한 주 (월요일~직전 일요일)
    since = datetime.combine(period_start - timedelta(days=7), datetime.min.time(), tzinfo=timezone.utc)
    until = datetime.combine(period_start, datetime.min.time(), tzinfo=timezone.utc)
    counts = _weekly_like_counts(db, since, until)

    # 응원 1개 이상 받은, 현재 노출 중인 작품만 순위 대상
    scored = [(wid, c) for wid, c in counts.items() if c >= 1]
    if scored:
        visible_ids = set(db.execute(
            select(StudentGameWorkSubmission.id).where(
                StudentGameWorkSubmission.id.in_([w for w, _ in scored]),
                StudentGameWorkSubmission.status.in_(_VISIBLE_STATUSES),
            )
        ).scalars().all())
        scored = [(wid, c) for wid, c in scored if wid in visible_ids]

    if not scored:
        # 이번 주 화제작 없음 — 빈 스냅샷 마커 1행도 안 남기지만, 재계산 방지 위해
        # placeholder 없이 그대로 반환(다음 접속도 빈 결과). 정직성: 없으면 없음.
        return period_start

    # 작품 소유자·현재 누적 좋아요(타이브레이크) 조회
    work_rows = db.execute(
        select(
            StudentGameWorkSubmission.id,
            StudentGameWorkSubmission.user_id,
            StudentGameWorkSubmission.likes_count,
        ).where(StudentGameWorkSubmission.id.in_([w for w, _ in scored]))
    ).all()
    owner = {r.id: r.user_id for r in work_rows}
    alltime = {r.id: (r.likes_count or 0) for r in work_rows}

    # 정렬: 주간 응원 desc → 누적 좋아요 desc → id asc
    scored.sort(key=lambda x: (-x[1], -alltime.get(x[0], 0), x[0]))

    prev = _prev_ranks(db, period_start - timedelta(days=7))

    # 스냅샷 저장
    ranked: list[tuple[int, int, int]] = []  # (work_id, rank, score)
    for i, (wid, score) in enumerate(scored, start=1):
        ranked.append((wid, i, score))
        db.add(StudentGamePlazaRank(
            period_start=period_start,
            work_id=wid,
            user_id=owner.get(wid),
            rank=i,
            score=score,
        ))

    # ── '좋은 소식만' 알림 생성 ──
    notify_owners = list({owner.get(wid) for wid, _, _ in ranked if owner.get(wid)})
    names = _author_names(db, notify_owners)
    for wid, rank, score in ranked:
        uid = owner.get(wid)
        if not uid:
            continue
        prev_rank = prev.get(wid)
        prev_featured = prev_rank is not None and prev_rank <= FEATURED_N
        nm = names.get(uid, "메이커")
        if rank <= FEATURED_N and not prev_featured:
            db.add(StudentGameNotification(
                user_id=uid,
                kind="plaza_featured",
                title="🎉 이번 주의 메이커에 올랐어요!",
                body=f"{nm}님 작품이 광장 메인 {rank}위에 전시되고 있어요.",
                link_url="plaza.html",
            ))
        elif prev_rank is not None and rank < prev_rank and rank <= RANK_UP_NOTIFY_MAX:
            db.add(StudentGameNotification(
                user_id=uid,
                kind="plaza_rank_up",
                title="📈 광장 순위가 올랐어요!",
                body=f"{nm}님 작품 순위가 {prev_rank}위 → {rank}위로 상승했어요.",
                link_url="plaza.html",
            ))

    try:
        db.commit()
    except IntegrityError:
        # 동시 최초 접속 — 다른 요청이 먼저 저장함. 조용히 무시.
        db.rollback()
    return period_start


def featured_work_ids(db: Session, period_start: date, n: int = FEATURED_N) -> list[int]:
    """이번 주 메인(featured) 작품 id — rank 오름차순."""
    rows = db.execute(
        select(StudentGamePlazaRank.work_id)
        .where(
            StudentGamePlazaRank.period_start == period_start,
            StudentGamePlazaRank.rank <= n,
        )
        .order_by(StudentGamePlazaRank.rank.asc())
    ).scalars().all()
    return list(rows)
