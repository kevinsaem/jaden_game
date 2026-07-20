"""캐시(W) + 마켓 + 구매 + 가방 — 4 모델."""
from __future__ import annotations

from datetime import datetime
from typing import Optional, Any

from sqlalchemy import (
    BigInteger, Boolean, DateTime, ForeignKey, Integer, String, func,
    UniqueConstraint,
)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from app.core.db import Base


# ── W 적립·사용 로그 ──────────────────────────────────────

class StudentGameCashLog(Base):
    __tablename__ = "student_game_cash_log"

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    user_id: Mapped[int] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True,
    )
    kind: Mapped[str] = mapped_column(
        String(20), nullable=False,
        comment="convert | purchase | refund | bonus",
    )
    delta_w: Mapped[int] = mapped_column(Integer, nullable=False)
    ref_purchase_id: Mapped[Optional[int]] = mapped_column(BigInteger, nullable=True)
    note: Mapped[Optional[str]] = mapped_column(String(160), nullable=True)
    occurred_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(),
        nullable=False, index=True,
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False,
    )


# ── 마켓 상품 마스터 ──────────────────────────────────────

class GameMarketItem(Base):
    __tablename__ = "game_market_item"

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    code: Mapped[str] = mapped_column(String(60), nullable=False, unique=True)
    category: Mapped[str] = mapped_column(
        String(20), nullable=False,
        comment="digital | reward | booster",
    )
    title: Mapped[str] = mapped_column(String(120), nullable=False)
    description: Mapped[Optional[str]] = mapped_column(String(400), nullable=True)
    image_emoji: Mapped[Optional[str]] = mapped_column(String(8), nullable=True)
    image_url: Mapped[Optional[str]] = mapped_column(String(400), nullable=True)
    price_w: Mapped[int] = mapped_column(Integer, nullable=False)
    stock_total: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)
    stock_left: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)
    season_start: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
    season_end: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False, server_default="true")
    sort_order: Mapped[int] = mapped_column(Integer, nullable=False, server_default="100")
    delivery_kind: Mapped[str] = mapped_column(
        String(20), nullable=False,
        comment="instant | manual_approve | consumable",
    )
    meta: Mapped[Optional[dict[str, Any]]] = mapped_column(JSONB, nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False,
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(),
        onupdate=func.now(), nullable=False,
    )


# ── 구매 ──────────────────────────────────────────────────

class StudentGamePurchase(Base):
    __tablename__ = "student_game_purchase"

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    user_id: Mapped[int] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), nullable=False,
    )
    item_id: Mapped[int] = mapped_column(
        ForeignKey("game_market_item.id", ondelete="RESTRICT"), nullable=False,
    )
    price_w_paid: Mapped[int] = mapped_column(Integer, nullable=False)
    status: Mapped[str] = mapped_column(
        String(20), nullable=False, server_default="approved",
        comment="approved | pending | delivered | refunded",
    )
    pickup_code: Mapped[Optional[str]] = mapped_column(String(6), nullable=True)
    approved_by: Mapped[Optional[int]] = mapped_column(BigInteger, nullable=True)
    approved_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
    delivered_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
    note: Mapped[Optional[str]] = mapped_column(String(300), nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(),
        nullable=False, index=True,
    )


# ── 인벤토리 (학생 보유) ────────────────────────────────

class StudentGameInventory(Base):
    __tablename__ = "student_game_inventory"

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    user_id: Mapped[int] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), nullable=False,
    )
    item_id: Mapped[int] = mapped_column(
        ForeignKey("game_market_item.id", ondelete="RESTRICT"), nullable=False,
    )
    qty: Mapped[int] = mapped_column(Integer, nullable=False, server_default="1")
    is_equipped: Mapped[bool] = mapped_column(Boolean, nullable=False, server_default="false")
    acquired_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False,
    )

    __table_args__ = (
        UniqueConstraint("user_id", "item_id", name="uq_sgi_user_item"),
    )
