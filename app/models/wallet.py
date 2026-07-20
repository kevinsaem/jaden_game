"""지갑(Wallet) — 활동 포인트(P) 적립·사용 로그.

기존 booking/admin 공유 테이블 무수정. 새 테이블 접두사 `student_game_*`.

재료비(C)는 unified.users.material_balance를 그대로 노출 — 충전·차감 상세 내역은
ASP 코드 받은 후 Phase 2에서 연동. 수익(W)은 정책 미정 — 일단 0.
"""
from __future__ import annotations

from datetime import datetime
from typing import Optional

from sqlalchemy import (
    BigInteger,
    CheckConstraint,
    DateTime,
    ForeignKey,
    Integer,
    String,
    Text,
    func,
)
from sqlalchemy.orm import Mapped, mapped_column

from app.core.db import Base


class StudentGamePointLog(Base):
    """학생별 활동 포인트(P) 적립·사용 로그 — 1행=1건.

    적립 트리거 자체는 Phase 3에서 활동별로 wire-up. 이 테이블은 표시·집계용.
    """
    __tablename__ = "student_game_point_log"

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    user_id: Mapped[int] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), index=True, nullable=False,
    )
    activity_key: Mapped[str] = mapped_column(
        String(40), nullable=False,
        comment="POINT_RULES key — daily_login | mission_complete | note_write | ...",
    )
    delta_p: Mapped[int] = mapped_column(
        Integer, nullable=False,
        comment="증감(양수=적립, 음수=사용)",
    )
    note: Mapped[Optional[str]] = mapped_column(
        String(120), nullable=True, comment="자유 메모",
    )
    occurred_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(),
        index=True, nullable=False,
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False,
    )

    def __repr__(self) -> str:
        return (
            f"<StudentGamePointLog user={self.user_id} "
            f"key={self.activity_key} delta={self.delta_p}>"
        )


class MaterialLedger(Base):
    """학생 재료비(C) 충전·차감 통합 거래 로그.

    ASP `ek_Meterial`(충전) + `ek_board`(완료된 사용, mstate=2) → 한 테이블 통합.
    잔액 = SUM(charge) - SUM(spend). `users.material_balance`와 대조 검증.

    booking/admin과 게임 사이트가 공유. 향후 booking/admin이 새 충전·차감 시
    이 테이블에 row를 INSERT.
    """
    __tablename__ = "material_ledger"

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    student_id: Mapped[int] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True,
    )
    direction: Mapped[str] = mapped_column(
        String(8), nullable=False,
        comment="charge=충전, spend=사용",
    )
    amount: Mapped[int] = mapped_column(
        Integer, nullable=False,
        comment="원 단위, 양수",
    )
    title: Mapped[Optional[str]] = mapped_column(String(120), nullable=True)
    detail: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    ref_request_id: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)
    occurred_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False,
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False,
    )
    created_by: Mapped[Optional[int]] = mapped_column(
        ForeignKey("users.id"), nullable=True,
    )

    __table_args__ = (
        CheckConstraint(
            "direction IN ('charge','spend')",
            name="ck_material_ledger_direction",
        ),
        CheckConstraint(
            "amount >= 0",
            name="ck_material_ledger_amount_nonneg",
        ),
    )

    def __repr__(self) -> str:
        return (
            f"<MaterialLedger student={self.student_id} "
            f"{self.direction} {self.amount}>"
        )
