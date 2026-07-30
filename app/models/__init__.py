"""모든 SQLAlchemy 모델을 여기서 import — alembic이 Base.metadata로 인식.

unified 공유 테이블(users 등)은 game alembic이 자동으로 건드리지 않도록
alembic/env.py의 include_object 필터에서 제외함.
"""
from app.core.db import Base  # noqa: F401

# unified 공유 모델 (읽기·인증용 — 마이그레이션 관리 X)
# Center는 User.center_id FK 해소를 위한 stub. 반드시 User보다 먼저 import.
from app.models.center import Center  # noqa: F401
from app.models.user import User, UserRole  # noqa: F401
from app.models.textbook import Textbook  # noqa: F401
from app.models.help_request import HelpRequest  # noqa: F401  (unified 공유 — 마이그레이션 X)

# 게임 사이트 신규 모델 (마이그레이션 관리 O)
from app.models.game import (  # noqa: F401
    StudentGameProfile,
    StudentGameMissionPlan,
    StudentGameDailyQuest,
    StudentGameReportWord,
    StudentGameSessionActualTime,
    GameNotice,
    GameNoticeView,
)
from app.models.lab import StudentLabChannel  # noqa: F401
from app.models.wallet import StudentGamePointLog, MaterialLedger  # noqa: F401
from app.models.work import (  # noqa: F401
    StudentGameWorkSubmission,
    StudentGameWorkReview,
    WORK_STATUSES,
)
from app.models.plaza_engagement import (  # noqa: F401
    StudentGameWorkLike,
    StudentGameWorkView,
    StudentGameWorkReport,
    StudentGameWorkFeedback,
    StudentGameWorkReaction,
    WORK_FEEDBACK_KINDS,
    WORK_REACTION_KINDS,
    WORK_REPORT_REASON_CODES,
    WORK_REPORT_STATUSES,
)
from app.models.future_stack import StudentGameFutureStackRun  # noqa: F401
from app.models.cashmarket import (  # noqa: F401
    StudentGameCashLog,
    GameMarketItem,
    StudentGamePurchase,
    StudentGameInventory,
)
from app.models.feedback import (  # noqa: F401
    StudentGameFeedback,
    FEEDBACK_KINDS,
    FEEDBACK_STATUSES,
)
from app.models.material_request import (  # noqa: F401
    StudentGameMaterialRequest,
    StudentGameMaterialRequestFile,
    MATERIAL_REQUEST_STATUSES,
)
from app.models.notification import (  # noqa: F401
    StudentGameNotification,
    NOTIFICATION_KINDS,
)
from app.models.plaza_rank import StudentGamePlazaRank  # noqa: F401
from app.models.point_rule import StudentGamePointRule  # noqa: F401
from app.models.companion import StudentGameCompanion  # noqa: F401
from app.models.explore import (  # noqa: F401
    StudentGameExploreJourney,
    StudentGameExploreUnit,
    StudentGameExploreResponse,
)
