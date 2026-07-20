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
    Numeric,
    SmallInteger,
    String,
    Text,
    UniqueConstraint,
    func,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from sqlalchemy.orm import relationship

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


class GameNotice(Base):
    """게임 사이트 공지사항 — admin 사이트나 직접 SQL로 관리."""
    __tablename__ = "game_notices"

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    title: Mapped[str] = mapped_column(Text, nullable=False, comment="한 줄 공지 (lobby NOTICES 카드)")
    body: Mapped[Optional[str]] = mapped_column(Text, comment="상세 내용 (필요 시)")
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, comment="비활성화 시 lobby에 안 보임")
    pinned: Mapped[bool] = mapped_column(Boolean, default=False, comment="상단 고정")
    starts_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), comment="노출 시작",
    )
    ends_at: Mapped[Optional[datetime]] = mapped_column(
        DateTime(timezone=True), comment="노출 종료 (NULL=무기한)",
    )
    created_by: Mapped[Optional[int]] = mapped_column(
        Integer, ForeignKey("users.id"), comment="작성자 user_id",
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now()
    )

    def __repr__(self) -> str:
        return f"<GameNotice id={self.id} pinned={self.pinned} active={self.is_active}>"


class StudentGameMissionLog(Base):
    """미션 등록 로그 — MISSION DOGFIGHT 게임 종료 시 일괄 저장.
    한 세션에서 격추한 모든 카드를 1행씩 기록.
    """
    __tablename__ = "student_game_mission_log"

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    user_id: Mapped[int] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), index=True
    )
    # NULL = 자유연습. FK class_sessions(id)는 DB 마이그레이션에만 정의 (공유 테이블이라 ORM 모델 없음)
    session_id: Mapped[Optional[int]] = mapped_column(
        Integer, nullable=True,
    )
    mission_kind: Mapped[str] = mapped_column(
        String(20),
        comment="activity | textbook | plaza | auto",
    )
    mission_ref: Mapped[str] = mapped_column(
        String(80),
        comment="activity:py-basic | textbook:155 | plaza:7 | auto:research-note",
    )
    minutes: Mapped[Optional[int]] = mapped_column(SmallInteger)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )

    __table_args__ = (
        CheckConstraint(
            "mission_kind IN ('activity','textbook','plaza','auto')",
            name="ck_sgml_kind",
        ),
    )

    def __repr__(self) -> str:
        return f"<StudentGameMissionLog user={self.user_id} ref={self.mission_ref}>"


class StudentGameSessionStats(Base):
    """게임 세션별 통계 — 명중률·콤보·세션 시간 (Q4=b)."""
    __tablename__ = "student_game_session_stats"

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    user_id: Mapped[int] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), index=True
    )
    # NULL = 자유연습. FK는 DB 마이그레이션에서만 (class_sessions ORM 모델 없음)
    session_id: Mapped[Optional[int]] = mapped_column(
        Integer, nullable=True,
    )
    mode: Mapped[str] = mapped_column(
        String(10), comment="regular | free",
    )
    total_shots: Mapped[int] = mapped_column(Integer, default=0)
    hits: Mapped[int] = mapped_column(Integer, default=0)
    accuracy: Mapped[Optional[float]] = mapped_column(
        Numeric(5, 2), comment="hits/total_shots × 100, 클라이언트 계산값"
    )
    max_combo: Mapped[int] = mapped_column(Integer, default=0)
    duration_sec: Mapped[Optional[int]] = mapped_column(Integer)
    played_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )

    __table_args__ = (
        CheckConstraint(
            "mode IN ('regular','free')", name="ck_sgss_mode",
        ),
    )

    def __repr__(self) -> str:
        return f"<StudentGameSessionStats user={self.user_id} mode={self.mode} acc={self.accuracy}>"


class StudentGameMissionReport(Base):
    """오늘의 리포트 — 학생당 하루, 수업 회차(session)별 1건.
    하루에 N개의 수업이 있으면 회차마다 리포트가 1건씩 존재한다.
    REPORT DOGFIGHT 게임에서 격추한 단어를 AI가 조합해 본문 작성.
    """
    __tablename__ = "student_game_mission_report"

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    user_id: Mapped[int] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), index=True
    )
    # FK는 DB만 (class_sessions 공유 테이블)
    session_id: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)
    report_date: Mapped[date] = mapped_column(Date, index=True)
    shot_words: Mapped[list[str]] = mapped_column(
        ARRAY(String), default=list, server_default="{}",
        comment="격추한 단어 목록 (감정·상황·키워드)",
    )
    ai_draft: Mapped[Optional[str]] = mapped_column(
        Text, comment="AI 첫 초안 (수정 전 보존)"
    )
    body: Mapped[Optional[str]] = mapped_column(
        Text, comment="학생 최종 수정본"
    )
    reward_claimed: Mapped[bool] = mapped_column(Boolean, default=False)
    ai_calls_today: Mapped[int] = mapped_column(
        SmallInteger, default=0,
        comment="오늘 ai-draft 호출 누적 (일일 3회 제한)",
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now()
    )

    __table_args__ = (
        # 회차(session_id)별 1건 — 하루 N회 수업 지원.
        # session_id가 NULL인 레거시 행은 Postgres 기본 NULL 비교 규칙상
        # 유니크 제약에 걸리지 않으며, 앱 로직이 최초 1행만 재사용한다.
        UniqueConstraint(
            "user_id", "report_date", "session_id",
            name="uq_sgmr_user_date_session",
        ),
    )

    def __repr__(self) -> str:
        return f"<StudentGameMissionReport user={self.user_id} date={self.report_date}>"


class StudentGameMissionReportItem(Base):
    """미션별 리포트 1개씩 — REPORT DOGFIGHT를 미션마다 진행."""
    __tablename__ = "student_game_mission_report_item"

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    report_id: Mapped[int] = mapped_column(
        BigInteger,
        ForeignKey("student_game_mission_report.id", ondelete="CASCADE"),
        index=True,
    )
    mission_ref: Mapped[str] = mapped_column(
        String(80),
        comment="activity:py-basic | textbook:155 | plaza:7",
    )
    mission_name: Mapped[Optional[str]] = mapped_column(String(120))
    mission_cat: Mapped[Optional[str]] = mapped_column(String(20))
    shot_words: Mapped[list[str]] = mapped_column(
        ARRAY(String), default=list, server_default="{}",
    )
    ai_draft: Mapped[Optional[str]] = mapped_column(Text)
    body: Mapped[Optional[str]] = mapped_column(Text)
    image_urls: Mapped[list[str]] = mapped_column(
        ARRAY(String), default=list, server_default="{}",
        comment="첨부 이미지 URL들 (/uploads/report-images/{uid}/...)",
    )
    ai_calls: Mapped[int] = mapped_column(
        SmallInteger, default=0,
        comment="이 미션 ai-draft 호출 누적 (미션당 3회 제한)",
    )
    seq: Mapped[int] = mapped_column(
        SmallInteger, default=0, comment="오늘 진행 순서 (0,1,2,...)"
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now()
    )

    __table_args__ = (
        UniqueConstraint("report_id", "mission_ref", name="uq_sgmri_report_mission"),
    )

    def __repr__(self) -> str:
        return f"<StudentGameMissionReportItem report={self.report_id} ref={self.mission_ref}>"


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


class StudentGameReportWord(Base):
    """학생이 리포트에서 직접 추가한 단어 — 다음 리포트에서도 재사용.

    user_id + kind(emotion|situation|keyword) + word 유니크.
    """
    __tablename__ = "student_game_report_word"

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    user_id: Mapped[int] = mapped_column(
        BigInteger, ForeignKey("users.id", ondelete="CASCADE"), index=True
    )
    kind: Mapped[str] = mapped_column(
        String(20),
        comment="emotion | situation | keyword",
    )
    word: Mapped[str] = mapped_column(String(40))
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )

    __table_args__ = (
        UniqueConstraint("user_id", "kind", "word", name="uq_sgrw_user_kind_word"),
        CheckConstraint(
            "kind IN ('emotion','situation','keyword')",
            name="ck_sgrw_kind",
        ),
    )

    def __repr__(self) -> str:
        return f"<StudentGameReportWord user={self.user_id} kind={self.kind} word={self.word!r}>"


class GameNoticeView(Base):
    """공지 조회 기록 — 학생별 공지 조회 이력 (누가·언제·몇 번)."""
    __tablename__ = "game_notice_views"

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    notice_id: Mapped[int] = mapped_column(
        Integer, nullable=False,
        comment="notices.id (공유 테이블이라 FK 안 둠)",
    )
    user_id: Mapped[int] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), nullable=False,
    )
    first_viewed_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False,
    )
    last_viewed_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False,
    )
    view_count: Mapped[int] = mapped_column(
        Integer, server_default="1", nullable=False,
    )

    __table_args__ = (
        UniqueConstraint("notice_id", "user_id", name="uq_game_notice_views_notice_user"),
    )

    def __repr__(self) -> str:
        return f"<GameNoticeView notice={self.notice_id} user={self.user_id} count={self.view_count}>"


class StudentGameSessionActualTime(Base):
    """학생의 실제 수업 시작·종료 시각 기록.

    - actual_start_at: 학생이 미션 만들기(dogfight) 게임 시작 시각 (최초 진입 1회만)
    - actual_end_at:   학생이 5분 리포트 제출 완료 시각 (최신값으로 업데이트)
    - 자유연습/세션 미배정도 기록 (session_id=NULL). 키는 user_id + session_date.
    """
    __tablename__ = "student_game_session_actual_time"

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    user_id: Mapped[int] = mapped_column(
        BigInteger, ForeignKey("users.id", ondelete="CASCADE"), index=True
    )
    # 자유연습은 NULL — class_sessions 매핑 없음
    session_id: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)
    session_date: Mapped[date] = mapped_column(Date, nullable=False)
    actual_start_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )
    actual_end_at: Mapped[Optional[datetime]] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now()
    )

    __table_args__ = (
        UniqueConstraint("user_id", "session_date", name="uq_sgsat_user_date"),
    )

    def __repr__(self) -> str:
        return (
            f"<StudentGameSessionActualTime user={self.user_id} date={self.session_date} "
            f"start={self.actual_start_at} end={self.actual_end_at}>"
        )
