"""소개(추천) 가입 추적 — ref 쿠키 → 가입 귀속 → 소개 학생 보상.

흐름:
1) 공유링크 `?ref={학생id}` 로 외부인이 공개 페이지(/gallery·/lab/*) 접속
   → `set_ref_cookie`가 first-touch 쿠키(kv_ref, 30일) 저장.
2) 그 외부인이 가입하면 `attribute_signup`이 recommended_by_id 기록 + referral_signup(+10P) 지급.
3) 관리자가 그 신규 학생 enrollment_status를 'active'로 바꾸면, 소개한 학생 다음 로그인 때
   `award_pending_enrollments`가 referral_enroll(+300P) 1회 지급(멱등).

정직성·어뷰징: 가입 즉시엔 소액(+10), 큰 보상(+300)은 관리자 정식 등록 확정 후에만.
"""
from __future__ import annotations

from typing import Optional

from fastapi import Request, Response
from sqlalchemy import select, text
from sqlalchemy.orm import Session

from app.core.notify import notify_referral_enroll, notify_referral_signup
from app.core.point_award import award_point
from app.models.user import User


REF_COOKIE = "kv_ref"
REF_MAX_AGE = 30 * 24 * 3600  # 30일
_ENROLLED_STATUSES = ("active", "trial")


def _parse_ref(raw: Optional[str]) -> Optional[int]:
    if not raw:
        return None
    raw = raw.strip()
    if not raw.isdigit() or len(raw) > 12:
        return None
    return int(raw)


def set_ref_cookie(request: Request, response: Response, ref_raw: Optional[str]) -> None:
    """공개 페이지 진입 시 ?ref → kv_ref 쿠키(first-touch). 이미 있으면 덮어쓰지 않음."""
    ref_id = _parse_ref(ref_raw)
    if ref_id is None:
        return
    if request.cookies.get(REF_COOKIE):
        return  # first-touch 유지
    response.set_cookie(
        key=REF_COOKIE, value=str(ref_id), max_age=REF_MAX_AGE,
        path="/", httponly=True, samesite="lax",
    )


def clear_ref_cookie(response: Response) -> None:
    response.delete_cookie(REF_COOKIE, path="/")


def attribute_signup(db: Session, new_user: User, ref_raw: Optional[str]) -> bool:
    """가입 귀속 + 소개 학생 referral_signup 지급. 귀속되면 True.

    커밋은 호출측. 유효하지 않은 ref(없음/자기자신/미존재/비학생)면 조용히 무시.
    """
    ref_id = _parse_ref(ref_raw)
    if ref_id is None or ref_id == new_user.id:
        return False
    referrer = db.get(User, ref_id)
    if referrer is None or not referrer.is_active or referrer.primary_role != "student":
        return False

    new_user.recommended_by_id = referrer.id
    new_user.channel_code = "student_share"

    delta = award_point(
        db, referrer.id, "referral_signup",
        note=f"소개 가입 보상: 친구 uid={new_user.id}",
    )
    notify_referral_signup(db, referrer.id, delta)
    return True


def award_pending_enrollments(db: Session, referrer_id: int) -> int:
    """소개한 친구 중 '정식 등록(active)'됐는데 아직 보상 안 준 건에 referral_enroll 지급.

    소개 학생 로그인 시 호출. 멱등: point_log note의 `uid={id}` 마커로 중복 방지.
    Returns 이번에 지급한 건수. (커밋 포함)
    """
    referred = db.execute(
        select(User.id).where(
            User.recommended_by_id == referrer_id,
            User.enrollment_status.in_(_ENROLLED_STATUSES),
            User.id != referrer_id,
        )
    ).scalars().all()
    if not referred:
        return 0

    awarded = 0
    for rid in referred:
        already = db.execute(
            text(
                "SELECT 1 FROM student_game_point_log "
                "WHERE user_id = :ref AND activity_key = 'referral_enroll' "
                "AND note LIKE :pat LIMIT 1"
            ),
            {"ref": referrer_id, "pat": f"%uid={rid}%"},
        ).first()
        if already is not None:
            continue
        delta = award_point(
            db, referrer_id, "referral_enroll",
            note=f"소개 등록 보상: 친구 uid={rid}",
        )
        notify_referral_enroll(db, referrer_id, delta)
        awarded += 1

    if awarded:
        db.commit()
    return awarded
