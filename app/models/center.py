"""Center stub 모델 — unified의 공유 테이블.

게임 프로젝트는 centers 테이블을 직접 다루지 않지만,
`users.center_id`의 ForeignKey("centers.id")를 SQLAlchemy가 해소하려면
같은 Base.metadata에 'centers'가 등록돼 있어야 한다.

unified `app/models/center.py` 풀 컬럼은 동기화하지 않는다 — 게임은 id만 알면 충분.
실제 컬럼 정의·마이그레이션은 unified 쪽에서 관리. (alembic env에서 include_object 필터로 game 마이그 대상 제외)
"""
from __future__ import annotations

from sqlalchemy.orm import Mapped, mapped_column

from app.core.db import Base


class Center(Base):
    __tablename__ = "centers"
    # 다른 컬럼들은 unified에서 관리 — 게임 프로젝트는 id만 인식하면 FK 해소 가능
    id: Mapped[int] = mapped_column(primary_key=True)
