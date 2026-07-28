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
from app.core.explore_ai import safe_eval_arith, sanitize_visual, verify_items, _extract_json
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


def test_verify_kinds():
    # input: 계산 성립해야 통과
    ok = verify_items([_item(kind="input", choices=None, answer_index=None,
                             answer_numeric=4, solution_expression="2*2")])
    assert len(ok) == 1 and ok[0]["kind"] == "input"
    assert verify_items([_item(kind="input", choices=None, answer_index=None,
                               answer_numeric=5, solution_expression="2*2")]) == []
    assert verify_items([_item(kind="input", choices=None, answer_index=None,
                               answer_numeric=None, solution_expression=None)]) == []
    # explain: expected_points 필수
    ok2 = verify_items([_item(kind="explain", choices=None, answer_index=None,
                              answer_numeric=None, solution_expression=None,
                              expected_points=["비는 두 수의 비교"])])
    assert len(ok2) == 1 and ok2[0]["kind"] == "explain"
    assert verify_items([_item(kind="explain", choices=None, answer_index=None,
                               answer_numeric=None, solution_expression=None,
                               expected_points=[])]) == []
    # kind 없으면 choices 유무로 추론
    assert verify_items([_item()])[0]["kind"] == "choice"


def test_sanitize_visual():
    assert sanitize_visual({"type": "bar_split", "total": 12, "filled": 9, "caption": "c"}) \
        == {"type": "bar_split", "total": 12, "filled": 9, "caption": "c"}
    assert sanitize_visual({"type": "groups", "total": 12, "per_group": 3, "caption": ""})["per_group"] == 3
    assert sanitize_visual({"type": "groups", "total": 12, "per_group": 5}) is None   # 나누어떨어지지 않음
    assert sanitize_visual({"type": "number_line", "max": 12, "mark": 9})["mark"] == 9
    assert sanitize_visual({"type": "number_line", "max": 12, "mark": 99}) is None
    assert sanitize_visual({"type": "evil", "x": 1}) is None
    assert sanitize_visual("문자열") is None
    # verify_items 가 잘못된 visual만 떼고 문항은 유지
    kept = verify_items([_item(visual_hint={"type": "bar_split", "total": 999, "filled": 1})])
    assert len(kept) == 1 and kept[0]["visual_hint"] is None
    kept2 = verify_items([_item(visual_hint={"type": "bar_split", "total": 4, "filled": 3})])
    assert kept2[0]["visual_hint"]["total"] == 4


def test_extract_json_variants():
    assert _extract_json('{"a":1}') == {"a": 1}
    assert _extract_json('설명\n```json\n{"a":1}\n```\n끝') == {"a": 1}
    assert _extract_json('앞말 {"a":{"b":2}} 뒷말') == {"a": {"b": 2}}


def test_age_tier_mapping():
    from app.core.explore_ai import age_tier
    assert age_tier("초1") == "T1" and age_tier("초2") == "T1"
    assert age_tier("초3") == "T2" and age_tier("초4") == "T2"
    assert age_tier("초5") == "T3" and age_tier("초6") == "T3"
    assert age_tier("중1") == "T4" and age_tier("중3") == "T4"
    assert age_tier("고1") == "T5" and age_tier("고3") == "T5"
    assert age_tier("") == "T3" and age_tier(None) == "T3"   # 정보 없으면 기본


# ── 루프 API 테스트 (AI 모킹) ───────────────────────────

_FAKE_DIAG = {
    "title": "준비 운동", "intro": "가보자!",
    "items": [_item(concept=f"개념{i}") for i in range(5)],
}
_FAKE_PLAN = {
    "refuse": False, "comment": "좋은 주제야!",
    "title_suggestions": ["비율 마스터 작전", "비와 비율 정복", "비율 탐험대"],
    "format": "설명+문제+실생활 미션", "n_sessions": 4,
    "sessions": [{"seq": i + 1, "title": f"{i+1}차시", "goal": "목표"} for i in range(4)],
}
_FAKE_UNIT = {
    "title": "1차시", "closing": "잘했어!",
    "blocks": [
        {"type": "say", "text": "설명이야"},
        {"type": "problem", "item": _item(concept="비",
            visual_hint={"type": "bar_split", "total": 4, "filled": 3, "caption": "c"})},
        {"type": "problem", "item": _item(concept="비율")},
        {"type": "problem", "item": _item(kind="input", concept="계산", choices=None,
                                          answer_index=None, answer_numeric=8,
                                          solution_expression="32/4")},
        {"type": "problem", "item": _item(kind="explain", concept="개념설명", choices=None,
                                          answer_index=None, answer_numeric=None,
                                          solution_expression=None,
                                          expected_points=["비는 두 수를 비교"])},
    ],
}
_FAKE_BUILD = {
    "title": "지뢰찾기 1차시 — 게임판", "intro": "재삐또야, 만들어보자!",
    "steps": [
        {"title": "새 파일", "desc": "mine.py 만들기", "code": "print('시작')", "lang": "python", "success": "시작 뜨면 OK"},
        {"title": "게임판", "desc": "5x5 판", "code": "board=[[0]*5 for _ in range(5)]", "lang": "python", "success": "오류 없으면 OK"},
        {"title": "출력", "desc": "판 그리기", "code": "print(board)", "lang": "python", "success": "판 보이면 OK"},
    ],
    "full_code": "print('시작')\nboard=[[0]*5 for _ in range(5)]\nprint(board)",
    "closing": "잘했어!",
}
_META = {"model": "claude-sonnet-5", "input_tokens": 1000, "output_tokens": 2000,
         "cost_krw": 46.2, "gen_ms": 5000}
_META_H = {"model": "claude-haiku-4-5", "input_tokens": 300, "output_tokens": 200,
           "cost_krw": 1.8, "gen_ms": 900}


class _FakeReviewer:
    def __init__(self, uid, name):
        self.id = uid; self.name = name; self.nickname = None
        self.is_reviewer = True; self.grade = "초6"


@pytest.fixture()
def reviewer(monkeypatch):
    db = SessionLocal()
    u = User(name="테스트_탐험검증자", primary_role="mentor", is_active=True)
    db.add(u); db.commit()
    uid = u.id
    fake = _FakeReviewer(uid, "테스트_탐험검증자")
    app.dependency_overrides[get_current_user] = lambda: fake
    monkeypatch.setattr(explore_ai, "generate_diagnostic", lambda *a, **k: (dict(_FAKE_DIAG), dict(_META)))
    monkeypatch.setattr(explore_ai, "propose_plan", lambda *a, **k: (dict(_FAKE_PLAN), dict(_META)))
    monkeypatch.setattr(explore_ai, "generate_unit", lambda *a, **k: (dict(_FAKE_UNIT), dict(_META)))
    monkeypatch.setattr(explore_ai, "estimate_level",
                        lambda *a, **k: ({"level": 3, "summary": "표준", "focus": ["비율"]}, dict(_META_H)))
    monkeypatch.setattr(explore_ai, "analyze_unit",
                        lambda *a, **k: ({"summary": "좋아", "strengths": ["집중"], "to_review": [],
                                          "next_direction": "계속", "next_level_delta": 1}, dict(_META_H)))
    monkeypatch.setattr(explore_ai, "answer_question", lambda *a, **k: ("좋은 질문이야!", dict(_META_H)))
    monkeypatch.setattr(explore_ai, "judge_answer",
                        lambda *a, **k: ({"verdict": "pass", "feedback": "잘 설명했어!"}, dict(_META_H)))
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


def test_daily_cap(client, reviewer, monkeypatch):
    from app.routers import explore as explore_router
    monkeypatch.setattr(explore_router, "_DAILY_GEN_CAP", 1)
    assert client.post("/api/explore/plan",
                       json={"script": "비와 비율 복습하고 싶어요"}).status_code == 200
    # 두 번째 생성은 한도 초과
    r = client.post("/api/explore/plan", json={"script": "또 하고 싶어요"})
    assert r.status_code == 429


def test_full_loop(client, reviewer):
    # 시작 전 조회 — AI 호출 없이 빈 상태
    r0 = client.get("/api/explore/current")
    assert r0.status_code == 200 and r0.json()["journey_id"] is None

    # 스크립트 → 계획 제안 (draft)
    r = client.post("/api/explore/plan", json={"script": "비와 비율이 헷갈려요. 복습하고 싶어요"})
    assert r.status_code == 200
    d = r.json()
    jid = d["journey_id"]
    assert len(d["plan"]["title_suggestions"]) == 3

    # /current 는 draft 상태 + 계획 반환
    cur = client.get("/api/explore/current").json()
    assert cur["journey_id"] == jid and cur["status"] == "draft"
    assert cur["plan"]["n_sessions"] == 4

    # 컨펌 → 1차시 생성
    c = client.post(f"/api/explore/journey/{jid}/confirm",
                    json={"title": "비율 마스터 작전"})
    assert c.status_code == 200
    cd = c.json()
    assert cd["status"] == "active" and cd["title"] == "비율 마스터 작전"
    assert cd["grade_band"] == "초6"   # 연령 단계 판정용 노출 (T3)
    unit = cd["current_unit"]
    assert unit["kind"] == "lesson" and unit["seq"] == 1
    probs = [b for b in unit["content"]["blocks"] if b["type"] == "problem"]
    assert len(probs) == 4
    assert "answer_index" not in probs[0]["item"]   # 정답은 서버에만
    assert probs[2]["item"]["kind"] == "input" and probs[2]["item"]["choices"] is None
    assert probs[3]["item"]["kind"] == "explain"

    # 중복 컨펌 차단
    assert client.post(f"/api/explore/journey/{jid}/confirm",
                       json={"title": "x다시"}).status_code == 409

    # 힌트(비용 0)·궁금해·풀이
    uid = unit["id"]
    h = client.get(f"/api/explore/units/{uid}/hint?item_index=0&level=1")
    assert h.status_code == 200 and h.json()["hint"] == "h1"
    assert h.json()["visual"] is None                     # 1단계엔 그림 없음
    h2 = client.get(f"/api/explore/units/{uid}/hint?item_index=0&level=2")
    assert h2.json()["visual"]["type"] == "bar_split"     # 2단계부터 시각 힌트
    q = client.post(f"/api/explore/units/{uid}/ask",
                    json={"item_index": 0, "question": "비가 뭐예요?"})
    assert q.status_code == 200
    for i in range(2):
        a = client.post(f"/api/explore/units/{uid}/answer",
                        json={"item_index": i, "choice_index": 0, "hint_level": 0})
        assert a.status_code == 200 and a.json()["correct"] is True

    # 숫자 입력형 — 오답 후 정답값 공개
    ain = client.post(f"/api/explore/units/{uid}/answer",
                      json={"item_index": 2, "value": 7})
    assert ain.status_code == 200
    assert ain.json()["correct"] is False and ain.json()["answer_value"] == 8

    # 서술형 — AI 판정 pass
    aex = client.post(f"/api/explore/units/{uid}/answer",
                      json={"item_index": 3, "text": "비는 두 수를 비교하는 거예요"})
    assert aex.status_code == 200
    assert aex.json()["verdict"] == "pass" and aex.json()["correct"] is True

    # 완료 → 분석만 즉시 반환 (다음 차시 생성은 선생성으로 분리)
    c2 = client.post(f"/api/explore/units/{uid}/complete")
    assert c2.status_code == 200
    assert c2.json()["analysis"]["n_correct"] == 3
    assert c2.json()["level_estimate"]["level"] == 4
    assert c2.json()["done"] is False
    assert "next_unit" not in c2.json()   # 완료 응답엔 다음 차시 없음

    # 선생성 — 다음 차시 미리 생성
    pn = client.post(f"/api/explore/journey/{jid}/prepare-next")
    assert pn.status_code == 200 and pn.json()["next_unit"]["seq"] == 2
    # 멱등 — 다시 호출해도 같은 차시(중복 생성 X)
    pn2 = client.post(f"/api/explore/journey/{jid}/prepare-next")
    assert pn2.json()["next_unit"]["seq"] == 2
    assert pn2.json()["next_unit"]["id"] == pn.json()["next_unit"]["id"]

    # 여정 조회 — 비용 합산
    j = client.get(f"/api/explore/journey/{jid}").json()
    assert j["totals"]["cost_krw"] > 0

    # 새 계획을 다시 만들면 기존 draft만 교체 (active는 유지)
    r2 = client.post("/api/explore/plan", json={"script": "이번엔 우주가 궁금해요"})
    assert r2.status_code == 200


# ── 관리 허브 (missions.html) API ───────────────────────

def _start_mission(client, script, title):
    jid = client.post("/api/explore/plan", json={"script": script}).json()["journey_id"]
    client.post(f"/api/explore/journey/{jid}/confirm", json={"title": title})
    return jid


def test_journeys_list_and_stats(client, reviewer):
    jid = _start_mission(client, "비와 비율 복습하고 싶어요", "비율 작전")
    lst = client.get("/api/explore/journeys").json()
    assert lst["active_count"] == 1 and lst["active_limit"] == 3
    assert lst["daily"]["cap"] == 12 and lst["daily"]["used"] >= 2
    assert lst["stats"]["active"] == 1
    card = next(c for c in lst["journeys"] if c["id"] == jid)
    assert card["status"] == "active" and card["n_planned"] == 4
    assert card["n_completed"] == 0 and card["current_seq"] == 1


def test_new_plan_keeps_previous_draft(client, reviewer):
    # 버그 재발 방지: 계획을 새로 만들어도 이전 미션(draft)이 사라지면 안 된다
    a = client.post("/api/explore/plan", json={"script": "수학 배우고 싶어요"}).json()["journey_id"]
    b = client.post("/api/explore/plan", json={"script": "영어 배우고 싶어요"}).json()["journey_id"]
    assert a != b
    ids = {c["id"] for c in client.get("/api/explore/journeys").json()["journeys"]}
    assert a in ids and b in ids   # 둘 다 살아있어야 함 (예전엔 A가 삭제됐음)
    # "다시 쓰기": journey_id로 B만 교체 — 새 미션이 안 생기고 개수 그대로
    b2 = client.post("/api/explore/plan",
                     json={"script": "영어 회화로 바꿔줘", "journey_id": b}).json()["journey_id"]
    assert b2 == b
    assert {c["id"] for c in client.get("/api/explore/journeys").json()["journeys"]} == ids


def test_active_limit_three(client, reviewer):
    ids = [_start_mission(client, f"주제 {i} 배우고 싶어요", f"미션{i}") for i in range(3)]
    # 4번째는 진행 중 슬롯이 없어 AI 호출 전에 차단
    assert client.post("/api/explore/plan", json={"script": "네 번째 주제요"}).status_code == 409
    # 하나 보류하면 슬롯이 생김
    assert client.post(f"/api/explore/journey/{ids[0]}/pause").status_code == 200
    assert client.post("/api/explore/plan", json={"script": "이제 되나요"}).status_code == 200


def test_time_tracking(client, reviewer):
    jid = _start_mission(client, "시간 측정 확인해보고 싶어요", "시간 미션")
    uid = client.get(f"/api/explore/journey/{jid}").json()["current_unit"]["id"]
    # 문항 활동 시간(elapsed_ms) 담아 답
    client.post(f"/api/explore/units/{uid}/answer",
                json={"item_index": 0, "choice_index": 0, "elapsed_ms": 4500})
    # 차시 전체 활동 시간(active_ms) 담아 완료
    client.post(f"/api/explore/units/{uid}/complete", json={"active_ms": 123456})
    db = SessionLocal()
    try:
        u = db.query(StudentGameExploreUnit).filter_by(id=uid).one()
        assert u.active_ms == 123456
        r0 = (db.query(StudentGameExploreResponse)
              .filter_by(unit_id=uid, item_index=0)
              .order_by(StudentGameExploreResponse.id.desc()).first())
        assert r0.elapsed_ms == 4500
    finally:
        db.close()


def test_build_mode_loop(client, reviewer, monkeypatch):
    build_plan = {**_FAKE_PLAN, "mode": "build", "n_sessions": 2,
                  "sessions": [{"seq": 1, "title": "1차시", "goal": "만들기"},
                               {"seq": 2, "title": "2차시", "goal": "만들기"}]}
    monkeypatch.setattr(explore_ai, "propose_plan", lambda *a, **k: (dict(build_plan), dict(_META)))
    monkeypatch.setattr(explore_ai, "generate_build_unit", lambda *a, **k: (dict(_FAKE_BUILD), dict(_META)))

    jid = client.post("/api/explore/plan", json={"script": "지뢰찾기 만드는 법 알려줘"}).json()["journey_id"]
    d = client.post(f"/api/explore/journey/{jid}/confirm", json={"title": "지뢰찾기 만들기"}).json()
    assert d["mode"] == "build"
    cu = d["current_unit"]
    assert cu["kind"] == "build" and cu["content"]["kind"] == "build"
    assert len(cu["content"]["steps"]) == 3 and cu["content"]["full_code"]
    assert "code" not in cu["content"].get("steps", [{}])[0] or cu["content"]["steps"][0]["code"] == "print('시작')"
    assert cu["done_steps"] == []
    uid = cu["id"]

    # 단계 완료 체크 (시간 포함)
    r = client.post(f"/api/explore/units/{uid}/step-done", json={"step_index": 0, "elapsed_ms": 3000})
    assert r.status_code == 200 and r.json()["done_steps"] == [0]
    client.post(f"/api/explore/units/{uid}/step-done", json={"step_index": 1})
    client.post(f"/api/explore/units/{uid}/step-done", json={"step_index": 2})
    # 해제 토글
    un = client.post(f"/api/explore/units/{uid}/step-done", json={"step_index": 2, "done": False})
    assert un.json()["done_steps"] == [0, 1]
    client.post(f"/api/explore/units/{uid}/step-done", json={"step_index": 2})

    # 완료 — AI 채점 없이 단계 요약
    c = client.post(f"/api/explore/units/{uid}/complete", json={"active_ms": 50000}).json()
    assert c["done"] is False
    assert c["analysis"]["n_items"] == 3 and c["analysis"]["n_correct"] == 3
    # 선생성도 build 차시
    pn = client.post(f"/api/explore/journey/{jid}/prepare-next").json()
    assert pn["next_unit"]["kind"] == "build" and pn["next_unit"]["content"]["kind"] == "build"


def test_language_selection(client, reviewer):
    # 언어 선택 → 여정에 저장·노출
    jid = client.post("/api/explore/plan",
                      json={"script": "learn ratios please", "language": "en"}).json()["journey_id"]
    d = client.post(f"/api/explore/journey/{jid}/confirm", json={"title": "Ratio Mission"}).json()
    assert d["language"] == "en"
    # 지원 안 하는 언어는 ko로 폴백
    jid2 = client.post("/api/explore/plan",
                       json={"script": "테스트 스크립트", "language": "xx"}).json()["journey_id"]
    assert client.get(f"/api/explore/journey/{jid2}").json()["language"] == "ko"


def test_translate_unit(client, reviewer, monkeypatch):
    import copy
    jid = _start_mission(client, "비와 비율 복습하고 싶어요", "비율 미션")
    uid = client.get(f"/api/explore/journey/{jid}").json()["current_unit"]["id"]

    def fake_tr(content, kind, language):
        c = copy.deepcopy(content)
        c["title"] = "EN:" + str(c.get("title"))
        return c, dict(_META_H)
    monkeypatch.setattr(explore_ai, "translate_content", fake_tr)

    r = client.post(f"/api/explore/units/{uid}/translate", json={"language": "en"})
    assert r.status_code == 200 and r.json()["language"] == "en"
    assert r.json()["content"]["title"].startswith("EN:")
    assert r.json()["cost_krw"] > 0
    # 두 번째 = 캐시 (비용 0, 같은 결과)
    r2 = client.post(f"/api/explore/units/{uid}/translate", json={"language": "en"}).json()
    assert r2["cost_krw"] == 0 and r2["content"]["title"].startswith("EN:")
    # 원본 언어(ko) = 번역 안 함, 비용 0
    r3 = client.post(f"/api/explore/units/{uid}/translate", json={"language": "ko"}).json()
    assert r3["cost_krw"] == 0 and not r3["content"]["title"].startswith("EN:")


def test_unit_report_send_mock(client, reviewer):
    from sqlalchemy import text
    from app.core.explore_report_send import send_unit_report
    jid = _start_mission(client, "리포트 발송 테스트해요", "리포트 미션")
    uid = client.get(f"/api/explore/journey/{jid}").json()["current_unit"]["id"]
    client.post(f"/api/explore/units/{uid}/answer", json={"item_index": 0, "choice_index": 0})
    client.post(f"/api/explore/units/{uid}/complete", json={"active_ms": 1000})
    db = SessionLocal()
    try:
        db.execute(text("UPDATE users SET parent_phone='010-1234-5678' WHERE id=:i"), {"i": reviewer})
        db.commit()
        r = send_unit_report(db, uid)
        assert r["ok"] and r["status"] == "mocked"     # 센터 키 없음 → mock
        u = db.query(StudentGameExploreUnit).filter_by(id=uid).one()
        assert u.report_token and u.report_sent_at is not None
        tok = u.report_token
        assert send_unit_report(db, uid).get("skipped") == "already_sent"   # 차시당 1회
    finally:
        db.execute(text("DELETE FROM sms_logs WHERE user_id=:i AND template='explore_unit_report'"),
                   {"i": reviewer})
        db.commit()
        db.close()
    rep = client.get(f"/api/explore/report?t={tok}")
    assert rep.status_code == 200 and rep.json()["mission_title"] == "리포트 미션"
    assert "answer_index" not in str(rep.json())        # 민감정보(정답) 없음


def test_pause_resume(client, reviewer):
    jid = _start_mission(client, "주제 배우기", "미션")
    assert client.post(f"/api/explore/journey/{jid}/pause").json()["status"] == "paused"
    assert client.post(f"/api/explore/journey/{jid}/pause").status_code == 409  # 중복 보류
    assert client.get("/api/explore/journeys").json()["active_count"] == 0
    assert client.post(f"/api/explore/journey/{jid}/resume").json()["status"] == "active"
    assert client.post(f"/api/explore/journey/{jid}/resume").status_code == 409  # 이미 진행 중


def test_last_session_marks_done(client, reviewer, monkeypatch):
    one = {**_FAKE_PLAN, "n_sessions": 1,
           "sessions": [{"seq": 1, "title": "1차시", "goal": "목표"}]}
    monkeypatch.setattr(explore_ai, "propose_plan", lambda *a, **k: (dict(one), dict(_META)))
    jid = _start_mission(client, "짧게 배우고 싶어요", "짧은 미션")
    uid = client.get(f"/api/explore/journey/{jid}").json()["current_unit"]["id"]
    for i in range(2):
        client.post(f"/api/explore/units/{uid}/answer", json={"item_index": i, "choice_index": 0})
    client.post(f"/api/explore/units/{uid}/answer", json={"item_index": 2, "value": 8})
    client.post(f"/api/explore/units/{uid}/answer", json={"item_index": 3, "text": "비는 두 수를 비교"})
    done = client.post(f"/api/explore/units/{uid}/complete").json()
    assert done["done"] is True
    # 완주한 미션은 선생성해도 다음 차시를 만들지 않음
    pn = client.post(f"/api/explore/journey/{jid}/prepare-next").json()
    assert pn["done"] is True and pn["next_unit"] is None
    lst = client.get("/api/explore/journeys").json()
    assert lst["stats"]["done"] == 1 and lst["active_count"] == 0
    assert next(c for c in lst["journeys"] if c["id"] == jid)["status"] == "done"
