"""모든 SQLAlchemy 모델을 여기서 import — alembic이 Base.metadata로 인식.

unified 공유 테이블(users 등)은 game alembic이 자동으로 건드리지 않도록
alembic/env.py의 include_object 필터에서 제외함.
"""
from app.core.db import Base  # noqa: F401

# unified 공유 모델 (읽기·인증용 — 마이그레이션 관리 X)
from app.models.user import User, UserRole  # noqa: F401

# 게임 사이트 신규 모델 (마이그레이션 관리 O)
from app.models.game import (  # noqa: F401
    StudentGameProfile,
    StudentGameMissionPlan,
    StudentGameDailyQuest,
)
