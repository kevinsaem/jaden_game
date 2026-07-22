"""메이커 광장 작품 피드백 API 테스트.

로컬 PostgreSQL에 학생 2명 + 승인 작품 1개를 만들어 실제 트랜잭션으로 검증.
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
from app.models.notification import StudentGameNotification
from app.models.plaza_engagement import StudentGameWorkFeedback
from app.models.user import User
from app.models.wallet import StudentGamePointLog
from app.models.work import StudentGameWorkSubmission


class _FakeStudent:
    def __init__(self, uid: int, name: str) -> None:
        self.id = uid
        self.name = name
        self.nickname = name


@pytest.fixture()
def setup():
    """owner(작품 주인) + viewer(피드백 작성자) + 승인 작품 1개."""
    db = SessionLocal()
    owner = User(name="테스트_피드백주인", primary_role="student", is_active=True)
    viewer = User(name="테스트_피드백작성자", primary_role="student", is_active=True)
    db.add_all([owner, viewer])
    db.commit()
    work = StudentGameWorkSubmission(
        user_id=owner.id, title="테스트 작품", status="approved",
    )
    db.add(work)
    db.commit()
    ids = {"owner": owner.id, "viewer": viewer.id, "work": work.id}
    yield ids
    app.dependency_overrides.clear()
    db.query(StudentGameWorkFeedback).filter_by(work_id=ids["work"]).delete()
    db.query(StudentGameNotification).filter_by(user_id=ids["owner"]).delete()
    db.query(StudentGamePointLog).filter(
        StudentGamePointLog.user_id.in_([ids["owner"], ids["viewer"]])
    ).delete()
    db.query(StudentGameWorkSubmission).filter_by(id=ids["work"]).delete()
    db.query(User).filter(User.id.in_([ids["owner"], ids["viewer"]])).delete()
    db.commit()
    db.close()


@pytest.fixture()
def client():
    return TestClient(app)


def _login_as(uid: int, name: str = "테스트") -> None:
    fake = _FakeStudent(uid, name)
    app.dependency_overrides[get_current_student] = lambda: fake
    app.dependency_overrides[get_current_user] = lambda: fake


def test_feedback_create_and_list(client, setup):
    _login_as(setup["viewer"], "피드백러")
    r = client.post(
        f"/api/game/plaza/items/{setup['work']}/feedback",
        json={"kind": "bug", "body": "버튼을 누르면 오류가 떠요!"},
    )
    assert r.status_code == 201
    d = r.json()
    assert d["kind"] == "bug"
    assert d["is_mine"] is True
    assert d["awarded_p"] == 3  # feedback_write 룰 (3P, 하루 5건)

    # 포인트 로그 실제 적립 확인
    db = SessionLocal()
    plog = (
        db.query(StudentGamePointLog)
        .filter_by(user_id=setup["viewer"], activity_key="feedback_write")
        .one()
    )
    assert plog.delta_p == 3
    db.close()

    r2 = client.get(f"/api/game/plaza/items/{setup['work']}/feedback")
    assert r2.status_code == 200
    lst = r2.json()
    assert lst["total_count"] == 1
    assert lst["items"][0]["body"] == "버튼을 누르면 오류가 떠요!"
    assert lst["items"][0]["author_name"] == "테스트_피드백작성자"

    # 작품 주인에게 알림 도착
    db = SessionLocal()
    n = (
        db.query(StudentGameNotification)
        .filter_by(user_id=setup["owner"], kind="work_feedback")
        .one()
    )
    assert "피드백" in n.title
    assert "[오류 제보]" in n.body
    db.close()


def test_feedback_own_work_blocked(client, setup):
    _login_as(setup["owner"])
    r = client.post(
        f"/api/game/plaza/items/{setup['work']}/feedback",
        json={"kind": "praise", "body": "내가 만든 최고 작품"},
    )
    assert r.status_code == 409


def test_feedback_invalid_kind_rejected(client, setup):
    _login_as(setup["viewer"])
    r = client.post(
        f"/api/game/plaza/items/{setup['work']}/feedback",
        json={"kind": "hack", "body": "이상한 종류"},
    )
    assert r.status_code == 422


def test_feedback_daily_limit(client, setup):
    _login_as(setup["viewer"])
    for i in range(3):
        r = client.post(
            f"/api/game/plaza/items/{setup['work']}/feedback",
            json={"kind": "idea", "body": f"아이디어 {i}번 — 이런 기능 어때요"},
        )
        assert r.status_code == 201
    r = client.post(
        f"/api/game/plaza/items/{setup['work']}/feedback",
        json={"kind": "idea", "body": "4번째는 막혀야 함"},
    )
    assert r.status_code == 429


def test_feedback_delete_own_only(client, setup):
    _login_as(setup["viewer"])
    r = client.post(
        f"/api/game/plaza/items/{setup['work']}/feedback",
        json={"kind": "praise", "body": "정말 멋진 작품이에요"},
    )
    fb_id = r.json()["id"]

    # 다른 학생(주인)은 삭제 불가
    _login_as(setup["owner"])
    assert client.delete(f"/api/game/plaza/feedback/{fb_id}").status_code == 403

    # 본인은 삭제 가능
    _login_as(setup["viewer"])
    assert client.delete(f"/api/game/plaza/feedback/{fb_id}").status_code == 204
    assert client.delete(f"/api/game/plaza/feedback/{fb_id}").status_code == 404


def test_feedback_hidden_work_404(client, setup):
    db = SessionLocal()
    db.query(StudentGameWorkSubmission).filter_by(id=setup["work"]).update(
        {"status": "draft"}
    )
    db.commit()
    db.close()
    _login_as(setup["viewer"])
    r = client.get(f"/api/game/plaza/items/{setup['work']}/feedback")
    assert r.status_code == 404
