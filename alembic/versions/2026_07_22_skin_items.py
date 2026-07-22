"""신규 공용 스킨 상품 2종 INSERT — skin_aurora_mint / skin_solar_gold

로비 3D 캐릭터 오라 스킨(전 캐릭터 공용, 배타 장착). game_market_item 에만 추가.

★ 데이터만 추가. 스키마 변경 없음. code 기준 ON CONFLICT DO NOTHING (멱등).
  market_seeds.py 시드와 동일 2종 — DB↔시드 불일치 방지.

Revision ID: d9e0f1a2
Revises: c8d9e0f1
Create Date: 2026-07-22 22:00:00+09:00
"""
from __future__ import annotations

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op


revision: str = "d9e0f1a2"
down_revision: Union[str, None] = "c8d9e0f1"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


# (code, title, description, emoji, price_w, sort_order, meta-json)
_NEW_SKINS = [
    (
        "skin_aurora_mint",
        "🌌 오로라 민트 스킨",
        "모든 캐릭터 — 발사대 위 오로라 민트 오라 (영구 보유)",
        "🌌", 300, 11,
        '{"skin_target": "all", "color_hex": "#3FE0B8"}',
    ),
    (
        "skin_solar_gold",
        "☀️ 솔라 골드 스킨",
        "모든 캐릭터 — 태양빛 골드 오라 (영구 보유)",
        "☀️", 400, 12,
        '{"skin_target": "all", "color_hex": "#F4C430"}',
    ),
]


def _has_table(name: str) -> bool:
    bind = op.get_bind()
    insp = sa.inspect(bind)
    return name in insp.get_table_names()


def upgrade() -> None:
    if not _has_table("game_market_item"):
        return
    for code, title, desc, emoji, price_w, sort_order, meta_json in _NEW_SKINS:
        op.execute(
            sa.text(
                "INSERT INTO game_market_item "
                "(code, category, title, description, image_emoji, price_w, "
                " stock_total, stock_left, is_active, sort_order, delivery_kind, meta) "
                "VALUES (:code, 'digital', :title, :desc, :emoji, :price_w, "
                " NULL, NULL, true, :sort, 'instant', CAST(:m AS jsonb)) "
                "ON CONFLICT (code) DO NOTHING"
            ).bindparams(
                code=code, title=title, desc=desc, emoji=emoji,
                price_w=price_w, sort=sort_order, m=meta_json,
            )
        )


def downgrade() -> None:
    # 학생이 이미 구매(인벤토리 보유)한 스킨은 FK(RESTRICT) 로 삭제 불가 —
    # 구매 이력 없는 스킨 상품만 안전 삭제. 데이터 손실 방지.
    if not _has_table("game_market_item"):
        return
    op.execute(
        sa.text(
            "DELETE FROM game_market_item mi "
            "WHERE mi.code IN ('skin_aurora_mint', 'skin_solar_gold') "
            "  AND NOT EXISTS ("
            "     SELECT 1 FROM student_game_purchase p WHERE p.item_id = mi.id"
            "  ) "
            "  AND NOT EXISTS ("
            "     SELECT 1 FROM student_game_inventory i WHERE i.item_id = mi.id"
            "  )"
        )
    )
