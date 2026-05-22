"""로컬 DB 부트스트랩 — Windows/Mac 로컬 개발용.

실서비스는 unified가 users/centers를 미리 만들지만, 로컬에서는 그게 없으므로
SQLAlchemy 모델 metadata로 한 번에 만들고 alembic은 head로 stamp만 한다.

실행:
    .venv\\Scripts\\python.exe scripts\\bootstrap_local_db.py
"""
from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from sqlalchemy import Column, DateTime, Integer, String, Table, func, text

from app.core.db import Base, engine
import app.models  # noqa: F401  Base.metadata 채우기


# centers — unified가 운영에서 만드는 테이블. 로컬에서는 더미로 만들어
# users.center_id FK가 해소되도록 한다.
Table(
    "centers",
    Base.metadata,
    Column("id", Integer, primary_key=True),
    Column("name", String(100), nullable=True),
    Column("created_at", DateTime(timezone=True), server_default=func.now()),
    extend_existing=True,
)


def main() -> None:
    print(f"[bootstrap] target: {engine.url}")

    Base.metadata.create_all(engine)
    print("[bootstrap] all model tables OK")

    from alembic.config import Config
    from alembic import command

    cfg = Config(str(Path(__file__).resolve().parents[1] / "alembic.ini"))
    command.stamp(cfg, "head")
    print("[bootstrap] alembic stamp head OK")


if __name__ == "__main__":
    main()
