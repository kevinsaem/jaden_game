"""메이커 광장 주간 순위 스냅샷 — 매주 월요일 갱신.

주간 '요즘 화제성'(최근 7일 받은 응원) 기준으로 작품 순위를 한 번 확정해 저장.
- 광장 '이번 주의 메이커' 메인 = 이 스냅샷 상위 N개
- 순위 변동 알림 = 이번 주 스냅샷 vs 지난 주 스냅샷 비교

배경 cron 없이, 그 주 첫 접속자가 계산해 저장하는 lazy 패턴(주간 보너스와 동일).
새 테이블 접두사 `student_game_*`. 기존 공유 테이블 무수정.
"""
from __future__ import annotations

from datetime import date, datetime

from sqlalchemy import (
    BigInteger,
    Date,
    DateTime,
    ForeignKey,
    Integer,
    UniqueConstraint,
    func,
)
from sqlalchemy.orm import Mapped, mapped_column

from app.core.db import Base


class StudentGamePlazaRank(Base):
    """주(period_start=월요일)별 작품 순위 1행. rank 1 = 그 주 1위."""
    __tablename__ = "student_game_plaza_rank"

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    period_start: Mapped[date] = mapped_column(
        Date, index=True, nullable=False,
        comment="그 주의 시작(월요일) — 주 단위 스냅샷 키",
    )
    work_id: Mapped[int] = mapped_column(
        ForeignKey("student_game_work_submission.id", ondelete="CASCADE"),
        nullable=False,
    )
    user_id: Mapped[int] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), index=True, nullable=False,
    )
    rank: Mapped[int] = mapped_column(
        Integer, nullable=False, comment="1-based 순위 (그 주 화제성 기준)",
    )
    score: Mapped[int] = mapped_column(
        Integer, nullable=False, comment="그 주 받은 응원 수 (실측)",
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False,
    )

    __table_args__ = (
        UniqueConstraint("period_start", "work_id", name="uq_sgpr_period_work"),
    )

    def __repr__(self) -> str:
        return f"<StudentGamePlazaRank {self.period_start} #{self.rank} work={self.work_id}>"
