"""스킨 장착(배타) + 로비 equipped_skin + 티어 응답 테스트.

로컬 PostgreSQL(kevin@5432/kevinsaem)에 임시 학생·테스트 상품을 만들어 실제
트랜잭션으로 검증. 테스트 종료 시 생성한 인벤토리·구매·상품·유저를 모두 삭제한다.

시드(market_seeds) 의존 없이 code에 test_ 접두사로 직접 상품 INSERT 후 삭제.
"""
from __future__ import annotations

import os

os.environ.setdefault(
    "DATABASE_URL", "postgresql+psycopg2://kevin@localhost:5432/kevinsaem"
)

import pytest
from fastapi.testclient import TestClient

from app.core.db import SessionLocal
from app.core.dependencies import get_current_student, get_current_user
from app.main import app
from app.models.cashmarket import (
    GameMarketItem,
    StudentGameInventory,
    StudentGamePurchase,
)
from app.models.wallet import StudentGamePointLog
from app.models.user import User


class _FakeStudent:
    """로비·마켓 라우터가 읽는 속성만 제공 — 세션 분리 문제 회피."""

    def __init__(self, user: User) -> None:
        self.id = user.id
        self.name = user.name
        self.nickname = user.nickname
        self.grade = user.grade
        self.center_id = user.center_id
        self.material_balance = user.material_balance


@pytest.fixture()
def ctx():
    """임시 학생 + 테스트 상품(스킨 A/B, 일반 디지털) 생성. 종료 시 전량 삭제."""
    db = SessionLocal()
    user = User(name="테스트_스킨장착", primary_role="student", is_active=True)
    db.add(user)
    db.commit()
    uid = user.id

    # 테스트 상품 3종 (test_ 접두사) — 시드 무관
    skin_a = GameMarketItem(
        code="test_skin_a", category="digital", title="테스트 스킨 A",
        price_w=100, delivery_kind="instant", is_active=True, sort_order=900,
        meta={"skin_target": "all", "color_hex": "#111111"},
    )
    skin_b = GameMarketItem(
        code="test_skin_b", category="digital", title="테스트 스킨 B",
        price_w=100, delivery_kind="instant", is_active=True, sort_order=901,
        meta={"skin_target": "all", "color_hex": "#222222"},
    )
    plain = GameMarketItem(
        code="test_plain_digital", category="digital", title="테스트 프레임",
        price_w=100, delivery_kind="instant", is_active=True, sort_order=902,
        meta={"frame": "gold"},   # skin_target 없음 → 스킨 아님
    )
    db.add_all([skin_a, skin_b, plain])
    db.commit()

    # 세 상품 모두 학생 가방에 보유(미장착 상태)
    inv_a = StudentGameInventory(user_id=uid, item_id=skin_a.id, qty=1, is_equipped=False)
    inv_b = StudentGameInventory(user_id=uid, item_id=skin_b.id, qty=1, is_equipped=False)
    inv_p = StudentGameInventory(user_id=uid, item_id=plain.id, qty=1, is_equipped=False)
    db.add_all([inv_a, inv_b, inv_p])
    db.commit()

    data = {
        "uid": uid,
        "skin_a_id": skin_a.id, "skin_b_id": skin_b.id, "plain_id": plain.id,
        "inv_a": inv_a.id, "inv_b": inv_b.id, "inv_p": inv_p.id,
        "color_a": "#111111", "color_b": "#222222",
    }

    fake = _FakeStudent(user)
    app.dependency_overrides[get_current_student] = lambda: fake
    app.dependency_overrides[get_current_user] = lambda: fake

    yield data

    app.dependency_overrides.clear()
    # 정리 — 자식(인벤토리·구매·포인트) → 상품 → 유저 순
    db.query(StudentGameInventory).filter_by(user_id=uid).delete()
    db.query(StudentGamePurchase).filter_by(user_id=uid).delete()
    db.query(StudentGamePointLog).filter_by(user_id=uid).delete()
    db.query(GameMarketItem).filter(
        GameMarketItem.code.in_(["test_skin_a", "test_skin_b", "test_plain_digital"])
    ).delete(synchronize_session=False)
    db.query(User).filter_by(id=uid).delete()
    db.commit()
    db.close()


@pytest.fixture()
def client():
    return TestClient(app)


def _seed_p(uid: int, amount: int) -> None:
    db = SessionLocal()
    db.add(StudentGamePointLog(
        user_id=uid, activity_key="class_attend", delta_p=amount, note="테스트 지급",
    ))
    db.commit()
    db.close()


def _equip(client, inv_id: int):
    return client.post(f"/api/market/inventory/{inv_id}/equip")


# ── ① 스킨 equip ON → is_equipped=true + meta 포함 ─────────
def test_skin_equip_on_returns_meta(client, ctx):
    r = _equip(client, ctx["inv_a"])
    assert r.status_code == 200
    d = r.json()
    assert d["is_equipped"] is True
    assert d["meta"] is not None
    assert d["meta"]["skin_target"] == "all"
    assert d["meta"]["color_hex"] == ctx["color_a"]


# ── ② ★배타: 스킨A 장착 후 스킨B 장착 → A 자동 해제 ───────
def test_skin_equip_exclusive(client, ctx):
    r1 = _equip(client, ctx["inv_a"])
    assert r1.json()["is_equipped"] is True
    r2 = _equip(client, ctx["inv_b"])
    assert r2.json()["is_equipped"] is True

    # A는 이제 자동 해제되어 있어야 한다
    db = SessionLocal()
    inv_a = db.get(StudentGameInventory, ctx["inv_a"])
    inv_b = db.get(StudentGameInventory, ctx["inv_b"])
    assert inv_a.is_equipped is False, "스킨B 장착 시 스킨A가 자동 해제되지 않음"
    assert inv_b.is_equipped is True
    db.close()


# ── ③ 토글 OFF ────────────────────────────────────────────
def test_skin_toggle_off(client, ctx):
    assert _equip(client, ctx["inv_a"]).json()["is_equipped"] is True
    r = _equip(client, ctx["inv_a"])   # 두 번째 호출 = OFF
    assert r.json()["is_equipped"] is False


# ── ④ 일반 디지털 장착이 스킨 상태를 안 건드림 ─────────────
def test_plain_digital_does_not_unequip_skin(client, ctx):
    _equip(client, ctx["inv_a"])            # 스킨 A ON
    r = _equip(client, ctx["inv_p"])        # 일반 프레임 ON
    assert r.json()["is_equipped"] is True

    db = SessionLocal()
    inv_a = db.get(StudentGameInventory, ctx["inv_a"])
    assert inv_a.is_equipped is True, "일반 디지털 장착이 스킨을 해제함(버그)"
    db.close()


# ── ⑤ 로비 equipped_skin.color_hex 일치 ───────────────────
def test_lobby_equipped_skin_color(client, ctx):
    _equip(client, ctx["inv_b"])   # 스킨 B 장착
    r = client.get("/api/game/lobby")
    assert r.status_code == 200
    es = r.json()["equipped_skin"]
    assert es is not None
    assert es["code"] == "test_skin_b"
    assert es["color_hex"] == ctx["color_b"]
    assert es["skin_target"] == "all"


# ── ⑥ 미장착 시 equipped_skin None ────────────────────────
def test_lobby_no_equipped_skin_is_none(client, ctx):
    r = client.get("/api/game/lobby")
    assert r.status_code == 200
    assert r.json()["equipped_skin"] is None


# ── ⑦ P0 → tier seed · lifetime_p 0 ───────────────────────
def test_lobby_tier_seed_at_zero(client, ctx):
    r = client.get("/api/game/lobby")
    assert r.status_code == 200
    d = r.json()
    assert d["lifetime_p"] == 0
    assert d["tier"]["key"] == "seed"


# ── ⑧ +1500P → tier gold ─────────────────────────────────
def test_lobby_tier_gold_at_1500(client, ctx):
    _seed_p(ctx["uid"], 1500)
    r = client.get("/api/game/lobby")
    assert r.status_code == 200
    d = r.json()
    assert d["lifetime_p"] == 1500
    assert d["tier"]["key"] == "gold"


# ── ⑨ inventory 응답에 meta 노출 ──────────────────────────
def test_inventory_exposes_meta(client, ctx):
    _equip(client, ctx["inv_a"])   # 스킨 A 장착 (정렬 확인용)
    r = client.get("/api/market/inventory")
    assert r.status_code == 200
    items = {it["code"]: it for it in r.json()["items"]}
    assert items["test_skin_a"]["meta"]["skin_target"] == "all"
    assert items["test_skin_a"]["meta"]["color_hex"] == ctx["color_a"]
    # 일반 디지털은 meta 존재하되 skin_target 없음
    assert "skin_target" not in (items["test_plain_digital"]["meta"] or {})
