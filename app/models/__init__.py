"""모든 SQLAlchemy 모델을 여기서 import — alembic이 인식하도록.

다음 단계(사장님 students 테이블 구조 확인 후) 추가:
    from app.models.student import Student
    from app.models.wallet import GameWallet
    from app.models.mission import GameMissionPlan, GameMissionLog
    from app.models.quest import GameDailyQuest
"""
from app.core.db import Base  # noqa: F401
