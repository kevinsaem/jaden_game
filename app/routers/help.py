"""도와줘요 케빈! — 학생 도움 요청 라우터 (게임웹).

관리자 수업현황보드와 같은 `help_requests` 테이블을 공유한다:
  학생이 이유와 함께 요청 → help_requests(status=pending) INSERT
  → 보드가 폴링으로 시간순(순차) 표시 + 멘토가 완료/거절 처리
보드/처리 API(resolve·reject·reset·mark-sound-played)는 unified(admin) 쪽에
이미 존재한다 — 여기서는 로그인한 학생 본인의 요청/조회/취소만 담당한다.

- GET  /api/help/request/status — 내 대기 요청 조회
- POST /api/help/request        — 도움 요청 생성 (중복 방지·최대 1000자·슬랙 알림)
- POST /api/help/request/cancel — 스스로 취소
"""
from __future__ import annotations

from datetime import datetime, timedelta, timezone
from urllib.parse import urlsplit

from fastapi import APIRouter, Depends, Request
from fastapi.responses import JSONResponse
from pydantic import BaseModel
from sqlalchemy import select, text
from sqlalchemy.orm import Session

from app.core.db import get_db
from app.core.dependencies import get_current_student
from app.models.help_request import HelpRequest
from app.models.user import User


router = APIRouter()

KST = timezone(timedelta(hours=9))

# 슬랙 웹훅 (feedback 라우터와 동일 — 사장님 모바일 알림)
_SLACK_WEBHOOK = (
    "https://hooks.slack.com/services/"
    "T078Z2AQNTG/B0B2UQE6257/hEi4yAAsaoDBmZL91BbEWprF"
)

# same-origin 방어에 허용할 호스트 (SameSite=lax 쿠키 + 아래 검증)
_ALLOWED_ORIGIN_HOSTS = {"game.kevinsaem.com", "localhost", "127.0.0.1"}


# ── 헬퍼 ────────────────────────────────────────────────

def _my_pending_help(db: Session, student_id: int) -> HelpRequest | None:
    """본인의 미해결(pending) 도움 요청 1건 (없으면 None)."""
    return db.execute(
        select(HelpRequest)
        .where(
            HelpRequest.student_id == student_id,
            HelpRequest.status == "pending",
        )
        .order_by(HelpRequest.id.desc())
        .limit(1)
    ).scalar_one_or_none()


def _help_payload(h: HelpRequest | None) -> dict:
    """모달 표시용 JSON 직렬화 (KST 시각 포함)."""
    if h is None:
        return {"pending": False}
    created = h.created_at
    if created is not None:
        if created.tzinfo is None:
            created = created.replace(tzinfo=timezone.utc)
        created = created.astimezone(KST)
    return {
        "pending": True,
        "id": h.id,
        "content": h.content,
        "time_hm": created.strftime("%H:%M") if created else "",
    }


def _is_same_origin(request: Request) -> bool:
    """same-origin 방어 — 쿠키가 SameSite=lax라 크로스사이트 POST엔 쿠키가
    안 실리지만, Origin/Referer 호스트까지 한 번 더 검증한다.
    same-origin 요청이 헤더를 생략하는 경우가 있어 '있을 때만' 검사한다."""
    src = request.headers.get("origin") or request.headers.get("referer")
    if not src:
        return True  # 헤더 없음 → SameSite=lax 쿠키 방어에 위임
    host = urlsplit(src).hostname or ""
    req_host = (urlsplit(str(request.base_url)).hostname
                or (request.headers.get("host") or "").split(":")[0])
    return host == req_host or host in _ALLOWED_ORIGIN_HOSTS


def _notify_slack(student: User, content: str, db: Session) -> None:
    """도움 요청 시 사장님 슬랙 알림. 실패해도 무시 (학생 저장은 성공)."""
    try:
        import requests

        center_name = ""
        if student.center_id:
            center_name = db.execute(
                text("SELECT name FROM centers WHERE id = :cid"),
                {"cid": student.center_id},
            ).scalar() or ""
        who = (student.name or student.nickname or f"#{student.id}")[:30]
        msg = (
            "🆘 도와줘요 케빈! (게임웹)\n"
            f"• 학생: {who}"
            f"{f' ({center_name})' if center_name else ''}  ·  user_id={student.id}\n"
            f"• 요청: {content[:200]}"
        )
        requests.post(_SLACK_WEBHOOK, json={"text": msg}, timeout=3)
    except Exception:
        pass


# ── 스키마 ──────────────────────────────────────────────

class HelpCreate(BaseModel):
    # 빈 값도 받아서 친절한 한국어 오류로 응답하기 위해 기본값 허용
    content: str = ""


# ── 엔드포인트 ──────────────────────────────────────────

@router.get("/request/status")
def help_request_status(
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_student),
) -> dict:
    """내 도움 요청 상태 (페이지 로드/모달 열 때 조회)."""
    return _help_payload(_my_pending_help(db, current_user.id))


@router.post("/request")
def help_request_create(
    payload: HelpCreate,
    request: Request,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_student),
):
    """수강생 도움 요청 생성. 이미 대기 중이면 그대로 반환(중복 방지)."""
    if not _is_same_origin(request):
        return JSONResponse(
            {"ok": False, "error": "요청 출처가 올바르지 않습니다."}, status_code=403
        )

    content = (payload.content or "").strip()
    if not content:
        return JSONResponse(
            {"ok": False, "error": "도움이 필요한 내용을 적어주세요."}, status_code=400
        )
    content = content[:1000]

    # 중복 방지 — 이미 대기 중인 요청이 있으면 그것을 그대로 반환
    existing = _my_pending_help(db, current_user.id)
    if existing is not None:
        return {"ok": True, "deduped": True, **_help_payload(existing)}

    h = HelpRequest(
        student_id=current_user.id,
        center_id=current_user.center_id,
        session_id=None,  # 게임웹은 수업 세션 데이터가 없어 v1은 비워둠 (보드는 센터+시간순 표시)
        content=content,
        status="pending",
    )
    db.add(h)
    db.commit()
    db.refresh(h)

    _notify_slack(current_user, content, db)

    return {"ok": True, "deduped": False, **_help_payload(h)}


@router.post("/request/cancel")
def help_request_cancel(
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_student),
) -> dict:
    """본인 대기 요청 취소 — 멘토가 처리하기 전 학생이 스스로 내림."""
    h = _my_pending_help(db, current_user.id)
    if h is None:
        return {"ok": True, "pending": False}
    h.status = "rejected"
    h.resolver_id = current_user.id
    h.resolved_at = datetime.now(timezone.utc)
    db.commit()
    return {"ok": True, "pending": False}
