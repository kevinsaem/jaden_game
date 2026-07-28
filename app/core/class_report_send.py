"""회차별 수업리포트 알림톡 자동 발송 — 학생 리포트 제출 완료 시 트리거.

unified(관리자) `app/services/class_report_notify.py` + `alimtalk.py` 의 동기(sync) 이식판.
같은 공유 DB(class_sessions·users·centers·parent_student_links·sms_logs·
class_report_short_codes)를 읽고 쓰므로 관리자 화면의 발송 뱃지·중복 방지와 그대로 호환된다.

동작 규칙 (관리자 수동 발송과 동일):
- 템플릿: 슈어엠 ai_day_report_002 (본문·버튼 '리포트확인' 동일)
- 수신자: 반드시 학부모 번호 (parent_student_links → users.parent_phone. 학생 번호 폴백 없음)
- 토글: users.alimtalk_class_report_enabled AND centers.alimtalk_class_report_enabled
- 센터 슈어엠 키 없으면 mock (sms_logs status='mocked' 기록만, 실발송 없음)
- 센터 테스트 override 번호(만료 전 + class_report 플래그 ON)면 수신번호 리라우팅
- 중복 방지: 같은 학생이 오늘(KST) 이미 ai_day_report% 발송(sent/mocked)됐으면 스킵
  → 관리자 일괄발송의 '발송완료' 판정과 같은 기준이라 양쪽이 서로 중복 발송하지 않는다.
"""
from __future__ import annotations

import logging
import os
import random
from datetime import date, datetime, timedelta, timezone

from sqlalchemy import text
from sqlalchemy.orm import Session

logger = logging.getLogger(__name__)

CLASS_REPORT_TEMPLATE_CODE = "ai_day_report_002"

# 경로변수 버튼(#{class_token}) 등록 템플릿 — button_set 로 보내야 완성 URL(토큰)이 그대로 나감.
# attachment.button 으로 보내면 카카오가 템플릿 기본 URL을 써서 토큰이 빠짐 → 조회코드 화면.
# (unified app/services/alimtalk.py 와 동일. 2026-07-28)
_BUTTON_SET_TEMPLATES = {"ai_day_report_003", "ai_report_004", "ai_absent_003", "ai_work_001"}


def _button_field(template_code: str, button_url: str, *, v2: bool) -> dict:
    """템플릿에 맞는 버튼 필드 — 경로변수 템플릿은 button_set, 그 외는 attachment.button."""
    if template_code in _BUTTON_SET_TEMPLATES:
        return {"button_set": {"button_type": "WL", "button_name": "리포트확인", "button_url": button_url}}
    return {"attachment": {"button": [{
        "name": "리포트확인", "type": "WL", "url_mobile": button_url, "url_pc": button_url}]}}
SUREM_V2_API_URL = "https://rest.surem.com/api/v1/send/alimtalk"
SUREM_V1_API_URL = "https://api.surem.com/alimtalk/v1/json"
_DOW = ["월", "화", "수", "목", "금", "토", "일"]

# unified student_missions.py 와 동일한 활동명 매핑 (미션명 폴백용)
_ACTIVITY_NAME = {
    "py-basic": "Python 기초", "py-advance": "Python 심화",
    "js": "JavaScript", "roblox": "Roblox", "project": "프로젝트 제작",
    "maker": "메이커 작품", "ai-lab": "AI 실험실", "idea": "아이디어 노트",
    "typing": "타자 연습", "review": "개념 복습", "quiz": "미니 퀴즈",
    "mentor": "1:1 멘토링", "team": "팀 프로젝트", "help": "친구 돕기",
}
_AUTO_NAME = {"research-note": "연구 노트"}


def _public_base_url() -> str:
    return os.environ.get("PUBLIC_BASE_URL", "https://booking.kevinsaem.com").rstrip("/")


def _format_kdate(d) -> str:
    if not d:
        return "미정"
    wd = _DOW[d.weekday()] if hasattr(d, "weekday") else ""
    return f"{d.strftime('%Y.%m.%d')}({wd})" if wd else d.strftime("%Y.%m.%d")


# ── 수신자·토글 ───────────────────────────────────────────

def _pick_parent_phone(db: Session, student_id: int) -> str | None:
    """반드시 학부모 번호 (사장님 정책 2026-07-01). 학생 번호 폴백 없음."""
    row = db.execute(text("""
        SELECT u.phone
        FROM parent_student_links pl
        JOIN users u ON u.id = pl.parent_id
        WHERE pl.student_id = :sid AND pl.status = 'linked'
          AND u.phone IS NOT NULL AND u.phone <> ''
        ORDER BY pl.id DESC LIMIT 1
    """), {"sid": student_id}).first()
    if row and row[0]:
        return row[0]
    pp = db.execute(
        text("SELECT parent_phone FROM users WHERE id = :sid"), {"sid": student_id}
    ).scalar()
    return pp.strip() if pp and pp.strip() else None


def _is_enabled(db: Session, student_id: int, center_id: int | None) -> tuple[bool, str | None]:
    """학생 + 센터 회차리포트 토글 (unified alimtalk_settings 와 동일. NULL=ON)."""
    u_on = db.execute(text(
        "SELECT COALESCE(alimtalk_class_report_enabled, true) FROM users WHERE id = :sid"
    ), {"sid": student_id}).scalar()
    if not u_on:
        return False, f"학생({student_id}) 토글 OFF"
    if center_id is not None:
        c_on = db.execute(text(
            "SELECT COALESCE(alimtalk_class_report_enabled, true) FROM centers WHERE id = :cid"
        ), {"cid": center_id}).scalar()
        if c_on is False:
            return False, f"센터({center_id}) 토글 OFF"
    return True, None


# ── 조회코드 ──────────────────────────────────────────────

def _get_or_create_short_code(db: Session, session_id: int, days: int = 180) -> str:
    """활성 코드 재사용, 없으면 4자리 유니크 발급 (unified 와 동일 테이블)."""
    now = datetime.now(timezone.utc)
    existing = db.execute(text("""
        SELECT code FROM class_report_short_codes
        WHERE class_session_id = :sid AND expires_at > :now
        ORDER BY created_at DESC LIMIT 1
    """), {"sid": session_id, "now": now}).scalar()
    if existing:
        return existing
    expires = now + timedelta(days=days)
    code = None
    for _ in range(30):
        cand = f"{random.randint(0, 9999):04d}"
        clash = db.execute(text(
            "SELECT 1 FROM class_report_short_codes WHERE code = :c AND expires_at > :now LIMIT 1"
        ), {"c": cand, "now": now}).first()
        if clash is None:
            code = cand
            break
    if code is None:
        code = f"{random.randint(0, 9999):04d}"
    db.execute(text("""
        INSERT INTO class_report_short_codes
          (code, class_session_id, created_at, expires_at, view_count, recipient_role)
        VALUES (:c, :sid, :now, :exp, 0, 'parent')
    """), {"c": code, "sid": session_id, "now": now, "exp": expires})
    return code


# ── 미션명 (activite) ─────────────────────────────────────

def _build_activite(db: Session, session_id: int, student_id: int) -> str:
    """미션 제목들 '교재5강, 메이커작품 외 N건' — unified 와 동일 규칙."""
    logs = db.execute(text("""
        SELECT mission_kind, mission_ref FROM student_game_mission_log
        WHERE session_id = :sid AND user_id = :uid
        ORDER BY created_at, id
    """), {"sid": session_id, "uid": student_id}).all()
    if not logs:
        return "수업 활동"

    names = {r.mission_ref: (r.mission_name or "").strip() for r in db.execute(text("""
        SELECT i.mission_ref, i.mission_name
        FROM student_game_mission_report_item i
        JOIN student_game_mission_report r ON r.id = i.report_id
        WHERE r.session_id = :sid AND r.user_id = :uid
    """), {"sid": session_id, "uid": student_id}).all()}

    titles: list[str] = []
    for ml in logs:
        kind, ref = ml.mission_kind or "", ml.mission_ref or ""
        tail = ref.split(":", 1)[1] if ":" in ref else ref
        title = names.get(ref, "")
        if not title:
            if kind == "textbook" and tail.isdigit():
                title = db.execute(text("SELECT title FROM textbooks WHERE id = :i"),
                                   {"i": int(tail)}).scalar() or f"교재 #{tail}"
            elif kind == "plaza" and tail.isdigit():
                title = db.execute(text("SELECT title FROM student_game_work_submission WHERE id = :i"),
                                   {"i": int(tail)}).scalar() or f"광장 작품 #{tail}"
            elif kind == "activity":
                title = _ACTIVITY_NAME.get(tail, tail or "-")
            elif kind == "auto":
                title = _AUTO_NAME.get(tail, tail or "-")
            else:
                title = tail or "-"
        if title:
            titles.append(title)
    if not titles:
        return "수업 활동"
    if len(titles) <= 3:
        return ", ".join(titles)
    return ", ".join(titles[:3]) + f" 외 {len(titles) - 3}건"


# ── 슈어엠 HTTP (동기) ────────────────────────────────────

def _normalize_phone_v2(phone: str) -> str:
    digits = "".join(ch for ch in (phone or "") if ch.isdigit())
    return f"82-{digits[-10:]}" if digits else ""


def _normalize_phone_v1(phone: str) -> str:
    digits = "".join(ch for ch in (phone or "") if ch.isdigit())
    return f"82{digits[-10:]}" if digits else ""


_SUCCESS_CODES = {"200", "0000", "0", "00", "1000", "success", "ok"}


def _surem_send_v2(phone: str, message: str, *, access_token: str, sender_key: str,
                   button_url: str, template_code: str = CLASS_REPORT_TEMPLATE_CODE
                   ) -> tuple[bool, str | None, str | None]:
    import httpx
    to = _normalize_phone_v2(phone)
    if not to:
        return False, None, "수신번호 비어있음"
    payload = {
        "bizType": "at", "senderKey": sender_key, "to": to,
        "text": message, "templateCode": template_code, "reSend": "Y",
        **_button_field(template_code, button_url, v2=True),
    }
    try:
        resp = httpx.post(SUREM_V2_API_URL, json=payload, timeout=10.0, headers={
            "Content-Type": "application/json",
            "Authorization": f"Bearer {access_token}",
        })
        body = (resp.text or "")[:1000]
        if resp.status_code // 100 == 2:
            try:
                data = resp.json()
                code = str(data.get("code") or "")
                ok = code.lower() in _SUCCESS_CODES
                return ok, None, f"code={code} msg={data.get('message')} raw={body[:400]}"
            except Exception:
                return False, None, f"non-json body={body[:400]}"
        return False, None, f"HTTP {resp.status_code} body={body}"
    except Exception as exc:  # noqa: BLE001
        return False, None, f"{type(exc).__name__}: {exc}"


def _surem_send_v1(phone: str, message: str, *, usercode: str, deptcode: str,
                   yellowid_key: str, button_url: str,
                   template_code: str = CLASS_REPORT_TEMPLATE_CODE
                   ) -> tuple[bool, str | None, str | None]:
    import httpx
    to = _normalize_phone_v1(phone)
    if not to:
        return False, None, "수신번호 비어있음"
    msg_id = datetime.now(timezone.utc).strftime("%Y%m%d%H%M%S") + str(random.randint(1000, 9999))
    payload = {
        "usercode": usercode, "deptcode": deptcode, "yellowid_key": yellowid_key,
        "messages": [{
            "type": "at", "message_id": msg_id, "to": to,
            "template_code": template_code, "text": message,
            **_button_field(template_code, button_url, v2=False),
        }],
    }
    try:
        resp = httpx.post(SUREM_V1_API_URL, json=payload, timeout=10.0,
                          headers={"Content-Type": "application/json"})
        body = (resp.text or "")[:1000]
        if resp.status_code // 100 == 2:
            try:
                data = resp.json()
                top = str(data.get("code") or data.get("result_code") or "")
                results = data.get("results") or data.get("messages") or []
                inner = results[0] if isinstance(results, list) and results else {}
                in_res = str(inner.get("result") or inner.get("result_code") or "")
                ok = top.lower() in _SUCCESS_CODES or in_res.lower() in _SUCCESS_CODES
                return ok, msg_id, f"top={top} inner={in_res} raw={body[:400]}"
            except Exception:
                return "success" in body.lower(), msg_id, f"non-json body={body[:400]}"
        return False, None, f"HTTP {resp.status_code} body={body}"
    except Exception as exc:  # noqa: BLE001
        return False, None, f"{type(exc).__name__}: {exc}"


# ── 중복 방지 ─────────────────────────────────────────────

def already_sent_today(db: Session, student_id: int) -> bool:
    """오늘(KST) 이 학생에게 회차리포트가 이미 발송됐나 — 관리자 일괄발송과 같은 판정."""
    row = db.execute(text("""
        SELECT 1 FROM sms_logs
        WHERE user_id = :sid AND channel = 'kakao_alimtalk'
          AND template LIKE 'ai_day_report%'
          AND status IN ('sent', 'mocked')
          AND (created_at AT TIME ZONE 'Asia/Seoul')::date
              = (now() AT TIME ZONE 'Asia/Seoul')::date
        LIMIT 1
    """), {"sid": student_id}).first()
    return row is not None


# ── 메인 발송 ─────────────────────────────────────────────

def send_class_report_for_session(db: Session, session_id: int) -> dict:
    """회차 1건 수업리포트 알림톡 발송 (커밋 포함). 반환 {ok, skipped?, error?}."""
    s = db.execute(text("""
        SELECT cs.id, cs.student_id, cs.session_date, cs.enrollment_id, cs.center_id,
               u.name AS student_name, u.center_id AS student_center_id
        FROM class_sessions cs
        JOIN users u ON u.id = cs.student_id
        WHERE cs.id = :sid AND cs.deleted_at IS NULL
    """), {"sid": session_id}).first()
    if s is None:
        return {"ok": False, "error": "세션 없음"}

    # 중복 방지 — 오늘 이미 발송(관리자 수동 포함)이면 스킵
    if already_sent_today(db, s.student_id):
        return {"ok": True, "skipped": "already_sent_today"}

    effective_center_id = s.student_center_id or s.center_id
    enabled, why = _is_enabled(db, s.student_id, effective_center_id)
    if not enabled:
        return {"ok": False, "skipped": f"disabled: {why}"}

    phone = _pick_parent_phone(db, s.student_id)
    if not phone:
        return {"ok": False, "error": "학부모 번호 없음"}

    # 다음 수업일
    nxt = db.execute(text("""
        SELECT session_date FROM class_sessions
        WHERE enrollment_id = :eid AND session_date > :d
          AND deleted_at IS NULL AND status IN ('scheduled', 'in_progress')
        ORDER BY session_date ASC LIMIT 1
    """), {"eid": s.enrollment_id, "d": s.session_date}).scalar() if s.enrollment_id else None

    code = _get_or_create_short_code(db, session_id)
    activite = _build_activite(db, session_id, s.student_id)
    mem = f"{s.student_name}수강생" if s.student_name else "수강생"
    message = (
        f"{_format_kdate(s.session_date)} {mem}의\n"
        f"코딩수업 보고서입니다.\n\n"
        f"{mem}은 {activite}의\n"
        f"수업 활동을 진행했습니다.\n\n"
        f"예정된 다음 수업일은\n"
        f"{_format_kdate(nxt) if nxt else '미정'}입니다.\n\n"
        f"▶ 조회코드: {code}"
    )
    button_url = f"{_public_base_url()}/parent/class-report?t={code}"

    # 센터 슈어엠 키 + 테스트 override (unified send_alimtalk 와 동일 우선순위 V2>V1>mock)
    c = db.execute(text("""
        SELECT alimtalk_user_code, alimtalk_dept_code, alimtalk_yellow_id,
               alimtalk_access_token, alimtalk_sender_key,
               alimtalk_test_override_phone, alimtalk_test_override_expires_at,
               COALESCE(alimtalk_test_override_class_report, false)
        FROM centers WHERE id = :cid
    """), {"cid": effective_center_id}).first() if effective_center_id else None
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

    use_v2 = bool(v2_token and v2_sender)
    use_v1 = bool(usercode and deptcode and yellowid) and not use_v2

    if use_v2:
        provider = "surem_v2"
        success, msg_id, error = _surem_send_v2(
            effective_phone, message,
            access_token=v2_token, sender_key=v2_sender, button_url=button_url,
        )
    elif use_v1:
        provider = "surem"
        success, msg_id, error = _surem_send_v1(
            effective_phone, message,
            usercode=usercode, deptcode=deptcode, yellowid_key=yellowid,
            button_url=button_url,
        )
    else:
        provider, success, msg_id, error = "mock", True, f"mock-{datetime.now(timezone.utc).timestamp():.0f}", None

    status = "mocked" if provider == "mock" else ("sent" if success else "failed")
    db.execute(text("""
        INSERT INTO sms_logs
          (user_id, phone, template, message, channel, status, provider,
           provider_message_id, error, sent_at, created_at, session_id)
        VALUES
          (:uid, :phone, :tpl, :msg, 'kakao_alimtalk', :st, :prov,
           :mid, :err, :sent_at, now(), :sid)
    """), {
        "uid": s.student_id, "phone": effective_phone,
        "tpl": CLASS_REPORT_TEMPLATE_CODE, "msg": message,
        "st": status, "prov": provider, "mid": msg_id, "err": error,
        "sent_at": datetime.now(timezone.utc) if success else None,
        "sid": session_id,   # 관리자 오늘일정 알림톡 탭이 '발송됨'으로 정확히 표시되도록 세션 기록 (2026-07-16)
    })
    db.commit()
    return {"ok": status in ("sent", "mocked"), "status": status,
            "sent_to": effective_phone, "error": error}


def is_session_report_complete(db: Session, session_id: int, student_id: int) -> bool:
    """그 회차의 모든 미션에 본문 있는 리포트가 작성됐나 (로비 완성 판정과 동일 기준)."""
    row = db.execute(text("""
        SELECT
          (SELECT count(*) FROM student_game_mission_log
            WHERE session_id = :sid AND user_id = :uid) AS total,
          (SELECT count(*) FROM student_game_mission_report_item it
            JOIN student_game_mission_report r ON r.id = it.report_id
            WHERE r.session_id = :sid AND r.user_id = :uid
              AND it.body IS NOT NULL AND LENGTH(TRIM(it.body)) > 0) AS done
    """), {"sid": session_id, "uid": student_id}).first()
    return bool(row and row.total > 0 and row.done >= row.total)


def auto_send_class_report(session_id: int) -> None:
    """BackgroundTask 진입점 — 자체 DB 세션으로 안전 발송. 실패해도 제출엔 영향 없음."""
    from app.core.db import SessionLocal
    db = SessionLocal()
    try:
        result = send_class_report_for_session(db, session_id)
        logger.info("[class-report auto-send] session=%s → %s", session_id, result)
    except Exception:  # noqa: BLE001
        logger.exception("[class-report auto-send] session=%s 실패", session_id)
        db.rollback()
    finally:
        db.close()
