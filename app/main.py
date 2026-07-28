"""FastAPI 진입점.

로컬 개발: uvicorn app.main:app --reload --port 8000
실서비스: gunicorn -k uvicorn.workers.UvicornWorker app.main:app --bind 0.0.0.0:8000
"""
from __future__ import annotations

from contextlib import asynccontextmanager
from html import escape as _html_escape
from pathlib import Path

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import (
    FileResponse,
    HTMLResponse,
    JSONResponse,
    RedirectResponse,
)
from fastapi.staticfiles import StaticFiles
from sqlalchemy import select

from app.core.config import get_settings
from app.core.db import SessionLocal
from app.core.referral import set_ref_cookie
from app.models.game import StudentGameProfile
from app.models.lab import StudentLabChannel
from app.models.user import User
from app.schemas.lab import grade_to_band


settings = get_settings()
ROOT_DIR = Path(__file__).resolve().parents[1]


@asynccontextmanager
async def lifespan(app: FastAPI):
    # startup
    print(f"[startup] APP_ENV={settings.app_env} debug={settings.app_debug}")
    print(f"[startup] DB host={settings.db_host}:{settings.db_port}/{settings.db_name}")
    yield
    # shutdown
    print("[shutdown] bye")


app = FastAPI(
    title="케빈샘 게임 사이트 API",
    version="0.1.0",
    debug=settings.app_debug,
    lifespan=lifespan,
)

# CORS — 정적 페이지가 다른 origin(예: localhost:8765)에서 fetch할 때 필요
app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origin_list,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


# ---------- 헬스 체크 ----------
@app.get("/api/health")
def health() -> dict:
    return {"status": "ok", "env": settings.app_env}


# ---------- 라우터 등록 ----------
from app.routers import auth, companion, explore, feedback, game, help, lab, market, materials, research_notes, share, wallet, work

app.include_router(auth.router, prefix="/api/auth", tags=["auth"])
app.include_router(game.router, prefix="/api/game", tags=["game"])
app.include_router(lab.router, prefix="/api/lab", tags=["lab"])
app.include_router(
    research_notes.router,
    prefix="/api/lab/research-notes",
    tags=["research-notes"],
)
app.include_router(work.router, prefix="/api/lab/works", tags=["works"])
app.include_router(wallet.router, prefix="/api/wallet", tags=["wallet"])
app.include_router(market.router, prefix="/api/market", tags=["market"])
app.include_router(feedback.router, prefix="/api/feedback", tags=["feedback"])
app.include_router(materials.router, prefix="/api/materials", tags=["materials"])
app.include_router(help.router, prefix="/api/help", tags=["help"])
app.include_router(companion.router, prefix="/api/game/companion", tags=["companion"])
app.include_router(share.router, tags=["share"])  # /api/share/* + 공개 /share/r/{token}
app.include_router(explore.router, prefix="/api/explore", tags=["explore"])  # 지식 탐험 P0


# ---------- 정적 파일 서빙 (개발 편의 — prod에서는 nginx가 직접 서빙 권장) ----------
# /assets/* → ./assets
app.mount("/assets", StaticFiles(directory=str(ROOT_DIR / "assets")), name="assets")

# /uploads/* → ./uploads (학생 업로드 대문 등 사용자 생성 콘텐츠)
UPLOADS_DIR = ROOT_DIR / "uploads"
(UPLOADS_DIR / "lab-covers").mkdir(parents=True, exist_ok=True)
app.mount("/uploads", StaticFiles(directory=str(UPLOADS_DIR)), name="uploads")

# /prototype-mobile/* → ./prototype-mobile (모바일 디자인 프로토타입, 사장님 확인용)
_PROTO_MOBILE_DIR = ROOT_DIR / "prototype-mobile"
if _PROTO_MOBILE_DIR.exists():
    class _NoCacheStatic(StaticFiles):
        """프로토타입 자산에 no-cache 강제 — 사장님 폰이 오래된 시안을 잡고 있지 않게."""
        async def get_response(self, path, scope):
            response = await super().get_response(path, scope)
            response.headers["Cache-Control"] = "no-cache, no-store, must-revalidate"
            response.headers["Pragma"] = "no-cache"
            response.headers["Expires"] = "0"
            return response
    app.mount(
        "/prototype-mobile",
        _NoCacheStatic(directory=str(_PROTO_MOBILE_DIR), html=True),
        name="prototype-mobile",
    )

    # /prototype-mobile-v2/* — 리디자인 v2 (밝은 학습앱, 게임요소 제외). 별도 폴더로 v1과 분리.
    _PROTO_MOBILE_V2_DIR = ROOT_DIR / "prototype-mobile-v2"
    if _PROTO_MOBILE_V2_DIR.exists():
        app.mount(
            "/prototype-mobile-v2",
            _NoCacheStatic(directory=str(_PROTO_MOBILE_V2_DIR), html=True),
            name="prototype-mobile-v2",
        )


# 모바일 기기 판정 — 루트 접속 시 모바일이면 새 모바일 프로토타입으로 분기
# (서비스 시작 전: 모바일 = prototype-mobile, PC = 기존 게임 사이트)
from app.core.useragent import is_mobile_ua as _is_mobile_ua  # 공용 헬퍼 재사용 (라우터와 공유)


# index/lobby/mission HTML — 루트와 직접 경로 둘 다 받음
@app.get("/")
def root(request: Request):
    # 모바일 접속 → 새 모바일 화면. PC → 기존 사이트.
    # no-store: 루트를 캐시하지 않아 재접속마다 기기 판정을 다시 하도록 (모바일 분기 확실히 반영)
    no_cache = {"Cache-Control": "no-store, no-cache, must-revalidate", "Pragma": "no-cache"}
    if _is_mobile_ua(request):
        # 모바일 → 새 v2 학습앱(로그인). 미로그인이면 로그인, 로그인돼 있으면 홈으로 자동 이동.
        return RedirectResponse(
            url="/prototype-mobile-v2/login.html", status_code=302, headers=no_cache
        )
    return FileResponse(str(ROOT_DIR / "index.html"), headers=no_cache)


@app.get("/lobby.html")
def lobby() -> FileResponse:
    return FileResponse(str(ROOT_DIR / "lobby.html"))


@app.get("/missions.html")
def missions_page() -> FileResponse:
    """나만의 미션 — 관리 허브 (지식 탐험). 로그인 사용자."""
    return FileResponse(str(ROOT_DIR / "missions.html"),
                        headers={"Cache-Control": "no-cache"})


@app.get("/explore-p0.html")
def explore_p0_page() -> FileResponse:
    """지식 탐험 P0 학습 실행 화면 (미공개 — 허브에서 진입, 로그인 사용자)."""
    return FileResponse(str(ROOT_DIR / "explore-p0.html"),
                        headers={"Cache-Control": "no-cache"})


@app.get("/voice-demo.html")
def voice_demo_page() -> FileResponse:
    """음성 읽어주기(TTS) + 궁금해요 마이크(STT) 시안 — 미공개, 사장님 검토용."""
    return FileResponse(str(ROOT_DIR / "voice-demo.html"),
                        headers={"Cache-Control": "no-cache"})


@app.get("/answer-voice-demo.html")
def answer_voice_demo_page() -> FileResponse:
    """주관식 음성 답변 + AI 평가(수학 답 코드확인) 시안 — 미공개, 사장님 검토용."""
    return FileResponse(str(ROOT_DIR / "answer-voice-demo.html"),
                        headers={"Cache-Control": "no-cache"})


@app.get("/mini-game-demo.html")
def mini_game_demo_page() -> FileResponse:
    """차시 준비 중 미니게임(암산 스피드) 시안 — 미공개, 사장님 검토용."""
    return FileResponse(str(ROOT_DIR / "mini-game-demo.html"),
                        headers={"Cache-Control": "no-cache"})


@app.get("/build-lesson-demo.html")
def build_lesson_demo_page() -> FileResponse:
    """만들기(단계별 튜토리얼+완료체크) 교재 형식 시안 — 미공개, 사장님 검토용."""
    return FileResponse(str(ROOT_DIR / "build-lesson-demo.html"),
                        headers={"Cache-Control": "no-cache"})


@app.get("/lang-demo.html")
def lang_demo_page() -> FileResponse:
    """다국어(한/영/중/베) 학습 화면 시안 — 미공개, 사장님 검토용."""
    return FileResponse(str(ROOT_DIR / "lang-demo.html"),
                        headers={"Cache-Control": "no-cache"})


@app.get("/parent/mission-report")
def parent_mission_report_page() -> FileResponse:
    """학부모 열람용 — 나만의 미션 차시 리포트 (알림톡 버튼 링크, 토큰 게이트, 로그인 불필요)."""
    return FileResponse(str(ROOT_DIR / "parent-mission-report.html"),
                        headers={"Cache-Control": "no-cache"})


@app.get("/mission-dogfight.html")
def mission_dogfight() -> FileResponse:
    """MISSION DOGFIGHT — 1인칭 비행 슈팅 (Plan B). 어려움 피드백 → mission-pick.html이 메인."""
    return FileResponse(str(ROOT_DIR / "mission-dogfight.html"))


@app.get("/future-stack.html")
def future_stack_page() -> FileResponse:
    """FUTURE STACK — 자유 연습 후속. 4분대 점수 + 미래 칭호 게임. 캐시 비활성(베타)."""
    return FileResponse(
        str(ROOT_DIR / "future-stack.html"),
        headers={
            "Cache-Control": "no-cache, no-store, must-revalidate",
            "Pragma": "no-cache",
            "Expires": "0",
        },
    )


@app.get("/mission-pick.html")
def mission_pick() -> FileResponse:
    """MISSION PICK — 그리드 + 탭 선택형 미션 만들기. 활성 개발 중이므로 캐시 비활성화."""
    return FileResponse(
        str(ROOT_DIR / "mission-pick.html"),
        headers={
            "Cache-Control": "no-cache, no-store, must-revalidate",
            "Pragma": "no-cache",
            "Expires": "0",
        },
    )


@app.get("/mission-report-dogfight.html")
def mission_report_dogfight() -> FileResponse:
    """REPORT DOGFIGHT — 수업 종료 후 단어 격추 → AI 회고 작성."""
    return FileResponse(str(ROOT_DIR / "mission-report-dogfight.html"))


# 레거시 /mission.html은 새 게임으로 리다이렉트 (옛 북마크 호환)
@app.get("/mission.html")
def mission_legacy_redirect() -> FileResponse:
    """레거시 경로 호환 — 새 비행 슈팅 게임으로 리다이렉트."""
    from fastapi.responses import RedirectResponse
    return RedirectResponse(url="/mission-dogfight.html", status_code=301)


@app.get("/plaza.html")
def plaza() -> FileResponse:
    return FileResponse(str(ROOT_DIR / "plaza.html"))


@app.get("/gallery")
def public_gallery(request: Request) -> FileResponse:
    """공개 학생 작품 갤러리 — 로그인 불필요. 수강생이 SNS로 공유하는 마케팅 페이지.

    로그인 리다이렉트 없이 밝은 공개 페이지를 바로 서빙(모바일·PC 공통 반응형).
    ?ref={학생id} 있으면 소개 추적 쿠키(kv_ref) first-touch 저장.
    """
    no_cache = {"Cache-Control": "no-store, must-revalidate"}
    resp = FileResponse(
        str(ROOT_DIR / "prototype-mobile-v2" / "plaza-public.html"),
        headers=no_cache,
    )
    set_ref_cookie(request, resp, request.query_params.get("ref"))
    return resp


@app.get("/lab.html")
def lab() -> FileResponse:
    return FileResponse(str(ROOT_DIR / "lab.html"))


@app.get("/admin-work-review.html")
def admin_work_review() -> FileResponse:
    """작품 심사 대시보드 (멘토·관리자 전용)."""
    return FileResponse(str(ROOT_DIR / "admin-work-review.html"))


@app.get("/research-notes.html")
def research_notes_page() -> FileResponse:
    """전체 연구노트 목록 (수강권별 그룹)."""
    return FileResponse(str(ROOT_DIR / "research-notes.html"))


@app.get("/wallet/points.html")
def wallet_points_page() -> FileResponse:
    """지갑 — 활동 포인트(P) 상세 페이지."""
    return FileResponse(str(ROOT_DIR / "wallet" / "points.html"))


@app.get("/wallet/materials.html")
def wallet_materials_page() -> FileResponse:
    """지갑 — 재료비(C) 상세 페이지."""
    return FileResponse(str(ROOT_DIR / "wallet" / "materials.html"))


@app.get("/wallet/cash.html")
def wallet_cash_page() -> FileResponse:
    """지갑 — 캐시(W) 전환 페이지."""
    return FileResponse(
        str(ROOT_DIR / "wallet" / "cash.html"),
        headers={
            "Cache-Control": "no-cache, no-store, must-revalidate",
            "Pragma": "no-cache", "Expires": "0",
        },
    )


@app.get("/market.html")
def market_page() -> FileResponse:
    """마켓 — 캐시(W)로 아이템 구매."""
    return FileResponse(
        str(ROOT_DIR / "market.html"),
        headers={
            "Cache-Control": "no-cache, no-store, must-revalidate",
            "Pragma": "no-cache", "Expires": "0",
        },
    )


@app.get("/growth.html")
def growth_page() -> FileResponse:
    """성장 안내 — 티어·스킨·포인트 정책을 수강생에게 소개."""
    return FileResponse(
        str(ROOT_DIR / "growth.html"),
        headers={
            "Cache-Control": "no-cache, no-store, must-revalidate",
            "Pragma": "no-cache", "Expires": "0",
        },
    )


@app.get("/workshop.html")
def workshop_page() -> FileResponse:
    """내 작업실 — 조립 로봇 버디 + 성장 공간."""
    return FileResponse(
        str(ROOT_DIR / "workshop.html"),
        headers={
            "Cache-Control": "no-cache, no-store, must-revalidate",
            "Pragma": "no-cache", "Expires": "0",
        },
    )


@app.get("/feedback.html")
def feedback_page() -> FileResponse:
    """학생 피드백 게시판 — 오류·제안·질문 작성 + 본인 글 보기."""
    return FileResponse(
        str(ROOT_DIR / "feedback.html"),
        headers={
            "Cache-Control": "no-cache, no-store, must-revalidate",
            "Pragma": "no-cache", "Expires": "0",
        },
    )


@app.get("/inventory.html")
def inventory_page() -> FileResponse:
    """내 가방 — 보유 아이템 + 장착 / 사용 / 수령 코드."""
    return FileResponse(
        str(ROOT_DIR / "inventory.html"),
        headers={
            "Cache-Control": "no-cache, no-store, must-revalidate",
            "Pragma": "no-cache", "Expires": "0",
        },
    )


@app.get("/index.html")
def index() -> FileResponse:
    return FileResponse(str(ROOT_DIR / "index.html"))


# ---------- 나의 연구실 공개 채널 (서버사이드 OG 렌더) ----------
#
# /lab/{slug}     — 슬러그 기반 공개 페이지
# /lab/u/{user_id} — 슬러그 미설정자 폴백
#
# OG 자리표시자(lab_public.html에 들어가야 함):
#   {{OG_TITLE}} {{OG_DESC}} {{OG_IMAGE}} {{OG_URL}} {{INITIAL_DATA_JSON}}
# 파일이 아직 없으면 임시 안내 텍스트로 200 응답 (frontend-dev 작업 대기 중).

_LAB_PUBLIC_PATH = ROOT_DIR / "lab_public.html"

# /lab/lab.html 같은 정적 페이지와의 충돌 회피
_RESERVED_LAB_PATHS = {"lab.html", "u"}


def _site_base_url() -> str:
    """OG URL용 절대 베이스. 운영은 game.kevinsaem.com 고정."""
    if settings.app_env == "prod":
        return "https://game.kevinsaem.com"
    return "http://localhost:8700"


def _render_lab_public(
    channel: "StudentLabChannel | None",
    owner: "User | None",
    canonical_path: str,
    *,
    request: "Request | None" = None,
    character_id: "int | None" = None,
) -> HTMLResponse:
    """공개 연구실 페이지. 비공개·미존재면 404.

    폰(모바일 UA) 접속이면 밝은 모바일 공개 페이지를, 그 외(PC·SNS 크롤러)엔
    기존 lab_public.html을 서빙. OG 메타는 양쪽 모두에 주입 → 카톡 미리보기 유지.
    """
    if channel is None or not channel.is_public:
        return HTMLResponse(
            "<h1>404</h1><p>채널을 찾을 수 없어요.</p>",
            status_code=404,
        )

    display_name = channel.display_name or "메이커"
    intro = (channel.intro_text or "케빈샘AI코딩학원 메이커의 연구실").strip()
    cover_n = f"{channel.cover_preset or 1:02d}"
    base = _site_base_url()
    # 공개 페이지 OG: approved + custom_cover_url 있으면 custom 우선, 아니면 프리셋
    if (
        getattr(channel, "custom_cover_status", None) == "approved"
        and getattr(channel, "custom_cover_url", None)
    ):
        og_image = f"{base}{channel.custom_cover_url}"
    else:
        # 프리셋 자산 확장자 자동 폴백: jpg 있으면 jpg, 없으면 svg
        # (사장님이 AI 이미지를 jpg로 업로드해둘 경우 대비)
        jpg_path = ROOT_DIR / "assets" / "lab-cover" / f"{cover_n}.jpg"
        ext = "jpg" if jpg_path.exists() else "svg"
        og_image = f"{base}/assets/lab-cover/{cover_n}.{ext}"
    og_url = f"{base}{canonical_path}"
    og_title = f"{display_name} · 케빈샘AI코딩학원"

    # HTML escape — 사용자 입력이 OG meta·title 속성/본문에 직접 들어가므로 XSS 방지
    og_title_safe = _html_escape(og_title, quote=True)
    intro_safe = _html_escape(intro, quote=True)
    display_name_safe = _html_escape(display_name, quote=True)
    og_image_safe = _html_escape(og_image, quote=True)
    og_url_safe = _html_escape(og_url, quote=True)

    # 초기 데이터 (frontend hydration용)
    import json as _json
    # 공개 페이지 대문: 승인된 커스텀 대문만 노출, 아니면 None (프런트가 프리셋 색/이미지)
    pub_custom_cover = (
        channel.custom_cover_url
        if (getattr(channel, "custom_cover_status", None) == "approved"
            and getattr(channel, "custom_cover_url", None))
        else None
    )
    initial_data = {
        "display_name": display_name,
        "intro_text": channel.intro_text,
        "cover_preset": channel.cover_preset,
        "avatar_character": channel.avatar_character,
        "character_id": character_id,          # 게임에서 고른 캐릭터(1~9) — 아바타용
        "custom_cover_url": pub_custom_cover,
        "grade_band": grade_to_band(owner.grade) if owner else None,
        "joined_year": owner.created_at.year if owner and owner.created_at else None,
        "view_count": channel.view_count,
        "slug": channel.channel_slug,
    }
    # JSON in <script> — </script> 탈출 + HTML 특수문자 방지
    initial_json = (
        _json.dumps(initial_data, ensure_ascii=False)
        .replace("<", "\\u003C")
        .replace(">", "\\u003E")
        .replace("&", "\\u0026")
        .replace(" ", "\\u2028")
        .replace(" ", "\\u2029")
    )

    # 폰이면 밝은 모바일 공개 페이지, 그 외(PC·SNS 크롤러)면 기존 PC 페이지
    template_path = _LAB_PUBLIC_PATH
    if request is not None and _is_mobile_ua(request):
        _mobile_public = ROOT_DIR / "prototype-mobile-v2" / "lab-public.html"
        if _mobile_public.exists():
            template_path = _mobile_public

    if not template_path.exists():
        # 템플릿 파일이 아직 없을 때 임시 안내 (OG 메타는 유지)
        return HTMLResponse(
            f"<!doctype html><meta charset='utf-8'>"
            f"<title>{og_title_safe}</title>"
            f"<meta property='og:title' content='{og_title_safe}'>"
            f"<meta property='og:description' content='{intro_safe}'>"
            f"<meta property='og:image' content='{og_image_safe}'>"
            f"<meta property='og:url' content='{og_url_safe}'>"
            f"<h1>{display_name_safe}</h1><p>{intro_safe}</p>"
            f"<p style='color:#888'>(공개 페이지 디자인 준비 중)</p>",
            status_code=200,
        )

    html = template_path.read_text(encoding="utf-8")
    html = (
        html.replace("{{OG_TITLE}}", og_title_safe)
        .replace("{{OG_DESC}}", intro_safe)
        .replace("{{OG_IMAGE}}", og_image_safe)
        .replace("{{OG_URL}}", og_url_safe)
        .replace("{{INITIAL_DATA_JSON}}", initial_json)
    )
    return HTMLResponse(html, status_code=200)


@app.get("/lab/u/{user_id}")
def lab_public_by_user(user_id: int, request: Request) -> HTMLResponse:
    """슬러그 미설정자 폴백. 본명 노출 없이 채널 정보만."""
    db = SessionLocal()
    try:
        channel = db.get(StudentLabChannel, user_id)
        owner = db.get(User, user_id) if channel else None
        prof = db.get(StudentGameProfile, user_id) if channel else None
        resp = _render_lab_public(
            channel, owner, canonical_path=f"/lab/u/{user_id}",
            request=request,
            character_id=prof.character_id if prof else None,
        )
        set_ref_cookie(request, resp, request.query_params.get("ref"))
        return resp
    finally:
        db.close()


@app.get("/lab/{slug}")
def lab_public_by_slug(slug: str, request: Request) -> HTMLResponse:
    """슬러그 기반 공개 페이지."""
    # 정적 페이지 충돌 회피 (`/lab.html`은 별도 라우트로 처리됨)
    if slug in _RESERVED_LAB_PATHS:
        return HTMLResponse("<h1>404</h1>", status_code=404)

    raw = slug.strip().lower()
    # @접두사 허용 (lab/@nick 형태)
    if raw.startswith("@"):
        raw = raw[1:]

    from app.schemas.lab import SLUG_PATTERN
    if not SLUG_PATTERN.match(raw):
        return HTMLResponse("<h1>404</h1>", status_code=404)

    db = SessionLocal()
    try:
        channel = db.execute(
            select(StudentLabChannel).where(StudentLabChannel.channel_slug == raw)
        ).scalar_one_or_none()
        owner = db.get(User, channel.user_id) if channel else None
        prof = db.get(StudentGameProfile, channel.user_id) if channel else None
        resp = _render_lab_public(
            channel, owner, canonical_path=f"/lab/{raw}",
            request=request,
            character_id=prof.character_id if prof else None,
        )
        set_ref_cookie(request, resp, request.query_params.get("ref"))
        return resp
    finally:
        db.close()


# 404 핸들러 (선택)
@app.exception_handler(404)
async def not_found(_, __):
    return JSONResponse({"detail": "Not Found"}, status_code=404)
