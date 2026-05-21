"""FastAPI 진입점.

로컬 개발: uvicorn app.main:app --reload --port 8000
실서비스: gunicorn -k uvicorn.workers.UvicornWorker app.main:app --bind 0.0.0.0:8000
"""
from __future__ import annotations

from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles

from app.core.config import get_settings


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


# ---------- 라우터 등록 (실제 API는 다음 단계) ----------
# from app.routers import auth, characters, missions
# app.include_router(auth.router,       prefix="/api/auth",       tags=["auth"])
# app.include_router(characters.router, prefix="/api/characters", tags=["characters"])
# app.include_router(missions.router,   prefix="/api/missions",   tags=["missions"])


# ---------- 정적 파일 서빙 (개발 편의 — prod에서는 nginx가 직접 서빙 권장) ----------
# /assets/* → ./assets
app.mount("/assets", StaticFiles(directory=str(ROOT_DIR / "assets")), name="assets")


# index/lobby/mission HTML — 루트와 직접 경로 둘 다 받음
@app.get("/")
def root() -> FileResponse:
    return FileResponse(str(ROOT_DIR / "index.html"))


@app.get("/lobby.html")
def lobby() -> FileResponse:
    return FileResponse(str(ROOT_DIR / "lobby.html"))


@app.get("/mission.html")
def mission() -> FileResponse:
    return FileResponse(str(ROOT_DIR / "mission.html"))


@app.get("/index.html")
def index() -> FileResponse:
    return FileResponse(str(ROOT_DIR / "index.html"))


# 404 핸들러 (선택)
@app.exception_handler(404)
async def not_found(_, __):
    return JSONResponse({"detail": "Not Found"}, status_code=404)
