"""캐시(W) + 마켓 — 4 테이블 신설.

- student_game_cash_log    — W 증감 로그 (convert/purchase/refund/bonus)
- game_market_item         — 마켓 상품 마스터 (admin 관리)
- student_game_purchase    — 구매 1행
- student_game_inventory   — 학생 보유 아이템
"""
from typing import Union
from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects.postgresql import JSONB


revision: str = "e8f3c5d2"
down_revision: Union[str, None] = "d7a2b4e9"
branch_labels = None
depends_on = None


def _has_table(name: str) -> bool:
    return sa.inspect(op.get_bind()).has_table(name)


def upgrade() -> None:
    # ─── 1) student_game_cash_log ─────────────────────
    if not _has_table("student_game_cash_log"):
        op.create_table(
            "student_game_cash_log",
            sa.Column("id", sa.BigInteger(), primary_key=True, autoincrement=True),
            sa.Column("user_id", sa.BigInteger(), nullable=False),
            sa.Column("kind", sa.String(20), nullable=False,
                      comment="convert | purchase | refund | bonus"),
            sa.Column("delta_w", sa.Integer(), nullable=False,
                      comment="증감(양수=적립, 음수=사용)"),
            sa.Column("ref_purchase_id", sa.BigInteger(), nullable=True),
            sa.Column("note", sa.String(160), nullable=True),
            sa.Column("occurred_at", sa.DateTime(timezone=True),
                      server_default=sa.func.now(), nullable=False, index=True),
            sa.Column("created_at", sa.DateTime(timezone=True),
                      server_default=sa.func.now(), nullable=False),
            sa.ForeignKeyConstraint(["user_id"], ["users.id"], ondelete="CASCADE"),
        )
        op.create_index("ix_sgcl_user_occurred",
                        "student_game_cash_log",
                        ["user_id", "occurred_at"])

    # ─── 2) game_market_item ─────────────────────────
    if not _has_table("game_market_item"):
        op.create_table(
            "game_market_item",
            sa.Column("id", sa.BigInteger(), primary_key=True, autoincrement=True),
            sa.Column("code", sa.String(60), nullable=False, unique=True,
                      comment="고유 코드 (예: skin_nova_violet)"),
            sa.Column("category", sa.String(20), nullable=False,
                      comment="digital | reward | booster"),
            sa.Column("title", sa.String(120), nullable=False),
            sa.Column("description", sa.String(400), nullable=True),
            sa.Column("image_emoji", sa.String(8), nullable=True,
                      comment="간단 표시용 (이미지 업로드 전)"),
            sa.Column("image_url", sa.String(400), nullable=True),
            sa.Column("price_w", sa.Integer(), nullable=False),
            sa.Column("stock_total", sa.Integer(), nullable=True,
                      comment="NULL=무제한, 0=품절"),
            sa.Column("stock_left", sa.Integer(), nullable=True),
            sa.Column("season_start", sa.DateTime(timezone=True), nullable=True),
            sa.Column("season_end", sa.DateTime(timezone=True), nullable=True),
            sa.Column("is_active", sa.Boolean(), nullable=False, server_default=sa.true()),
            sa.Column("sort_order", sa.Integer(), nullable=False, server_default="100"),
            sa.Column("delivery_kind", sa.String(20), nullable=False,
                      comment="instant | manual_approve | consumable"),
            sa.Column("meta", JSONB(), nullable=True),
            sa.Column("created_at", sa.DateTime(timezone=True),
                      server_default=sa.func.now(), nullable=False),
            sa.Column("updated_at", sa.DateTime(timezone=True),
                      server_default=sa.func.now(), nullable=False),
        )
        op.create_index("ix_gmi_category_active",
                        "game_market_item",
                        ["category", "is_active", "sort_order"])

    # ─── 3) student_game_purchase ─────────────────────
    if not _has_table("student_game_purchase"):
        op.create_table(
            "student_game_purchase",
            sa.Column("id", sa.BigInteger(), primary_key=True, autoincrement=True),
            sa.Column("user_id", sa.BigInteger(), nullable=False),
            sa.Column("item_id", sa.BigInteger(), nullable=False),
            sa.Column("price_w_paid", sa.Integer(), nullable=False),
            sa.Column("status", sa.String(20), nullable=False,
                      server_default="approved",
                      comment="approved | pending | delivered | refunded"),
            sa.Column("pickup_code", sa.String(6), nullable=True,
                      comment="실물 수령용 6자리 코드 (학원 카운터)"),
            sa.Column("approved_by", sa.BigInteger(), nullable=True),
            sa.Column("approved_at", sa.DateTime(timezone=True), nullable=True),
            sa.Column("delivered_at", sa.DateTime(timezone=True), nullable=True),
            sa.Column("note", sa.String(300), nullable=True),
            sa.Column("created_at", sa.DateTime(timezone=True),
                      server_default=sa.func.now(), nullable=False, index=True),
            sa.ForeignKeyConstraint(["user_id"], ["users.id"], ondelete="CASCADE"),
            sa.ForeignKeyConstraint(["item_id"], ["game_market_item.id"], ondelete="RESTRICT"),
        )
        op.create_index("ix_sgp_user_created",
                        "student_game_purchase",
                        ["user_id", "created_at"])

    # ─── 4) student_game_inventory ────────────────────
    if not _has_table("student_game_inventory"):
        op.create_table(
            "student_game_inventory",
            sa.Column("id", sa.BigInteger(), primary_key=True, autoincrement=True),
            sa.Column("user_id", sa.BigInteger(), nullable=False),
            sa.Column("item_id", sa.BigInteger(), nullable=False),
            sa.Column("qty", sa.Integer(), nullable=False, server_default="1",
                      comment="소비형 누적 개수. 0=다 씀"),
            sa.Column("is_equipped", sa.Boolean(), nullable=False, server_default=sa.false(),
                      comment="디지털 아이템 장착 상태"),
            sa.Column("acquired_at", sa.DateTime(timezone=True),
                      server_default=sa.func.now(), nullable=False),
            sa.ForeignKeyConstraint(["user_id"], ["users.id"], ondelete="CASCADE"),
            sa.ForeignKeyConstraint(["item_id"], ["game_market_item.id"], ondelete="RESTRICT"),
            sa.UniqueConstraint("user_id", "item_id", name="uq_sgi_user_item"),
        )


def downgrade() -> None:
    for t in ("student_game_inventory", "student_game_purchase",
              "game_market_item", "student_game_cash_log"):
        if _has_table(t):
            op.drop_table(t)
