"""게임 데이터 라우터 — 캐릭터 선택·로비 데이터."""
from __future__ import annotations

from datetime import datetime, timezone

from fastapi import APIRouter, Depends, status
from sqlalchemy.orm import Session

from app.core.db import get_db
from app.core.dependencies import get_current_student
from app.models.game import StudentGameProfile
from app.models.user import User
from app.schemas.game import (
    CharacterPickRequest,
    GameProfileResponse,
    LobbyData,
)


router = APIRouter()


# ── 캐릭터 선택 ───────────────────────────────────────────

# 기본 캐릭터별 시작 스킨 (DB 별도 마스터 테이블 추가 전까지 코드 매핑)
_DEFAULT_SKINS = {
    1: "CRT MONITOR",   # MINA
    2: "NEON DRIVE",    # NOVA
    3: "LUNAR SCOPE",   # LUNA
    4: "GRID HOODIE",   # CODE
    5: "PRISM JACKET",  # RAY
    6: "CARGO PACK",    # FIN
    7: "IGNITE GEAR",   # BLAZE
    8: "SILENT CLOAK",  # ACY
    9: "CONDUCTOR",     # MOMO
}


@router.get("/profile", response_model=GameProfileResponse | None)
def get_profile(
    db: Session = Depends(get_db),
    student: User = Depends(get_current_student),
) -> GameProfileResponse | None:
    """현재 학생의 게임 프로필. 캐릭터 미선택이면 null."""
    profile = db.get(StudentGameProfile, student.id)
    if profile is None:
        return None
    return GameProfileResponse(
        user_id=profile.user_id,
        character_id=profile.character_id,
        starter_skin=profile.starter_skin,
        onboarded_at=profile.onboarded_at,
        last_played_at=profile.last_played_at,
    )


@router.post(
    "/profile/character",
    response_model=GameProfileResponse,
    status_code=status.HTTP_200_OK,
)
def pick_character(
    payload: CharacterPickRequest,
    db: Session = Depends(get_db),
    student: User = Depends(get_current_student),
) -> GameProfileResponse:
    """캐릭터 선택·변경 (1~9). 최초면 INSERT, 이후엔 UPDATE."""
    profile = db.get(StudentGameProfile, student.id)
    skin = payload.starter_skin or _DEFAULT_SKINS.get(payload.character_id)

    if profile is None:
        profile = StudentGameProfile(
            user_id=student.id,
            character_id=payload.character_id,
            starter_skin=skin,
        )
        db.add(profile)
    else:
        profile.character_id = payload.character_id
        profile.starter_skin = skin
        profile.last_played_at = datetime.now(timezone.utc)

    db.commit()
    db.refresh(profile)
    return GameProfileResponse(
        user_id=profile.user_id,
        character_id=profile.character_id,
        starter_skin=profile.starter_skin,
        onboarded_at=profile.onboarded_at,
        last_played_at=profile.last_played_at,
    )


# ── 로비 데이터 ───────────────────────────────────────────

@router.get("/lobby", response_model=LobbyData)
def get_lobby(
    db: Session = Depends(get_db),
    student: User = Depends(get_current_student),
) -> LobbyData:
    """로비 첫 화면에 필요한 데이터 묶음.

    MVP: 캐릭터·기본 정보만. 자산 P/C/W는 unified의 point_transactions 합계로 추후 확장.
    """
    profile = db.get(StudentGameProfile, student.id)
    return LobbyData(
        user_name=student.name,
        nickname=student.nickname,
        grade=student.grade,
        character_id=profile.character_id if profile else None,
        balance_p=0,  # TODO: SUM(point_transactions WHERE point_type='activity')
        balance_c=student.material_balance or 0,
        balance_w=0,  # TODO: SUM(point_transactions WHERE point_type='revenue')
    )
