"""나만의 미션 (지식 탐험 P0) 라우터 — 미공개 URL, 로그인 사용자.

루프: POST /plan (스크립트→AI 계획 제안) → POST /journey/{id}/confirm (컨펌→1차시 생성)
      → (차시 풀이) → POST /units/{id}/complete → 분석 + 다음 차시 생성 → 반복

정답은 서버에만 저장 — 클라이언트 응답에서는 answer_* 필드 제거, 채점은 서버가.
모든 생성 호출의 토큰·비용·시간을 unit 행에 실측 기록 (P0 목표).
"""
from __future__ import annotations

import json
from typing import Any, Optional

from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException, status
from pydantic import BaseModel, Field, field_validator
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.db import get_db
from app.core.dependencies import get_current_user
from app.core import explore_ai
from app.core.explore_ai import ExploreAiError
from app.models.explore import (
    StudentGameExploreJourney,
    StudentGameExploreResponse,
    StudentGameExploreUnit,
)
from app.models.user import User

router = APIRouter()

# P0 고정 주제 (계획서 P0 범위)
_P0_TOPIC = "6학년 1학기 수학 — 비와 비율 복습"
_P0_SUBJECT = "math"
_P0_GRADE = "초6"


def _require_p0_access(user: User = Depends(get_current_user)) -> User:
    """P0: 로그인한 사용자 누구나 (미공개 URL) — 비용은 일일 생성 한도로 보호."""
    return user


_DAILY_GEN_CAP = 12   # 사용자당 하루 AI 생성(계획+차시) 최대 횟수 — P0 안전핀
_ACTIVE_LIMIT = 3     # 동시 진행(active) 미션 최대 개수 — P0 임시 제한
_LANGS = ("ko", "en", "zh", "vi")   # 콘텐츠 언어 (미션 만들 때 선택 / 차시 중 번역)


def _count_active(db: Session, user_id: int) -> int:
    """진행 중(active) 미션 수 — 3개 제한 판정용. draft·paused·done 제외."""
    from sqlalchemy import func as _f
    return db.execute(
        select(_f.count(StudentGameExploreJourney.id))
        .where(StudentGameExploreJourney.user_id == user_id,
               StudentGameExploreJourney.status == "active")
    ).scalar_one() or 0


def _require_active_slot(db: Session, user_id: int) -> None:
    if _count_active(db, user_id) >= _ACTIVE_LIMIT:
        raise HTTPException(
            status_code=409,
            detail=f"진행 중인 미션이 {_ACTIVE_LIMIT}개예요. 하나를 완주하거나 "
                   "보류·정리한 뒤 새 미션을 시작할 수 있어요.",
        )


def _daily_used(db: Session, user_id: int) -> int:
    """오늘 사용한 AI 생성 횟수 (계획 + 차시)."""
    from sqlalchemy import func as _f
    from datetime import date as _date
    n_units = db.execute(
        select(_f.count(StudentGameExploreUnit.id))
        .join(StudentGameExploreJourney,
              StudentGameExploreJourney.id == StudentGameExploreUnit.journey_id)
        .where(StudentGameExploreJourney.user_id == user_id,
               _f.date(StudentGameExploreUnit.created_at) == _date.today())
    ).scalar_one() or 0
    n_plans = db.execute(
        select(_f.count(StudentGameExploreJourney.id))
        .where(StudentGameExploreJourney.user_id == user_id,
               _f.date(StudentGameExploreJourney.created_at) == _date.today())
    ).scalar_one() or 0
    return n_units + n_plans


def _check_daily_cap(db: Session, user_id: int) -> None:
    if _daily_used(db, user_id) >= _DAILY_GEN_CAP:
        raise HTTPException(
            status_code=429,
            detail="오늘은 여기까지! 내일 다시 만들 수 있어요 (P0 일일 한도)",
        )


def _strip_item(item: dict) -> dict:
    """클라이언트로 보낼 문항 — 정답·해설 제거 (채점은 서버)."""
    kind = item.get("kind") or "choice"
    return {
        "kind": kind,
        "q": item.get("q"),
        "choices": item.get("choices") if kind == "choice" else None,
        "concept": item.get("concept"),
        "n_hints": len(item.get("hints") or []),
    }


def _strip_content(kind: str, c: dict) -> dict:
    """content(dict) → 클라이언트용 (정답 제거). 원본/번역본 모두에 사용."""
    if kind == "build":
        return {
            "kind": "build",
            "title": c.get("title"), "intro": c.get("intro"),
            "steps": c.get("steps", []), "full_code": c.get("full_code", ""),
            "closing": c.get("closing"),
        }
    if kind == "diagnostic":
        return {"title": c.get("title"), "intro": c.get("intro"),
                "items": [_strip_item(i) for i in c.get("items", [])]}
    blocks = []
    for b in c.get("blocks", []):
        if b.get("type") == "say":
            blocks.append(b)
        else:
            blocks.append({"type": "problem", "item": _strip_item(b.get("item", {}))})
    return {"title": c.get("title"), "blocks": blocks, "closing": c.get("closing")}


def _base_content(unit: StudentGameExploreUnit) -> dict:
    """번역 캐시(_translations)를 뺀 원본 언어 content."""
    return {k: v for k, v in (unit.content or {}).items() if k != "_translations"}


def _content_for_lang(unit: StudentGameExploreUnit, lang: Optional[str]) -> dict:
    """뷰 언어에 맞는 content — 번역 캐시 있으면 그것, 없으면 원본."""
    if lang:
        tr = (unit.content or {}).get("_translations") or {}
        if lang in tr:
            return tr[lang]
    return _base_content(unit)


def _client_content(unit: StudentGameExploreUnit) -> dict:
    return _strip_content(unit.kind, _base_content(unit))


def _journey_mode(j: StudentGameExploreJourney) -> str:
    return (j.plan or {}).get("mode") or "learn"


def _build_done_steps(db: Session, unit_id: int) -> list[int]:
    """만들기 차시에서 완료 체크된 단계 index 리스트."""
    rows = db.execute(
        select(StudentGameExploreResponse.item_index)
        .where(StudentGameExploreResponse.unit_id == unit_id,
               StudentGameExploreResponse.is_correct.is_(True))
    ).scalars().all()
    return sorted(set(int(r) for r in rows))


def _gen_unit(mode: str, name: str, grade: str, title: str, seq: int,
              level, prior, plan, script, language: str = "ko") -> tuple[dict, dict, str]:
    """모드에 맞는 차시 생성 → (content, meta, kind). build=만들기, learn=개념+문제."""
    if mode == "build":
        data, meta = explore_ai.generate_build_unit(
            name, grade, title, seq, level, prior, plan=plan, script=script, language=language)
        return data, meta, "build"
    data, meta = explore_ai.generate_unit(
        name, grade, title, seq, level, prior, plan=plan, script=script, language=language)
    return data, meta, "lesson"


def _current_unit_payload(db: Session, unit: StudentGameExploreUnit) -> dict:
    payload = {**_unit_meta(unit), "content": _client_content(unit)}
    if unit.kind == "build":
        payload["done_steps"] = _build_done_steps(db, unit.id)
    return payload


def _items_of(kind: str, content: dict) -> list[dict]:
    if kind == "diagnostic":
        return list(content.get("items", []))
    return [b["item"] for b in content.get("blocks", []) if b.get("type") == "problem"]


def _unit_items(unit: StudentGameExploreUnit) -> list[dict]:
    """유닛의 문항 리스트 (원본 언어, 순서 = item_index) — 채점은 항상 이걸로."""
    return _items_of(unit.kind, _base_content(unit))


def _unit_items_lang(unit: StudentGameExploreUnit, lang: Optional[str]) -> list[dict]:
    """뷰 언어 문항 리스트 (표시용 텍스트 — 힌트·해설). 정답은 원본과 동일."""
    return _items_of(unit.kind, _content_for_lang(unit, lang))


def _unit_meta(unit: StudentGameExploreUnit) -> dict:
    return {
        "id": unit.id, "seq": unit.seq, "kind": unit.kind, "title": unit.title,
        "status": unit.status, "model": unit.model,
        "input_tokens": unit.input_tokens, "output_tokens": unit.output_tokens,
        "cost_krw": float(unit.cost_krw or 0), "gen_ms": unit.gen_ms,
    }


def _save_unit(db: Session, journey_id: int, seq: int, kind: str,
               data: dict, meta: dict) -> StudentGameExploreUnit:
    unit = StudentGameExploreUnit(
        journey_id=journey_id, seq=seq, kind=kind,
        title=str(data.get("title") or "무제")[:160],
        content=data, model=meta["model"],
        input_tokens=meta["input_tokens"], output_tokens=meta["output_tokens"],
        cost_krw=meta["cost_krw"], gen_ms=meta["gen_ms"],
    )
    db.add(unit)
    db.flush()
    return unit


def _display_name(user: User) -> str:
    return (user.nickname or user.name or "친구").strip()


# ── 스키마 ──────────────────────────────────────────────

class AnswerRequest(BaseModel):
    item_index: int = Field(..., ge=0, le=50)
    choice_index: Optional[int] = Field(None, ge=0, le=10)   # kind=choice
    value: Optional[float] = None                            # kind=input (숫자 입력)
    text: Optional[str] = Field(None, max_length=600)        # kind=explain (서술)
    hint_level: int = Field(0, ge=0, le=3)
    elapsed_ms: Optional[int] = Field(None, ge=0, le=3_600_000)   # 그 문항 활동 시간(ms)
    lang: Optional[str] = None                               # 현재 보고 있는 언어(해설·피드백 언어)


class TranslateRequest(BaseModel):
    language: str = Field("ko")

    @field_validator("language")
    @classmethod
    def _lang_ok(cls, v: str) -> str:
        return v if v in _LANGS else "ko"


class CompleteRequest(BaseModel):
    active_ms: int = Field(0, ge=0, le=7_200_000)            # 차시 전체 활동 시간(ms)


class StepRequest(BaseModel):
    step_index: int = Field(..., ge=0, le=50)               # 만들기 단계 번호
    done: bool = True                                       # True=완료 체크, False=해제
    elapsed_ms: Optional[int] = Field(None, ge=0, le=3_600_000)


class AskRequest(BaseModel):
    item_index: int = Field(0, ge=0, le=50)
    question: str = Field(..., min_length=2, max_length=300)
    lang: Optional[str] = None   # 보고 있는 언어(답변 언어)


# ── 엔드포인트 ──────────────────────────────────────────

@router.get("/current")
def current_journey(
    db: Session = Depends(get_db),
    user: User = Depends(_require_p0_access),
) -> dict:
    """진행 중 여정 조회 — 없으면 journey_id=None (AI 호출 없음)."""
    existing = db.execute(
        select(StudentGameExploreJourney)
        .where(StudentGameExploreJourney.user_id == user.id,
               StudentGameExploreJourney.status.in_(("active", "draft")))
        .order_by(StudentGameExploreJourney.id.desc())
    ).scalars().first()
    if not existing:
        return {"journey_id": None}
    return get_journey(existing.id, db, user)


@router.get("/me")
def my_profile(
    db: Session = Depends(get_db),
    user: User = Depends(_require_p0_access),
) -> dict:
    """인트로 화면 '수준' 사다리 기본값용 — 학년/기본 수준 (AI 호출 없음)."""
    grade = (user.grade or "초6").strip() or "초6"
    return {"grade_band": grade, "default_level": explore_ai.level_of_grade(grade)}


@router.get("/journeys")
def list_journeys(
    db: Session = Depends(get_db),
    user: User = Depends(_require_p0_access),
) -> dict:
    """미션 관리 허브용 — 내 미션 전체 + 진행률 + 일일 한도 + 나의 기록 (AI 호출 없음)."""
    from sqlalchemy import func as _f
    journeys = db.execute(
        select(StudentGameExploreJourney)
        .where(StudentGameExploreJourney.user_id == user.id)
        .order_by(StudentGameExploreJourney.id.desc())
    ).scalars().all()

    jids = [j.id for j in journeys]
    units = []
    if jids:
        units = db.execute(
            select(StudentGameExploreUnit)
            .where(StudentGameExploreUnit.journey_id.in_(jids))
        ).scalars().all()
    by_j: dict[int, list[StudentGameExploreUnit]] = {}
    for u in units:
        by_j.setdefault(u.journey_id, []).append(u)

    items_solved = 0
    uids = [u.id for u in units]
    if uids:
        items_solved = db.execute(
            select(_f.count(StudentGameExploreResponse.id))
            .where(StudentGameExploreResponse.unit_id.in_(uids),
                   StudentGameExploreResponse.is_correct.isnot(None))
        ).scalar_one() or 0

    cards = []
    units_completed_total = 0
    for j in journeys:
        us = sorted(by_j.get(j.id, []), key=lambda u: u.seq)
        n_completed = sum(1 for u in us if u.status == "completed")
        units_completed_total += n_completed
        current = next((u for u in us if u.status == "ready"), None)
        n_planned = (j.plan or {}).get("n_sessions") if j.plan else None
        titles = (j.plan or {}).get("title_suggestions") if j.status == "draft" and j.plan else None
        cards.append({
            "id": j.id,
            "title": j.title,
            "status": j.status,
            "grade_band": j.grade_band,
            "n_units": len(us),
            "n_completed": n_completed,
            "n_planned": n_planned if isinstance(n_planned, int) else None,
            "current_seq": current.seq if current else None,
            "cost_krw": round(sum(float(u.cost_krw or 0) for u in us), 2),
            "created_at": j.created_at.isoformat() if j.created_at else None,
            "title_suggestions": titles,
        })

    active = sum(1 for j in journeys if j.status == "active")
    paused = sum(1 for j in journeys if j.status == "paused")
    done = sum(1 for j in journeys if j.status == "done")
    return {
        "journeys": cards,
        "active_count": active,
        "active_limit": _ACTIVE_LIMIT,
        "daily": {"used": _daily_used(db, user.id), "cap": _DAILY_GEN_CAP},
        "stats": {
            "active": active,
            "paused": paused,
            "done": done,
            "units_completed": units_completed_total,
            "items_solved": int(items_solved),
        },
    }


class PlanRequest(BaseModel):
    script: str = Field(..., min_length=5, max_length=1200)
    journey_id: Optional[int] = None   # 있으면 그 draft를 새 계획으로 교체 ("다시 쓰기")
    language: str = Field("ko")
    level: Optional[int] = None        # 수준 수동 선택 1~5 (없으면 학년 기본)

    @field_validator("language")
    @classmethod
    def _lang_ok(cls, v: str) -> str:
        return v if v in _LANGS else "ko"

    @field_validator("level")
    @classmethod
    def _level_ok(cls, v):
        return v if isinstance(v, int) and 1 <= v <= 5 else None


def _eff_grade(j: StudentGameExploreJourney) -> str:
    """생성·난이도 계산에 쓸 유효 학년 — 수준 수동선택이 있으면 그 대표 학년, 없으면 실제 학년."""
    return explore_ai.grade_band_for_level(getattr(j, "tier_override", None)) or j.grade_band


@router.post("/plan")
def make_plan(
    payload: PlanRequest,
    db: Session = Depends(get_db),
    user: User = Depends(_require_p0_access),
) -> dict:
    """스크립트 → AI 미션 계획 제안 (컨펌 전).

    journey_id가 오면 그 draft '한 개'만 새 계획으로 덮어쓴다("다시 쓰기").
    안 오면 새 draft를 만든다. 다른 미션(다른 draft·active·완주)은 절대 건드리지 않는다.
    """
    # "다시 쓰기" 대상 draft를 먼저 찾는다 (있으면 새 미션이 아니므로 슬롯 체크 생략)
    target: Optional[StudentGameExploreJourney] = None
    if payload.journey_id is not None:
        cand = db.get(StudentGameExploreJourney, payload.journey_id)
        if cand is not None and cand.user_id == user.id and cand.status == "draft":
            target = cand

    if target is None:
        _require_active_slot(db, user.id)   # 새 미션일 때만 3개 제한 (AI 호출 전 차단)
    _check_daily_cap(db, user.id)

    name = _display_name(user)
    grade = (user.grade or "초6").strip() or "초6"
    # 수준 수동선택이 있으면 그 대표 학년으로 계획을 짠다(글씨·말투·난이도). 없으면 실제 학년.
    eff_grade = explore_ai.grade_band_for_level(payload.level) or grade
    try:
        plan, meta = explore_ai.propose_plan(name, eff_grade, payload.script.strip(),
                                             language=payload.language)
    except ExploreAiError as e:
        raise HTTPException(status_code=502, detail=f"{e}")

    if target is None:
        target = StudentGameExploreJourney(
            user_id=user.id, subject="custom", grade_band=grade, status="draft",
        )
        db.add(target)
    target.title = str(plan["title_suggestions"][0])[:120]
    target.grade_band = grade                 # 실제 학년은 그대로 보존
    target.tier_override = payload.level       # 수동 선택(없으면 None=학년 기본)
    target.language = payload.language
    target.plan = {**plan, "_meta": meta}
    target.source_script = payload.script.strip()
    db.commit()
    return {"journey_id": target.id, "plan": plan, "plan_cost_krw": meta["cost_krw"],
            "plan_gen_ms": meta["gen_ms"]}


class ConfirmRequest(BaseModel):
    title: str = Field(..., min_length=2, max_length=120)


@router.post("/journey/{journey_id}/confirm")
def confirm_plan(
    journey_id: int,
    payload: ConfirmRequest,
    db: Session = Depends(get_db),
    user: User = Depends(_require_p0_access),
) -> dict:
    """계획 컨펌 → 여정 활성화 + 1차시 생성."""
    j = db.get(StudentGameExploreJourney, journey_id)
    if j is None or j.user_id != user.id:
        raise HTTPException(status_code=404, detail="여정을 찾을 수 없어요")
    if j.status != "draft":
        raise HTTPException(status_code=409, detail="이미 시작된 미션이에요")
    _require_active_slot(db, user.id)   # 컨펌 시점 재확인 (동시 진행 3개 제한)
    _check_daily_cap(db, user.id)

    name = _display_name(user)
    try:
        data, meta, kind = _gen_unit(
            _journey_mode(j), name, _eff_grade(j), payload.title.strip(), 1,
            j.level_estimate, None, j.plan, j.source_script, j.language)
    except ExploreAiError as e:
        raise HTTPException(status_code=502, detail=f"AI 생성 실패: {e}")

    j.title = payload.title.strip()
    j.status = "active"
    unit = _save_unit(db, j.id, 1, kind, data, meta)
    db.commit()
    return get_journey(j.id, db, user)


@router.get("/journey/{journey_id}")
def get_journey(
    journey_id: int,
    db: Session = Depends(get_db),
    user: User = Depends(_require_p0_access),
) -> dict:
    j = db.get(StudentGameExploreJourney, journey_id)
    if j is None or j.user_id != user.id:
        raise HTTPException(status_code=404, detail="여정을 찾을 수 없어요")
    units = db.execute(
        select(StudentGameExploreUnit)
        .where(StudentGameExploreUnit.journey_id == j.id)
        .order_by(StudentGameExploreUnit.seq)
    ).scalars().all()
    current = next((u for u in units if u.status == "ready"), None)
    return {
        "journey_id": j.id,
        "title": j.title,
        "status": j.status,
        "grade_band": j.grade_band,
        "language": j.language,
        "level": (j.tier_override or explore_ai.level_of_grade(j.grade_band)),
        "level_is_override": j.tier_override is not None,
        "mode": _journey_mode(j),
        "plan": (j.plan if j.status == "draft" else None),
        "level_estimate": j.level_estimate,
        "units": [_unit_meta(u) for u in units],
        "current_unit": (_current_unit_payload(db, current) if current else None),
        "totals": {
            "cost_krw": round(sum(float(u.cost_krw or 0) for u in units), 2),
            "input_tokens": sum(u.input_tokens for u in units),
            "output_tokens": sum(u.output_tokens for u in units),
        },
    }


@router.get("/report")
def public_unit_report(t: str, db: Session = Depends(get_db)) -> dict:
    """부모 열람용 — 토큰으로 차시 AI 분석 조회 (인증 없음, 토큰 게이트). 정답 등 민감정보 없음."""
    if not t or len(t) < 6:
        raise HTTPException(status_code=404, detail="리포트를 찾을 수 없어요")
    unit = db.execute(
        select(StudentGameExploreUnit).where(StudentGameExploreUnit.report_token == t)
    ).scalars().first()
    if unit is None:
        raise HTTPException(status_code=404, detail="리포트를 찾을 수 없어요")
    j = db.get(StudentGameExploreJourney, unit.journey_id)
    student = db.get(User, j.user_id) if j else None
    name = ((student.nickname or student.name) if student else None) or "우리 아이"
    a = unit.analysis or {}
    return {
        "student": name,
        "mission_title": j.title if j else "",
        "mode": _journey_mode(j) if j else "learn",
        "language": (j.language if j else "ko"),
        "seq": unit.seq, "kind": unit.kind,
        "n_correct": a.get("n_correct"), "n_items": a.get("n_items"),
        "summary": a.get("summary"),
        "strengths": a.get("strengths") or [],
        "to_review": a.get("to_review") or [],
        "level": (j.level_estimate or {}).get("level") if j else None,
        "created_at": unit.created_at.isoformat() if unit.created_at else None,
    }


def _get_unit_for_user(db: Session, unit_id: int, user: User) -> tuple[
        StudentGameExploreUnit, StudentGameExploreJourney]:
    unit = db.get(StudentGameExploreUnit, unit_id)
    if unit is None:
        raise HTTPException(status_code=404, detail="유닛을 찾을 수 없어요")
    j = db.get(StudentGameExploreJourney, unit.journey_id)
    if j is None or j.user_id != user.id:
        raise HTTPException(status_code=404, detail="유닛을 찾을 수 없어요")
    return unit, j


@router.post("/units/{unit_id}/answer")
def answer_item(
    unit_id: int,
    payload: AnswerRequest,
    db: Session = Depends(get_db),
    user: User = Depends(_require_p0_access),
) -> dict:
    """문항 채점 — 서버 저장 정답과 대조. 채점 후 해설·정답 공개.

    채점은 항상 원본 언어 문항(정답 동일)으로, 해설·피드백은 보고 있는 언어(payload.lang)로.
    """
    unit, j = _get_unit_for_user(db, unit_id, user)
    view_lang = payload.lang or j.language
    items = _unit_items(unit)                          # 채점용 (원본, 정답 동일)
    view_items = _unit_items_lang(unit, view_lang)     # 표시용 해설
    if payload.item_index >= len(items):
        raise HTTPException(status_code=400, detail="문항 번호가 맞지 않아요")
    item = items[payload.item_index]
    view_item = view_items[payload.item_index] if payload.item_index < len(view_items) else item
    kind = item.get("kind") or "choice"

    feedback = None
    verdict = None
    answer_index = None
    answer_value = None

    if kind == "choice":
        if payload.choice_index is None:
            raise HTTPException(status_code=400, detail="보기를 골라주세요")
        correct = int(item["answer_index"]) == payload.choice_index
        answer_index = int(item["answer_index"])
        stored = str(payload.choice_index)
    elif kind == "input":
        if payload.value is None:
            raise HTTPException(status_code=400, detail="숫자를 입력해주세요")
        target = float(item["answer_numeric"])
        correct = abs(float(payload.value) - target) <= 1e-3
        answer_value = target
        stored = str(payload.value)
    else:  # explain — AI 판정
        text = (payload.text or "").strip()
        if len(text) < 2:
            raise HTTPException(status_code=400, detail="답을 적어주세요")
        try:
            judged, meta = explore_ai.judge_answer(
                _display_name(user), j.grade_band, str(view_item.get("q") or item.get("q") or ""),
                list(item.get("expected_points") or []), text, language=view_lang,
            )
        except ExploreAiError as e:
            raise HTTPException(status_code=502, detail=f"판정 실패: {e}")
        verdict = judged["verdict"]
        feedback = judged["feedback"]
        correct = verdict == "pass"
        stored = text
        unit.input_tokens += meta["input_tokens"]
        unit.output_tokens += meta["output_tokens"]
        unit.cost_krw = float(unit.cost_krw or 0) + meta["cost_krw"]

    db.add(StudentGameExploreResponse(
        unit_id=unit.id, item_index=payload.item_index,
        answer=stored, is_correct=correct,
        hint_level=payload.hint_level, elapsed_ms=payload.elapsed_ms,
    ))
    db.commit()
    return {
        "correct": correct,
        "kind": kind,
        "verdict": verdict,
        "feedback": feedback,
        "answer_index": answer_index,
        "answer_value": answer_value,
        "explain": view_item.get("explain") or item.get("explain"),
    }


@router.get("/units/{unit_id}/hint")
def get_hint(
    unit_id: int,
    item_index: int,
    level: int,
    lang: Optional[str] = None,
    db: Session = Depends(get_db),
    user: User = Depends(_require_p0_access),
) -> dict:
    """힌트 3단계 — 사전 생성된 힌트 반환 (AI 호출 없음 = 비용 0). lang이면 그 언어 힌트."""
    unit, _ = _get_unit_for_user(db, unit_id, user)
    items = _unit_items_lang(unit, lang)
    if item_index >= len(items):
        raise HTTPException(status_code=400, detail="문항 번호가 맞지 않아요")
    hints = items[item_index].get("hints") or []
    if not (1 <= level <= len(hints)):
        raise HTTPException(status_code=400, detail="힌트 단계가 맞지 않아요")
    # 시각 힌트(그림·애니메이션)는 2단계부터 함께 제공 (숫자라 언어 무관)
    visual = items[item_index].get("visual_hint") if level >= 2 else None
    return {"level": level, "hint": hints[level - 1], "max": len(hints),
            "visual": visual}


@router.post("/units/{unit_id}/translate")
def translate_unit(
    unit_id: int,
    payload: TranslateRequest,
    db: Session = Depends(get_db),
    user: User = Depends(_require_p0_access),
) -> dict:
    """차시 내용을 다른 언어로 번역해 반환 (처음만 AI, 이후 캐싱=무료). 정답·코드는 그대로."""
    unit, j = _get_unit_for_user(db, unit_id, user)
    lang = payload.language
    base_lang = j.language or "ko"
    if lang == base_lang:   # 원본 언어 → 번역 불필요
        return {"language": lang, "content": _client_content(unit), "cost_krw": 0,
                "done_steps": (_build_done_steps(db, unit.id) if unit.kind == "build" else None)}

    tr = (unit.content or {}).get("_translations") or {}
    if lang not in tr:      # 캐시 없으면 번역 (Haiku)
        try:
            translated, meta = explore_ai.translate_content(_base_content(unit), unit.kind, lang)
        except ExploreAiError as e:
            raise HTTPException(status_code=502, detail=f"번역 실패: {e}")
        unit.content = {**unit.content, "_translations": {**tr, lang: translated}}
        unit.input_tokens += meta["input_tokens"]
        unit.output_tokens += meta["output_tokens"]
        unit.cost_krw = float(unit.cost_krw or 0) + meta["cost_krw"]
        db.commit()
        cost = meta["cost_krw"]
    else:
        cost = 0
    content = _strip_content(unit.kind, _content_for_lang(unit, lang))
    return {"language": lang, "content": content, "cost_krw": cost,
            "done_steps": (_build_done_steps(db, unit.id) if unit.kind == "build" else None)}


@router.post("/units/{unit_id}/ask")
def ask_question(
    unit_id: int,
    payload: AskRequest,
    db: Session = Depends(get_db),
    user: User = Depends(_require_p0_access),
) -> dict:
    """궁금해 버튼 — Haiku 즉답 + 기록."""
    unit, j = _get_unit_for_user(db, unit_id, user)
    view_lang = payload.lang or j.language
    items = _unit_items_lang(unit, view_lang)
    ctx = items[payload.item_index].get("concept") if payload.item_index < len(items) else j.title
    try:
        ans, meta = explore_ai.answer_question(
            _display_name(user), j.grade_band, str(ctx or j.title), payload.question,
            language=view_lang,
        )
    except ExploreAiError as e:
        raise HTTPException(status_code=502, detail=f"AI 응답 실패: {e}")
    db.add(StudentGameExploreResponse(
        unit_id=unit.id, item_index=payload.item_index,
        question=payload.question, question_answer=ans,
    ))
    # 질문 답변 비용도 유닛에 합산 (실측 누계)
    unit.input_tokens += meta["input_tokens"]
    unit.output_tokens += meta["output_tokens"]
    unit.cost_krw = float(unit.cost_krw or 0) + meta["cost_krw"]
    db.commit()
    return {"answer": ans, "cost_krw": meta["cost_krw"]}


@router.post("/units/{unit_id}/step-done")
def mark_step(
    unit_id: int,
    payload: StepRequest,
    db: Session = Depends(get_db),
    user: User = Depends(_require_p0_access),
) -> dict:
    """만들기 차시 — 단계 완료 체크/해제 저장 (진행 복원·활동 시간 기록용)."""
    unit, _ = _get_unit_for_user(db, unit_id, user)
    if unit.kind != "build":
        raise HTTPException(status_code=400, detail="만들기 차시가 아니에요")
    existing = db.execute(
        select(StudentGameExploreResponse)
        .where(StudentGameExploreResponse.unit_id == unit.id,
               StudentGameExploreResponse.item_index == payload.step_index,
               StudentGameExploreResponse.is_correct.is_(True))
    ).scalars().first()
    if payload.done and existing is None:
        db.add(StudentGameExploreResponse(
            unit_id=unit.id, item_index=payload.step_index,
            answer="done", is_correct=True, elapsed_ms=payload.elapsed_ms,
        ))
    elif not payload.done and existing is not None:
        db.delete(existing)
    db.commit()
    return {"done_steps": _build_done_steps(db, unit.id)}


@router.post("/units/{unit_id}/complete")
def complete_unit(
    unit_id: int,
    background: BackgroundTasks,
    payload: CompleteRequest = CompleteRequest(),
    db: Session = Depends(get_db),
    user: User = Depends(_require_p0_access),
) -> dict:
    """유닛 완료 → (진단이면 수준 추정) 분석. 계획 마지막 차시면 완주. 활동 시간 기록.

    완료 후 학부모 알림톡(회차별 리포트)을 백그라운드로 발송 (차시당 1회, 실패해도 완료엔 영향 없음).
    """
    unit, j = _get_unit_for_user(db, unit_id, user)
    if unit.status == "completed":
        raise HTTPException(status_code=409, detail="이미 완료한 유닛이에요")
    if payload.active_ms:
        unit.active_ms = payload.active_ms

    # 계획한 마지막 차시면 완주 처리 (다음 차시는 prepare-next에서 생성)
    n_planned = (j.plan or {}).get("n_sessions") if j.plan else None
    is_last = (unit.kind != "diagnostic"
               and isinstance(n_planned, int) and unit.seq >= n_planned)

    name = _display_name(user)

    if unit.kind == "build":
        # 만들기: 문제 채점·AI 분석 없이 완료 단계 수로 요약 (비용 0)
        steps = (unit.content or {}).get("steps", [])
        n_correct = len(_build_done_steps(db, unit.id))
        n_items = len(steps)
        analysis = {
            "summary": f"{name}, {n_correct}단계까지 완성했어! 하나씩 따라 만든 게 대단해.",
            "strengths": [], "to_review": [],
            "next_direction": "다음 단계 만들러 가기",
        }
        meta_a = {"input_tokens": 0, "output_tokens": 0, "cost_krw": 0.0}
    else:
        items = _unit_items(unit)
        rows = db.execute(
            select(StudentGameExploreResponse)
            .where(StudentGameExploreResponse.unit_id == unit.id,
                   StudentGameExploreResponse.is_correct.isnot(None))
            .order_by(StudentGameExploreResponse.id)
        ).scalars().all()
        # 문항별 마지막 응답 기준 요약
        by_item: dict[int, StudentGameExploreResponse] = {}
        for r in rows:
            by_item[r.item_index] = r
        summary_lines = []
        n_correct = 0
        for idx, item in enumerate(items):
            r = by_item.get(idx)
            if r is None:
                summary_lines.append(f"{idx+1}. [{item.get('concept','')}] 미풀이")
                continue
            mark = "정답" if r.is_correct else "오답"
            if r.is_correct:
                n_correct += 1
            hint = f", 힌트 {r.hint_level}단계" if r.hint_level else ""
            summary_lines.append(f"{idx+1}. [{item.get('concept','')}] {mark}{hint}")
        summary = "\n".join(summary_lines) or "풀이 기록 없음"
        n_items = len(items)
        # 아이가 스스로 던진 '궁금해요' 질문 (is_correct=NULL 별도 행) — 부모 내러티브 근거
        q_rows = db.execute(
            select(StudentGameExploreResponse.question)
            .where(StudentGameExploreResponse.unit_id == unit.id,
                   StudentGameExploreResponse.question.isnot(None))
            .order_by(StudentGameExploreResponse.id)
        ).scalars().all()
        cur_questions = [q for q in q_rows if q and len(q.strip()) > 1]
        try:
            if unit.kind == "diagnostic":
                level, meta_a = explore_ai.estimate_level(name, _eff_grade(j), j.title, summary, language=j.language)
                j.level_estimate = level
                analysis = {
                    "summary": level.get("summary"),
                    "strengths": [],
                    "to_review": level.get("focus", []),
                    "next_direction": "수준에 맞춘 첫 차시 시작",
                }
            else:
                analysis, meta_a = explore_ai.analyze_unit(name, j.grade_band, j.title, summary,
                                                           language=j.language, questions=cur_questions)
                # 난이도 조정 반영 (첫 차시면 표준 레벨 3에서 시작)
                base = j.level_estimate or {"level": 3, "summary": "", "focus": []}
                if analysis.get("next_level_delta") in (-1, 0, 1):
                    lv = int(base.get("level", 3)) + int(analysis["next_level_delta"])
                    base = {**base, "level": max(1, min(5, lv)),
                            "focus": analysis.get("to_review", [])}
                j.level_estimate = base
        except ExploreAiError as e:
            raise HTTPException(status_code=502, detail=f"분석 실패: {e}")

    unit.status = "completed"
    unit.analysis = {**analysis, "n_correct": n_correct, "n_items": n_items}
    # 분석 호출 비용은 완료된 유닛에 합산
    unit.input_tokens += meta_a["input_tokens"]
    unit.output_tokens += meta_a["output_tokens"]
    unit.cost_krw = float(unit.cost_krw or 0) + meta_a["cost_krw"]
    if is_last:
        j.status = "done"   # 계획한 차시 전부 완료 → 완주 보관함으로
    db.commit()
    # 학부모 알림톡: 차시 완료 즉시 발송하지 않는다. 완료 차시는 report_sent_at=NULL 로 쌓이고,
    # 매일 21시 크론(app.jobs.explore_daily_report)이 학생별로 묶어 하루 1건만 발송한다.
    # 다음 차시 생성은 여기서 하지 않는다 — 분석은 즉시 보여주고(빠름),
    # 프론트가 /prepare-next 를 백그라운드로 호출해 다음 차시를 미리 만든다(대기 제거).
    return {
        "analysis": unit.analysis,
        "level_estimate": j.level_estimate,
        "done": is_last,
    }


@router.post("/journey/{journey_id}/prepare-next")
def prepare_next_unit(
    journey_id: int,
    db: Session = Depends(get_db),
    user: User = Depends(_require_p0_access),
) -> dict:
    """다음 차시 선생성 — 학생이 분석을 읽는 동안 프론트가 백그라운드로 호출해 대기를 없앤다.

    이미 준비된(ready) 차시가 있으면 그대로 반환(멱등 — 중복 호출·재접속 안전).
    완주한 미션은 생성하지 않는다.
    """
    j = db.get(StudentGameExploreJourney, journey_id)
    if j is None or j.user_id != user.id:
        raise HTTPException(status_code=404, detail="미션을 찾을 수 없어요")
    if j.status == "done":
        return {"ready": False, "done": True, "next_unit": None}

    units = db.execute(
        select(StudentGameExploreUnit)
        .where(StudentGameExploreUnit.journey_id == j.id)
        .order_by(StudentGameExploreUnit.seq)
    ).scalars().all()
    ready = next((u for u in units if u.status == "ready"), None)
    if ready:   # 이미 준비됨 → 그대로 반환
        return {"ready": True, "next_unit": _current_unit_payload(db, ready)}

    completed = [u for u in units if u.status == "completed"]
    if not completed:
        raise HTTPException(status_code=409, detail="완료된 차시가 없어요")
    last = max(completed, key=lambda u: u.seq)
    _check_daily_cap(db, user.id)

    name = _display_name(user)
    try:
        next_data, meta, kind = _gen_unit(
            _journey_mode(j), name, _eff_grade(j), j.title, last.seq + 1,
            j.level_estimate, last.analysis, j.plan, j.source_script, j.language)
    except ExploreAiError as e:
        raise HTTPException(status_code=502, detail=f"AI 생성 실패: {e}")
    next_unit = _save_unit(db, j.id, last.seq + 1, kind, next_data, meta)
    db.commit()
    return {"ready": True, "next_unit": _current_unit_payload(db, next_unit)}


@router.post("/journey/{journey_id}/pause")
def pause_journey(
    journey_id: int,
    db: Session = Depends(get_db),
    user: User = Depends(_require_p0_access),
) -> dict:
    """미션 보류 — 진행 중(active) 슬롯을 비워 다른 미션을 시작할 수 있게."""
    j = db.get(StudentGameExploreJourney, journey_id)
    if j is None or j.user_id != user.id:
        raise HTTPException(status_code=404, detail="미션을 찾을 수 없어요")
    if j.status != "active":
        raise HTTPException(status_code=409, detail="진행 중인 미션만 보류할 수 있어요")
    j.status = "paused"
    db.commit()
    return {"status": "paused"}


@router.post("/journey/{journey_id}/resume")
def resume_journey(
    journey_id: int,
    db: Session = Depends(get_db),
    user: User = Depends(_require_p0_access),
) -> dict:
    """보류한 미션 다시 진행 — 동시 진행 3개 제한 재확인."""
    j = db.get(StudentGameExploreJourney, journey_id)
    if j is None or j.user_id != user.id:
        raise HTTPException(status_code=404, detail="미션을 찾을 수 없어요")
    if j.status != "paused":
        raise HTTPException(status_code=409, detail="보류 중인 미션만 다시 시작할 수 있어요")
    _require_active_slot(db, user.id)
    j.status = "active"
    db.commit()
    return {"status": "active"}


@router.delete("/journey/{journey_id}", status_code=status.HTTP_204_NO_CONTENT)
def reset_journey(
    journey_id: int,
    db: Session = Depends(get_db),
    user: User = Depends(_require_p0_access),
):
    """P0 검증용 — 여정 삭제하고 처음부터 다시."""
    from fastapi import Response
    j = db.get(StudentGameExploreJourney, journey_id)
    if j is None or j.user_id != user.id:
        raise HTTPException(status_code=404, detail="여정을 찾을 수 없어요")
    db.delete(j)
    db.commit()
    return Response(status_code=status.HTTP_204_NO_CONTENT)
