"""지식 탐험 P0 테스트 — 수학 코드 검증 + 루프 API (AI 모킹)."""
from __future__ import annotations

import os

os.environ.setdefault(
    "DATABASE_URL", "postgresql+psycopg2://kevin@localhost:5432/kevinsaem"
)

import pytest
from fastapi.testclient import TestClient

from app.core import explore_ai
from app.core.db import SessionLocal
from app.core.dependencies import get_current_user
from app.core.explore_ai import safe_eval_arith, verify_items, _extract_json
from app.main import app
from app.models.explore import (
    StudentGameExploreJourney,
    StudentGameExploreResponse,
    StudentGameExploreUnit,
)
from app.models.user import User


# ── 순수 로직 테스트 ─────────────────────────────────────

def test_safe_eval_arith():
    assert safe_eval_arith("2/3*6") == pytest.approx(4.0)
    assert safe_eval_arith("(3+2)**2") == 25
    with pytest.raises(ValueError):
        safe_eval_arith("__import__('os')")
    with pytest.raises(ValueError):
        safe_eval_arith("'a'*3")


def _item(**kw):
    base = {
        "q": "문제", "choices": ["1", "2", "3"], "answer_index": 0,
        "answer_numeric": 1, "solution_expression": "1",
        "concept": "c", "hints": ["h1", "h2", "h3"], "explain": "e",
    }
    base.update(kw)
    return base


def test_verify_items_pass_and_reject():
    ok = verify_items([_item()])
    assert len(ok) == 1
    # AI 정답이 계산과 다르면 폐기
    assert verify_items([_item(answer_numeric=5, solution_expression="2+2")]) == []
    # 정답 보기가 계산값과 다르면 폐기
    assert verify_items([_item(choices=["9", "2", "3"], answer_index=0)]) == []
    # answer_index 범위 밖 폐기
    assert verify_items([_item(answer_index=7)]) == []
    # 보기 중복 폐기
    assert verify_items([_item(choices=["1", "1", "3"])]) == []
    # 개념 문항(숫자 검증 없음)은 구조만 통과
    assert len(verify_items([_item(answer_numeric=None, solution_expression=None,
                                   choices=["가", "나", "다"])])) == 1
    # ÷·× 기호는 정규화 후 평가
    assert len(verify_items([_item(choices=["3", "2", "6"], answer_index=0,
                                   answer_numeric=3, solution_expression="6÷2×1")])) == 1
    # 식이 산술식이 아니면 numeric 주장만 버리고 구조 통과 유지
    kept = verify_items([_item(solution_expression="x+2")])
    assert len(kept) == 1 and kept[0]["solution_expression"] is None
    # '2:3' 비 표기 보기는 보기 숫자 대조 건너뜀
    assert len(verify_items([_item(choices=["2:3", "3:2", "1:3"], answer_index=0,
                                   answer_numeric=None, solution_expression=None)])) == 1
    # '12개' 같은 단위 붙은 보기도 숫자 추출 대조
    assert len(verify_items([_item(choices=["4개", "2개", "3개"], answer_index=0,
                                   answer_numeric=4, solution_expression="2*2")])) == 1
    assert verify_items([_item(choices=["5개", "2개", "3개"], answer_index=0,
                               answer_numeric=4, solution_expression="2*2")]) == []


def test_extract_json_variants():
    assert _extract_json('{"a":1}') == {"a": 1}
    assert _extract_json('설명\n```json\n{"a":1}\n```\n끝') == {"a": 1}
    assert _extract_json('앞말 {"a":{"b":2}} 뒷말') == {"a": {"b": 2}}


# ── 루프 API 테스트 (AI 모킹) ───────────────────────────

_FAKE_DIAG = {
    "title": "준비 운동", "intro": "가보자!",
    "items": [_item(concept=f"개념{i}") for i in range(5)],
}
_FAKE_UNIT = {
    "title": "1차시", "closing": "잘했어!",
    "blocks": [
        {"type": "say", "text": "설명이야"},
        {"type": "problem", "item": _item(concept="비")},
        {"type": "problem", "item": _item(concept="비율")},
    ],
}
_META = {"model": "claude-sonnet-5", "input_tokens": 1000, "output_tokens": 2000,
         "cost_krw": 46.2, "gen_ms": 5000}
_META_H = {"model": "claude-haiku-4-5", "input_tokens": 300, "output_tokens": 200,
           "cost_krw": 1.8, "gen_ms": 900}


class _FakeReviewer:
    def __init__(self, uid, name):
        self.id = uid; self.name = name; self.nickname = None
        self.is_reviewer = True


@pytest.fixture()
def reviewer(monkeypatch):
    db = SessionLocal()
    u = User(name="테스트_탐험검증자", primary_role="mentor", is_active=True)
    db.add(u); db.commit()
    uid = u.id
    fake = _FakeReviewer(uid, "테스트_탐험검증자")
    app.dependency_overrides[get_current_user] = lambda: fake
    monkeypatch.setattr(explore_ai, "generate_diagnostic", lambda *a, **k: (dict(_FAKE_DIAG), dict(_META)))
    monkeypatch.setattr(explore_ai, "generate_unit", lambda *a, **k: (dict(_FAKE_UNIT), dict(_META)))
    monkeypatch.setattr(explore_ai, "estimate_level",
                        lambda *a, **k: ({"level": 3, "summary": "표준", "focus": ["비율"]}, dict(_META_H)))
    monkeypatch.setattr(explore_ai, "analyze_unit",
                        lambda *a, **k: ({"summary": "좋아", "strengths": ["집중"], "to_review": [],
                                          "next_direction": "계속", "next_level_delta": 1}, dict(_META_H)))
    monkeypatch.setattr(explore_ai, "answer_question", lambda *a, **k: ("좋은 질문이야!", dict(_META_H)))
    yield uid
    app.dependency_overrides.clear()
    js = db.query(StudentGameExploreJourney).filter_by(user_id=uid).all()
    for j in js:
        units = db.query(StudentGameExploreUnit).filter_by(journey_id=j.id).all()
        for un in units:
            db.query(StudentGameExploreResponse).filter_by(unit_id=un.id).delete()
        db.query(StudentGameExploreUnit).filter_by(journey_id=j.id).delete()
        db.delete(j)
    db.query(User).filter_by(id=uid).delete()
    db.commit(); db.close()


@pytest.fixture()
def client():
    return TestClient(app)


def test_student_blocked(client, reviewer):
    class _Student:
        id = 1; name = "학생"; nickname = None; is_reviewer = False
    app.dependency_overrides[get_current_user] = lambda: _Student()
    assert client.post("/api/explore/start").status_code == 403


def test_full_loop(client, reviewer):
    # 시작 전 조회 — AI 호출 없이 빈 상태
    r0 = client.get("/api/explore/current")
    assert r0.status_code == 200 and r0.json()["journey_id"] is None

    # 시작 → 진단 유닛
    r = client.post("/api/explore/start")
    assert r.status_code == 200
    d = r.json()
    uid = d["current_unit"]["id"]
    assert d["current_unit"]["kind"] == "diagnostic"
    items = d["current_unit"]["content"]["items"]
    assert len(items) == 5
    assert "answer_index" not in items[0]      # 정답은 클라이언트에 없음
    assert "explain" not in items[0]
    assert items[0]["n_hints"] == 3

    # 힌트 (AI 호출 없음)
    h = client.get(f"/api/explore/units/{uid}/hint?item_index=0&level=1")
    assert h.status_code == 200 and h.json()["hint"] == "h1"

    # 궁금해
    q = client.post(f"/api/explore/units/{uid}/ask",
                    json={"item_index": 0, "question": "비가 뭐예요?"})
    assert q.status_code == 200 and "질문" in q.json()["answer"]

    # 5문항 풀이 (정답 index 0)
    for i in range(5):
        a = client.post(f"/api/explore/units/{uid}/answer",
                        json={"item_index": i, "choice_index": 0, "hint_level": 1 if i == 0 else 0})
        assert a.status_code == 200
        assert a.json()["correct"] is True
        assert a.json()["answer_index"] == 0

    # 완료 → 수준 추정 + 1차시 생성
    c = client.post(f"/api/explore/units/{uid}/complete")
    assert c.status_code == 200
    cd = c.json()
    assert cd["level_estimate"]["level"] == 3
    assert cd["analysis"]["n_correct"] == 5
    nu = cd["next_unit"]
    assert nu["kind"] == "lesson" and nu["seq"] == 1
    probs = [b for b in nu["content"]["blocks"] if b["type"] == "problem"]
    assert len(probs) == 2 and "answer_index" not in probs[0]["item"]

    # 중복 완료 차단
    assert client.post(f"/api/explore/units/{uid}/complete").status_code == 409

    # 차시 풀이 → 완료 → 분석 + 난이도 상승 + 다음 차시
    for i in range(2):
        client.post(f"/api/explore/units/{nu['id']}/answer",
                    json={"item_index": i, "choice_index": 0, "hint_level": 0})
    c2 = client.post(f"/api/explore/units/{nu['id']}/complete")
    assert c2.status_code == 200
    assert c2.json()["level_estimate"]["level"] == 4      # delta +1 반영
    assert c2.json()["next_unit"]["seq"] == 2

    # 여정 조회 — 비용 합산 확인
    j = client.get(f"/api/explore/journey/{client.post('/api/explore/start').json()['journey_id']}")
    assert j.status_code == 200
    assert j.json()["totals"]["cost_krw"] > 0
