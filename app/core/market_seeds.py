"""마켓 시드 아이템 — 사장님 결정 9종 (2026-06-22).

`code`를 기준으로 멱등 upsert. 운영 중 가격·재고만 바꾸고 싶으면 admin에서 따로 처리.
"""
from __future__ import annotations

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models.cashmarket import GameMarketItem


# (code, category, title, description, emoji, price_w, delivery_kind, stock_total, sort, meta)
SEED_ITEMS: list[dict] = [
    # 🎨 디지털 (5종) — 즉시 지급, 영구 보존
    {
        "code": "skin_nova_violet", "category": "digital",
        "title": "🪐 NOVA 보라 스킨", "description": "NOVA 캐릭터 보라 컬러 변형 — 영구 보유",
        "image_emoji": "🪐", "price_w": 200, "delivery_kind": "instant",
        "stock_total": None, "sort_order": 10,
        "meta": {"skin_target": "nova", "color_hex": "#B19BFF"},
    },
    {
        "code": "cockpit_neon_cyan", "category": "digital",
        "title": "💠 콕핏 네온 시안", "description": "도그파이트 콕핏 라이트 시안 네온 — 출격이 더 멋있게",
        "image_emoji": "💠", "price_w": 150, "delivery_kind": "instant",
        "stock_total": None, "sort_order": 20,
        "meta": {"cockpit_tint": "#3FD7C9"},
    },
    {
        "code": "frame_gold", "category": "digital",
        "title": "🏆 골드 프로필 프레임", "description": "연구실 프로필에 골드 빛 프레임 — 한눈에 콜렉터",
        "image_emoji": "🏆", "price_w": 100, "delivery_kind": "instant",
        "stock_total": None, "sort_order": 30,
        "meta": {"frame": "gold"},
    },
    {
        "code": "trail_rainbow", "category": "digital",
        "title": "🌈 무지개 트레일", "description": "FUTURE STACK 비행 트레일이 무지개로 — 화려한 출격",
        "image_emoji": "🌈", "price_w": 250, "delivery_kind": "instant",
        "stock_total": None, "sort_order": 40,
        "meta": {"trail": "rainbow"},
    },
    {
        "code": "badge_pioneer", "category": "digital",
        "title": "🏅 개척자 뱃지", "description": "베타 기간 한정 — 초기 학생 인증 뱃지",
        "image_emoji": "🏅", "price_w": 80, "delivery_kind": "instant",
        "stock_total": 100, "sort_order": 5,   # 한정 100개, 정렬 앞쪽
        "meta": {"badge": "pioneer"},
    },
    # ✨ 전 캐릭터 공용 오라 스킨 (2종, 2026-07-22) — 배타 장착
    {
        "code": "skin_aurora_mint", "category": "digital",
        "title": "🌌 오로라 민트 스킨",
        "description": "모든 캐릭터 — 발사대 위 오로라 민트 오라 (영구 보유)",
        "image_emoji": "🌌", "price_w": 300, "delivery_kind": "instant",
        "stock_total": None, "sort_order": 11,
        "meta": {"skin_target": "all", "color_hex": "#3FE0B8"},
    },
    {
        "code": "skin_solar_gold", "category": "digital",
        "title": "☀️ 솔라 골드 스킨",
        "description": "모든 캐릭터 — 태양빛 골드 오라 (영구 보유)",
        "image_emoji": "☀️", "price_w": 400, "delivery_kind": "instant",
        "stock_total": None, "sort_order": 12,
        "meta": {"skin_target": "all", "color_hex": "#F4C430"},
    },

    # 🎮 게임 부스터 (2종) — 소비형
    {
        "code": "boost_autolock", "category": "booster",
        "title": "🎯 Auto-Lock 1회권",
        "description": "FUTURE STACK 다음 한 판 — 락온 보조 ON (AI 분대 격추 ↑)",
        "image_emoji": "🎯", "price_w": 50, "delivery_kind": "consumable",
        "stock_total": None, "sort_order": 110,
        "meta": {"booster_kind": "autolock", "duration_runs": 1},
    },
    {
        "code": "boost_double_coin", "category": "booster",
        "title": "💰 Double Coin (1웨이브)",
        "description": "FUTURE STACK 다음 한 판 — CASH 분대 보상 ×2",
        "image_emoji": "💰", "price_w": 80, "delivery_kind": "consumable",
        "stock_total": None, "sort_order": 120,
        "meta": {"booster_kind": "double_cash", "duration_runs": 1},
    },

    # 🎟 학원 리워드 (2종) — 사장님 승인 후 학원 카운터 수령
    {
        "code": "reward_sticker_pack", "category": "reward",
        "title": "🎴 케빈샘 학원 스티커 팩",
        "description": "학원 오리지널 스티커 5장 묶음 — 학원 카운터에서 6자리 코드로 수령",
        "image_emoji": "🎴", "price_w": 300, "delivery_kind": "manual_approve",
        "stock_total": 50, "sort_order": 210,
        "meta": {"physical": True},
    },
    {
        "code": "reward_mentor_30m", "category": "reward",
        "title": "🤝 1:1 멘토링 30분 추가권",
        "description": "수업 외 1:1 멘토링 30분 추가 — 학원 카운터에서 6자리 코드 제시",
        "image_emoji": "🤝", "price_w": 1000, "delivery_kind": "manual_approve",
        "stock_total": 20, "sort_order": 220,
        "meta": {"physical": False, "service_kind": "mentor_30m"},
    },
]


def seed_market_items(db: Session) -> dict:
    """code 기준 멱등 upsert. 신규는 INSERT, 기존은 그대로 두고 stock_left만 보강.

    (가격·설명 변경은 자동으로 안 함 — admin에서 명시적으로 바꿔야 함.)
    """
    inserted, existed = 0, 0
    for it in SEED_ITEMS:
        row = db.execute(
            select(GameMarketItem).where(GameMarketItem.code == it["code"])
        ).scalar_one_or_none()
        if row is not None:
            existed += 1
            # stock_left 비어 있으면 stock_total로 초기화 (마이그레이션 보정)
            if it["stock_total"] is not None and row.stock_left is None:
                row.stock_left = it["stock_total"]
            continue
        obj = GameMarketItem(
            code=it["code"],
            category=it["category"],
            title=it["title"],
            description=it["description"],
            image_emoji=it["image_emoji"],
            price_w=it["price_w"],
            stock_total=it["stock_total"],
            stock_left=it["stock_total"],
            sort_order=it["sort_order"],
            delivery_kind=it["delivery_kind"],
            is_active=True,
            meta=it.get("meta"),
        )
        db.add(obj)
        inserted += 1
    db.commit()
    return {"inserted": inserted, "existed": existed}
