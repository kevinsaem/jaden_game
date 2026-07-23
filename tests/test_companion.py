"""내 작업실 — 조립 로봇 버디 엔드포인트 테스트.

로컬 PostgreSQL(kevinsaem@5432)에 임시 학생을 만들어 실제 트랜잭션으로 검증.
stage·mood·오브제가 저장 없이 실데이터에서 파생되는지 확인한다.
"""
from __future__ import annotations

import os

os.environ.setdefault(
    "DATABASE_URL", "postgresql+psycopg2://kevin@localhost:5432/kevinsaem"
)

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import text

from app.core.db import SessionLocal
from app.core.dependencies import get_current_student, get_current_user
from app.main import app
from app.models.companion import StudentGameCompanion
from app.models.game import StudentGameMissionLog
from app.models.user import User
from app.models.wallet import StudentGamePointLog
from app.models.work import StudentGameWorkSubmission


class _FakeStudent:
    """라우터가 쓰는 .id 만 제공."""

    def __init__(self, uid: int) -> None:
        self.id = uid


def _new_user() -> int:
    db = SessionLocal()
    user = User(name="테스트_작업실", primary_role="student", is_active=True)
    db.add(user)
    db.commit()
    uid = user.id
    db.close()
    return uid


def _cleanup(uid: int) -> None:
    db = SessionLocal()
    db.query(StudentGameCompanion).filter_by(user_id=uid).delete()
    db.query(StudentGameMissionLog).filter_by(user_id=uid).delete()
    db.query(StudentGameWorkSubmission).filter_by(user_id=uid).delete()
    db.query(StudentGamePointLog).filter_by(user_id=uid).delete()
    db.query(User).filter_by(id=uid).delete()
    db.commit()
    db.close()


def _override(uid: int) -> None:
    fake = _FakeStudent(uid)
    app.dependency_overrides[get_current_student] = lambda: fake
    app.dependency_overrides[get_current_user] = lambda: fake


@pytest.fixture()
def student_id():
    uid = _new_user()
    _override(uid)
    yield uid
    app.dependency_overrides.clear()
    _cleanup(uid)


@pytest.fixture()
def client():
    return TestClient(app)


# ── 시드 헬퍼 ──────────────────────────────────────────────
def _seed_p(uid: int, key: str, amount: int, count: int = 1) -> None:
    db = SessionLocal()
    for _ in range(count):
        db.add(StudentGamePointLog(
            user_id=uid, activity_key=key, delta_p=amount, note="테스트",
        ))
    db.commit()
    db.close()


def _age_last_activity(uid: int, days: int) -> None:
    """가장 최근 적립 로그의 occurred_at을 N일 전으로 밀어 mood 파생 검증."""
    db = SessionLocal()
    db.execute(
        text(
            "UPDATE student_game_point_log "
            "SET occurred_at = now() - (:d || ' days')::interval "
            "WHERE user_id = :uid"
        ),
        {"d": days, "uid": uid},
    )
    db.commit()
    db.close()


def _seed_work(uid: int, status: str) -> None:
    db = SessionLocal()
    db.add(StudentGameWorkSubmission(user_id=uid, title="테스트작품", status=status))
    db.commit()
    db.close()


def _seed_missions(uid: int, count: int) -> None:
    db = SessionLocal()
    for i in range(count):
        db.add(StudentGameMissionLog(
            user_id=uid, mission_kind="activity", mission_ref=f"activity:t{i}",
        ))
    db.commit()
    db.close()


# ── 테스트 ─────────────────────────────────────────────────
def test_new_student_empty_state(client, student_id):
    r = client.get("/api/game/companion")
    assert r.status_code == 200
    d = r.json()
    # 이름 미작명 → null
    assert d["robot"]["name"] is None
    assert d["robot"]["born_at"] is None
    # seed 단계 / core 부품 / sleepy
    assert d["robot"]["stage_index"] == 0
    assert d["robot"]["stage_key"] == "seed"
    assert d["robot"]["parts_on"] == ["core"]
    assert d["robot"]["stage_min_p"] == 0
    assert d["robot"]["mood"] == "sleepy"
    assert d["robot"]["mood_label"] == "쿨쿨"
    assert d["robot"]["last_active_days"] is None
    assert d["lifetime_p"] == 0
    # 오브제 8개 전부 잠김
    assert d["space"]["total_count"] == 8
    assert d["space"]["unlocked_count"] == 0
    assert all(o["unlocked"] is False for o in d["space"]["objects"])
    # 다음 단계 bronze
    assert d["next_stage"]["stage_key"] == "bronze"
    assert d["next_stage"]["min_p"] == 100
    assert d["next_stage"]["to_next_p"] == 100


def test_name_create_and_rename(client, student_id):
    # 최초 작명 → 201
    r = client.post("/api/game/companion/name", json={"name": "삐약이"})
    assert r.status_code == 201
    d = r.json()
    assert d["name"] == "삐약이"
    assert d["born_at"] is not None
    born = d["born_at"]

    # GET에 반영
    g = client.get("/api/game/companion").json()
    assert g["robot"]["name"] == "삐약이"

    # 재작명 → 200, born_at 유지
    r2 = client.post("/api/game/companion/name", json={"name": "로보캅"})
    assert r2.status_code == 200
    assert r2.json()["name"] == "로보캅"
    assert r2.json()["born_at"] == born


def test_name_validation_422(client, student_id):
    # 공백만
    assert client.post("/api/game/companion/name", json={"name": "   "}).status_code == 422
    # 13자 초과
    assert client.post(
        "/api/game/companion/name", json={"name": "가" * 13}
    ).status_code == 422
    # 금칙어
    assert client.post(
        "/api/game/companion/name", json={"name": "admin"}
    ).status_code == 422


def test_gold_stage_at_1500p(client, student_id):
    _seed_p(student_id, "class_attend", 1500)  # 오늘 적립
    d = client.get("/api/game/companion").json()
    assert d["lifetime_p"] == 1500
    assert d["robot"]["stage_key"] == "gold"
    assert d["robot"]["stage_index"] == 3
    assert "head" in d["robot"]["parts_on"]
    assert d["robot"]["stage_min_p"] == 1500
    # 다음 단계 platinum까지 2000P
    assert d["next_stage"]["stage_key"] == "platinum"
    assert d["next_stage"]["to_next_p"] == 2000


def test_mood_excited_today(client, student_id):
    _seed_p(student_id, "daily_login", 1)  # 오늘 활동
    d = client.get("/api/game/companion").json()
    assert d["robot"]["last_active_days"] == 0
    assert d["robot"]["mood"] == "excited"
    assert d["robot"]["mood_label"] == "신남"


def test_mood_sleepy_after_4days(client, student_id):
    _seed_p(student_id, "daily_login", 1)
    _age_last_activity(student_id, 4)
    d = client.get("/api/game/companion").json()
    assert d["robot"]["last_active_days"] == 4
    assert d["robot"]["mood"] == "sleepy"


def test_objects_unlock(client, student_id):
    _seed_work(student_id, "approved")   # trophy(비-draft) + shelf(approved) 해금
    _seed_missions(student_id, 10)        # medal(≥10) 해금
    d = client.get("/api/game/companion").json()
    objs = {o["key"]: o for o in d["space"]["objects"]}
    assert objs["trophy_first_work"]["unlocked"] is True
    assert objs["trophy_first_work"]["count"] == 1
    assert objs["shelf_works"]["unlocked"] is True
    assert objs["medal_missions"]["unlocked"] is True
    assert objs["medal_missions"]["count"] == 10
    assert d["space"]["unlocked_count"] == 3


def test_mission_threshold_boundary(client, student_id):
    _seed_missions(student_id, 9)  # 9 < 10 → 잠김
    d = client.get("/api/game/companion").json()
    objs = {o["key"]: o for o in d["space"]["objects"]}
    assert objs["medal_missions"]["count"] == 9
    assert objs["medal_missions"]["unlocked"] is False


def test_draft_work_not_counted(client, student_id):
    _seed_work(student_id, "draft")  # draft는 trophy에 미포함
    d = client.get("/api/game/companion").json()
    objs = {o["key"]: o for o in d["space"]["objects"]}
    assert objs["trophy_first_work"]["count"] == 0
    assert objs["trophy_first_work"]["unlocked"] is False


def test_idor_isolation(client, student_id):
    # A(student_id)가 로봇 작명
    client.post("/api/game/companion/name", json={"name": "에이"})

    # B 학생으로 전환 → A의 로봇이 안 보여야 한다
    uid_b = _new_user()
    try:
        _override(uid_b)
        d = client.get("/api/game/companion").json()
        assert d["robot"]["name"] is None
    finally:
        _override(student_id)  # fixture cleanup용 복원
        _cleanup(uid_b)
