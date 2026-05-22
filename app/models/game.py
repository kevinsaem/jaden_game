"""게임 사이트 전용 신규 모델 — student_game_* 접두사로 unified와 충돌 회피.

이 파일의 모델만 game 프로젝트가 직접 마이그레이션 관리. unified 테이블(users, point_transactions 등)은
이 파일에서 건드리지 않음 (FK 참조만).
"""
from __future__ import annotations

from datetime import date, datetime
from typing import Optional

from sqlalchemy import (
    ARRAY,
    BigInteger,
    Boolean,
    CheckConstraint,
    Date,
    DateTime,
    ForeignKey,
    Integer,
    SmallInteger,
    String,
    UniqueConstraint,
    func,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.db import Base


class StudentGameProfile(Base):
    """학생당 1:1 게임 메타데이터 (캐릭터 선택·스킨·게임 가입일)."""
    __tablename__ = "student_game_profile"

    user_id: Mapped[int] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), primary_key=True
    )
    character_id: Mapped[int] = mapped_column(
        SmallInteger,
        comment="1=MINA 2=NOVA 3=LUNA 4=CODE 5=RAY 6=FIN 7=BLAZE 8=ACY 9=MOMO",
    )
    starter_skin: Mapped[Optional[str]] = mapped_column(String(40))
    onboarded_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )
    last_played_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True))
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now()
    )

    __table_args__ = (
        CheckConstraint(
            "character_id BETWEEN 1 AND 9", name="ck_sgp_character_id_range"
        ),
    )

    def __repr__(self) -> str:
        return f"<StudentGameProfile user_id={self.user_id} char={self.character_id}>"


class StudentGameMissionPlan(Base):
    """오늘의 미션 계획 — 학생당 하루 1개."""
    __tablename__ = "student_game_mission_plan"

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    user_id: Mapped[int] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), index=True
    )
    plan_date: Mapped[date] = mapped_column(Date, index=True)
    total_min: Mapped[int] = mapped_column(SmallInteger, comment="90 | 150")
    alloc_py: Mapped[int] = mapped_column(SmallInteger, default=0)
    alloc_ty: Mapped[int] = mapped_column(SmallInteger, default=0)
    alloc_rb: Mapped[int] = mapped_column(SmallInteger, default=0)
    picked_tiles: Mapped[list[str]] = mapped_column(
        ARRAY(String),
        default=list,
        server_default="{}",
        comment="['mine','build','train',...]",
    )
    seat_no: Mapped[Optional[int]] = mapped_column(SmallInteger)
    status: Mapped[str] = mapped_column(
        String(20), default="planned",
        comment="planned | entered | completed | cancelled",
    )
    entered_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True))
    completed_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True))
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now()
    )

    __table_args__ = (
        UniqueConstraint("user_id", "plan_date", name="uq_sgmp_user_date"),
        CheckConstraint("total_min IN (90, 150)", name="ck_sgmp_total_min"),
    )

    def __repr__(self) -> str:
        return f"<StudentGameMissionPlan user={self.user_id} date={self.plan_date} status={self.status}>"


class StudentGameDailyQuest(Base):
    """일일 퀘스트 진행 상태 — 보상 수령 시 unified.point_transactions에 적립."""
    __tablename__ = "student_game_daily_quest"

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    user_id: Mapped[int] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), index=True
    )
    quest_date: Mapped[date] = mapped_column(Date)
    quest_key: Mapped[str] = mapped_column(
        String(40),
        comment="login | pick_mission | help_friend | quiz | streak_keep | ...",
    )
    done: Mapped[bool] = mapped_column(Boolean, default=False)
    reward_p: Mapped[int] = mapped_column(Integer)
    claimed_at: Mapped[Optional[datetime]] = mapped_column(
        DateTime(timezone=True), comment="NULL = 보상 미수령"
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )

    __table_args__ = (
        UniqueConstraint(
            "user_id", "quest_date", "quest_key", name="uq_sgdq_user_date_key"
        ),
    )

    def __repr__(self) -> str:
        return f"<StudentGameDailyQuest user={self.user_id} key={self.quest_key} done={self.done}>"
