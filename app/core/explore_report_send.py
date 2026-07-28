"""나만의 미션 차시 완료 → 학부모 알림톡 (회차별 리포트).

사장님 결정 2026-07-28:
- 발송 시점: **차시 하나 마칠 때마다** (차시당 1회, unit.report_sent_at 로 중복 방지)
- 템플릿: **기존 수업리포트 슈어엠 템플릿 재활용**(ai_day_report_002) — 새 카카오 승인 불필요
  · 알림톡 본문은 승인 템플릿 문구 그대로, 실제 AI 분석은 버튼 링크(부모 열람 페이지)에서 봄
- 수업리포트 발송과 **엉키지 않게**: sms_logs.template 은 별도 라벨('explore_unit_report'),
  session_id 는 비움 → 관리자 수업리포트 뱃지·중복방지(ai_day_report%)와 서로 충돌하지 않음
- 실발송/mock 은 기존과 동일: 센터 슈어엠 키 있으면 실발송, 없으면 mocked(기록만).
  토글(users/centers.alimtalk_class_report_enabled) OFF면 스킵.
"""
from __future__ import annotations

import logging
import os
import secrets
from datetime import datetime, timezone

from sqlalchemy import text
from sqlalchemy.orm import Session

from app.core.class_report_send import (
    _format_kdate,
    _is_enabled,
    _pick_parent_phone,
    _surem_send_v1,
    _surem_send_v2,
)

logger = logging.getLogger(__name__)

# 회차별리포트 전용 승인 템플릿 (2026-07-28 사장님 등록) — 조회코드 없이 버튼만
EXPLORE_REPORT_TEMPLATE_CODE = "ai_day_report_003"


def _booking_base_url() -> str:
    # 알림톡 버튼은 승인 템플릿(ai_day_report_003)에 booking 도메인으로 등록돼 있음.
    # booking(admin) /parent/class-report/{token} 이 나만의 미션 토큰을 인식해 리포트를 보여준다.
    return os.environ.get("PUBLIC_BASE_URL", "https://booking.kevinsaem.com").rstrip("/")


def _make_token(db: Session) -> str:
    for _ in range(20):
        t = secrets.token_urlsafe(8)[:12]
        clash = db.execute(text(
            "SELECT 1 FROM student_game_explore_unit WHERE report_token = :t LIMIT 1"
        ), {"t": t}).first()
        if clash is None:
            return t
    return secrets.token_urlsafe(8)[:12]


def send_unit_report(db: Session, unit_id: int) -> dict:
    """차시 1건 완료 리포트 알림톡 발송 (커밋 포함). 반환 {ok, skipped?, error?}."""
    row = db.execute(text("""
        SELECT u.id, u.seq, u.kind, u.title, u.report_token, u.report_sent_at,
               j.id AS journey_id, j.title AS journey_title, j.user_id,
               su.name AS student_name, su.center_id
        FROM student_game_explore_unit u
        JOIN student_game_explore_journey j ON j.id = u.journey_id
        JOIN users su ON su.id = j.user_id
        WHERE u.id = :uid
    """), {"uid": unit_id}).first()
    if row is None:
        return {"ok": False, "error": "차시 없음"}
    if row.report_sent_at is not None:
        return {"ok": True, "skipped": "already_sent"}     # 차시당 1회
    if row.kind not in ("lesson", "build"):
        return {"ok": True, "skipped": f"kind={row.kind}"}

    student_id, center_id = row.user_id, row.center_id
    enabled, why = _is_enabled(db, student_id, center_id)
    if not enabled:
        return {"ok": False, "skipped": f"disabled: {why}"}

    phone = _pick_parent_phone(db, student_id)
    if not phone:
        return {"ok": False, "error": "학부모 번호 없음"}

    from datetime import date as _date
    token = row.report_token or _make_token(db)
    mem = f"{row.student_name}수강생" if row.student_name else "수강생"
    # 승인 템플릿(ai_day_report_003) 문구 그대로 — 조회코드 줄 없음, AI 분석은 버튼 링크에서
    activite = f"{row.journey_title} {row.seq}차시" if row.journey_title else f"{row.seq}차시"
    message = (
        f"{_format_kdate(_date.today())} {mem}의\n"
        f"코딩수업 보고서입니다.\n\n"
        f"{mem}은 {activite}의\n"
        f"수업 활동을 진행했습니다.\n\n"
        f"예정된 다음 수업일은\n"
        f"미정입니다."
    )
    button_url = f"{_booking_base_url()}/parent/class-report/{token}"

    # 센터 슈어엠 키 (기존 send_class_report_for_session 와 동일 우선순위 V2>V1>mock)
    c = db.execute(text("""
        SELECT alimtalk_user_code, alimtalk_dept_code, alimtalk_yellow_id,
               alimtalk_access_token, alimtalk_sender_key,
               alimtalk_test_override_phone, alimtalk_test_override_expires_at,
               COALESCE(alimtalk_test_override_class_report, false)
        FROM centers WHERE id = :cid
    """), {"cid": center_id}).first() if center_id else None
    usercode = (c[0] or "").strip() if c else ""
    deptcode = (c[1] or "").strip() if c else ""
    yellowid = (c[2] or "").strip() if c else ""
    v2_token = (c[3] or "").strip() if c else ""
    v2_sender = (c[4] or "").strip() if c else ""

    effective_phone = phone
    if c and (c[5] or "").strip() and c[6] is not None and c[7]:
        exp = c[6]
        if exp.tzinfo is None:
            exp = exp.replace(tzinfo=timezone.utc)
        if exp > datetime.now(timezone.utc):
            effective_phone = c[5].strip()

    # 전역 킬스위치 — EXPLORE_REPORT_SEND=off 면 실발송 중단(mock 기록만). 긴급 차단용.
    kill = os.environ.get("EXPLORE_REPORT_SEND", "on").strip().lower() not in ("on", "true", "1")
    use_v2 = bool(v2_token and v2_sender) and not kill
    use_v1 = bool(usercode and deptcode and yellowid) and not use_v2 and not kill

    if use_v2:
        provider = "surem_v2"
        success, msg_id, error = _surem_send_v2(
            effective_phone, message, access_token=v2_token, sender_key=v2_sender,
            button_url=button_url, template_code=EXPLORE_REPORT_TEMPLATE_CODE)
    elif use_v1:
        provider = "surem"
        success, msg_id, error = _surem_send_v1(
            effective_phone, message, usercode=usercode, deptcode=deptcode,
            yellowid_key=yellowid, button_url=button_url,
            template_code=EXPLORE_REPORT_TEMPLATE_CODE)
    else:
        provider, success, msg_id, error = "mock", True, f"mock-{datetime.now(timezone.utc).timestamp():.0f}", None

    status = "mocked" if provider == "mock" else ("sent" if success else "failed")
    db.execute(text("""
        INSERT INTO sms_logs
          (user_id, phone, template, message, channel, status, provider,
           provider_message_id, error, sent_at, created_at)
        VALUES
          (:uid, :phone, 'explore_unit_report', :msg, 'kakao_alimtalk', :st, :prov,
           :mid, :err, :sent_at, now())
    """), {
        "uid": student_id, "phone": effective_phone, "msg": message,
        "st": status, "prov": provider, "mid": msg_id, "err": error,
        "sent_at": datetime.now(timezone.utc) if success else None,
    })
    # 성공/mock 이면 차시에 토큰·발송시각 기록 (중복 방지)
    if status in ("sent", "mocked"):
        db.execute(text(
            "UPDATE student_game_explore_unit SET report_token = :t, report_sent_at = now() WHERE id = :uid"
        ), {"t": token, "uid": unit_id})
    db.commit()
    return {"ok": status in ("sent", "mocked"), "status": status,
            "sent_to": effective_phone, "provider": provider, "error": error}


def auto_send_unit_report(unit_id: int) -> None:
    """BackgroundTask 진입점 — 자체 DB 세션. 실패해도 차시 완료엔 영향 없음."""
    from app.core.db import SessionLocal
    db = SessionLocal()
    try:
        result = send_unit_report(db, unit_id)
        logger.info("[explore report] unit=%s → %s", unit_id, result)
    except Exception:  # noqa: BLE001
        logger.exception("[explore report] unit=%s 실패", unit_id)
        db.rollback()
    finally:
        db.close()
