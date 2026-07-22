"""마켓 라우터 — 아이템 목록·구매·인벤토리.

- GET  /api/market/items             — 카테고리별 상품 목록 + 핫딜
- GET  /api/market/items/{id}        — 단건 상세
- POST /api/market/purchase          — 구매 (W 차감 + 인벤토리 INSERT + 로그)
- GET  /api/market/inventory         — 내 가방
- POST /api/market/inventory/{id}/equip  — 디지털 장착 토글
- POST /api/market/inventory/{id}/use    — 부스터 1개 소비
"""
from __future__ import annotations

import secrets
from datetime import date, datetime
from typing import Any, Literal, Optional

from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel, Field
from sqlalchemy import func, select, text as sql_text
from sqlalchemy.orm import Session

from app.core.db import get_db
from app.core.dependencies import get_current_student
from app.models.cashmarket import (
    GameMarketItem,
    StudentGameCashLog,
    StudentGameInventory,
    StudentGamePurchase,
)
from app.models.user import User


router = APIRouter()


# ── 스키마 ──────────────────────────────────────────────

Category = Literal["digital", "reward", "booster", "all"]
DeliveryKind = Literal["instant", "manual_approve", "consumable"]


class MarketItemBrief(BaseModel):
    id: int
    code: str
    category: str
    title: str
    description: Optional[str] = None
    image_emoji: Optional[str] = None
    image_url: Optional[str] = None
    price_w: int
    effective_price_w: int        # 핫딜 할인 적용 후
    is_hot_deal: bool = False
    discount_pct: int = 0
    stock_left: Optional[int] = None
    is_limited: bool = False      # stock_total is not None
    season_end: Optional[datetime] = None
    delivery_kind: str
    sold_out: bool = False
    owned: bool = False           # 디지털이면 이미 보유 중인지


class MarketListResponse(BaseModel):
    items: list[MarketItemBrief]
    balance_w: int                # 학생이 카드별 구매 가능 여부 즉시 판단
    hot_deal_id: Optional[int] = None
    hot_deal_discount_pct: int = 0


class PurchaseRequest(BaseModel):
    item_id: int


class PurchaseResponse(BaseModel):
    purchase_id: int
    item_code: str
    item_title: str
    paid_w: int
    balance_w: int
    delivery_kind: str
    pickup_code: Optional[str] = None
    status: str
    inventory_id: int


class InventoryItem(BaseModel):
    id: int
    item_id: int
    code: str
    category: str
    title: str
    image_emoji: Optional[str] = None
    delivery_kind: str
    qty: int
    is_equipped: bool
    acquired_at: datetime
    pickup_code: Optional[str] = None      # 가장 최근 manual_approve 구매의 코드
    purchase_status: Optional[str] = None  # 가장 최근 manual_approve 구매 상태
    meta: Optional[dict[str, Any]] = None  # 상품 meta (skin_target·color_hex 등) — 스킨 판별용


class InventoryResponse(BaseModel):
    items: list[InventoryItem]


# ── 헬퍼 ───────────────────────────────────────────────

def _cash_balance(db: Session, user_id: int) -> int:
    val = db.execute(
        select(func.coalesce(func.sum(StudentGameCashLog.delta_w), 0))
        .where(StudentGameCashLog.user_id == user_id)
    ).scalar_one() or 0
    return int(val)


def _hot_deal_item_id(db: Session) -> Optional[int]:
    """오늘의 핫딜 — 활성 아이템 중 id를 날짜 시드로 해시해 1개 선택. 매일 자정 자동 회전."""
    rows = db.execute(
        select(GameMarketItem.id).where(
            GameMarketItem.is_active == True,    # noqa: E712
            GameMarketItem.delivery_kind != "manual_approve",  # 실물은 핫딜 제외
        ).order_by(GameMarketItem.id)
    ).scalars().all()
    if not rows:
        return None
    today = date.today()
    seed = today.year * 10000 + today.month * 100 + today.day
    return int(rows[seed % len(rows)])


HOT_DEAL_DISCOUNT_PCT = 30


def _effective_price(item: GameMarketItem, hot_deal_id: Optional[int]) -> int:
    if hot_deal_id is not None and item.id == hot_deal_id:
        return max(1, int(item.price_w * (100 - HOT_DEAL_DISCOUNT_PCT) / 100))
    return int(item.price_w)


def _delivery_behavior_map(db: Session) -> dict[str, str]:
    """지급방식 key → 게임 동작(instant|manual_approve|consumable).

    admin(booking)이 관리하는 game_market_delivery_kind 테이블 기반 (2026-07-16).
    테이블이 없거나 key 미등록이면 key 자신을 동작으로 간주 — 기본 3종 하위호환.
    """
    # SAVEPOINT로 감싼다 — 테이블이 없는 환경(로컬 등)에서 SELECT가 실패해도
    # 바깥 트랜잭션이 aborted 상태로 오염되지 않도록. (prod엔 테이블 존재 → 정상)
    try:
        with db.begin_nested():
            rows = db.execute(sql_text(
                "SELECT key, behavior FROM game_market_delivery_kind"
            )).all()
        return {r[0]: r[1] for r in rows}
    except Exception:
        return {}


def _bhv(bmap: dict[str, str], kind: str) -> str:
    """지급방식 → 동작. 미등록 key 는 그대로 (instant/manual_approve/consumable)."""
    return bmap.get(kind, kind)


def _owned_digital_ids(db: Session, user_id: int) -> set[int]:
    bmap = _delivery_behavior_map(db)
    instant_keys = {k for k, v in bmap.items() if v == "instant"} | {"instant"}
    rows = db.execute(
        select(StudentGameInventory.item_id, GameMarketItem.delivery_kind)
        .join(GameMarketItem, GameMarketItem.id == StudentGameInventory.item_id)
        .where(
            StudentGameInventory.user_id == user_id,
            GameMarketItem.delivery_kind.in_(instant_keys),
            StudentGameInventory.qty > 0,
        )
    ).all()
    return {r[0] for r in rows}


def _is_skin(item: GameMarketItem) -> bool:
    """스킨 상품 판별 — meta 에 skin_target 키가 있으면 스킨.

    스킨은 캐릭터 오라를 바꾸는 배타(한 번에 하나만 장착) 아이템이다.
    """
    return bool(item.meta and item.meta.get("skin_target"))


def _generate_pickup_code() -> str:
    """6자리 영숫자 픽업 코드 (사람이 읽기 쉽게 1·0·I·O 제외)."""
    alphabet = "23456789ABCDEFGHJKLMNPQRSTUVWXYZ"
    return "".join(secrets.choice(alphabet) for _ in range(6))


# ── 엔드포인트 ──────────────────────────────────────────

@router.get("/items", response_model=MarketListResponse)
def list_items(
    category: Category = "all",
    db: Session = Depends(get_db),
    student: User = Depends(get_current_student),
) -> MarketListResponse:
    """카테고리별 상품 목록. 핫딜·재고·보유 여부 함께 노출."""
    stmt = select(GameMarketItem).where(GameMarketItem.is_active == True)  # noqa: E712
    if category != "all":
        stmt = stmt.where(GameMarketItem.category == category)
    stmt = stmt.order_by(GameMarketItem.sort_order, GameMarketItem.id)
    rows = db.execute(stmt).scalars().all()

    hot_id = _hot_deal_item_id(db)
    owned = _owned_digital_ids(db, student.id)
    bmap = _delivery_behavior_map(db)

    out: list[MarketItemBrief] = []
    for it in rows:
        eff = _effective_price(it, hot_id)
        sold_out = it.stock_left is not None and it.stock_left <= 0
        out.append(MarketItemBrief(
            id=it.id, code=it.code, category=it.category,
            title=it.title, description=it.description,
            image_emoji=it.image_emoji, image_url=it.image_url,
            price_w=it.price_w,
            effective_price_w=eff,
            is_hot_deal=(it.id == hot_id),
            discount_pct=HOT_DEAL_DISCOUNT_PCT if it.id == hot_id else 0,
            stock_left=it.stock_left,
            is_limited=(it.stock_total is not None),
            season_end=it.season_end,
            delivery_kind=_bhv(bmap, it.delivery_kind),
            sold_out=sold_out,
            owned=(it.id in owned),
        ))
    return MarketListResponse(
        items=out,
        balance_w=_cash_balance(db, student.id),
        hot_deal_id=hot_id,
        hot_deal_discount_pct=HOT_DEAL_DISCOUNT_PCT if hot_id else 0,
    )


@router.post("/purchase", response_model=PurchaseResponse, status_code=status.HTTP_201_CREATED)
def purchase_item(
    payload: PurchaseRequest,
    db: Session = Depends(get_db),
    student: User = Depends(get_current_student),
) -> PurchaseResponse:
    """구매:
    - W 잔액 ≥ 가격 (핫딜 할인 적용)
    - 재고 > 0 (한정판)
    - 디지털(instant) 중복 구매 차단
    - manual_approve: pickup_code 6자리 생성, status=pending
    - consumable: 같은 item 이미 보유면 qty +=1
    """
    item = db.get(GameMarketItem, payload.item_id)
    if item is None or not item.is_active:
        raise HTTPException(status_code=404, detail="아이템을 찾을 수 없어요")
    if item.stock_left is not None and item.stock_left <= 0:
        raise HTTPException(status_code=410, detail="품절된 아이템이에요")

    hot_id = _hot_deal_item_id(db)
    price = _effective_price(item, hot_id)

    bal = _cash_balance(db, student.id)
    if bal < price:
        raise HTTPException(
            status_code=409,
            detail=f"캐시가 부족해요 — 현재 {bal}W, 필요 {price}W",
        )

    _behavior = _bhv(_delivery_behavior_map(db), item.delivery_kind)

    # 디지털 중복 차단
    if _behavior == "instant":
        existing_inv = db.execute(
            select(StudentGameInventory).where(
                StudentGameInventory.user_id == student.id,
                StudentGameInventory.item_id == item.id,
            )
        ).scalar_one_or_none()
        if existing_inv is not None and existing_inv.qty > 0:
            raise HTTPException(
                status_code=409, detail="이미 보유 중인 디지털 아이템이에요",
            )

    # ── W 차감 ──
    db.add(StudentGameCashLog(
        user_id=student.id, kind="purchase", delta_w=-price,
        note=f"구매: {item.title}",
    ))

    # ── 재고 감소 ──
    if item.stock_left is not None:
        item.stock_left = max(0, item.stock_left - 1)

    # ── 구매 + 인벤토리 ──
    pickup_code: Optional[str] = None
    purchase_status = "approved"
    if _behavior == "manual_approve":
        pickup_code = _generate_pickup_code()
        purchase_status = "pending"  # 사장님 카운터 확인 후 delivered

    purchase = StudentGamePurchase(
        user_id=student.id, item_id=item.id, price_w_paid=price,
        status=purchase_status,
        pickup_code=pickup_code,
        note=f"하트딜 적용 ({HOT_DEAL_DISCOUNT_PCT}%)" if item.id == hot_id else None,
    )
    db.add(purchase)
    db.flush()  # purchase.id 확보

    # ref_purchase_id 연결
    db.execute(
        # 마지막 cash_log 에 ref 채우기 — 같은 트랜잭션 안 마지막 행
        StudentGameCashLog.__table__.update()
        .where(StudentGameCashLog.id == (
            select(func.max(StudentGameCashLog.id))
            .where(StudentGameCashLog.user_id == student.id)
            .scalar_subquery()
        ))
        .values(ref_purchase_id=purchase.id)
    )

    # 인벤토리 — instant/consumable 모두 본인 가방에 추가
    inv = db.execute(
        select(StudentGameInventory).where(
            StudentGameInventory.user_id == student.id,
            StudentGameInventory.item_id == item.id,
        )
    ).scalar_one_or_none()
    if inv is None:
        inv = StudentGameInventory(
            user_id=student.id, item_id=item.id, qty=1, is_equipped=False,
        )
        db.add(inv)
        db.flush()
    else:
        inv.qty += 1
    db.commit()

    return PurchaseResponse(
        purchase_id=purchase.id,
        item_code=item.code,
        item_title=item.title,
        paid_w=price,
        balance_w=_cash_balance(db, student.id),
        delivery_kind=_behavior,
        pickup_code=pickup_code,
        status=purchase_status,
        inventory_id=inv.id,
    )


@router.get("/inventory", response_model=InventoryResponse)
def get_inventory(
    db: Session = Depends(get_db),
    student: User = Depends(get_current_student),
) -> InventoryResponse:
    """내 가방 — 보유 중인 아이템 (qty > 0). manual_approve는 가장 최근 구매의 pickup_code 함께."""
    invs = db.execute(
        select(StudentGameInventory, GameMarketItem)
        .join(GameMarketItem, GameMarketItem.id == StudentGameInventory.item_id)
        .where(
            StudentGameInventory.user_id == student.id,
            StudentGameInventory.qty > 0,
        )
        .order_by(StudentGameInventory.acquired_at.desc())
    ).all()

    # 각 item 별 가장 최근 manual_approve 구매 lookup
    item_ids = [i.item_id for i, _ in invs]
    pickup_map: dict[int, tuple[str, str]] = {}
    if item_ids:
        rows = db.execute(
            select(StudentGamePurchase)
            .where(
                StudentGamePurchase.user_id == student.id,
                StudentGamePurchase.item_id.in_(item_ids),
                StudentGamePurchase.pickup_code.isnot(None),
            )
            .order_by(StudentGamePurchase.created_at.desc())
        ).scalars().all()
        for p in rows:
            if p.item_id not in pickup_map and p.status != "delivered":
                pickup_map[p.item_id] = (p.pickup_code or "", p.status)

    bmap = _delivery_behavior_map(db)
    out = []
    for inv, item in invs:
        pc, ps = pickup_map.get(item.id, (None, None))
        out.append(InventoryItem(
            id=inv.id, item_id=item.id, code=item.code, category=item.category,
            title=item.title, image_emoji=item.image_emoji,
            delivery_kind=_bhv(bmap, item.delivery_kind),
            qty=inv.qty, is_equipped=inv.is_equipped,
            acquired_at=inv.acquired_at,
            pickup_code=pc, purchase_status=ps,
            meta=item.meta,
        ))
    return InventoryResponse(items=out)


@router.post("/inventory/{inv_id}/equip", response_model=InventoryItem)
def equip_inventory(
    inv_id: int,
    db: Session = Depends(get_db),
    student: User = Depends(get_current_student),
) -> InventoryItem:
    """디지털(instant) 아이템 장착 토글.

    스킨(meta.skin_target 보유)은 배타 장착 — 켜면 같은 학생의 다른 스킨은 전부 해제.
    (캐릭터 오라는 한 번에 하나만 표시되므로. 스킨 외 디지털은 종전대로 단순 토글.)
    """
    inv = db.get(StudentGameInventory, inv_id)
    if inv is None or inv.user_id != student.id:
        raise HTTPException(status_code=404, detail="가방 아이템을 찾을 수 없어요")
    item = db.get(GameMarketItem, inv.item_id)
    if item is None:
        raise HTTPException(status_code=404, detail="아이템 정보를 찾을 수 없어요")
    _behavior = _bhv(_delivery_behavior_map(db), item.delivery_kind)
    if _behavior != "instant":
        raise HTTPException(status_code=409, detail="이 아이템은 장착할 수 없어요")

    turning_on = not inv.is_equipped
    # 스킨을 켜는 경우: 같은 학생의 다른 스킨 인벤토리 행을 전부 해제 (배타 장착)
    if turning_on and _is_skin(item):
        other_skins = db.execute(
            select(StudentGameInventory)
            .join(GameMarketItem, GameMarketItem.id == StudentGameInventory.item_id)
            .where(
                StudentGameInventory.user_id == student.id,
                StudentGameInventory.id != inv.id,
                StudentGameInventory.is_equipped == True,   # noqa: E712
                GameMarketItem.meta["skin_target"].isnot(None),
            )
        ).scalars().all()
        for other in other_skins:
            other.is_equipped = False

    inv.is_equipped = turning_on
    db.commit()
    return InventoryItem(
        id=inv.id, item_id=item.id, code=item.code, category=item.category,
        title=item.title, image_emoji=item.image_emoji,
        delivery_kind=_behavior,
        qty=inv.qty, is_equipped=inv.is_equipped,
        acquired_at=inv.acquired_at,
        meta=item.meta,
    )


@router.post("/inventory/{inv_id}/use", response_model=InventoryItem)
def use_inventory(
    inv_id: int,
    db: Session = Depends(get_db),
    student: User = Depends(get_current_student),
) -> InventoryItem:
    """부스터(consumable) 1개 소비. 실제 효과 적용은 게임 측 — 여기서는 qty 차감만."""
    inv = db.get(StudentGameInventory, inv_id)
    if inv is None or inv.user_id != student.id:
        raise HTTPException(status_code=404, detail="가방 아이템을 찾을 수 없어요")
    item = db.get(GameMarketItem, inv.item_id)
    if item is None:
        raise HTTPException(status_code=404, detail="아이템 정보를 찾을 수 없어요")
    _behavior = _bhv(_delivery_behavior_map(db), item.delivery_kind)
    if _behavior != "consumable":
        raise HTTPException(status_code=409, detail="소비 가능한 아이템이 아니에요")
    if inv.qty <= 0:
        raise HTTPException(status_code=409, detail="더 이상 남아있지 않아요")
    inv.qty -= 1
    db.commit()
    return InventoryItem(
        id=inv.id, item_id=item.id, code=item.code, category=item.category,
        title=item.title, image_emoji=item.image_emoji,
        delivery_kind=_behavior,
        qty=inv.qty, is_equipped=inv.is_equipped,
        acquired_at=inv.acquired_at,
        meta=item.meta,
    )
