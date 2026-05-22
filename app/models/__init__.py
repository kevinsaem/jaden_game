"""모든 SQLAlchemy 모델을 여기서 import — alembic이 Base.metadata로 인식.

unified 공유 테이블(users 등)은 game alembic이 자동으로 건드리지 않도록
alembic/env.py의 include_object 필터에서 제외함.
"""
from sqlalchemy import Column, DateTime, Integer, String, Table, func

from app.core.db import Base  # noqa: F401

# unified 공유 테이블 stub — User.center_id FK 해석용.
# 실제 운영(unified)에서 만들고 관리하며, 게임 사이트는 FK 참조만 한다.
# 게임 alembic의 include_object가 이 테이블을 마이그레이션에서 제외하므로 prod 영향 없음.
Table(
    "centers",
    Base.metadata,
    Column("id", Integer, primary_key=True),
    Column("name", String(100), nullable=True),
    Column("created_at", DateTime(timezone=True), server_default=func.now()),
    extend_existing=True,
)

# unified 공유 모델 (읽기·인증용 — 마이그레이션 관리 X)
from app.models.user import User, UserRole  # noqa: F401, E402

# 게임 사이트 신규 모델 (마이그레이션 관리 O)
from app.models.game import (  # noqa: F401, E402
    StudentGameProfile,
    StudentGameMissionPlan,
    StudentGameDailyQuest,
)
