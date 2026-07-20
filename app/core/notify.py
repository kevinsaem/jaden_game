"""학생 개인 알림 생성 헬퍼 — 여러 라우터에서 공용."""
from __future__ import annotations

from typing import Optional

from sqlalchemy.orm import Session

from app.models.notification import StudentGameNotification


def notify_like_received(
    db: Session,
    owner_id: int,
    work_title: Optional[str],
    delta_p: int,
) -> None:
    """작품이 응원(좋아요)을 받았을 때 주인에게 알림 1건 추가 (commit은 호출측).

    delta_p > 0 이면 적립된 포인트를 함께 표기. 하루 상한을 넘어 0이면 포인트 문구 생략.
    """
    t = (work_title or "내 작품").strip() or "내 작품"
    if len(t) > 20:
        t = t[:20] + "…"
    body = f"‘{t}’에 응원이 도착했어요"
    if delta_p and delta_p > 0:
        body += f" · +{delta_p}P"
    db.add(StudentGameNotification(
        user_id=owner_id,
        kind="like_received",
        title="❤️ 작품이 응원받았어요!",
        body=body,
        link_url="lab.html",
    ))


def notify_referral_signup(db: Session, referrer_id: int, delta_p: int) -> None:
    """내 소개로 친구가 가입했을 때 알림 (commit은 호출측)."""
    body = "내가 공유한 링크로 친구가 가입했어요!"
    if delta_p and delta_p > 0:
        body += f" · +{delta_p}P"
    db.add(StudentGameNotification(
        user_id=referrer_id,
        kind="referral_signup",
        title="🎉 내 소개로 친구가 가입했어요!",
        body=body,
        link_url="grow.html",
    ))


def notify_referral_enroll(db: Session, referrer_id: int, delta_p: int) -> None:
    """소개한 친구가 정식 등록했을 때 알림 (commit은 호출측)."""
    body = "소개한 친구가 학원에 정식 등록했어요! 고마워요 🙌"
    if delta_p and delta_p > 0:
        body += f" · +{delta_p}P"
    db.add(StudentGameNotification(
        user_id=referrer_id,
        kind="referral_enroll",
        title="🎊 소개한 친구가 정식 등록했어요!",
        body=body,
        link_url="grow.html",
    ))
