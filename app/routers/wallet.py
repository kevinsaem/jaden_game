"""지갑(Wallet) 라우터 — 활동 포인트(P) · 재료비(C) 상세 페이지 데이터.

GET /api/wallet/points    — 활동 포인트 잔액·룰·내역
GET /api/wallet/materials — 재료비 잔액 (충전·차감 내역은 Phase 2)

수익(W)은 정책 미정 — 별도 엔드포인트 없음. 로비 응답에서 0만 노출.
"""
from __future__ import annotations

from fastapi import APIRouter, Depends
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from datetime import date

from fastapi import HTTPException, status

from app.core.db import get_db
from app.core.dependencies import get_current_student
from app.core.point_award import lifetime_earned_p, tier_for
from app.core.point_rules import list_rules, label_for
from app.models.cashmarket import StudentGameCashLog
from app.models.user import User
from app.models.wallet import MaterialLedger, StudentGamePointLog
from app.schemas.wallet import (
    CashLogItem,
    ConvertRequest,
    ConvertResponse,
    MaterialLogItem,
    PointLogItem,
    PointRule,
    WalletCashResponse,
    WalletMaterialsResponse,
    WalletPointsResponse,
)


# ── 환율·한도 정수 상수 ────────────────────────────────
RATE_P_TO_W = 10                # 10 P = 1 W
DAILY_CONVERT_LIMIT_W = 200     # 폴백(티어 미상) 기본 한도

# 등급별 일일 전환 한도 (사장님 결정 2026-07-14, A안)
# 많이 번 학생일수록 상점에서 더 쓸 수 있게 — P 싱크 + 등급 실용 혜택.
_TIER_CONVERT_LIMIT_W: dict[str, int] = {
    "seed": 100,
    "bronze": 100,
    "silver": 200,
    "gold": 300,
    "platinum": 400,
    "diamond": 500,
}


def daily_convert_limit_w(db: Session, user_id: int) -> int:
    """학생의 현재 등급(평생 번 P 기준)에 따른 일일 전환 한도."""
    tier = tier_for(lifetime_earned_p(db, user_id))
    return _TIER_CONVERT_LIMIT_W.get(tier["key"], DAILY_CONVERT_LIMIT_W)


router = APIRouter()


_MATERIAL_PLACEHOLDER_EMPTY = "아직 충전·사용 내역이 없어요"


def _combine_note(title: str | None, detail: str | None) -> str | None:
    """title과 detail을 한 줄 메모로 결합. detail 너무 길면 자름."""
    parts = []
    if title:
        parts.append(title.strip())
    if detail:
        d = detail.strip().replace("\n", " ")
        if len(d) > 80:
            d = d[:80] + "…"
        if d:
            parts.append(d)
    if not parts:
        return None
    return " · ".join(parts)


@router.get("/points", response_model=WalletPointsResponse)
def wallet_points(
    db: Session = Depends(get_db),
    student: User = Depends(get_current_student),
) -> WalletPointsResponse:
    """활동 포인트(P) 잔액·룰·최근 50건 내역."""
    # 잔액 = SUM(delta_p) — 행 없으면 0
    balance = db.execute(
        select(func.coalesce(func.sum(StudentGamePointLog.delta_p), 0))
        .where(StudentGamePointLog.user_id == student.id)
    ).scalar_one()

    # 전체 내역 수
    total_count = db.execute(
        select(func.count(StudentGamePointLog.id))
        .where(StudentGamePointLog.user_id == student.id)
    ).scalar_one()

    # 최근 50건 (occurred_at DESC)
    rows = db.execute(
        select(StudentGamePointLog)
        .where(StudentGamePointLog.user_id == student.id)
        .order_by(StudentGamePointLog.occurred_at.desc(), StudentGamePointLog.id.desc())
        .limit(50)
    ).scalars().all()

    items = [
        PointLogItem(
            id=r.id,
            activity_key=r.activity_key,
            activity_label=label_for(db, r.activity_key),
            delta_p=r.delta_p,
            note=r.note,
            occurred_at=r.occurred_at,
        )
        for r in rows
    ]

    rules = [PointRule(**r) for r in list_rules(db)]

    return WalletPointsResponse(
        balance_p=int(balance),
        rules=rules,
        items=items,
        total_count=int(total_count),
    )


@router.get("/materials", response_model=WalletMaterialsResponse)
def wallet_materials(
    db: Session = Depends(get_db),
    student: User = Depends(get_current_student),
) -> WalletMaterialsResponse:
    """재료비(C) 잔액 + 충전·차감 내역 최근 50건.

    잔액은 `users.material_balance` (booking/admin이 관리).
    내역은 `material_ledger` (충전·완료된 사용을 1행씩 기록 — booking/admin이 INSERT).
    """
    rows = db.execute(
        select(MaterialLedger)
        .where(MaterialLedger.student_id == student.id)
        .order_by(MaterialLedger.occurred_at.desc(), MaterialLedger.id.desc())
        .limit(50)
    ).scalars().all()

    items = [
        MaterialLogItem(
            id=r.id,
            kind="charge" if r.direction == "charge" else "use",
            amount=int(r.amount),
            note=_combine_note(r.title, r.detail),
            occurred_at=r.occurred_at,
        )
        for r in rows
    ]

    placeholder = "" if items else _MATERIAL_PLACEHOLDER_EMPTY

    return WalletMaterialsResponse(
        balance_c=int(student.material_balance or 0),
        items=items,
        placeholder_note=placeholder,
    )


# ── 캐시(W) 잔액·내역 ─────────────────────────────────

def _cash_balance(db: Session, user_id: int) -> int:
    val = db.execute(
        select(func.coalesce(func.sum(StudentGameCashLog.delta_w), 0))
        .where(StudentGameCashLog.user_id == user_id)
    ).scalar_one() or 0
    return int(val)


def _today_converted_w(db: Session, user_id: int) -> int:
    """오늘 양의 convert 합계 — 일일 전환 한도 체크용."""
    val = db.execute(
        select(func.coalesce(func.sum(StudentGameCashLog.delta_w), 0))
        .where(
            StudentGameCashLog.user_id == user_id,
            StudentGameCashLog.kind == "convert",
            StudentGameCashLog.delta_w > 0,
            func.date(StudentGameCashLog.occurred_at) == date.today(),
        )
    ).scalar_one() or 0
    return int(val)


def _p_balance(db: Session, user_id: int) -> int:
    val = db.execute(
        select(func.coalesce(func.sum(StudentGamePointLog.delta_p), 0))
        .where(StudentGamePointLog.user_id == user_id)
    ).scalar_one() or 0
    return int(val)


@router.get("/cash", response_model=WalletCashResponse)
def wallet_cash(
    db: Session = Depends(get_db),
    student: User = Depends(get_current_student),
) -> WalletCashResponse:
    """캐시(W) 잔액 + 환율 + 일 한도 + 최근 50건 로그."""
    rows = db.execute(
        select(StudentGameCashLog)
        .where(StudentGameCashLog.user_id == student.id)
        .order_by(StudentGameCashLog.occurred_at.desc(), StudentGameCashLog.id.desc())
        .limit(50)
    ).scalars().all()
    total = db.execute(
        select(func.count(StudentGameCashLog.id))
        .where(StudentGameCashLog.user_id == student.id)
    ).scalar_one() or 0
    items = [
        CashLogItem(
            id=r.id, kind=r.kind, delta_w=r.delta_w,
            note=r.note, occurred_at=r.occurred_at,
        )
        for r in rows
    ]
    return WalletCashResponse(
        balance_w=_cash_balance(db, student.id),
        balance_p=_p_balance(db, student.id),
        rate_p_to_w=RATE_P_TO_W,
        daily_convert_limit_w=daily_convert_limit_w(db, student.id),
        today_converted_w=_today_converted_w(db, student.id),
        items=items,
        total_count=int(total),
    )


@router.post("/convert", response_model=ConvertResponse, status_code=status.HTTP_201_CREATED)
def convert_p_to_w(
    payload: ConvertRequest,
    db: Session = Depends(get_db),
    student: User = Depends(get_current_student),
) -> ConvertResponse:
    """P → W 전환.

    - amount_p 는 환율 배수여야 함 (10 단위)
    - 보유 P >= amount_p
    - 오늘 전환량 + 새 W <= 일 한도
    - 멱등성·동시성: 한 트랜잭션 안에서 잔액 → 차감 → 적립
    """
    amount_p = int(payload.amount_p)
    if amount_p <= 0 or amount_p % RATE_P_TO_W != 0:
        raise HTTPException(
            status_code=400,
            detail=f"{RATE_P_TO_W}P 단위로만 전환할 수 있어요 (예: 100P → 10W)",
        )
    received_w = amount_p // RATE_P_TO_W

    # 같은 학생의 동시 전환 요청 직렬화 — 더블클릭·중복 탭이 잔액 검증을
    # 동시에 통과해 P가 음수가 되는 것을 방지 (커밋 시 잠금 해제)
    db.execute(select(User.id).where(User.id == student.id).with_for_update())

    bal_p = _p_balance(db, student.id)
    if bal_p < amount_p:
        raise HTTPException(
            status_code=409,
            detail=f"활동 포인트가 부족해요 — 현재 {bal_p}P, 필요 {amount_p}P",
        )

    limit_w = daily_convert_limit_w(db, student.id)
    today_converted = _today_converted_w(db, student.id)
    if today_converted + received_w > limit_w:
        remain = max(0, limit_w - today_converted)
        raise HTTPException(
            status_code=429,
            detail=f"오늘 전환 한도 초과 — 오늘 {limit_w}W 까지, "
                   f"남은 {remain}W ({remain*RATE_P_TO_W}P)",
        )

    # P 차감 (음수 로그)
    db.add(StudentGamePointLog(
        user_id=student.id,
        activity_key="cash_convert",
        delta_p=-amount_p,
        note=f"캐시 전환: {amount_p}P → {received_w}W",
    ))
    # W 적립
    db.add(StudentGameCashLog(
        user_id=student.id,
        kind="convert",
        delta_w=received_w,
        note=f"포인트 전환: {amount_p}P → {received_w}W",
    ))
    db.commit()
    return ConvertResponse(
        converted_p=amount_p,
        received_w=received_w,
        balance_p=_p_balance(db, student.id),
        balance_w=_cash_balance(db, student.id),
        today_converted_w=_today_converted_w(db, student.id),
    )
