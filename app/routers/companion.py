"""내 작업실 — 조립 로봇 버디 라우터.

GET  /api/game/companion       — 로봇 상태 + 다음 단계 + 작업실 오브제 (전부 실데이터 파생)
POST /api/game/companion/name  — 로봇 작명/재작명

인증: get_current_student (경로 파라미터 없음 → IDOR 원천 차단, 항상 본인 것만).
저장하는 건 로봇 이름·종류·생성시각뿐. stage·mood·오브제는 저장 안 함.
"""
from __future__ import annotations

from datetime import date

from fastapi import APIRouter, Depends, HTTPException, Response, status
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.db import get_db
from app.core.dependencies import get_current_student
from app.core.lab_blocklist import is_forbidden
from app.core.point_award import lifetime_earned_p, tier_for
from app.models.companion import StudentGameCompanion
from app.models.game import StudentGameMissionLog
from app.models.user import User
from app.models.wallet import StudentGamePointLog
from app.models.work import StudentGameWorkSubmission
from app.schemas.companion import (
    CompanionOut,
    NameRequest,
    NameResponse,
    NextStageOut,
    RobotOut,
    SpaceObjectOut,
    SpaceOut,
)


router = APIRouter()


# ── 조립 단계 매핑 (티어 key → 단계) ────────────────────────
# 티어 로직은 tier_for() 재사용 — 여기선 표시용 매핑만.
# parts_on은 누적(하위 단계 부품 유지).
_STAGES: dict[str, tuple[int, str, list[str]]] = {
    "seed":     (0, "코어 기동",   ["core"]),
    "bronze":   (1, "팔 장착",     ["core", "arms"]),
    "silver":   (2, "다리 장착",   ["core", "arms", "legs"]),
    "gold":     (3, "헤드 장착",   ["core", "arms", "legs", "head"]),
    "platinum": (4, "디테일 점등", ["core", "arms", "legs", "head", "antenna", "panel"]),
    "diamond":  (5, "완전체",       ["core", "arms", "legs", "head", "antenna", "panel", "glow", "wing"]),
}

# ── 기분(mood) 매핑 ────────────────────────────────────────
_MOOD_LABEL = {"excited": "신남", "normal": "보통", "sleepy": "쿨쿨"}


def _mood_for(last_active_days: int | None) -> str:
    """마지막 활동 후 경과일 → 기분."""
    if last_active_days is None:
        return "sleepy"
    if last_active_days == 0:
        return "excited"
    if last_active_days <= 2:
        return "normal"
    return "sleepy"


# ── 작업실 오브제 8종 정의 (key, label, icon, threshold, desc) ──
# count 소스는 아래 _object_counts()에서 실데이터로 채운다.
_OBJECT_DEFS: list[tuple[str, str, str, int, str]] = [
    ("flag_first_day",   "개국 깃발",      "flag",   1,  "첫 출석 도장을 찍으면 작업실에 개국 깃발이 걸려요."),
    ("trophy_first_work", "첫 작품 트로피", "trophy", 1,  "작품을 하나 제출하면 첫 작품 트로피가 놓여요."),
    ("shelf_works",      "명예 선반",      "shelf",  1,  "승인된 작품이 생기면 명예 선반에 전시돼요."),
    ("medal_missions",   "미션 훈장",      "medal",  10, "미션 10개를 완료하면 미션 훈장을 받아요."),
    ("book_notes",       "연구노트 책장",  "book",   5,  "연구노트를 5번 쓰면 책장이 가득 채워져요."),
    ("plant_streak7",    "성장 화분",      "plant",  1,  "7일 연속 출석하면 성장 화분이 자라나요."),
    ("clock_streak30",   "황금 시계",      "clock",  1,  "30일 연속 출석하면 황금 시계가 돌아가요."),
    ("frame_likes",      "인기 액자",      "heart",  5,  "응원 받은 기록이 5개 모이면 인기 액자가 걸려요."),
]


def _object_counts(db: Session, uid: int) -> dict[str, int]:
    """오브제 8종의 카운트를 실데이터에서 파생 — 쿼리 최소화."""
    # 1) point_log 4종 활동 카운트 (GROUP BY 한 방)
    rows = db.execute(
        select(StudentGamePointLog.activity_key, func.count())
        .where(
            StudentGamePointLog.user_id == uid,
            StudentGamePointLog.activity_key.in_(
                ("note_write", "streak_7", "streak_30", "like_received")
            ),
        )
        .group_by(StudentGamePointLog.activity_key)
    ).all()
    plog = {k: int(c) for k, c in rows}

    # 2) daily_login 서로 다른 날짜 수 (DISTINCT DATE 한 방)
    distinct_login_days = db.execute(
        select(func.count(func.distinct(func.date(StudentGamePointLog.occurred_at))))
        .where(
            StudentGamePointLog.user_id == uid,
            StudentGamePointLog.activity_key == "daily_login",
        )
    ).scalar_one() or 0

    # 3) 작품: 제출(비-draft) / 승인·게재 카운트 (한 방, FILTER)
    w = db.execute(
        select(
            func.count().filter(StudentGameWorkSubmission.status != "draft"),
            func.count().filter(
                StudentGameWorkSubmission.status.in_(("approved", "published"))
            ),
        ).where(StudentGameWorkSubmission.user_id == uid)
    ).one()
    work_non_draft = int(w[0] or 0)
    work_visible = int(w[1] or 0)

    # 4) 미션 로그 (로비 리포트와 동일 필터: mission_kind != 'auto')
    mission_count = db.execute(
        select(func.count())
        .select_from(StudentGameMissionLog)
        .where(
            StudentGameMissionLog.user_id == uid,
            StudentGameMissionLog.mission_kind != "auto",
        )
    ).scalar_one() or 0

    return {
        "flag_first_day":    int(distinct_login_days),
        "trophy_first_work": work_non_draft,
        "shelf_works":       work_visible,
        "medal_missions":    int(mission_count),
        "book_notes":        plog.get("note_write", 0),
        "plant_streak7":     plog.get("streak_7", 0),
        "clock_streak30":    plog.get("streak_30", 0),
        "frame_likes":       plog.get("like_received", 0),
    }


def _last_active_days(db: Session, uid: int) -> int | None:
    """마지막 적립(delta_p>0) 활동일로부터 오늘까지 경과일. 기록 없으면 None."""
    last = db.execute(
        select(func.max(func.date(StudentGamePointLog.occurred_at))).where(
            StudentGamePointLog.user_id == uid,
            StudentGamePointLog.delta_p > 0,
        )
    ).scalar_one()
    if last is None:
        return None
    return (date.today() - last).days


def _build_space(db: Session, uid: int) -> SpaceOut:
    counts = _object_counts(db, uid)
    objects: list[SpaceObjectOut] = []
    unlocked = 0
    for key, label, icon, threshold, desc in _OBJECT_DEFS:
        cnt = counts.get(key, 0)
        is_unlocked = cnt >= threshold
        if is_unlocked:
            unlocked += 1
        objects.append(
            SpaceObjectOut(
                key=key, label=label, icon=icon,
                unlocked=is_unlocked, count=cnt, threshold=threshold, desc=desc,
            )
        )
    return SpaceOut(objects=objects, unlocked_count=unlocked, total_count=len(objects))


@router.get("", response_model=CompanionOut)
def get_companion(
    student: User = Depends(get_current_student),
    db: Session = Depends(get_db),
) -> CompanionOut:
    """로봇 버디 현재 상태 전체 — 이름 미작명이면 name/born_at은 null."""
    uid = student.id
    lifetime_p = lifetime_earned_p(db, uid)
    tier = tier_for(lifetime_p)

    stage_index, stage_label, parts_on = _STAGES[tier["key"]]

    last_days = _last_active_days(db, uid)
    mood = _mood_for(last_days)

    row = db.get(StudentGameCompanion, uid)

    robot = RobotOut(
        name=row.name if row else None,
        born_at=row.born_at if row else None,
        stage_index=stage_index,
        stage_key=tier["key"],
        stage_label=stage_label,
        stage_min_p=tier["min_p"],
        parts_on=parts_on,
        mood=mood,
        mood_label=_MOOD_LABEL[mood],
        last_active_days=last_days,
    )

    next_stage = None
    if tier["next_key"] is not None:
        next_stage = NextStageOut(
            stage_key=tier["next_key"],
            label=_STAGES[tier["next_key"]][1],
            min_p=tier["next_min_p"],
            to_next_p=tier["to_next"],
        )

    return CompanionOut(
        robot=robot,
        next_stage=next_stage,
        lifetime_p=lifetime_p,
        space=_build_space(db, uid),
    )


@router.post("/name", response_model=NameResponse)
def set_name(
    payload: NameRequest,
    response: Response,
    student: User = Depends(get_current_student),
    db: Session = Depends(get_db),
) -> NameResponse:
    """로봇 작명/재작명 — 행 없으면 201 생성, 있으면 200 갱신."""
    name = (payload.name or "").strip()
    if not (1 <= len(name) <= 12):
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="이름은 1~12자로 지어주세요.",
        )
    if is_forbidden(name):
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="사용할 수 없는 이름이에요. 다른 이름을 지어주세요.",
        )

    uid = student.id
    row = db.get(StudentGameCompanion, uid)
    if row is None:
        row = StudentGameCompanion(user_id=uid, name=name)
        db.add(row)
        response.status_code = status.HTTP_201_CREATED
    else:
        row.name = name
        response.status_code = status.HTTP_200_OK
    db.commit()
    db.refresh(row)
    return NameResponse(name=row.name, born_at=row.born_at)
