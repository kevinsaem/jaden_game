"""SQLAlchemy 엔진·세션. 모든 라우터는 get_db()로 세션 주입."""
from __future__ import annotations

from collections.abc import Generator

from sqlalchemy import create_engine
from sqlalchemy.orm import DeclarativeBase, Session, sessionmaker

from app.core.config import get_settings


_settings = get_settings()

engine = create_engine(
    _settings.sqlalchemy_url,
    pool_pre_ping=True,      # 죽은 연결 자동 재시도
    pool_recycle=1800,       # 30분마다 연결 재활용
    echo=_settings.app_debug and not _settings.is_prod,
)

SessionLocal = sessionmaker(bind=engine, autoflush=False, autocommit=False)


class Base(DeclarativeBase):
    """모든 모델의 부모. 게임용 테이블은 game_* 접두사로 통일."""
    pass


def get_db() -> Generator[Session, None, None]:
    """FastAPI 의존성. 요청당 세션 1개, 끝나면 close."""
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()
