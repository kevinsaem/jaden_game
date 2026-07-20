"""리포트 바이럴 공유 — 공개 랜딩 + 조회 포인트 지급 + 학생 직접 공유.

- POST /api/share/create           — 학생이 부모 응원 없이도 직접 공유 링크 발급
- GET  /share/r/{token}            — 외부인 공개 랜딩(OG 메타 주입). 열람만.
- POST /api/share/r/{token}/view   — JS 확정 핑. 디바이스 스로틀 → 포인트 지급 → 알림.

포인트 정책(확정 2026-07-20): 첫반응 50P / 새방문 10P / 주간 상한 300P.
어뷰징 방지: 쿠키 UUID(kv_device) + IP·UA 소금해시. 학생당 디바이스 주1회.
DB 유니크 인덱스 uq_sgsv_reward 로 이중지급 구조적 차단.
"""
from __future__ import annotations

import hashlib
import html as _html
import json
import secrets
import uuid
from datetime import date, datetime, timedelta, timezone
from typing import Optional

from fastapi import APIRouter, Cookie, Depends, Request, Response
from fastapi.responses import HTMLResponse, JSONResponse
from sqlalchemy import func, select, text
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.db import get_db
from app.core.dependencies import get_current_student
from app.core.point_award import award_point
from app.core.referral import set_ref_cookie
from app.core.useragent import is_mobile_ua
from app.models.notification import StudentGameNotification
from app.models.report_share import (
    StudentGameReportShare,
    StudentGameShareView,
)
from app.models.user import User


router = APIRouter()
_settings = get_settings()
_GAME_BASE = "https://game.kevinsaem.com"

DEVICE_COOKIE_NAME = "kv_device"
DEVICE_COOKIE_MAX_AGE = 60 * 60 * 24 * 730  # 2년
_WEEKLY_CAP_P = 300   # 학생 1명이 공유로 버는 주간 상한(확정)
_SHARE_EXPIRE_DAYS = 180

# 사장님 보고용 슬랙 웹훅 (바이럴 이벤트 알림). requests 미설치 → httpx 사용.
_SLACK_WEBHOOK_URL = "https://hooks.slack.com/services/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"

# SNS 크롤러/봇 — 페이지 프리페치용. 포인트 지급 대상에서 제외.
_BOT_UA = (
    "bot", "crawler", "spider", "facebookexternalhit", "kakaotalk-scrap",
    "slackbot", "twitterbot", "whatsapp", "line-poker", "telegrambot",
    "discordbot", "embedly", "preview", "prerender", "headless",
)


def _sha(value: str) -> str:
    return hashlib.sha256(f"{value}|{_settings.secret_key}".encode("utf-8")).hexdigest()[:64]


def _client_ip(request: Request) -> str:
    xff = request.headers.get("x-forwarded-for")
    if xff:
        return xff.split(",")[0].strip()
    return request.client.host if request.client else ""


def _device_signature(request: Request) -> tuple[str, Optional[str], Optional[str]]:
    device_id = request.cookies.get(DEVICE_COOKIE_NAME) or uuid.uuid4().hex
    ip = _client_ip(request)
    ua = request.headers.get("user-agent", "")
    return device_id, (_sha(ip) if ip else None), (_sha(ua) if ua else None)


def _is_bot(request: Request) -> bool:
    ua = (request.headers.get("user-agent", "") or "").lower()
    return any(b in ua for b in _BOT_UA)


def _week_start(d: Optional[date] = None) -> date:
    d = d or datetime.now(timezone.utc).date()
    return d - timedelta(days=d.weekday())  # 월요일


# ── 학생 직접 공유 링크 발급 ──────────────────────────────

@router.post("/api/share/create")
def create_share(
    payload: Optional[dict] = None,
    db: Session = Depends(get_db),
    student: User = Depends(get_current_student),
) -> JSONResponse:
    """학생이 자기 리포트를 부모 응원 없이도 직접 공유.
    body {session_id} 를 주면 그 세션, 없으면 '오늘 내 리포트 세션'을 자동 선택.
    세션·학생당 1 공유로 수렴(있으면 재사용)."""
    session_id = int((payload or {}).get("session_id") or 0)
    if session_id <= 0:
        # 오늘(KST) 내가 미션을 등록한 가장 최근 세션
        row = db.execute(text(
            "SELECT session_id FROM student_game_mission_log "
            "WHERE user_id=:u AND (created_at AT TIME ZONE 'Asia/Seoul')::date "
            "    = (now() AT TIME ZONE 'Asia/Seoul')::date "
            "ORDER BY created_at DESC LIMIT 1"
        ), {"u": student.id}).first()
        if row is None:
            return JSONResponse({"ok": False, "error": "오늘 작성한 리포트가 없어요"}, status_code=404)
        session_id = int(row[0])

    # 본인 세션인지 확인 (미션 로그로 소유 검증)
    owns = db.execute(text(
        "SELECT 1 FROM student_game_mission_log WHERE session_id=:s AND user_id=:u LIMIT 1"
    ), {"s": session_id, "u": student.id}).first()
    if owns is None:
        return JSONResponse({"ok": False, "error": "내 리포트만 공유할 수 있어요"}, status_code=403)

    share = db.execute(
        select(StudentGameReportShare).where(
            StudentGameReportShare.class_session_id == session_id,
            StudentGameReportShare.student_id == student.id,
        ).limit(1)
    ).scalar_one_or_none()

    if share is None:
        # 최소 스냅샷 — 관리자(부모 응원)가 아직 안 만든 경우
        row = db.execute(text("""
            SELECT cs.session_date, u.name AS student_name,
                   ce.name AS center_name, pk.name AS course_name
            FROM class_sessions cs
            JOIN users u ON u.id = cs.student_id
            LEFT JOIN enrollments e ON e.id = cs.enrollment_id
            LEFT JOIN centers ce ON ce.id = e.center_id
            LEFT JOIN packages pk ON pk.id = e.package_id
            WHERE cs.id = :s
        """), {"s": session_id}).first()
        nm = (row.student_name if row else "") or ""
        masked = (nm[0] + "○" * (len(nm) - 1)) if len(nm) >= 2 else (nm or "우리 친구")
        topics = [
            r[0] for r in db.execute(text(
                "SELECT DISTINCT mission_name FROM student_game_mission_report_item i "
                "JOIN student_game_mission_report r ON r.id=i.report_id "
                "WHERE r.session_id=:s AND i.mission_name IS NOT NULL LIMIT 6"
            ), {"s": session_id}).all()
        ]
        snapshot = {
            "masked_name": masked,
            "center": (row.center_name if row else "") or "",
            "course": (row.course_name if row else "") or "",
            "date": row.session_date.isoformat() if row and row.session_date else "",
            "topics": topics,
            "cheer": "",
            "v": 1,
        }
        share = StudentGameReportShare(
            share_token=secrets.token_urlsafe(16),
            class_session_id=session_id, student_id=student.id,
            created_by_role="student", public_snapshot=snapshot,
            expires_at=datetime.now(timezone.utc) + timedelta(days=_SHARE_EXPIRE_DAYS),
        )
        db.add(share)
        db.commit()

    return JSONResponse({"ok": True, "share_url": f"{_GAME_BASE}/share/r/{share.share_token}"})


# ── 공개 랜딩 (OG 주입) ───────────────────────────────────

def _render_public_page(share: StudentGameReportShare) -> str:
    snap = share.public_snapshot or {}
    name = _html.escape(str(snap.get("masked_name") or "우리 친구"))
    center = _html.escape(str(snap.get("center") or "케빈샘 AI코딩학원"))
    course = _html.escape(str(snap.get("course") or ""))
    dt = _html.escape(str(snap.get("date") or ""))
    cheer = _html.escape(str(snap.get("cheer") or ""))
    cheer_label = _html.escape(str(snap.get("cheer_label") or "부모님의 응원 💌"))
    topics = [(_html.escape(str(t))) for t in (snap.get("topics") or [])][:6]
    topics_html = "".join(f'<span class="chip">{t}</span>' for t in topics) or '<span class="chip">오늘의 수업</span>'
    og_title = f"{center} · {name} 학생의 오늘 수업 🎓"
    og_desc = (cheer[:80] if cheer else f"{name} 학생이 오늘 {(topics[0] if topics else '코딩')}을(를) 배웠어요!")
    cheer_block = (
        f'<div class="cheer"><div class="cheer-label">{cheer_label}</div>'
        f'<div class="cheer-msg">{cheer}</div></div>' if cheer else ""
    )
    token = _html.escape(share.share_token)
    return f"""<!doctype html><html lang="ko"><head>
<meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">
<title>{og_title}</title>
<meta property="og:title" content="{og_title}">
<meta property="og:description" content="{og_desc}">
<meta property="og:type" content="website">
<meta name="twitter:card" content="summary">
<style>
  :root {{ --brand:#16a34a; --ink:#16241c; --soft:#5a6b60; --line:#e3ebe4; }}
  * {{ box-sizing:border-box; }}
  body {{ margin:0; background:#f4f8f4; color:var(--ink); font-family:-apple-system,BlinkMacSystemFont,"Apple SD Gothic Neo","Malgun Gothic",system-ui,sans-serif; line-height:1.6; }}
  .wrap {{ max-width:480px; margin:0 auto; padding:24px 18px 40px; }}
  .logo {{ text-align:center; font-weight:800; color:var(--brand); font-size:1.05rem; margin-bottom:4px; }}
  .card {{ background:#fff; border:1px solid var(--line); border-radius:16px; padding:22px 20px; margin-top:14px; box-shadow:0 2px 14px rgba(20,60,30,.05); }}
  h1 {{ font-size:1.28rem; margin:.2em 0 .1em; line-height:1.3; }}
  .meta {{ color:var(--soft); font-size:.9rem; }}
  .sec-label {{ font-size:.78rem; font-weight:700; color:var(--brand); letter-spacing:.02em; margin:18px 0 8px; }}
  .chips {{ display:flex; flex-wrap:wrap; gap:7px; }}
  .chip {{ background:#e8f5ec; color:#0c7a36; font-size:.86rem; font-weight:600; padding:6px 12px; border-radius:999px; }}
  .cheer {{ background:#fbf7ea; border:1px solid #f0e4c4; border-radius:12px; padding:14px 16px; margin-top:18px; }}
  .cheer-label {{ font-size:.78rem; font-weight:700; color:#b4741a; margin-bottom:5px; }}
  .cheer-msg {{ font-size:1rem; white-space:pre-wrap; }}
  .cta {{ display:block; text-align:center; background:var(--brand); color:#fff; text-decoration:none; font-weight:700; padding:15px; border-radius:12px; margin-top:22px; font-size:1.02rem; }}
  .note {{ text-align:center; color:var(--soft); font-size:.82rem; margin-top:14px; }}
  .reward {{ text-align:center; font-size:.9rem; color:#0c7a36; background:#e8f5ec; border-radius:10px; padding:10px; margin-top:14px; display:none; }}
</style></head><body>
<div class="wrap">
  <div class="logo">케빈샘 AI코딩학원</div>
  <div class="card">
    <h1>{name} 학생의 오늘 수업 🎓</h1>
    <div class="meta">{center}{(' · ' + course) if course else ''}{(' · ' + dt) if dt else ''}</div>
    <div class="sec-label">오늘 배운 것</div>
    <div class="chips">{topics_html}</div>
    {cheer_block}
    <div class="reward" id="reward"></div>
    <a class="cta" href="https://booking.kevinsaem.com" onclick="return true;">우리 아이도 코딩 시작하기 →</a>
    <div class="note">열어봐 주셔서 감사해요! 학생에게 응원 포인트가 전해졌어요 💛</div>
  </div>
</div>
<script>
  // JS 확정 핑 — 크롤러(JS 미실행)는 여기 도달 못 함 → 포인트 대상에서 자연 제외
  (function(){{
    fetch('/api/share/r/{token}/view', {{ method:'POST', credentials:'same-origin' }})
      .then(function(r){{ return r.json(); }})
      .then(function(d){{
        if (d && d.msg) {{ var el=document.getElementById('reward'); el.textContent=d.msg; el.style.display='block'; }}
      }}).catch(function(){{}});
  }})();
</script>
</body></html>"""


@router.get("/share/r/{token}", response_class=HTMLResponse)
def public_share_landing(
    token: str,
    request: Request,
    response: Response,
    db: Session = Depends(get_db),
) -> HTMLResponse:
    """외부인 공개 랜딩. 열람만(포인트 없음). 디바이스 쿠키 심기."""
    share = db.execute(
        select(StudentGameReportShare).where(
            StudentGameReportShare.share_token == token,
            StudentGameReportShare.is_active.is_(True),
        ).limit(1)
    ).scalar_one_or_none()
    # 없음/비활성/만료 모두 동일 404 (토큰 열거 방지)
    if share is None or (share.expires_at and share.expires_at < datetime.now(timezone.utc)):
        return HTMLResponse(
            "<!doctype html><meta charset=utf-8><title>케빈샘</title>"
            "<div style='font-family:sans-serif;text-align:center;padding:60px'>"
            "링크를 찾을 수 없어요.</div>", status_code=404)

    # 전체 열람 카운트(마케팅 노출) — 봇 제외
    if not _is_bot(request):
        share.total_view_count = (share.total_view_count or 0) + 1
        share.last_viewed_at = datetime.now(timezone.utc)
        db.commit()

    resp = HTMLResponse(_render_public_page(share))
    # 디바이스 쿠키 심기(없을 때만)
    if not request.cookies.get(DEVICE_COOKIE_NAME):
        resp.set_cookie(
            DEVICE_COOKIE_NAME, uuid.uuid4().hex,
            max_age=DEVICE_COOKIE_MAX_AGE, httponly=True,
            samesite="lax", secure=True,
        )
    # 소개 귀속 — 외부인이 이 공유로 유입 후 게임웹 가입하면 이 학생이 소개자로 자동 연결.
    # (기존 referral 엔진: 가입 +10P, 정식등록 시 +300P 자동 지급) first-touch 유지.
    set_ref_cookie(request, resp, str(share.student_id))
    resp.headers["Cache-Control"] = "no-store"
    return resp


# ── 조회 확정 핑 → 디바이스 스로틀 → 포인트 지급 ──────────

@router.post("/api/share/r/{token}/view")
def confirm_view(
    token: str,
    request: Request,
    response: Response,
    db: Session = Depends(get_db),
    kg_session: Optional[str] = Cookie(default=None),
) -> JSONResponse:
    """브라우저 JS 전용. 디바이스 판정 → 게이트 → 지급 → 알림.
    페이지 노출은 항상 허용, 여기서 포인트만 게이트한다."""
    share = db.execute(
        select(StudentGameReportShare).where(
            StudentGameReportShare.share_token == token,
            StudentGameReportShare.is_active.is_(True),
        ).limit(1)
    ).scalar_one_or_none()
    if share is None:
        return JSONResponse({"ok": False}, status_code=404)

    device_id, ip_hash, ua_hash = _device_signature(request)
    is_mobile = is_mobile_ua(request)
    is_bot = _is_bot(request)
    wk = _week_start()
    now = datetime.now(timezone.utc)

    def _log(skip: Optional[str], rewarded: bool, pt: int, plog: Optional[int]) -> None:
        db.add(StudentGameShareView(
            share_id=share.id, student_id=share.student_id,
            device_id=device_id, ip_hash=ip_hash, ua_hash=ua_hash,
            is_mobile=is_mobile, is_bot=is_bot,
            rewarded=rewarded, reward_point=pt, skip_reason=skip,
            point_log_id=plog, week_start=wk,
        ))

    # ── 지급 제외 게이트 (조회는 이미 허용됨, 포인트만) ──
    # 1) 봇/크롤러
    if is_bot:
        _log("bot", False, 0, None); db.commit()
        return JSONResponse({"ok": True, "rewarded": False})
    # 2) 로그인 회원(본인/가족 자작극) — 게임 세션 쿠키 있으면 제외
    if kg_session:
        _log("member", False, 0, None); db.commit()
        return JSONResponse({"ok": True, "rewarded": False,
                             "msg": "가족이 열람하면 포인트가 쌓이지 않아요. 친구·지인에게 공유해 주세요!"})
    # 3) 이번 주 이 학생 총 지급 상한(300P)
    earned = db.execute(text(
        "SELECT COALESCE(SUM(reward_point),0) FROM student_game_share_view "
        "WHERE student_id=:s AND week_start=:w AND rewarded"
    ), {"s": share.student_id, "w": wk}).scalar() or 0
    if earned >= _WEEKLY_CAP_P:
        _log("weekly_cap", False, 0, None); db.commit()
        return JSONResponse({"ok": True, "rewarded": False,
                             "msg": "이번 주 응원 포인트가 가득 찼어요. 리포트는 계속 볼 수 있어요 :)"})
    # 4) 같은 디바이스 주1회 — 유니크 인덱스로 하드가드. 미리 조회로 UX 메시지.
    dup = db.execute(text(
        "SELECT 1 FROM student_game_share_view "
        "WHERE student_id=:s AND week_start=:w AND rewarded "
        "AND (device_id=:d OR (ip_hash=:ih AND ua_hash=:uh AND :ih IS NOT NULL)) LIMIT 1"
    ), {"s": share.student_id, "w": wk, "d": device_id, "ih": ip_hash, "uh": ua_hash}).first()
    if dup is not None:
        _log("device_week", False, 0, None); db.commit()
        return JSONResponse({"ok": True, "rewarded": False,
                             "msg": "이미 이번 주에 응원해 주셨어요. 다음 주에 또 열어주시면 포인트가 쌓여요!"})

    # ── 지급 ── 첫 반응(이 공유의 첫 유니크) 50P, 그 외 10P
    first_reward = (share.unique_reward_count or 0) == 0
    key = "report_share_first" if first_reward else "report_share_view"
    # 주간 캡 초과 방지 — 남은 한도만큼만
    remaining = _WEEKLY_CAP_P - earned
    delta = award_point(db, share.student_id, key, note=f"리포트 공유 조회 (share {share.id})")
    if delta <= 0:
        _log("rule_off", False, 0, None); db.commit()
        return JSONResponse({"ok": True, "rewarded": False})
    if delta > remaining:
        # 룰 값이 남은 한도보다 크면 이번엔 남은 만큼만 — point_log 를 보정
        # (award_point 는 이미 delta 를 적립했으므로 차액을 되돌린다)
        adj = delta - remaining
        db.add_all([])  # noop
        db.execute(text(
            "INSERT INTO student_game_point_log (user_id, activity_key, delta_p, note) "
            "VALUES (:u, 'report_share_cap_adj', :d, '주간 상한 보정')"
        ), {"u": share.student_id, "d": -adj})
        delta = remaining

    # 방금 적립된 point_log id
    plog = db.execute(text(
        "SELECT id FROM student_game_point_log WHERE user_id=:u "
        "AND activity_key=:k ORDER BY id DESC LIMIT 1"
    ), {"u": share.student_id, "k": key}).scalar()

    try:
        _log(None, True, delta, plog)
        share.unique_reward_count = (share.unique_reward_count or 0) + 1
        db.flush()
    except Exception:
        # 유니크 인덱스 충돌(동시 요청) → 이중지급 차단
        db.rollback()
        return JSONResponse({"ok": True, "rewarded": False,
                             "msg": "이미 이번 주에 응원해 주셨어요!"})

    # 학생 알림 — 실제 지급된 순간만.
    # 아이가 '엄마·아빠 덕분에 포인트!'를 보고 부모에게 더 공유해달라고 조르게 만드는 게 핵심.
    week_earned = earned + delta
    left = max(0, (_WEEKLY_CAP_P - week_earned) // 10)
    _by_parent = (share.created_by_role or "parent") == "parent"
    if _by_parent:
        _title = f"💛 엄마·아빠가 공유한 리포트를 누군가 봤어요! +{delta}P"
        _body = (f"이번 주 응원 포인트 {week_earned}P 획득 · 부모님께 고마워요 한마디 어때요?"
                 + (f" (남은 기회 약 {left}회)" if left else " · 이번 주 상한 도달!"))
    else:
        _title = f"🎉 내가 공유한 리포트를 누군가 봤어요! +{delta}P"
        _body = (f"이번 주 응원 포인트 {week_earned}P 획득"
                 + (f" · 남은 기회 약 {left}회" if left else " · 이번 주 상한 도달!"))
    db.add(StudentGameNotification(
        user_id=share.student_id, kind="share_reward",
        title=_title, body=_body,
        link_url="/inventory.html",
    ))
    db.commit()

    # 사장님 슬랙 알림 — 공유 링크가 외부인에게 실제 조회되어 포인트가 지급된 순간(바이럴 신호).
    # 실패해도 조회/지급엔 영향 없음. requests 미설치 → httpx 사용.
    try:
        import httpx
        _row = db.execute(text(
            "SELECT u.name, c.name FROM users u "
            "LEFT JOIN centers c ON c.id = u.center_id WHERE u.id = :id"
        ), {"id": share.student_id}).first()
        _who = (_row[0] if _row and _row[0] else f"#{share.student_id}")
        _center = (_row[1] if _row and _row[1] else "")
        _snap = share.public_snapshot or {}
        _info = " · ".join([x for x in [_snap.get("course"), _snap.get("date")] if x])
        _msg = ("📣 공유 리포트가 열렸어요! (바이럴)\n"
                f"• 학생: {_who}{f' ({_center})' if _center else ''}\n"
                + (f"• 리포트: {_info}\n" if _info else "")
                + f"• 이번 조회 +{delta}P · 누적 열람 {share.total_view_count}회 · 응원 {share.unique_reward_count}명")
        httpx.post(_SLACK_WEBHOOK_URL, json={"text": _msg}, timeout=3)
    except Exception:
        pass

    return JSONResponse({"ok": True, "rewarded": True, "point": delta,
                         "msg": f"🎉 열어봐 주셔서 감사해요! 학생에게 {delta}P가 전해졌어요."})
