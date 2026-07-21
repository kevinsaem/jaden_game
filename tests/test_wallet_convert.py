"""P → W 캐시 전환 엔드포인트 테스트.

로컬 PostgreSQL(kevinsaem@5432)에 임시 학생을 만들어 실제 트랜잭션으로 검증.
테스트 종료 시 생성한 로그·유저를 모두 삭제한다.
"""
from __future__ import annotations

import os

os.environ.setdefault(
    "DATABASE_URL", "postgresql+psycopg2://kevin@localhost:5432/kevinsaem"
)

from concurrent.futures import ThreadPoolExecutor

import pytest
from fastapi.testclient import TestClient

from app.core.db import SessionLocal
from app.core.dependencies import get_current_student, get_current_user
from app.core.point_rules import label_for
from app.main import app
from app.models.cashmarket import StudentGameCashLog
from app.models.user import User
from app.models.wallet import StudentGamePointLog


class _FakeStudent:
    """라우터가 쓰는 .id 만 제공 — 세션 분리 문제 회피."""

    def __init__(self, uid: int) -> None:
        self.id = uid


@pytest.fixture()
def student_id():
    db = SessionLocal()
    user = User(name="테스트_캐시전환", primary_role="student", is_active=True)
    db.add(user)
    db.commit()
    uid = user.id
    fake = _FakeStudent(uid)
    app.dependency_overrides[get_current_student] = lambda: fake
    app.dependency_overrides[get_current_user] = lambda: fake
    yield uid
    app.dependency_overrides.clear()
    db.query(StudentGameCashLog).filter_by(user_id=uid).delete()
    db.query(StudentGamePointLog).filter_by(user_id=uid).delete()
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


def test_cash_endpoint_initial(client, student_id):
    r = client.get("/api/wallet/cash")
    assert r.status_code == 200
    d = r.json()
    assert d["balance_w"] == 0
    assert d["balance_p"] == 0
    assert d["rate_p_to_w"] == 10
    assert d["daily_convert_limit_w"] == 100  # 평생 0P → seed 티어 한도
    assert d["today_converted_w"] == 0
    assert d["items"] == []


def test_convert_success(client, student_id):
    _seed_p(student_id, 500)
    r = client.post("/api/wallet/convert", json={"amount_p": 100})
    assert r.status_code == 201
    d = r.json()
    assert d["converted_p"] == 100
    assert d["received_w"] == 10
    assert d["balance_p"] == 400
    assert d["balance_w"] == 10
    assert d["today_converted_w"] == 10

    # 로그 2건(P 차감·W 적립) + 포인트 내역 한글 라벨 확인
    db = SessionLocal()
    plog = (
        db.query(StudentGamePointLog)
        .filter_by(user_id=student_id, activity_key="cash_convert")
        .one()
    )
    assert plog.delta_p == -100
    assert label_for(db, "cash_convert") == "캐시 전환 (P→W)"
    wlog = db.query(StudentGameCashLog).filter_by(user_id=student_id).one()
    assert wlog.kind == "convert" and wlog.delta_w == 10
    db.close()


def test_convert_rejects_non_multiple(client, student_id):
    _seed_p(student_id, 500)
    r = client.post("/api/wallet/convert", json={"amount_p": 15})
    assert r.status_code == 400
    assert "10P 단위" in r.json()["detail"]


def test_convert_rejects_insufficient_balance(client, student_id):
    _seed_p(student_id, 50)
    r = client.post("/api/wallet/convert", json={"amount_p": 100})
    assert r.status_code == 409
    assert "부족" in r.json()["detail"]


def test_convert_rejects_over_daily_limit(client, student_id):
    _seed_p(student_id, 400)  # 평생 400P → 브론즈 티어(한도 100W) 유지
    # 티어 한도 100W 중 95W 를 이미 오늘 전환한 상태로 만든다
    db = SessionLocal()
    db.add(StudentGameCashLog(
        user_id=student_id, kind="convert", delta_w=95, note="테스트 선전환",
    ))
    db.commit()
    db.close()
    r = client.post("/api/wallet/convert", json={"amount_p": 100})
    assert r.status_code == 429
    assert "한도" in r.json()["detail"]


def test_convert_double_click_race(client, student_id):
    """잔액 100P 로 동시에 100P 전환 2건 → 정확히 1건만 성공해야 한다."""
    _seed_p(student_id, 100)

    def _convert():
        return client.post("/api/wallet/convert", json={"amount_p": 100})

    with ThreadPoolExecutor(max_workers=2) as ex:
        results = list(ex.map(lambda _: _convert(), range(2)))

    codes = sorted(r.status_code for r in results)
    assert codes == [201, 409], f"동시 전환 이중 처리: {codes}"

    final = client.get("/api/wallet/cash").json()
    assert final["balance_p"] == 0
    assert final["balance_w"] == 10
