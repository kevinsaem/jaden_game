"""게임 데이터 라우터 — 캐릭터 선택·로비 데이터."""
from __future__ import annotations

from datetime import date, datetime, timedelta, timezone

from fastapi import (
    APIRouter, BackgroundTasks, Cookie, Depends, File, HTTPException,
    Query, Request, Response, UploadFile, status,
)
from sqlalchemy.orm import Session

from app.core.db import get_db
from app.core.dependencies import get_current_student
from app.core.report_words import CAT_LABELS, build_mission_suggestions
from app.core.session import SESSION_COOKIE_NAME, read_session
from app.core.useragent import is_mobile_ua

from sqlalchemy import func, or_, select, text, update

from app.models.game import (
    GameNotice,
    GameNoticeView,
    StudentGameProfile,
    StudentGameMissionLog,
    StudentGameSessionStats,
    StudentGameSessionActualTime,
    StudentGameMissionReport,
    StudentGameMissionReportItem,
    StudentGameReportWord,
)
from app.models.plaza_engagement import (
    StudentGameWorkFeedback,
    StudentGameWorkLike,
    StudentGameWorkReaction,
    StudentGameWorkReport,
    StudentGameWorkView,
)
from app.core.point_award import (
    award_point,
    has_ever_awarded,
    today_p_total,
    lifetime_earned_p,
    tier_for,
    consecutive_login_days,
)
from app.models.wallet import StudentGamePointLog
from app.models.cashmarket import (
    StudentGameCashLog,
    GameMarketItem,
    StudentGameInventory,
)
from app.models.future_stack import StudentGameFutureStackRun
from app.models.textbook import Textbook, TextbookAdoption
from app.models.user import User
from app.models.work import StudentGameWorkSubmission
from app.models.notification import StudentGameNotification
from app.core.class_report_send import (
    auto_send_class_report,
    is_session_report_complete,
)
from app.core.notify import notify_like_received
from app.core.plaza_ranking import (
    ensure_weekly_ranking,
    featured_work_ids,
    week_start as _plaza_week_start,
)
from app.schemas.game import (
    AiDraftRequest,
    AiDraftResponse,
    CharacterPickRequest,
    EquippedSkinInfo,
    GameProfileResponse,
    LikeToggleResponse,
    LobbyData,
    MarkReadResponse,
    NotificationItem,
    NotificationsResponse,
    PointTierInfo,
    NoticeBrief,
    NoticeDetail,
    MissionTodayRequest,
    MissionTodayResponse,
    PlazaItem,
    PlazaItemDetail,
    PlazaResponse,
    ReportCustomWordAddRequest,
    ReportCustomWordItem,
    ReportCustomWordsResponse,
    ReportItem,
    ReportMission,
    ReportRequest,
    ReportResponse,
    WorkFeedbackCreateRequest,
    WorkFeedbackItem,
    WorkFeedbackListResponse,
    ReactionKindState,
    WorkReactionResponse,
    FeedbackReplyRequest,
    ReportSubmitRequest,
    ReportTodayData,
    MissionSuggestWords,
    SuggestWordsRequest,
    SuggestWordsResponse,
    TextbookItem,
    TextbookListResponse,
    TextbookPlaceholder,
    TodaySession,
    TodaySessionSlot,
    ViewResponse,
    VisitResponse,
)
from app.schemas.lab import grade_to_band as _grade_to_band_kr


# class_sessions.status 중 "오늘 수업 있음(미션 활성)"으로 처리할 값
_ACTIVE_SESSION_STATUSES = {"scheduled", "makeup", "completed"}

# 미션 카드 풀에서 숨기는 textbook id (트레이 끝에 자동 슬롯으로 강제 포함되는 카드)
# - 24: '연구노트 작성' (수업 마무리 5분 고정)
_HIDDEN_TEXTBOOK_IDS = {24}


router = APIRouter()


# ── 실제 수업 시간 기록 (start / end) — 학생의 실제 출석·종료 시각 ───
def _record_actual_start(
    db: Session, user_id: int, session_id: int | None
) -> StudentGameSessionActualTime:
    """학생의 실제 수업 시작 시각 기록. 같은 날 이미 있으면 그대로 유지(시작 시간은 최초 1회만)."""
    today_d = date.today()
    rec = db.execute(
        select(StudentGameSessionActualTime).where(
            StudentGameSessionActualTime.user_id == user_id,
            StudentGameSessionActualTime.session_date == today_d,
        )
    ).scalar_one_or_none()
    if rec is None:
        rec = StudentGameSessionActualTime(
            user_id=user_id,
            session_id=session_id,
            session_date=today_d,
            actual_start_at=datetime.now(timezone.utc),
        )
        db.add(rec)
        db.flush()
    else:
        # 기존 행에 session_id가 비었으면 채워줌
        if rec.session_id is None and session_id is not None:
            rec.session_id = session_id
            db.flush()
    return rec


def _record_actual_end(
    db: Session, user_id: int, session_id: int | None
) -> StudentGameSessionActualTime | None:
    """학생의 실제 수업 종료 시각 기록. 시작 기록 없으면 생성하면서 동시 기록."""
    today_d = date.today()
    rec = db.execute(
        select(StudentGameSessionActualTime).where(
            StudentGameSessionActualTime.user_id == user_id,
            StudentGameSessionActualTime.session_date == today_d,
        )
    ).scalar_one_or_none()
    now_utc = datetime.now(timezone.utc)
    if rec is None:
        # 시작 기록 누락된 채 종료 — 시작도 동시에 기록 (방어적)
        rec = StudentGameSessionActualTime(
            user_id=user_id,
            session_id=session_id,
            session_date=today_d,
            actual_start_at=now_utc,
            actual_end_at=now_utc,
        )
        db.add(rec)
        db.flush()
    else:
        rec.actual_end_at = now_utc
        if rec.session_id is None and session_id is not None:
            rec.session_id = session_id
        db.flush()
    return rec


@router.post("/class-actual/start", status_code=status.HTTP_204_NO_CONTENT)
def class_actual_start(
    db: Session = Depends(get_db),
    student: User = Depends(get_current_student),
) -> Response:
    """학생이 미션 만들기(dogfight) 게임 시작 시각 기록. 이미 있으면 NO-OP."""
    _can, _reason, sid = _today_can_play_report(db, student.id)
    _record_actual_start(db, student.id, sid)
    db.commit()
    return Response(status_code=status.HTTP_204_NO_CONTENT)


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

# ── 메이커 광장 ─────────────────────────────────────────
#
# 본격 가동 (2026-06-10): student_game_work_submission 실데이터.
# 좋아요/조회/신고는 student_game_work_like/view/report에 영구 저장.
# 더미 데이터는 제거됨.

# ── 학년 영문 코드 매핑 (사장님 결정: elem|mid|high|adult) ──
_GRADE_BAND_KR_TO_EN = {
    "초등": "elem",
    "중등": "mid",
    "고등": "high",
    "성인": "adult",
}


def _grade_band_en(grade: str | None) -> str | None:
    kr = _grade_to_band_kr(grade)
    if kr is None:
        return None
    return _GRADE_BAND_KR_TO_EN.get(kr)


# ── 광장 정렬·필터링 상수 ──────────────────────────────
_PLAZA_VISIBLE_STATUSES = ("approved", "published")  # under_review 노출 X
_PLAZA_CATEGORIES = {"game", "web", "app", "code"}
_PLAZA_GRADE_BANDS = {"elem", "mid", "high", "adult"}

# 자동 검수 트리거 (신고 N건 누적 시 작품 status='under_review')
_PLAZA_REPORT_AUTO_REVIEW_THRESHOLD = 5

# 좋아요 rate-limit (학생당 분당)
_PLAZA_LIKE_PER_MINUTE = 30

# is_hot 판정 (최근 7일 좋아요 ≥ N)
_PLAZA_HOT_RECENT_DAYS = 7
_PLAZA_HOT_MIN_LIKES = 5

# is_new (게재 N일 이내)
_PLAZA_NEW_DAYS = 14


def _optional_student(
    session_cookie: str | None = Cookie(default=None, alias=SESSION_COOKIE_NAME),
    db: Session = Depends(get_db),
) -> User | None:
    """비로그인 허용 — 광장 목록·상세는 게스트도 OK."""
    uid = read_session(session_cookie)
    if uid is None:
        return None
    user = db.get(User, uid)
    if user is None or not user.is_active:
        return None
    return user


# ── 광장 내부 헬퍼 ─────────────────────────────────────

def _plaza_now() -> datetime:
    return datetime.now(timezone.utc)


def _plaza_top_ids(db: Session, n: int = 3) -> set[int]:
    """전체 likes_count 상위 N개 작품 id 셋 (is_top 표시용)."""
    rows = db.execute(
        select(StudentGameWorkSubmission.id)
        .where(StudentGameWorkSubmission.status.in_(_PLAZA_VISIBLE_STATUSES))
        .order_by(StudentGameWorkSubmission.likes_count.desc())
        .limit(n)
    ).scalars().all()
    return set(rows)


def _plaza_hot_work_ids(db: Session) -> set[int]:
    """최근 7일 좋아요 ≥ 5인 작품 id 셋 (is_hot)."""
    since = _plaza_now() - timedelta(days=_PLAZA_HOT_RECENT_DAYS)
    rows = db.execute(
        select(
            StudentGameWorkLike.work_id,
            func.count(StudentGameWorkLike.id).label("cnt"),
        )
        .where(StudentGameWorkLike.created_at >= since)
        .group_by(StudentGameWorkLike.work_id)
        .having(func.count(StudentGameWorkLike.id) >= _PLAZA_HOT_MIN_LIKES)
    ).all()
    return {r.work_id for r in rows}


def _plaza_liked_ids(db: Session, user_id: int, work_ids: list[int]) -> set[int]:
    """학생이 이미 좋아요 누른 작품 id."""
    if not work_ids:
        return set()
    rows = db.execute(
        select(StudentGameWorkLike.work_id).where(
            StudentGameWorkLike.user_id == user_id,
            StudentGameWorkLike.work_id.in_(work_ids),
        )
    ).scalars().all()
    return set(rows)


def _plaza_author_meta(db: Session, user_ids: list[int]) -> dict[int, dict]:
    """학생 id → {name, nickname, grade, character_id} 한 번에 조회."""
    if not user_ids:
        return {}
    rows = db.execute(
        select(
            User.id, User.name, User.nickname, User.grade,
            StudentGameProfile.character_id,
        )
        .outerjoin(
            StudentGameProfile, StudentGameProfile.user_id == User.id,
        )
        .where(User.id.in_(user_ids))
    ).all()
    out: dict[int, dict] = {}
    for r in rows:
        out[r.id] = {
            "name": r.name,
            "nickname": r.nickname,
            "grade": r.grade,
            "character_id": r.character_id,
        }
    return out


def _plaza_to_item(
    w: StudentGameWorkSubmission,
    author: dict,
    *,
    days_ago: int | None,
    is_top: bool,
    is_hot: bool,
    is_liked: bool,
    is_mine: bool,
) -> PlazaItem:
    """work + 메타 → PlazaItem dict 변환 (공통)."""
    stack_str = " · ".join(w.stack_tags) if w.stack_tags else None
    # author_name: nickname 우선, 없으면 실명 그대로 (학원 신뢰 환경)
    author_name = (author.get("nickname") or author.get("name") or "메이커")
    grade_raw = author.get("grade")
    # 게재 기준은 approved_at — 게재일을 별도로 두지 않음
    is_new_flag = (days_ago is not None) and (days_ago <= _PLAZA_NEW_DAYS)
    return PlazaItem(
        id=w.id,
        title=w.title,
        category=(w.category or "code"),
        author_name=author_name,
        author_grade=grade_raw,
        author_grade_band=_grade_band_en(grade_raw),
        author_character_id=author.get("character_id"),
        description=(w.summary or (w.description or "")[:200] or "—"),
        stack=stack_str,
        days_ago=days_ago,
        likes=w.likes_count or 0,
        views=w.view_count or 0,
        is_hot=is_hot,
        is_new=is_new_flag,
        is_top=is_top,
        is_liked_by_me=is_liked,
        is_mine=is_mine,
        url=w.external_url,
        thumbnail_url=w.thumbnail_url,
    )


def _plaza_days_ago(approved_at: datetime | None, now: datetime) -> int | None:
    if approved_at is None:
        return None
    try:
        return max(0, (now - approved_at).days)
    except Exception:
        return None


# ── 광장 목록 ─────────────────────────────────────────

@router.get("/plaza/items", response_model=PlazaResponse, tags=["plaza"])
def plaza_items(
    sort: str = Query("latest", pattern="^(latest|popular|hot)$"),
    category: str = Query("all"),
    grade_band: str = Query("all"),
    limit: int = Query(24, ge=1, le=60),
    offset: int = Query(0, ge=0),
    db: Session = Depends(get_db),
    me: User | None = Depends(_optional_student),
) -> PlazaResponse:
    """메이커 광장 목록 — 실데이터, 본인 작품 포함.

    - status IN (approved, published), under_review 제외
    - 본인 작품도 노출 O (is_mine=true만 표시). 프런트가 ♡ 버튼만 숨김
    - sort: latest(approved_at desc) / popular(likes desc) / hot(최근 7일 좋아요 desc)
    - category: game|web|app|code|all
    - grade_band: elem|mid|high|adult|all
    """
    now = _plaza_now()
    # 그 주 첫 접속자가 주간 순위 스냅샷을 계산·저장 (배경 cron 없음)
    ensure_weekly_ranking(db)

    base_filters = [
        StudentGameWorkSubmission.status.in_(_PLAZA_VISIBLE_STATUSES),
    ]
    if category in _PLAZA_CATEGORIES:
        base_filters.append(StudentGameWorkSubmission.category == category)

    # grade_band 필터는 User.grade 기준 (영문 코드 → 한글 prefix)
    grade_band_norm = grade_band if grade_band in _PLAZA_GRADE_BANDS else "all"

    stmt = select(StudentGameWorkSubmission, User.grade, User.id.label("uid")).join(
        User, User.id == StudentGameWorkSubmission.user_id,
    ).where(*base_filters)

    if grade_band_norm != "all":
        # 학생 grade 문자열로 필터 (LIKE)
        if grade_band_norm == "elem":
            stmt = stmt.where(User.grade.like("초%"))
        elif grade_band_norm == "mid":
            stmt = stmt.where(User.grade.like("중%"))
        elif grade_band_norm == "high":
            stmt = stmt.where(User.grade.like("고%"))
        elif grade_band_norm == "adult":
            stmt = stmt.where(User.grade == "성인")

    # 정렬
    if sort == "popular":
        stmt = stmt.order_by(
            StudentGameWorkSubmission.likes_count.desc(),
            StudentGameWorkSubmission.approved_at.desc().nullslast(),
        )
    elif sort == "hot":
        # 최근 7일 좋아요 카운트 서브쿼리
        since = now - timedelta(days=_PLAZA_HOT_RECENT_DAYS)
        recent_likes_sq = (
            select(
                StudentGameWorkLike.work_id,
                func.count(StudentGameWorkLike.id).label("recent_likes"),
            )
            .where(StudentGameWorkLike.created_at >= since)
            .group_by(StudentGameWorkLike.work_id)
            .subquery()
        )
        stmt = stmt.outerjoin(
            recent_likes_sq,
            recent_likes_sq.c.work_id == StudentGameWorkSubmission.id,
        ).order_by(
            func.coalesce(recent_likes_sq.c.recent_likes, 0).desc(),
            StudentGameWorkSubmission.likes_count.desc(),
        )
    else:  # latest
        stmt = stmt.order_by(
            StudentGameWorkSubmission.approved_at.desc().nullslast(),
            StudentGameWorkSubmission.id.desc(),
        )

    stmt = stmt.limit(limit).offset(offset)
    rows = db.execute(stmt).all()

    works = [r[0] for r in rows]
    author_ids = list({w.user_id for w in works})
    authors = _plaza_author_meta(db, author_ids)

    top_ids = _plaza_top_ids(db, n=3)
    hot_ids = _plaza_hot_work_ids(db)
    liked_ids = _plaza_liked_ids(db, me.id, [w.id for w in works]) if me else set()

    items: list[PlazaItem] = []
    for w in works:
        author = authors.get(w.user_id, {})
        items.append(_plaza_to_item(
            w, author,
            days_ago=_plaza_days_ago(w.approved_at, now),
            is_top=(w.id in top_ids),
            is_hot=(w.id in hot_ids),
            is_liked=(w.id in liked_ids),
            is_mine=(me is not None and me.id == w.user_id),
        ))
    return PlazaResponse(items=items)


# ── 이번 주의 메이커 (featured) ───────────────────────────

@router.get("/plaza/featured", response_model=PlazaResponse, tags=["plaza"])
def plaza_featured(
    db: Session = Depends(get_db),
    me: User | None = Depends(_optional_student),
) -> PlazaResponse:
    """이번 주의 메이커 — 주간 순위 상위 N개(고정). 없으면 빈 목록(정직성: 0이면 0)."""
    now = _plaza_now()
    period_start = ensure_weekly_ranking(db)
    fids = featured_work_ids(db, period_start)
    if not fids:
        return PlazaResponse(items=[])

    rows = db.execute(
        select(StudentGameWorkSubmission).where(
            StudentGameWorkSubmission.id.in_(fids),
            StudentGameWorkSubmission.status.in_(_PLAZA_VISIBLE_STATUSES),
        )
    ).scalars().all()
    by_id = {w.id: w for w in rows}
    # rank 순서 유지 (featured_work_ids가 rank asc)
    works = [by_id[i] for i in fids if i in by_id]

    author_ids = list({w.user_id for w in works})
    authors = _plaza_author_meta(db, author_ids)
    top_ids = _plaza_top_ids(db, n=3)
    hot_ids = _plaza_hot_work_ids(db)
    liked_ids = _plaza_liked_ids(db, me.id, [w.id for w in works]) if me else set()

    items = [
        _plaza_to_item(
            w, authors.get(w.user_id, {}),
            days_ago=_plaza_days_ago(w.approved_at, now),
            is_top=(w.id in top_ids),
            is_hot=(w.id in hot_ids),
            is_liked=(w.id in liked_ids),
            is_mine=(me is not None and me.id == w.user_id),
        )
        for w in works
    ]
    return PlazaResponse(items=items)


# ── 학생 개인 알림함 ──────────────────────────────────────

@router.get("/notifications", response_model=NotificationsResponse, tags=["notification"])
def list_notifications(
    limit: int = Query(30, ge=1, le=100),
    db: Session = Depends(get_db),
    student: User = Depends(get_current_student),
) -> NotificationsResponse:
    """내 알림 최근 N건 + 안읽음 수. '좋은 소식' 위주."""
    rows = db.execute(
        select(StudentGameNotification)
        .where(StudentGameNotification.user_id == student.id)
        .order_by(StudentGameNotification.created_at.desc(), StudentGameNotification.id.desc())
        .limit(limit)
    ).scalars().all()
    unread = db.execute(
        select(func.count(StudentGameNotification.id)).where(
            StudentGameNotification.user_id == student.id,
            StudentGameNotification.is_read.is_(False),
        )
    ).scalar_one() or 0
    items = [
        NotificationItem(
            id=r.id, kind=r.kind, title=r.title, body=r.body,
            link_url=r.link_url, is_read=r.is_read, created_at=r.created_at,
        )
        for r in rows
    ]
    return NotificationsResponse(items=items, unread_count=int(unread))


@router.post("/notifications/read", response_model=MarkReadResponse, tags=["notification"])
def mark_notifications_read(
    db: Session = Depends(get_db),
    student: User = Depends(get_current_student),
) -> MarkReadResponse:
    """내 안읽은 알림 전부 읽음 처리."""
    db.execute(
        update(StudentGameNotification)
        .where(
            StudentGameNotification.user_id == student.id,
            StudentGameNotification.is_read.is_(False),
        )
        .values(is_read=True)
    )
    db.commit()
    return MarkReadResponse(unread_count=0)


# ── 광장 상세 ─────────────────────────────────────────

@router.get(
    "/plaza/items/{work_id}",
    response_model=PlazaItemDetail,
    tags=["plaza"],
)
def plaza_item_detail(
    work_id: int,
    db: Session = Depends(get_db),
    me: User | None = Depends(_optional_student),
) -> PlazaItemDetail:
    """광장 작품 상세. under_review는 본인만 접근."""
    w = db.get(StudentGameWorkSubmission, work_id)
    if w is None:
        raise HTTPException(status_code=404, detail="작품을 찾을 수 없어요")

    is_mine = me is not None and me.id == w.user_id
    # 가시성: visible 상태 OR (under_review이면서 본인)
    if w.status not in _PLAZA_VISIBLE_STATUSES:
        if not (w.status == "under_review" and is_mine):
            raise HTTPException(status_code=404, detail="작품을 찾을 수 없어요")

    authors = _plaza_author_meta(db, [w.user_id])
    author = authors.get(w.user_id, {})
    now = _plaza_now()

    top_ids = _plaza_top_ids(db, n=3)
    hot_ids = _plaza_hot_work_ids(db)
    liked_ids = _plaza_liked_ids(db, me.id, [w.id]) if me else set()

    base = _plaza_to_item(
        w, author,
        days_ago=_plaza_days_ago(w.approved_at, now),
        is_top=(w.id in top_ids),
        is_hot=(w.id in hot_ids),
        is_liked=(w.id in liked_ids),
        is_mine=is_mine,
    )
    # 상세는 description 풀버전으로 덮어쓰기
    base_dict = base.model_dump()
    base_dict["description"] = (w.description or w.summary or "—")

    # 본인·관리자만 의미 있는 신고 카운트 (그래도 모두 반환 — 0이면 0)
    reports_count = db.execute(
        select(func.count(StudentGameWorkReport.id)).where(
            StudentGameWorkReport.work_id == w.id,
            StudentGameWorkReport.status == "open",
        )
    ).scalar_one() or 0

    return PlazaItemDetail(**base_dict, reports_count=int(reports_count))


# ── 좋아요 토글 ──────────────────────────────────────

def _check_like_rate_limit(db: Session, user_id: int) -> None:
    """학생당 분당 좋아요 INSERT 30회 초과 시 429.
    Redis 없이 DB로 단순 카운트 (분 단위)."""
    since = datetime.now(timezone.utc) - timedelta(minutes=1)
    n = db.execute(
        select(func.count(StudentGameWorkLike.id)).where(
            StudentGameWorkLike.user_id == user_id,
            StudentGameWorkLike.created_at >= since,
        )
    ).scalar_one() or 0
    if n >= _PLAZA_LIKE_PER_MINUTE:
        raise HTTPException(
            status_code=429,
            detail="잠깐만요! 좋아요는 1분에 30번까지만 누를 수 있어요",
        )


@router.post(
    "/plaza/items/{work_id}/like",
    response_model=LikeToggleResponse,
    tags=["plaza"],
)
def plaza_toggle_like(
    work_id: int,
    db: Session = Depends(get_db),
    student: User = Depends(get_current_student),
) -> LikeToggleResponse:
    """좋아요 토글 — 본인 작품 차단, 분당 30 rate-limit."""
    w = db.get(StudentGameWorkSubmission, work_id)
    if w is None or w.status not in _PLAZA_VISIBLE_STATUSES:
        raise HTTPException(status_code=404, detail="작품을 찾을 수 없어요")
    if w.user_id == student.id:
        raise HTTPException(
            status_code=409, detail="내 작품엔 좋아요 못 눌러요",
        )

    existing = db.execute(
        select(StudentGameWorkLike).where(
            StudentGameWorkLike.work_id == work_id,
            StudentGameWorkLike.user_id == student.id,
        )
    ).scalar_one_or_none()

    if existing is not None:
        # 토글 OFF
        db.delete(existing)
        # likes_count 감소 (0 이하로 떨어지지 않도록 GREATEST)
        db.execute(
            text(
                "UPDATE student_game_work_submission "
                "SET likes_count = GREATEST(likes_count - 1, 0) "
                "WHERE id = :wid"
            ),
            {"wid": work_id},
        )
        db.commit()
        new_count = db.execute(
            select(StudentGameWorkSubmission.likes_count).where(
                StudentGameWorkSubmission.id == work_id,
            )
        ).scalar_one() or 0
        return LikeToggleResponse(liked=False, likes_count=int(new_count))

    # 토글 ON — rate-limit 체크 (insert 직전)
    _check_like_rate_limit(db, student.id)
    rec = StudentGameWorkLike(work_id=work_id, user_id=student.id)
    db.add(rec)
    db.execute(
        text(
            "UPDATE student_game_work_submission "
            "SET likes_count = likes_count + 1 WHERE id = :wid"
        ),
        {"wid": work_id},
    )
    db.commit()
    new_count = db.execute(
        select(StudentGameWorkSubmission.likes_count).where(
            StudentGameWorkSubmission.id == work_id,
        )
    ).scalar_one() or 0

    # ── 활동 포인트 적립 ───────────────────────────
    # 좋아요 누른 학생: like_friend 1P (일 5건 한도)
    # 처음이라면 first_like 10P 추가
    # 좋아요 받은 작품 주인: like_received 2P (일 10건 한도)
    awarded = award_point(db, student.id, "like_friend",
                          note=f"좋아요: 작품 #{work_id}")
    if awarded > 0 and not has_ever_awarded(db, student.id, "first_like"):
        award_point(db, student.id, "first_like",
                    note="첫 친구 작품 좋아요 💎")
    # 작품 주인에게도 적립 (본인 ≠ 좋아요 누른 학생, 위에서 이미 차단됨) + 응원 알림
    delta_owner = award_point(db, w.user_id, "like_received",
                              note=f"내 작품 «{(w.title or '')[:30]}»에 좋아요 받음 🤝")
    notify_like_received(db, w.user_id, w.title, delta_owner)
    db.commit()

    return LikeToggleResponse(liked=True, likes_count=int(new_count))


# ── 조회 (학생당 1행, UPSERT) ────────────────────────

@router.post(
    "/plaza/items/{work_id}/view",
    response_model=ViewResponse,
    tags=["plaza"],
)
def plaza_view(
    work_id: int,
    db: Session = Depends(get_db),
    student: User = Depends(get_current_student),
) -> ViewResponse:
    """작품 조회 기록 — UPSERT. 첫 조회면 work.view_count 1 증가."""
    w = db.get(StudentGameWorkSubmission, work_id)
    if w is None:
        raise HTTPException(status_code=404, detail="작품을 찾을 수 없어요")
    is_mine = w.user_id == student.id
    if w.status not in _PLAZA_VISIBLE_STATUSES and not (
        w.status == "under_review" and is_mine
    ):
        raise HTTPException(status_code=404, detail="작품을 찾을 수 없어요")

    # UPSERT: 첫 조회면 INSERT (view_count=1) + work.view_count++,
    # 이후엔 last_viewed_at + view_count++. 학생당 1행, work 집계는 학생당 첫 조회에서만 1 증가.
    result = db.execute(
        text(
            """
            INSERT INTO student_game_work_view
                (work_id, user_id, first_viewed_at, last_viewed_at, view_count)
            VALUES (:wid, :uid, NOW(), NOW(), 1)
            ON CONFLICT (work_id, user_id) DO UPDATE
            SET last_viewed_at = NOW(),
                view_count = student_game_work_view.view_count + 1
            RETURNING (xmax = 0) AS inserted
            """
        ),
        {"wid": work_id, "uid": student.id},
    ).fetchone()
    inserted = bool(result and result.inserted)

    if inserted:
        db.execute(
            text(
                "UPDATE student_game_work_submission "
                "SET view_count = view_count + 1 WHERE id = :wid"
            ),
            {"wid": work_id},
        )

    db.commit()
    vc = db.execute(
        select(StudentGameWorkSubmission.view_count).where(
            StudentGameWorkSubmission.id == work_id,
        )
    ).scalar_one() or 0
    return ViewResponse(view_count=int(vc))


# ── 외부 URL 클릭 카운트 ────────────────────────────

@router.post(
    "/plaza/items/{work_id}/visit",
    response_model=VisitResponse,
    tags=["plaza"],
)
def plaza_visit(
    work_id: int,
    db: Session = Depends(get_db),
    student: User = Depends(get_current_student),
) -> VisitResponse:
    """외부 URL 클릭 시 visit_count 1 증가."""
    w = db.get(StudentGameWorkSubmission, work_id)
    if w is None or w.status not in _PLAZA_VISIBLE_STATUSES:
        raise HTTPException(status_code=404, detail="작품을 찾을 수 없어요")
    db.execute(
        text(
            "UPDATE student_game_work_submission "
            "SET visit_count = visit_count + 1 WHERE id = :wid"
        ),
        {"wid": work_id},
    )
    db.commit()
    vc = db.execute(
        select(StudentGameWorkSubmission.visit_count).where(
            StudentGameWorkSubmission.id == work_id,
        )
    ).scalar_one() or 0
    return VisitResponse(visit_count=int(vc))


# ── 신고 (UPSERT, 5건 누적 시 자동 under_review + 슬랙) ──

_SLACK_WEBHOOK_URL = (
    "https://hooks.slack.com/services/"
    "T078Z2AQNTG/B0B2UQE6257/hEi4yAAsaoDBmZL91BbEWprF"
)


def _slack_notify_auto_review(work: StudentGameWorkSubmission) -> None:
    """신고 5건 도달 시 슬랙 알림. 실패해도 무시."""
    try:
        import requests
        title = (work.title or "(제목 없음)")[:60]
        text_msg = (
            f"🚨 메이커 광장 자동 검수 전환\n"
            f"• 작품 id={work.id} 「{title}」\n"
            f"• 신고 5건 누적 → status=under_review\n"
            f"• 멘토 검토 후 처리 필요"
        )
        requests.post(
            _SLACK_WEBHOOK_URL,
            json={"text": text_msg},
            timeout=3,
        )
    except Exception:
        pass


@router.post(
    "/plaza/items/{work_id}/report",
    response_model=ReportResponse,
    status_code=status.HTTP_201_CREATED,
    tags=["plaza"],
)
def plaza_report(
    work_id: int,
    payload: ReportRequest,
    db: Session = Depends(get_db),
    student: User = Depends(get_current_student),
) -> ReportResponse:
    """작품 신고 — 학생당 작품당 1행 UPSERT.
    open 5건 도달 시 work.status='under_review' + 슬랙 알림.
    """
    w = db.get(StudentGameWorkSubmission, work_id)
    if w is None:
        raise HTTPException(status_code=404, detail="작품을 찾을 수 없어요")
    # 본인 작품 차단
    if w.user_id == student.id:
        raise HTTPException(
            status_code=409, detail="내 작품은 신고할 수 없어요",
        )
    # 이미 under_review거나 비공개면 신고 의미 X
    if w.status not in _PLAZA_VISIBLE_STATUSES and w.status != "under_review":
        raise HTTPException(status_code=404, detail="작품을 찾을 수 없어요")

    reason_text = (payload.reason_text or None)
    if reason_text is not None:
        reason_text = reason_text.strip() or None

    # UPSERT (work_id, reporter_user_id)
    db.execute(
        text(
            """
            INSERT INTO student_game_work_report
                (work_id, reporter_user_id, reason_code, reason_text,
                 status, created_at)
            VALUES (:wid, :uid, :rc, :rt, 'open', NOW())
            ON CONFLICT (work_id, reporter_user_id) DO UPDATE
            SET reason_code = EXCLUDED.reason_code,
                reason_text = EXCLUDED.reason_text,
                status = 'open',
                created_at = NOW()
            """
        ),
        {
            "wid": work_id,
            "uid": student.id,
            "rc": payload.reason_code,
            "rt": reason_text,
        },
    )

    # open 카운트 ≥ 5 → 자동 under_review
    open_count = db.execute(
        select(func.count(StudentGameWorkReport.id)).where(
            StudentGameWorkReport.work_id == work_id,
            StudentGameWorkReport.status == "open",
        )
    ).scalar_one() or 0

    triggered_auto_review = False
    if (
        open_count >= _PLAZA_REPORT_AUTO_REVIEW_THRESHOLD
        and w.status != "under_review"
    ):
        db.execute(
            text(
                "UPDATE student_game_work_submission "
                "SET status = 'under_review' WHERE id = :wid"
            ),
            {"wid": work_id},
        )
        triggered_auto_review = True

    db.commit()

    if triggered_auto_review:
        _slack_notify_auto_review(w)

    return ReportResponse(ok=True)


# ── 작품 피드백 (수강생 상호 피드백) ──────────────────────

_FEEDBACK_PER_WORK_PER_DAY = 3        # 같은 학생 → 같은 작품 하루 한도
_FEEDBACK_LIST_LIMIT = 100
_FEEDBACK_KIND_LABEL = {"praise": "칭찬", "bug": "오류 제보", "idea": "아이디어"}

# 빠른 반응 (원탭 응원)
_REACTION_KINDS = ("cool", "wow", "help")
_REACTION_LABEL = {"cool": "멋져요", "wow": "신기해요", "help": "도움됐어요"}


def _reaction_summary(db: Session, work_id: int, me: User | None) -> list[ReactionKindState]:
    """작품의 빠른 반응 요약 — 종류별 개수 + 내가 눌렀는지 (항상 3종 고정 순서)."""
    rows = db.execute(
        select(StudentGameWorkReaction.kind, func.count(StudentGameWorkReaction.id))
        .where(StudentGameWorkReaction.work_id == work_id)
        .group_by(StudentGameWorkReaction.kind)
    ).all()
    counts = {k: int(c) for k, c in rows}
    mine: set[str] = set()
    if me is not None:
        mrows = db.execute(
            select(StudentGameWorkReaction.kind).where(
                StudentGameWorkReaction.work_id == work_id,
                StudentGameWorkReaction.user_id == me.id,
            )
        ).scalars().all()
        mine = set(mrows)
    return [
        ReactionKindState(kind=k, count=counts.get(k, 0), mine=(k in mine))
        for k in _REACTION_KINDS
    ]


def _feedback_visible_work(
    db: Session, work_id: int, me: User | None,
) -> StudentGameWorkSubmission:
    """피드백 조회·작성 가능한 작품 — 상세와 같은 가시성 규칙."""
    w = db.get(StudentGameWorkSubmission, work_id)
    if w is None:
        raise HTTPException(status_code=404, detail="작품을 찾을 수 없어요")
    if w.status not in _PLAZA_VISIBLE_STATUSES:
        if not (w.status == "under_review" and me is not None and me.id == w.user_id):
            raise HTTPException(status_code=404, detail="작품을 찾을 수 없어요")
    return w


@router.get(
    "/plaza/items/{work_id}/feedback",
    response_model=WorkFeedbackListResponse,
    tags=["plaza"],
)
def plaza_feedback_list(
    work_id: int,
    db: Session = Depends(get_db),
    me: User | None = Depends(_optional_student),
) -> WorkFeedbackListResponse:
    """작품 피드백 목록 — 최신순 최대 100건."""
    w = _feedback_visible_work(db, work_id, me)
    rows = db.execute(
        select(StudentGameWorkFeedback)
        .where(StudentGameWorkFeedback.work_id == work_id)
        .order_by(
            StudentGameWorkFeedback.created_at.desc(),
            StudentGameWorkFeedback.id.desc(),
        )
        .limit(_FEEDBACK_LIST_LIMIT)
    ).scalars().all()
    total = db.execute(
        select(func.count(StudentGameWorkFeedback.id))
        .where(StudentGameWorkFeedback.work_id == work_id)
    ).scalar_one() or 0

    authors = _plaza_author_meta(db, list({r.author_id for r in rows}))
    items = [
        WorkFeedbackItem(
            id=r.id,
            kind=r.kind,
            body=r.body,
            author_name=(
                (authors.get(r.author_id) or {}).get("nickname")
                or (authors.get(r.author_id) or {}).get("name")
                or "친구"
            ),
            is_mine=(me is not None and me.id == r.author_id),
            reply=r.reply,
            created_at=r.created_at,
        )
        for r in rows
    ]
    return WorkFeedbackListResponse(
        items=items,
        total_count=int(total),
        is_owner=(me is not None and me.id == w.user_id),
        reactions=_reaction_summary(db, work_id, me),
    )


@router.post(
    "/plaza/items/{work_id}/feedback",
    response_model=WorkFeedbackItem,
    status_code=status.HTTP_201_CREATED,
    tags=["plaza"],
)
def plaza_feedback_create(
    work_id: int,
    payload: WorkFeedbackCreateRequest,
    db: Session = Depends(get_db),
    student: User = Depends(get_current_student),
) -> WorkFeedbackItem:
    """작품에 피드백 남기기 — 본인 작품 차단, 작품당 하루 3건.

    작성되면 작품 주인에게 개인 알림 1건 발송.
    """
    w = _feedback_visible_work(db, work_id, student)
    if w.user_id == student.id:
        raise HTTPException(
            status_code=409,
            detail="내 작품에는 스스로 피드백을 남길 수 없어요",
        )

    body = payload.body.strip()
    if len(body) < 2:
        raise HTTPException(status_code=400, detail="내용을 2자 이상 적어주세요")

    today_count = db.execute(
        select(func.count(StudentGameWorkFeedback.id)).where(
            StudentGameWorkFeedback.work_id == work_id,
            StudentGameWorkFeedback.author_id == student.id,
            func.date(StudentGameWorkFeedback.created_at) == date.today(),
        )
    ).scalar_one() or 0
    if today_count >= _FEEDBACK_PER_WORK_PER_DAY:
        raise HTTPException(
            status_code=429,
            detail=f"이 작품에는 오늘 {_FEEDBACK_PER_WORK_PER_DAY}개까지만 남길 수 있어요"
                   " — 내일 또 남겨주세요!",
        )

    fb = StudentGameWorkFeedback(
        work_id=work_id,
        author_id=student.id,
        kind=payload.kind,
        body=body,
    )
    db.add(fb)

    # 작품 주인에게 알림 (commit 함께)
    author_display = student.nickname or student.name or "친구"
    title = (w.title or "내 작품").strip()
    if len(title) > 20:
        title = title[:20] + "…"

    # 작성자에게 포인트 (룰 feedback_write — 하루 한도는 award_point가 체크)
    awarded = award_point(
        db, student.id, "feedback_write",
        note=f"작품 피드백 작성: {title}",
    )
    preview = body if len(body) <= 60 else body[:60] + "…"
    db.add(StudentGameNotification(
        user_id=w.user_id,
        kind="work_feedback",
        title=f"💬 ‘{title}’에 피드백이 왔어요!",
        body=f"{author_display} · [{_FEEDBACK_KIND_LABEL[payload.kind]}] {preview}",
        link_url="plaza.html",
    ))
    db.commit()
    db.refresh(fb)

    return WorkFeedbackItem(
        id=fb.id,
        kind=fb.kind,
        body=fb.body,
        author_name=student.nickname or student.name or "친구",
        is_mine=True,
        awarded_p=int(awarded or 0),
        created_at=fb.created_at,
    )


@router.delete(
    "/plaza/feedback/{feedback_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    tags=["plaza"],
)
def plaza_feedback_delete(
    feedback_id: int,
    db: Session = Depends(get_db),
    student: User = Depends(get_current_student),
) -> Response:
    """내가 쓴 피드백 삭제 (본인만)."""
    fb = db.get(StudentGameWorkFeedback, feedback_id)
    if fb is None:
        raise HTTPException(status_code=404, detail="피드백을 찾을 수 없어요")
    if fb.author_id != student.id:
        raise HTTPException(status_code=403, detail="내가 쓴 피드백만 지울 수 있어요")
    db.delete(fb)
    db.commit()
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.post(
    "/plaza/items/{work_id}/reaction/{kind}",
    response_model=WorkReactionResponse,
    tags=["plaza"],
)
def plaza_reaction_toggle(
    work_id: int,
    kind: str,
    db: Session = Depends(get_db),
    student: User = Depends(get_current_student),
) -> WorkReactionResponse:
    """빠른 반응 토글 (멋져요·신기해요·도움됐어요). 본인 작품엔 못 남김."""
    if kind not in _REACTION_KINDS:
        raise HTTPException(status_code=400, detail="알 수 없는 반응이에요")
    w = _feedback_visible_work(db, work_id, student)
    if w.user_id == student.id:
        raise HTTPException(status_code=409, detail="내 작품에는 반응을 남길 수 없어요")

    existing = db.execute(
        select(StudentGameWorkReaction).where(
            StudentGameWorkReaction.work_id == work_id,
            StudentGameWorkReaction.user_id == student.id,
            StudentGameWorkReaction.kind == kind,
        )
    ).scalar_one_or_none()
    if existing is not None:
        db.delete(existing)
        mine_on = False
    else:
        db.add(StudentGameWorkReaction(work_id=work_id, user_id=student.id, kind=kind))
        mine_on = True
    db.commit()
    return WorkReactionResponse(
        reactions=_reaction_summary(db, work_id, student),
        mine_on=mine_on,
    )


@router.post(
    "/plaza/feedback/{feedback_id}/reply",
    response_model=WorkFeedbackItem,
    tags=["plaza"],
)
def plaza_feedback_reply(
    feedback_id: int,
    payload: FeedbackReplyRequest,
    db: Session = Depends(get_db),
    student: User = Depends(get_current_student),
) -> WorkFeedbackItem:
    """작품 주인이 받은 피드백에 답글 — 작품 주인만. 피드백 작성자에게 알림."""
    fb = db.get(StudentGameWorkFeedback, feedback_id)
    if fb is None:
        raise HTTPException(status_code=404, detail="피드백을 찾을 수 없어요")
    w = db.get(StudentGameWorkSubmission, fb.work_id)
    if w is None or w.user_id != student.id:
        raise HTTPException(status_code=403, detail="작품 주인만 답글을 남길 수 있어요")

    body = payload.body.strip()
    if len(body) < 1:
        raise HTTPException(status_code=400, detail="답글을 적어주세요")
    fb.reply = body
    fb.replied_at = datetime.now(timezone.utc)

    # 피드백 작성자에게 알림 (본인 아닌 경우)
    if fb.author_id != student.id:
        owner_name = student.nickname or student.name or "작품 주인"
        preview = body if len(body) <= 60 else body[:60] + "…"
        db.add(StudentGameNotification(
            user_id=fb.author_id,
            kind="feedback_reply",
            title="💬 내 피드백에 답글이 왔어요!",
            body=f"{owner_name} · {preview}",
            link_url="plaza.html",
        ))
    db.commit()
    db.refresh(fb)

    authors = _plaza_author_meta(db, [fb.author_id])
    return WorkFeedbackItem(
        id=fb.id,
        kind=fb.kind,
        body=fb.body,
        author_name=(
            (authors.get(fb.author_id) or {}).get("nickname")
            or (authors.get(fb.author_id) or {}).get("name")
            or "친구"
        ),
        is_mine=(fb.author_id == student.id),
        reply=fb.reply,
        created_at=fb.created_at,
    )


# ── 교재 (booking/admin 공유 테이블) ────────────────────
# placeholder 색상 알고리즘 — booking 관리자 화면과 동일 결과

_PLACEHOLDER_PALETTE = [
    "#6366f1", "#0ea5e9", "#10b981", "#f59e0b", "#ef4444", "#8b5cf6",
    "#ec4899", "#14b8a6", "#f97316", "#3b82f6", "#84cc16", "#06b6d4",
]


def _placeholder_color(title: str) -> str:
    s = sum(ord(c) for c in (title or ""))
    return _PLACEHOLDER_PALETTE[s % len(_PLACEHOLDER_PALETTE)]


def _level_minutes(level: str | None) -> int:
    return {"basic": 20, "intermediate": 30, "advanced": 45}.get(level or "", 25)


def _level_difficulty(level: str | None) -> int:
    return {"basic": 1, "intermediate": 2, "advanced": 3}.get(level or "", 1)


def _level_reward(level: str | None) -> int:
    bonus = {"basic": 0, "intermediate": 10, "advanced": 20}.get(level or "", 0)
    return _level_minutes(level) + bonus


@router.get("/textbooks", response_model=TextbookListResponse, tags=["textbook"])
def textbooks_list(
    db: Session = Depends(get_db),
    student: User = Depends(get_current_student),
) -> TextbookListResponse:
    """학생 센터가 채택(active)한 교재만 노출 — 미션 만들기·자유연습용.

    필터 정책 (2026-07-01 갱신: adoption이 단독 진실 원천):
      - 학생 센터가 textbook_adoptions 에 status='active'로 채택한 교재만
      - is_published 는 무시 (admin은 per-center adoption만 토글하므로
        구 컬럼과 신 모델 불일치로 놓치는 교재 방지 — 2026-07-01 사장님 승인)
      - '전체공통(center_id IS NULL)' 교재라도 채택 안 되면 보이지 않음
      - 센터 미배정 학생은 빈 목록
    """
    if student.center_id is None:
        return TextbookListResponse(items=[], count=0)

    sid = student.center_id
    adopted_exists = (
        select(TextbookAdoption.id)
        .where(
            TextbookAdoption.textbook_id == Textbook.id,
            TextbookAdoption.center_id == sid,
            TextbookAdoption.status == "active",
        )
        .exists()
    )
    conditions = [
        Textbook.id.notin_(_HIDDEN_TEXTBOOK_IDS),
        adopted_exists,
    ]

    rows = db.execute(
        select(Textbook)
        .where(*conditions)
        .order_by(Textbook.display_order.asc(), Textbook.id.asc())
    ).scalars().all()

    items: list[TextbookItem] = []
    for t in rows:
        ph = None
        if not t.thumbnail_url:
            first = (t.title or "?")[0]
            ph = TextbookPlaceholder(first=first, color=_placeholder_color(t.title))
        items.append(TextbookItem(
            id=t.id,
            title=t.title,
            summary=t.summary,
            thumbnail_url=t.thumbnail_url,
            placeholder=ph,
            online_url=t.online_url,
            level=t.level,
            target_age=t.target_age,
            suggested_minutes=_level_minutes(t.level),
            suggested_difficulty=_level_difficulty(t.level),
            suggested_reward=_level_reward(t.level),
        ))
    return TextbookListResponse(items=items, count=len(items))


# ── 미션 인기도 (최근 N일, 미션 만들기 카드 정렬용) ───────
@router.get("/mission/popularity", tags=["mission"])
def mission_popularity(
    days: int = 30,
    db: Session = Depends(get_db),
    student: User = Depends(get_current_student),
) -> dict:
    """최근 N일간 전체 수강생들이 등록한 mission_ref → 선택 카운트 매핑.

    응답 예: { "counts": {"textbook:23": 87, "plaza:17": 42, ...}, "days": 30 }
    프론트가 미션 카드 풀을 이 카운트로 내림차순 정렬.
    """
    d = max(1, min(int(days), 90))
    rows = db.execute(
        text("""
            SELECT mission_ref, COUNT(*) AS cnt
            FROM student_game_mission_log
            WHERE created_at >= NOW() - (:d * INTERVAL '1 day')
              AND mission_kind != 'auto'
              AND mission_ref IS NOT NULL
            GROUP BY mission_ref
        """),
        {"d": d},
    ).fetchall()
    counts = {r.mission_ref: int(r.cnt) for r in rows}
    return {"days": d, "counts": counts, "total_unique": len(counts)}


@router.get("/mission/recent", tags=["mission"])
def mission_recent(
    limit: int = 8,
    db: Session = Depends(get_db),
    student: User = Depends(get_current_student),
) -> dict:
    """이 학생이 최근 등록한 미션 ref(교재·광장) — 중복 제거·최신순.
    미션 만들기 화면 상단 '빠른 선택(최근 사용)'에 사용. 읽기 전용."""
    n = max(1, min(int(limit), 20))
    rows = db.execute(
        text("""
            SELECT mission_ref, MAX(created_at) AS last_at
            FROM student_game_mission_log
            WHERE user_id = :uid
              AND mission_kind IN ('textbook', 'plaza')
              AND mission_ref IS NOT NULL
            GROUP BY mission_ref
            ORDER BY last_at DESC
            LIMIT :n
        """),
        {"uid": student.id, "n": n},
    ).fetchall()
    return {"refs": [r.mission_ref for r in rows]}


@router.get("/lobby", response_model=LobbyData)
def get_lobby(
    db: Session = Depends(get_db),
    student: User = Depends(get_current_student),
) -> LobbyData:
    """로비 첫 화면에 필요한 데이터 묶음.

    MVP: 캐릭터·기본 정보만. 자산 P/C/W는 unified의 point_transactions 합계로 추후 확장.
    """
    profile = db.get(StudentGameProfile, student.id)

    # 홈 진입도 그 주 첫 접속이면 주간 순위 갱신·알림 생성 트리거 (배경 cron 없음)
    ensure_weekly_ranking(db)
    unread_notifications = int(db.execute(
        select(func.count(StudentGameNotification.id)).where(
            StudentGameNotification.user_id == student.id,
            StudentGameNotification.is_read.is_(False),
        )
    ).scalar_one() or 0)

    # 활성 공지 — 공유 booking DB의 notices 테이블 (관리자가 작성)
    # 학생 소속 센터 매칭 OR 전체 공지(center_id NULL)
    now = datetime.now(timezone.utc)
    notice_rows = db.execute(
        text("""
            SELECT id, title, notice_type, center_id, created_at
            FROM notices
            WHERE is_published = true
              AND (center_id IS NULL OR center_id = :cid)
            ORDER BY
              CASE notice_type WHEN 'urgent' THEN 0 WHEN 'event' THEN 1 ELSE 2 END,
              created_at DESC
            LIMIT 10
        """),
        {"cid": student.center_id or 0},
    ).fetchall()
    notices = [
        NoticeBrief(
            id=r.id,
            title=r.title,
            notice_type=r.notice_type,
            created_at=r.created_at,
        )
        for r in notice_rows
    ]

    # 오늘 수업 — 하루 N회 가능. 모든 회차를 가져와 today_sessions로 노출.
    # today_session(단일)은 호환성 위해 첫 회차로 채움.
    today_session: TodaySession | None = None
    today_sessions: list[TodaySessionSlot] = []
    free_practice_allowed = False  # Q5=a: 수업 없는 날 OR 수업 종료 후
    session_ended = False          # U.2: 수업 종료 시각 지났나
    # 오늘 수업 + 해당 수강권(enrollment)의 패키지 class_type 같이 조회
    # → 진로반(career)=150분, 취미반(hobby)=90분 결정에 사용
    rows = db.execute(
        text(
            """
            SELECT cs.id, cs.start_time, cs.end_time, cs.status,
                   cs.enrollment_id, p.class_type
            FROM class_sessions cs
            LEFT JOIN enrollments e ON e.id = cs.enrollment_id
            LEFT JOIN packages    p ON p.id = e.package_id
            WHERE cs.student_id = :sid
              AND cs.session_date = CURRENT_DATE
              AND cs.deleted_at IS NULL
            ORDER BY cs.start_time
            """
        ),
        {"sid": student.id},
    ).fetchall()
    # 각 회차의 미션·리포트 완료 여부를 한 번에 조회 (session_id 별)
    sess_with_mission: set[int] = set()
    sess_with_report: set[int] = set()
    if rows:
        ids = [r.id for r in rows]
        # 미션 등록 여부 (회차별 미션 카운트 + 본문 작성 카운트)
        mr = db.execute(
            text("""
                SELECT session_id,
                       COUNT(*) AS total_missions
                FROM student_game_mission_log
                WHERE user_id = :uid
                  AND DATE(created_at) = CURRENT_DATE
                  AND mission_kind != 'auto'
                  AND session_id = ANY(:ids)
                GROUP BY session_id
            """),
            {"uid": student.id, "ids": ids},
        ).fetchall()
        sess_total_mission: dict[int, int] = {
            r.session_id: int(r.total_missions) for r in mr if r.session_id is not None
        }
        sess_with_mission = set(sess_total_mission.keys())

        # 리포트 본문 작성 카운트 (회차별)
        # student_game_mission_report.session_id 가 회차 ID
        rep_rows = db.execute(
            text("""
                SELECT r.session_id,
                       COUNT(it.id) FILTER (
                         WHERE it.body IS NOT NULL AND LENGTH(TRIM(it.body)) > 0
                       ) AS done_items
                FROM student_game_mission_report r
                LEFT JOIN student_game_mission_report_item it ON it.report_id = r.id
                WHERE r.user_id = :uid
                  AND r.report_date = CURRENT_DATE
                  AND r.session_id = ANY(:ids)
                GROUP BY r.session_id
            """),
            {"uid": student.id, "ids": ids},
        ).fetchall()
        for rr in rep_rows:
            if rr.session_id is None:
                continue
            total = sess_total_mission.get(rr.session_id, 0)
            if total > 0 and int(rr.done_items or 0) >= total:
                sess_with_report.add(rr.session_id)

    for i, r in enumerate(rows):
        status_val = r.status or ""
        slot = TodaySessionSlot(
            session_id=r.id,
            start_time=str(r.start_time or "")[:5],
            end_time=str(r.end_time or "")[:5],
            status=status_val,
            is_active=status_val in _ACTIVE_SESSION_STATUSES,
            has_mission=r.id in sess_with_mission,
            has_report=r.id in sess_with_report,
        )
        today_sessions.append(slot)
        # 첫 회차 = 기존 today_session 호환
        if i == 0:
            today_session = TodaySession(
                session_id=r.id,
                start_time=slot.start_time,
                end_time=slot.end_time,
                status=status_val,
                is_active=slot.is_active,
            )
    # 가장 늦은 회차의 종료 시각으로 자유연습/세션 종료 판단
    if rows:
        last_end = str(rows[-1].end_time or "")
        if last_end and ":" in last_end:
            try:
                hh, mm = last_end[:5].split(":")
                local_now = datetime.now()  # 서버 로컬(=KST 가정)
                end_dt = local_now.replace(
                    hour=int(hh), minute=int(mm), second=0, microsecond=0
                )
                if local_now > end_dt:
                    free_practice_allowed = True
                    session_ended = True
            except ValueError:
                pass
    else:
        # 수업 행 자체가 없으면 자유연습
        free_practice_allowed = True

    # U.2: 오늘 정규 미션 등록 여부 (mission_log에 오늘 row 있나)
    has_mission = db.execute(
        text("""
            SELECT EXISTS(
                SELECT 1 FROM student_game_mission_log
                WHERE user_id = :uid AND DATE(created_at) = CURRENT_DATE
                  AND mission_kind != 'auto'
            ) AS e
        """),
        {"uid": student.id},
    ).fetchone()
    has_mission_today = bool(has_mission and has_mission.e)

    # U.2: 오늘 리포트가 모든 미션에 작성됐나
    has_report_today = False
    if has_mission_today:
        rep_check = db.execute(
            text("""
                SELECT
                  (SELECT COUNT(*) FROM student_game_mission_log
                    WHERE user_id = :uid AND DATE(created_at) = CURRENT_DATE
                      AND mission_kind != 'auto') AS total_missions,
                  (SELECT COUNT(*) FROM student_game_mission_report_item it
                    JOIN student_game_mission_report r ON r.id = it.report_id
                    WHERE r.user_id = :uid AND r.report_date = CURRENT_DATE
                      AND it.body IS NOT NULL AND LENGTH(TRIM(it.body)) > 0) AS done_items
            """),
            {"uid": student.id},
        ).fetchone()
        if rep_check and rep_check.total_missions > 0:
            has_report_today = rep_check.done_items >= rep_check.total_missions

    # 활동 포인트(P) 잔액 — student_game_point_log SUM(delta_p) (없으면 0)
    p_sum = db.execute(
        select(func.coalesce(func.sum(StudentGamePointLog.delta_p), 0))
        .where(StudentGamePointLog.user_id == student.id)
    ).scalar_one()
    balance_p = int(p_sum)
    # 캐시(W) 잔액 — student_game_cash_log SUM(delta_w)
    w_sum = db.execute(
        select(func.coalesce(func.sum(StudentGameCashLog.delta_w), 0))
        .where(StudentGameCashLog.user_id == student.id)
    ).scalar_one()
    balance_w = int(w_sum)

    # 게이미피케이션 — 오늘 적립 P / 연속일수 / 티어
    # 티어는 '평생 번 P'(양수 적립 누적) 기준 — 캐시로 바꿔 써도 등급 유지.
    today_p = today_p_total(db, student.id)
    lifetime_p = lifetime_earned_p(db, student.id)
    streak_days = consecutive_login_days(db, student.id)
    tier_dict = tier_for(lifetime_p)

    # ── 장착 스킨 (로비 3D 캐릭터 오라) ──
    # is_equipped + qty>0 + meta 에 skin_target·color_hex 있는 것 중 최근 획득 1건.
    equipped_skin = None
    skin_row = db.execute(
        select(GameMarketItem)
        .join(StudentGameInventory, StudentGameInventory.item_id == GameMarketItem.id)
        .where(
            StudentGameInventory.user_id == student.id,
            StudentGameInventory.is_equipped == True,   # noqa: E712
            StudentGameInventory.qty > 0,
            GameMarketItem.meta["skin_target"].isnot(None),
            GameMarketItem.meta["color_hex"].isnot(None),
        )
        .order_by(StudentGameInventory.acquired_at.desc())
        .limit(1)
    ).scalars().first()
    if skin_row is not None and skin_row.meta:
        equipped_skin = EquippedSkinInfo(
            code=skin_row.code,
            title=skin_row.title,
            color_hex=skin_row.meta["color_hex"],
            skin_target=skin_row.meta["skin_target"],
        )

    # ── 수업 시간 결정 (사장님 정책 2026-06-25) ──
    # 진로반(career) = 150분, 취미반(hobby) = 90분
    # 1순위: 오늘 수업 세션의 enrollment.package.class_type
    # 2순위: 학생의 가장 최근 active enrollment의 class_type
    # 3순위: 학년 폴백 (고/성인 = 150, 그 외 = 90)
    class_type = None
    for r in rows:
        if getattr(r, "class_type", None):
            # 진로반 우선 — 같은 날 둘 다 있으면 career 선택
            if r.class_type == "career":
                class_type = "career"; break
            if class_type is None:
                class_type = r.class_type
    if class_type is None:
        # 최근 active enrollment 폴백
        en_row = db.execute(
            text("""
                SELECT p.class_type
                FROM enrollments e
                JOIN packages p ON p.id = e.package_id
                WHERE e.student_id = :sid
                  AND e.status = 'active'
                ORDER BY e.start_date DESC
                LIMIT 1
            """),
            {"sid": student.id},
        ).fetchone()
        if en_row and en_row.class_type:
            class_type = en_row.class_type

    if class_type == "career":
        class_minutes = 150
    elif class_type == "hobby":
        class_minutes = 90
    else:
        # 학년 폴백 (가입 직후·수강권 없음 등)
        g = student.grade or ""
        class_minutes = 150 if (g.startswith("고") or g == "성인") else 90

    return LobbyData(
        user_name=student.name,
        nickname=student.nickname,
        grade=student.grade,
        character_id=profile.character_id if profile else None,
        balance_p=balance_p,
        balance_c=student.material_balance or 0,
        balance_w=balance_w,
        lifetime_p=lifetime_p,
        today_p=today_p,
        streak_days=streak_days,
        tier=PointTierInfo(**tier_dict),
        equipped_skin=equipped_skin,
        class_minutes=class_minutes,
        class_type=class_type,
        unread_notifications=unread_notifications,
        notices=notices,
        today_session=today_session,
        today_sessions=today_sessions,
        free_practice_allowed=free_practice_allowed,
        has_mission_today=has_mission_today,
        has_report_today=has_report_today,
        session_ended=session_ended,
    )


# ── MISSION DOGFIGHT 게임 종료 저장 (M3) ──────────────────

_VALID_KINDS = {"activity", "textbook", "plaza", "auto", "explore"}


@router.post(
    "/mission/today",
    response_model=MissionTodayResponse,
    status_code=status.HTTP_201_CREATED,
)
def submit_mission_today(
    payload: MissionTodayRequest,
    request: Request,
    db: Session = Depends(get_db),
    student: User = Depends(get_current_student),
) -> MissionTodayResponse:
    """게임 종료 시 등록 미션·통계 일괄 저장.

    - mode='regular' 면 오늘 활성 세션이 필요
    - mode='free' 면 세션 없거나 종료 후여야 함 (Q5=a)
    """
    # 오늘 세션 — 하루 N회 가능. payload.session_id 있으면 그 회차로, 없으면 첫 회차로 폴백.
    today_rows = db.execute(
        text(
            """
            SELECT id, end_time, status
            FROM class_sessions
            WHERE student_id = :sid
              AND session_date = CURRENT_DATE
              AND deleted_at IS NULL
            ORDER BY start_time
            """
        ),
        {"sid": student.id},
    ).fetchall()
    today_row = None
    if payload.session_id is not None:
        # 본인 세션인지 보안 검증 — 다른 학생/날짜 위변조 차단
        for r in today_rows:
            if r.id == payload.session_id:
                today_row = r
                break
        if today_row is None:
            from fastapi import HTTPException
            raise HTTPException(
                status_code=403,
                detail="요청한 회차는 오늘 본인의 수업이 아닙니다",
            )
    else:
        today_row = today_rows[0] if today_rows else None

    today_session_id: int | None = None
    if today_row is not None and (today_row.status or "") in _ACTIVE_SESSION_STATUSES:
        today_session_id = today_row.id

    # mode 검증
    if payload.mode == "regular":
        if today_session_id is None:
            from fastapi import HTTPException
            raise HTTPException(
                status_code=409,
                detail="오늘 수업이 없거나 비활성 — 자유연습으로 저장하세요",
            )
    else:  # free
        # 자유연습 조건: 세션 없음 OR 수업 종료 후
        is_free_ok = today_row is None
        if today_row is not None:
            end_str = str(today_row.end_time or "")
            if end_str and ":" in end_str:
                try:
                    hh, mm = end_str[:5].split(":")
                    now_l = datetime.now()
                    end_dt = now_l.replace(
                        hour=int(hh), minute=int(mm), second=0, microsecond=0
                    )
                    is_free_ok = now_l > end_dt
                except ValueError:
                    is_free_ok = False
        if not is_free_ok:
            from fastapi import HTTPException
            raise HTTPException(
                status_code=409,
                detail="아직 수업 중 — 자유연습은 수업 종료 후만 가능",
            )
        # 자유연습은 session_id 없음
        today_session_id = None

    # 실제 수업 시작 시각 기록 — 미션 등록 그 시점이 학생의 "수업 시작"
    # 사장님 결정 (2026-06-17): 시간표(시간표·로비·관리자 대시보드)는 스케줄 시각이 아니라
    # 실제 미션 만들기 시각을 기준으로 한다. 늦게 와서 14:30에 등록하면 14:30이 기준.
    # _record_actual_start 는 같은 날 이미 있으면 NO-OP 이라 멱등.
    if payload.mode == "regular":
        _record_actual_start(db, student.id, today_session_id)

    # 미션 로그 적재 — regular는 회차별, free(자유연습)는 오늘 무회차(session_id NULL)로 저장.
    # ※ 변경(2026-07-13): 예전엔 자유연습을 mission_log에 안 넣어(U.1) 홈(로비)에 미션이
    #   안 떴다. 모바일에서 "미션 만들기"가 곧 오늘 학습 계획이라, 자유연습도 저장해
    #   홈에 그대로 보이게 한다. (포인트는 free에 주지 않아 악용 방지 — 아래 적립 블록 참고)
    saved = 0
    # REPLACE 동작 — 같은 범위 재등록 시 기존 항목만 삭제하고 새로 넣는다(중복 방지).
    if payload.mode == "regular":
        db.execute(
            text("""
                DELETE FROM student_game_mission_log
                WHERE user_id = :uid AND DATE(created_at) = CURRENT_DATE
                  AND session_id = :sid
            """),
            {"uid": student.id, "sid": today_session_id},
        )
        db.execute(
            text("""
                DELETE FROM student_game_session_stats
                WHERE user_id = :uid AND mode = 'regular'
                  AND DATE(played_at) = CURRENT_DATE
                  AND session_id = :sid
            """),
            {"uid": student.id, "sid": today_session_id},
        )
    else:  # free — 오늘 무회차 미션(session_id NULL)만 교체
        db.execute(
            text("""
                DELETE FROM student_game_mission_log
                WHERE user_id = :uid AND DATE(created_at) = CURRENT_DATE
                  AND session_id IS NULL
            """),
            {"uid": student.id},
        )

    for ref in payload.mission_refs:
        if ":" not in ref:
            continue
        kind, sub = ref.split(":", 1)
        if kind not in _VALID_KINDS or not sub:
            continue
        minutes = payload.minutes_map.get(ref)
        db.add(StudentGameMissionLog(
            user_id=student.id,
            session_id=today_session_id,   # free면 None
            mission_kind=kind,
            mission_ref=ref,
            minutes=minutes,
        ))
        saved += 1

    # 통계 적재
    stats_id: int | None = None
    if payload.stats is not None:
        s = payload.stats
        acc = (s.hits / s.total_shots * 100.0) if s.total_shots > 0 else None
        stats_row = StudentGameSessionStats(
            user_id=student.id,
            session_id=today_session_id,
            mode=payload.mode,
            total_shots=s.total_shots,
            hits=s.hits,
            accuracy=round(acc, 2) if acc is not None else None,
            max_combo=s.max_combo,
            duration_sec=s.duration_sec,
        )
        db.add(stats_row)
        db.flush()
        stats_id = stats_row.id

    db.commit()
    # 프로필 last_played_at 갱신
    prof = db.get(StudentGameProfile, student.id)
    if prof is not None:
        prof.last_played_at = datetime.now(timezone.utc)
        db.commit()

    # ── 활동 포인트 적립 ────────────────────────────
    # regular 모드 첫 등록: class_attend 20P (일 1회 한도)
    # 카드 등록 건수만큼 mission_card 5P (일 12 한도)
    if payload.mode == "regular" and saved > 0:
        award_point(db, student.id, "class_attend",
                    note="오늘 수업 출석 ✓")
        _mult = 2 if is_mobile_ua(request) else 1
        for _ in range(saved):
            award_point(db, student.id, "mission_card", multiplier=_mult,
                        note=("미션 등록 (모바일 2배)" if _mult == 2 else None))
        db.commit()

    return MissionTodayResponse(
        saved=saved,
        today_session_id=today_session_id,
        stats_id=stats_id,
        mode=payload.mode,
    )


# ── REPORT DOGFIGHT — 오늘 리포트 (RD) ────────────────────

_REPORT_AI_DAILY_LIMIT = 3  # 학생당 일일 ai-draft 호출 한도


def _today_can_play_report(db: Session, student_id: int) -> tuple[bool, str | None, int | None]:
    """리포트 게임 진입 가능 여부.
    정책 변경(2026-06-09): 미션 등록만 됐다면 수업 진행 중이든 종료 후든 언제든 작성 가능.
    오늘 수업 세션이 있으면 session_id 같이 반환, 없으면 자유 작성.

    Returns (can_play, reason, session_id|None)
    """
    row = db.execute(
        text("""
            SELECT id
            FROM class_sessions
            WHERE student_id = :sid
              AND session_date = CURRENT_DATE
              AND deleted_at IS NULL
            ORDER BY start_time
            LIMIT 1
        """),
        {"sid": student_id},
    ).fetchone()
    return True, None, (row.id if row else None)


def _stub_ai_draft(words: list[str]) -> str:
    """ANTHROPIC_API_KEY 없거나 호출 실패 시 임시 양식."""
    if not words:
        return "오늘은 단어를 격추하지 못했어요. 그래도 한 일을 한 줄로 적어볼까요?"
    head = ", ".join(words[:5])
    tail = ", ".join(words[5:10]) if len(words) > 5 else ""
    parts = [
        f"오늘은 {head} 같은 느낌이 들었어요.",
    ]
    if tail:
        parts.append(f"또 {tail} 같은 순간도 있었습니다.")
    parts.append("내일은 어떻게 해볼지 한 줄 적어볼게요.")
    return " ".join(parts) + "\n\n(⚠ 이 글은 임시 양식입니다. AI 키 설정 후 진짜 코파일럿이 작성합니다.)"


def _get_today_other_drafts(
    db: Session, user_id: int, exclude_ref: str
) -> list[str]:
    """오늘 같은 학생이 이미 생성한 다른 미션 회고들 (현재 미션 제외).
    AI 응답 패턴 다양화 — 같은 시작 문장 반복 방지에 사용.
    """
    rows = db.execute(
        text("""
            SELECT it.ai_draft
            FROM student_game_mission_report r
            JOIN student_game_mission_report_item it ON it.report_id = r.id
            WHERE r.user_id = :uid AND r.report_date = CURRENT_DATE
              AND it.mission_ref != :ref
              AND it.ai_draft IS NOT NULL
              AND LENGTH(TRIM(it.ai_draft)) > 0
            ORDER BY it.seq, it.id
        """),
        {"uid": user_id, "ref": exclude_ref},
    ).fetchall()
    return [r.ai_draft for r in rows]


def _grade_voice(grade: str | None) -> str:
    """학년별 어투/어휘 가이드. AI 프롬프트에 삽입해 어울리는 문체를 유도.
    4 갈래: 초·중·고·성인. 각각 어휘 난이도, 문장 길이, 어미, 표현 톤을 명시.
    """
    g = (grade or "").strip()
    if g.startswith("초"):
        # 초1~초6 — 초저학년 기준 최소 기대치. 어려운 개념어 금지.
        return (
            "학생 학년: 초등학생. 다음 규칙을 반드시 지켜:\n"
            "- 어휘: 초등 저학년도 아는 쉬운 말만 사용. "
            "'분석/성찰/의의/맥락/응용/개선/도전 과제' 같은 어른 어휘 금지. "
            "'재밌다/신기하다/어려웠지만 해냈다/도와줬다' 같이 아이 말투.\n"
            "- 문장 길이: 12~20자 정도로 짧고 또렷하게. 3~4문장.\n"
            "- 어미: '~했어요/~했다/~좋았어요' 처럼 일기 톤. 존댓말·반말 아무거나 하나로 통일.\n"
            "- 자기 자랑·과장 X, 오늘 실제로 한 일과 느낀 감정만."
        )
    if g.startswith("중"):
        return (
            "학생 학년: 중학생. 다음 규칙을 반드시 지켜:\n"
            "- 어휘: 교과서 수준의 개념어는 허용 (예: '이해했다/원리/과정/실수/보완'). "
            "성인 비즈니스 어휘('성찰/시사점/역량/도전 과제')는 피해.\n"
            "- 문장 길이: 20~35자, 3~5문장. 한 문장에 한 가지 생각.\n"
            "- 어미: '~했다/~이었다' 담담한 일기 톤 또는 '~했어요' 정중체 중 하나로 통일.\n"
            "- 배운 개념·시도한 방법·잘 안 됐던 부분 중 최소 하나 언급."
        )
    if g.startswith("고"):
        return (
            "학생 학년: 고등학생. 다음 규칙을 반드시 지켜:\n"
            "- 어휘: 개념어·전문어 자연스럽게 사용 가능 "
            "(예: '원리/과정/구조/한계/응용/개선점/재현'). 그러나 지나친 학술어는 피해.\n"
            "- 문장 길이: 25~45자, 3~5문장. 인과·비교·평가 문장 하나 이상.\n"
            "- 어미: '~했다/~이다' 정갈한 담담체. 감상만 나열하지 말고 관찰→해석 흐름.\n"
            "- 오늘의 학습에서 얻은 결론 또는 다음에 시도할 방향 한 문장 포함."
        )
    if g == "성인":
        return (
            "학습자: 성인. 다음 규칙을 반드시 지켜:\n"
            "- 어휘: 성숙한 어휘·전문어 자연스럽게 사용. 감정 나열보다 학습 목표·전략·수확 중심.\n"
            "- 문장 길이: 30~50자, 3~5문장. 사실·해석·다음 계획이 균형 있게.\n"
            "- 어미: '~했다/~이다' 담담체. 아이 같은 감탄·이모지·과장 금지.\n"
            "- 오늘의 학습 초점, 진전된 지점, 남은 과제 순으로 구성."
        )
    # grade 미상 → 무난한 학생 어투
    return (
        "학생 학년 미상. 자연스럽고 진솔한 회고로 써. "
        "3~5문장, 담담한 일기 톤. 과장·이모지·머리말 금지."
    )


def _call_anthropic(
    words: list[str],
    grade: str | None,
    mission_name: str | None = None,
    mission_cat: str | None = None,
    prior_drafts: list[str] | None = None,
) -> tuple[str, bool]:
    """Claude Haiku 호출. 키 없으면 (stub, True). 성공이면 (draft, False).
    mission_name·cat이 있으면 그 미션 한정 회고로 한정.
    prior_drafts: 같은 학생 같은 날 다른 미션의 회고 — 패턴 다양화 유도.
    """
    import os
    from app.core.config import get_settings
    api_key = get_settings().anthropic_api_key or os.getenv("ANTHROPIC_API_KEY")
    if not api_key:
        return _stub_ai_draft(words), True
    try:
        from anthropic import Anthropic
        client = Anthropic(api_key=api_key)
        tone = _grade_voice(grade)
        word_list = ", ".join(words) if words else "(없음)"
        mission_ctx = ""
        if mission_name:
            mission_ctx = f"\n오늘 한 미션: \"{mission_name}\""
            cat_kr = {
                'c-code': '코딩', 'c-build': '제작', 'c-creat': '창의',
                'c-train': '연습', 'c-mentor': '멘토', 'c-team': '팀',
                'c-textbook': '교재', 'c-plaza': '광장',
            }.get(mission_cat or '', '')
            if cat_kr:
                mission_ctx += f" (분야: {cat_kr})"

        # 패턴 다양화 — 같은 날 다른 미션 첫 문장 모아 회피 지시
        avoid_block = ""
        if prior_drafts:
            first_sents = []
            for d in prior_drafts[:4]:
                t = (d or "").strip().split("\n")[0]
                # 첫 마침표 기준 한 문장 (없으면 60자)
                first = t.split(".")[0].split("。")[0].strip()
                if first and len(first) > 4:
                    first_sents.append(first[:80])
            if first_sents:
                joined = "\n".join(f"- {s}." for s in first_sents)
                avoid_block = (
                    "\n\n[중요] 같은 학생이 오늘 이미 작성한 다른 미션 회고의 시작 문장:\n"
                    f"{joined}\n"
                    "위와 절대 비슷한 시작·구조로 쓰지 마. "
                    "시작 단어·관점·문체를 의도적으로 바꿔서 (예: 시간/장소/느낌/배운점/다음다짐/질문/비교 중 다른 진입). "
                    "'오늘은 ~을 했어요/소개했어요' 같은 정형 문구 금지."
                )

        prompt = (
            f"너는 코딩학원 학생의 오늘 학습 회고 코파일럿이야. "
            f"학생이 선택한 단어들과 미션 정보를 줄 거야. "
            f"이 단어들을 자연스럽게 엮어 **그 미션 하나에 대한 회고**를 한국어로 써. "
            f"가짜 정보·과장 X. 단어가 적으면 짧게.\n\n"
            f"[학년별 문체 가이드]\n{tone}\n"
            f"{mission_ctx}\n"
            f"학생이 고른 단어: {word_list}"
            f"{avoid_block}\n\n"
            f"리포트 본문만 출력. 머리말·제목·미션명 반복 X."
        )
        msg = client.messages.create(
            model="claude-haiku-4-5",
            max_tokens=400,
            temperature=0.9,   # 다양성 강화 (0.7 기본 → 0.9)
            messages=[{"role": "user", "content": prompt}],
        )
        text_blocks = [b.text for b in msg.content if hasattr(b, "text")]
        draft = "".join(text_blocks).strip()
        return (draft or _stub_ai_draft(words), False)
    except Exception as e:  # noqa
        return (_stub_ai_draft(words) + f"\n\n(AI 호출 오류: {type(e).__name__})", True)


def _resolve_mission_meta(db: Session, kind: str, ref_id_part: str) -> tuple[str, str]:
    """ref의 sub 부분(id 또는 슬러그)에서 이름·카테고리 결정."""
    if kind == "activity":
        cat_map = {
            'py-basic':'c-code','py-advance':'c-code','js':'c-code','roblox':'c-code',
            'project':'c-build','maker':'c-build','maker-plaza':'c-plaza',
            'ai-lab':'c-creat','idea':'c-creat','my-mission':'c-creat',
            'typing':'c-train','review':'c-train','quiz':'c-train',
            'mentor':'c-mentor','team':'c-team','help':'c-team',
        }
        name_map = {
            'py-basic':'Python 기초','py-advance':'Python 심화','js':'JavaScript','roblox':'Roblox',
            'project':'프로젝트 제작','maker':'메이커 작품','maker-plaza':'메이커광장 체험',
            'ai-lab':'AI 실험실','idea':'아이디어 노트','my-mission':'나만의 미션',
            'typing':'타자 연습','review':'개념 복습','quiz':'미니 퀴즈',
            'mentor':'1:1 멘토링','team':'팀 프로젝트','help':'친구 돕기',
        }
        return name_map.get(ref_id_part, ref_id_part), cat_map.get(ref_id_part, 'c-code')
    if kind == "textbook":
        try:
            tb_id = int(ref_id_part)
            tb = db.execute(text("SELECT title FROM textbooks WHERE id=:i"),
                            {"i": tb_id}).fetchone()
            if tb:
                return tb.title, 'c-textbook'
        except ValueError:
            pass
        return f"교재 #{ref_id_part}", 'c-textbook'
    if kind == "plaza":
        try:
            work_id = int(ref_id_part)
            w = db.execute(
                text("SELECT title FROM student_game_work_submission WHERE id=:i"),
                {"i": work_id},
            ).fetchone()
            if w and w.title:
                return w.title, 'c-plaza'
        except ValueError:
            pass
        return f"광장 작품 #{ref_id_part}", 'c-plaza'
    if kind == "explore":
        # 나만의 미션(지식 탐험) — journey 제목으로 표시
        try:
            jid = int(ref_id_part)
            j = db.execute(
                text("SELECT title FROM student_game_explore_journey WHERE id=:i"),
                {"i": jid},
            ).fetchone()
            if j and j.title:
                return j.title, 'c-creat'
        except ValueError:
            pass
        return "나만의 미션", 'c-creat'
    return ref_id_part, 'c-code'


def _get_today_missions(
    db: Session, user_id: int, session_id: int | None = None
) -> list[ReportMission]:
    """오늘 등록한 미션 로그 → ReportMission 리스트.
    session_id 지정 시 그 회차 미션만 (하루 N회 수업 분리용)."""
    params: dict = {"uid": user_id}
    extra = ""
    if session_id is not None:
        params["sid"] = session_id
        extra = " AND session_id = :sid"
    rows = db.execute(
        text(f"""
            SELECT mission_kind, mission_ref, minutes
            FROM student_game_mission_log
            WHERE user_id = :uid AND DATE(created_at) = CURRENT_DATE
              AND mission_kind != 'auto'{extra}
            ORDER BY id
        """),
        params,
    ).fetchall()
    out: list[ReportMission] = []
    for r in rows:
        sub = r.mission_ref.split(":", 1)[-1]
        name, cat = _resolve_mission_meta(db, r.mission_kind, sub)
        raw_url: str | None = None
        # 외부 URL을 함께 — 로비 "오늘의 작전"에서 제목 클릭 시 새창 진입에 사용
        # - plaza: student_game_work_submission.external_url
        # - textbook: textbooks.online_url (엔트리·스크래치 등 온라인 도구 직링크)
        if r.mission_kind == "plaza":
            try:
                work_id = int(sub)
                row = db.execute(
                    text("SELECT external_url FROM student_game_work_submission WHERE id=:i"),
                    {"i": work_id},
                ).fetchone()
                if row and row.external_url:
                    raw_url = row.external_url
            except ValueError:
                pass
        elif r.mission_kind == "textbook":
            try:
                tb_id = int(sub)
                row = db.execute(
                    text("SELECT online_url FROM textbooks WHERE id=:i"),
                    {"i": tb_id},
                ).fetchone()
                if row and row.online_url:
                    raw_url = row.online_url
            except ValueError:
                pass
        # 안전 필터 — http/https만 허용 (javascript: 등 차단)
        url = raw_url if (raw_url and raw_url.lower().startswith(("http://", "https://"))) else None
        # explore(나만의 미션) — 내부 상대경로로 그 미션 이어하기 (int로만 구성, 안전)
        if r.mission_kind == "explore":
            try:
                url = f"/explore-p0.html?journey={int(sub)}"
            except ValueError:
                url = None
        out.append(ReportMission(
            ref=r.mission_ref, name=name, cat=cat, minutes=r.minutes, url=url,
        ))
    return out


def _get_or_create_report(
    db: Session, user_id: int, session_id: int | None = None
) -> StudentGameMissionReport:
    """리포트 1행 — 회차별로 분리 (하루 N회 수업 지원).
    매칭: (user_id, today, session_id). session_id가 None이면 (user_id, today, NULL).
    호환: 기존 NULL 1행이 있을 때 session_id로 호출하면 그 행을 그 회차에 귀속시킴.
    """
    if session_id is not None:
        # 1) 정확히 그 회차의 리포트 찾기
        rep = db.execute(
            text("SELECT id FROM student_game_mission_report "
                 "WHERE user_id=:u AND report_date=CURRENT_DATE AND session_id=:s"),
            {"u": user_id, "s": session_id},
        ).fetchone()
        if rep is not None:
            return db.get(StudentGameMissionReport, rep.id)
        # 2) session_id NULL 행 있으면 그 회차에 귀속 (마이그레이션 폴백)
        rep_null = db.execute(
            text("SELECT id FROM student_game_mission_report "
                 "WHERE user_id=:u AND report_date=CURRENT_DATE AND session_id IS NULL"),
            {"u": user_id},
        ).fetchone()
        if rep_null is not None:
            obj = db.get(StudentGameMissionReport, rep_null.id)
            obj.session_id = session_id
            db.flush()
            return obj
    else:
        # session_id 없음 — NULL 행 또는 첫 행
        rep = db.execute(
            text("SELECT id FROM student_game_mission_report "
                 "WHERE user_id=:u AND report_date=CURRENT_DATE "
                 "ORDER BY (session_id IS NOT NULL), id LIMIT 1"),
            {"u": user_id},
        ).fetchone()
        if rep is not None:
            return db.get(StudentGameMissionReport, rep.id)

    obj = StudentGameMissionReport(
        user_id=user_id,
        report_date=date.today(),
        session_id=session_id,
        shot_words=[],
    )
    db.add(obj)
    db.flush()
    return obj


@router.get("/report/today", response_model=ReportTodayData)
def report_today(
    session: int | None = None,
    db: Session = Depends(get_db),
    student: User = Depends(get_current_student),
) -> ReportTodayData:
    """오늘 등록 미션 + 미션별 기존 작성본 + 진입 가능 여부.
    ?session=N 지정 시 그 회차 미션과 그 회차 리포트만 (하루 N회 수업)."""
    can_play, reason, _session_id = _today_can_play_report(db, student.id)
    # 회차 지정 시 그 회차 미션만, 안 받으면 오늘 전체
    missions = _get_today_missions(db, student.id, session_id=session)

    # 기존 리포트 + items
    items: list[ReportItem] = []
    reward = False
    if session is not None:
        rep = db.execute(
            text("SELECT id, reward_claimed FROM student_game_mission_report "
                 "WHERE user_id=:u AND report_date=CURRENT_DATE AND session_id=:s"),
            {"u": student.id, "s": session},
        ).fetchone()
    else:
        rep = db.execute(
            text("SELECT id, reward_claimed FROM student_game_mission_report "
                 "WHERE user_id=:u AND report_date=CURRENT_DATE"),
            {"u": student.id},
        ).fetchone()
    if rep is not None:
        reward = bool(rep.reward_claimed)
        rows = db.execute(
            text("""
                SELECT mission_ref, mission_name, mission_cat, shot_words,
                       ai_draft, body, image_urls, ai_calls, seq
                FROM student_game_mission_report_item
                WHERE report_id = :rid
                ORDER BY seq, id
            """),
            {"rid": rep.id},
        ).fetchall()
        for r in rows:
            items.append(ReportItem(
                mission_ref=r.mission_ref,
                mission_name=r.mission_name,
                mission_cat=r.mission_cat,
                shot_words=list(r.shot_words or []),
                ai_draft=r.ai_draft,
                body=r.body,
                image_urls=list(r.image_urls or []),
                ai_calls=int(r.ai_calls or 0),
                ai_calls_remaining=max(0, _REPORT_AI_DAILY_LIMIT - int(r.ai_calls or 0)),
                seq=int(r.seq or 0),
            ))

    # 실제 시작·종료 시각 조회 (있으면)
    actual = db.execute(
        select(StudentGameSessionActualTime.actual_start_at,
               StudentGameSessionActualTime.actual_end_at)
        .where(
            StudentGameSessionActualTime.user_id == student.id,
            StudentGameSessionActualTime.session_date == date.today(),
        )
    ).first()
    actual_start = actual.actual_start_at.isoformat() if actual and actual.actual_start_at else None
    actual_end = actual.actual_end_at.isoformat() if actual and actual.actual_end_at else None

    return ReportTodayData(
        can_play=can_play,
        reason=reason,
        report_date=str(date.today()),
        missions=missions,
        items=items,
        reward_claimed=reward,
        actual_start_at=actual_start,
        actual_end_at=actual_end,
    )


def _get_or_create_item(
    db: Session, report_id: int, mission_ref: str, mission_name: str | None,
    mission_cat: str | None,
) -> StudentGameMissionReportItem:
    row = db.execute(
        text("SELECT id FROM student_game_mission_report_item "
             "WHERE report_id=:r AND mission_ref=:m"),
        {"r": report_id, "m": mission_ref},
    ).fetchone()
    if row is not None:
        return db.get(StudentGameMissionReportItem, row.id)
    obj = StudentGameMissionReportItem(
        report_id=report_id,
        mission_ref=mission_ref,
        mission_name=mission_name,
        mission_cat=mission_cat,
        shot_words=[],
    )
    db.add(obj)
    db.flush()
    return obj


@router.post("/report/ai-draft", response_model=AiDraftResponse)
def report_ai_draft(
    payload: AiDraftRequest,
    db: Session = Depends(get_db),
    student: User = Depends(get_current_student),
) -> AiDraftResponse:
    """미션 ref + 격추 단어 → AI 초안. 미션당 일일 3회 제한."""
    from fastapi import HTTPException
    # 오늘 수업 세션이 있으면 그 id를 리포트에 채워둠 (나의 연구실 매칭용)
    _can, _reason, _today_sid = _today_can_play_report(db, student.id)
    rep = _get_or_create_report(db, student.id, session_id=_today_sid)
    # 미션 메타 (있으면)
    kind = payload.mission_ref.split(":", 1)[0]
    sub = payload.mission_ref.split(":", 1)[-1]
    name, cat = _resolve_mission_meta(db, kind, sub)
    item = _get_or_create_item(db, rep.id, payload.mission_ref, name, cat)
    if item.ai_calls >= _REPORT_AI_DAILY_LIMIT:
        raise HTTPException(status_code=429,
                            detail="이 미션 재생성 한도 도달 (3회)")
    # 같은 학생 오늘 다른 미션 회고 — AI 패턴 다양화용
    prior = _get_today_other_drafts(db, student.id, payload.mission_ref)
    draft, is_stub = _call_anthropic(
        payload.shot_words, student.grade, name, cat, prior_drafts=prior,
    )
    item.shot_words = list(payload.shot_words)
    item.ai_draft = draft
    item.ai_calls = (item.ai_calls or 0) + 1
    db.commit()
    return AiDraftResponse(
        ok=True,
        draft=draft,
        is_stub=is_stub,
        mission_ref=payload.mission_ref,
        regen_left=max(0, _REPORT_AI_DAILY_LIMIT - item.ai_calls),
    )


@router.post("/report/suggest-words", response_model=SuggestWordsResponse)
def report_suggest_words(
    payload: SuggestWordsRequest,
    db: Session = Depends(get_db),
    student: User = Depends(get_current_student),
) -> SuggestWordsResponse:
    """리포트 추천단어 — PC(main-report.js)와 동일 정책의 단일 소스.

    미션 ref 목록을 받아 미션마다 3갈래(미션 키워드·감정·활동·태도) 추천단어를 돌려준다.
    학년·미션 이름·카테고리에 맞춰 결정적으로 계산되므로 PC와 결과가 같다.
    """
    items: list[MissionSuggestWords] = []
    for ref in (payload.mission_refs or [])[:20]:
        if ":" not in ref:
            continue
        kind, sub = ref.split(":", 1)
        name, cat = _resolve_mission_meta(db, kind, sub)
        sug = build_mission_suggestions(ref, name, cat, student.grade)
        items.append(MissionSuggestWords(mission_ref=ref, **sug))
    return SuggestWordsResponse(items=items, labels=dict(CAT_LABELS))


@router.post("/report/today", response_model=ReportTodayData,
             status_code=status.HTTP_201_CREATED)
def report_submit(
    payload: ReportSubmitRequest,
    request: Request,
    background_tasks: BackgroundTasks,
    db: Session = Depends(get_db),
    student: User = Depends(get_current_student),
) -> ReportTodayData:
    """미션 1건의 최종 본문 저장.
    payload.session_id 지정 시 그 회차 리포트에 저장 (하루 N회 수업).
    없으면 오늘의 첫 회차 폴백."""
    if payload.session_id is not None:
        # 본인 세션 검증 — 오늘·본인 회차인지 확인
        sess_row = db.execute(
            text("""
                SELECT id FROM class_sessions
                WHERE id = :sid AND student_id = :uid
                  AND session_date = CURRENT_DATE
                  AND deleted_at IS NULL
            """),
            {"sid": payload.session_id, "uid": student.id},
        ).fetchone()
        if sess_row is None:
            from fastapi import HTTPException
            raise HTTPException(status_code=403,
                                detail="요청한 회차는 오늘 본인의 수업이 아닙니다")
        _today_sid = payload.session_id
    else:
        _can, _reason, _today_sid = _today_can_play_report(db, student.id)
    rep = _get_or_create_report(db, student.id, session_id=_today_sid)
    kind = payload.mission_ref.split(":", 1)[0]
    sub = payload.mission_ref.split(":", 1)[-1]
    name, cat = _resolve_mission_meta(db, kind, sub)
    item = _get_or_create_item(db, rep.id, payload.mission_ref, name, cat)
    item.shot_words = list(payload.shot_words)
    if payload.ai_draft is not None:
        item.ai_draft = payload.ai_draft
    item.body = payload.body
    # 첨부 이미지 — 본인 업로드 경로만 허용 (타인 파일·경로 주입 차단)
    _img_prefix = f"/uploads/report-images/{student.id}/"
    item.image_urls = [
        u for u in payload.image_urls
        if u.startswith(_img_prefix) and ".." not in u
    ][:3]
    item.seq = payload.seq
    # 실제 수업 종료 시각 기록 (리포트 1건 제출 시점 = 학생이 그 미션 마침)
    _record_actual_end(db, student.id, _today_sid)
    db.commit()

    # ── 활동 포인트 적립 — note_write 10P (일 5건 한도) ──
    # 본문이 비어있지 않은 진짜 작성 건만 적립
    if payload.body and payload.body.strip():
        _mult = 2 if is_mobile_ua(request) else 1
        awarded_now = award_point(db, student.id, "note_write", multiplier=_mult,
                                  note=(f"노트: {name[:40]}" + (" (모바일 2배)" if _mult == 2 else "")))
        # 첫 노트 보너스 — 평생 1회
        if awarded_now > 0 and not has_ever_awarded(db, student.id, "first_note"):
            award_point(db, student.id, "first_note",
                        note="첫 연구노트 작성 축하 💎")
        db.commit()

    # ── 회차 리포트 완성 → 학부모 알림톡 자동 발송 (사장님 2026-07-15) ──
    # 그 회차의 모든 미션 리포트가 작성 완료된 시점에 1회. 중복은 sms_logs로 방지
    # (관리자 수동/일괄 발송과 같은 판정이라 서로 겹치지 않음). 응답 후 백그라운드 실행.
    if _today_sid is not None and is_session_report_complete(db, _today_sid, student.id):
        background_tasks.add_task(auto_send_class_report, _today_sid)
        # 학생에게 '공유 요청' 알림 (회차당 1회, dedup by link_url 세션 마커)
        _link = f"/report.html?rs={_today_sid}"
        _dup = db.execute(text(
            "SELECT 1 FROM student_game_notification "
            "WHERE user_id=:u AND kind='share_prompt' AND link_url=:l LIMIT 1"
        ), {"u": student.id, "l": _link}).first()
        if _dup is None:
            db.add(StudentGameNotification(
                user_id=student.id, kind="share_prompt",
                title="📣 리포트가 완성됐어요!",
                body="부모님이 응원+공유하면 친구들이 볼 때마다 최대 300P! 부모님께 공유를 부탁해보세요.",
                link_url=_link,
            ))
            db.commit()

    return report_today(db=db, student=student)


# ── 리포트 이미지 첨부 업로드 ──────────────────────────────

_REPORT_IMG_DIR_NAME = "report-images"
_REPORT_IMG_MAX_BYTES = 5 * 1024 * 1024   # validate_image 기본과 동일


@router.post("/report/upload-image", status_code=status.HTTP_201_CREATED)
async def report_upload_image(
    file: UploadFile = File(...),
    student: User = Depends(get_current_student),
) -> dict:
    """리포트 첨부 이미지 1장 업로드 → {url}.

    JPG/PNG/WebP·5MB 이하만. 저장: uploads/report-images/{user_id}/{uuid}.{ext}
    (uploads/ 는 배포 rsync 제외 + 일일 백업 대상 — 학생 데이터 보호).
    실제 리포트 연결은 /report/today 제출의 image_urls 로 이뤄진다.
    """
    import tempfile
    import uuid as _uuid
    from pathlib import Path as _Path

    from app.core.lab_cover_mask import validate_image

    uploads_root = _Path(__file__).resolve().parent.parent.parent / "uploads"
    target_dir = uploads_root / _REPORT_IMG_DIR_NAME / str(student.id)
    target_dir.mkdir(parents=True, exist_ok=True)

    # 스트림 저장 (메모리 폭주 방지) + 크기 제한
    suffix = ""
    if file.filename and "." in file.filename:
        suffix = "." + file.filename.rsplit(".", 1)[-1].lower()[:8]
    tmp = tempfile.NamedTemporaryFile(delete=False, suffix=suffix)
    size = 0
    try:
        while chunk := await file.read(1024 * 256):
            size += len(chunk)
            if size > _REPORT_IMG_MAX_BYTES:
                raise HTTPException(status_code=413, detail="5MB 이하만 업로드 가능해요")
            tmp.write(chunk)
        tmp.close()
        try:
            validate_image(tmp.name, max_bytes=_REPORT_IMG_MAX_BYTES)
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc))
        # 실제 포맷 기준 확장자 결정 (파일명 위장 차단)
        from PIL import Image as _Image
        with _Image.open(tmp.name) as im:
            ext = {"JPEG": "jpg", "PNG": "png", "WEBP": "webp"}.get(
                (im.format or "").upper(), "jpg")
        filename = f"{_uuid.uuid4().hex}.{ext}"
        final_path = target_dir / filename
        import shutil
        shutil.move(tmp.name, final_path)
    finally:
        _Path(tmp.name).unlink(missing_ok=True)

    return {"url": f"/uploads/{_REPORT_IMG_DIR_NAME}/{student.id}/{filename}"}


# ── 미션 초기화 (사장님 U.1) ───────────────────────────────

@router.delete("/mission/today", status_code=status.HTTP_200_OK)
def reset_today_mission(
    session: int | None = None,
    db: Session = Depends(get_db),
    student: User = Depends(get_current_student),
) -> dict:
    """오늘 초기화: 정규 미션 + stats + 리포트(+items CASCADE) 삭제.

    - ?session=N 지정 시 **그 회차만** 초기화 (하루 N회 수업 — 다른 회차는 보존)
    - 미지정 시 오늘 전체 초기화 (단일 회차/자유연습 호환)
    회차 지정 시 본인 오늘 회차인지 검증(위변조 차단).
    """
    sid = session
    if sid is not None:
        owns = db.execute(
            text("""
                SELECT 1 FROM class_sessions
                WHERE id = :sid AND student_id = :uid
                  AND session_date = CURRENT_DATE AND deleted_at IS NULL
            """),
            {"sid": sid, "uid": student.id},
        ).fetchone()
        if owns is None:
            from fastapi import HTTPException
            raise HTTPException(status_code=403, detail="요청한 회차는 오늘 본인의 수업이 아닙니다")

    # 회차 지정 시에만 session_id 조건 추가
    cond = " AND session_id = :sid" if sid is not None else ""
    params: dict = {"uid": student.id}
    if sid is not None:
        params["sid"] = sid

    removed = db.execute(
        text(f"""
            DELETE FROM student_game_mission_log
            WHERE user_id = :uid AND DATE(created_at) = CURRENT_DATE{cond}
        """),
        params,
    ).rowcount or 0
    stats_removed = db.execute(
        text(f"""
            DELETE FROM student_game_session_stats
            WHERE user_id = :uid AND mode = 'regular'
              AND DATE(played_at) = CURRENT_DATE{cond}
        """),
        params,
    ).rowcount or 0
    # 오늘 리포트 삭제 (report_item은 ON DELETE CASCADE)
    reports_removed = db.execute(
        text(f"""
            DELETE FROM student_game_mission_report
            WHERE user_id = :uid AND report_date = CURRENT_DATE{cond}
        """),
        params,
    ).rowcount or 0
    # 실제 수업 시작·종료 시각 — 전체 초기화(회차 미지정)일 때만 삭제.
    # 회차별 초기화는 그날 다른 회차 기록이 남아 있을 수 있어 보존.
    actual_removed = 0
    if sid is None:
        actual_removed = db.execute(
            text("""
                DELETE FROM student_game_session_actual_time
                WHERE user_id = :uid AND session_date = CURRENT_DATE
            """),
            {"uid": student.id},
        ).rowcount or 0
    db.commit()
    return {
        "removed": removed,
        "stats_removed": stats_removed,
        "reports_removed": reports_removed,
        "actual_time_removed": actual_removed,
        "session_id": sid,
    }


# ── REPORT CUSTOM WORDS — 학생이 직접 추가한 단어 재사용 ──────────
_REPORT_WORD_KINDS = {"emotion", "situation", "keyword"}


@router.get(
    "/report/custom-words",
    response_model=ReportCustomWordsResponse,
    tags=["report"],
)
def get_report_custom_words(
    db: Session = Depends(get_db),
    student: User = Depends(get_current_student),
) -> ReportCustomWordsResponse:
    """학생이 이전에 직접 추가한 단어 목록 — 다음 리포트에서 카드로 재노출."""
    rows = db.execute(
        select(StudentGameReportWord)
        .where(StudentGameReportWord.user_id == student.id)
        .order_by(StudentGameReportWord.created_at.desc())
    ).scalars().all()
    items = [
        ReportCustomWordItem(id=r.id, kind=r.kind, word=r.word)
        for r in rows
    ]
    return ReportCustomWordsResponse(items=items)


@router.post(
    "/report/custom-words",
    response_model=ReportCustomWordItem,
    status_code=status.HTTP_201_CREATED,
    tags=["report"],
)
def add_report_custom_word(
    payload: ReportCustomWordAddRequest,
    db: Session = Depends(get_db),
    student: User = Depends(get_current_student),
) -> ReportCustomWordItem:
    """학생이 추가한 단어 저장. 같은 (user, kind, word) 중복이면 기존 레코드 반환."""
    from fastapi import HTTPException
    kind = (payload.kind or "").strip()
    word = (payload.word or "").strip()
    if kind not in _REPORT_WORD_KINDS:
        raise HTTPException(status_code=400, detail="kind는 emotion/situation/keyword 중 하나")
    if not word or len(word) > 40:
        raise HTTPException(status_code=400, detail="word는 1~40자")
    # 중복이면 기존 반환 (UPSERT 효과)
    existing = db.execute(
        select(StudentGameReportWord).where(
            StudentGameReportWord.user_id == student.id,
            StudentGameReportWord.kind == kind,
            StudentGameReportWord.word == word,
        )
    ).scalar_one_or_none()
    if existing is not None:
        return ReportCustomWordItem(id=existing.id, kind=existing.kind, word=existing.word)
    rec = StudentGameReportWord(user_id=student.id, kind=kind, word=word)
    db.add(rec)
    db.commit()
    db.refresh(rec)
    return ReportCustomWordItem(id=rec.id, kind=rec.kind, word=rec.word)


@router.delete(
    "/report/custom-words/{word_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    response_class=Response,
    tags=["report"],
)
def delete_report_custom_word(
    word_id: int,
    db: Session = Depends(get_db),
    student: User = Depends(get_current_student),
):
    """학생이 직접 추가한 단어 삭제 — 본인 단어만 삭제 가능."""
    rec = db.execute(
        select(StudentGameReportWord).where(
            StudentGameReportWord.id == word_id,
            StudentGameReportWord.user_id == student.id,
        )
    ).scalar_one_or_none()
    if rec is None:
        raise HTTPException(status_code=404, detail="단어를 찾을 수 없어요")
    db.delete(rec)
    db.commit()
    return Response(status_code=status.HTTP_204_NO_CONTENT)


# ── 공지 상세 (학생이 클릭 시 모달용) ─────────────────────

@router.get("/notices/{notice_id}", response_model=NoticeDetail)
def get_notice_detail(
    notice_id: int,
    db: Session = Depends(get_db),
    student: User = Depends(get_current_student),
) -> NoticeDetail:
    """공지 본문 상세 + 조회 기록 자동 (학생별 첫 조회·마지막 조회·횟수)."""
    # 본문 조회 — 학생 센터 매칭 OR 전체 공지만
    row = db.execute(
        text("""
            SELECT id, title, content, notice_type, center_id, created_at
            FROM notices
            WHERE id = :nid
              AND is_published = true
              AND (center_id IS NULL OR center_id = :cid)
            LIMIT 1
        """),
        {"nid": notice_id, "cid": student.center_id or 0},
    ).fetchone()
    if row is None:
        raise HTTPException(status_code=404, detail="공지를 찾을 수 없어요")

    # 조회 기록 — 첫 조회 INSERT, 이후 last_viewed_at + view_count++ (UPSERT)
    db.execute(
        text("""
            INSERT INTO game_notice_views (notice_id, user_id, first_viewed_at, last_viewed_at, view_count)
            VALUES (:nid, :uid, NOW(), NOW(), 1)
            ON CONFLICT (notice_id, user_id) DO UPDATE
            SET last_viewed_at = NOW(),
                view_count = game_notice_views.view_count + 1
        """),
        {"nid": notice_id, "uid": student.id},
    )

    # 본인 view_count 반환
    vc = db.execute(
        text("SELECT view_count FROM game_notice_views WHERE notice_id=:nid AND user_id=:uid"),
        {"nid": notice_id, "uid": student.id},
    ).scalar() or 1

    db.commit()

    return NoticeDetail(
        id=row.id,
        title=row.title,
        content=row.content,
        notice_type=row.notice_type,
        created_at=row.created_at,
        view_count=int(vc),
    )


# ──────────────────────────────────────────────────────────
# FUTURE STACK — 한 판 결과 저장 + P 적립
# ──────────────────────────────────────────────────────────

from pydantic import BaseModel as _FsBaseModel  # 로컬 import (스키마 파일 분리는 차후)


class FutureStackRunRequest(_FsBaseModel):
    score_ai: int = 0
    score_cash: int = 0
    score_stack: int = 0
    score_impact: int = 0
    title_key: str | None = None
    title_name: str | None = None
    duration_sec: int | None = None
    accuracy: int | None = None
    max_combo: int | None = None


class FutureStackRunResponse(_FsBaseModel):
    run_id: int
    awarded_p: int
    new_title_discovered: bool
    master_first_time: bool


_FS_VALID_TITLE_KEYS = {
    "ai+cash", "ai+stack", "ai+impact",
    "cash+stack", "cash+impact", "stack+impact",
    "master",
}


@router.post(
    "/future-stack/run",
    response_model=FutureStackRunResponse,
    status_code=status.HTTP_201_CREATED,
    tags=["future-stack"],
)
def future_stack_run(
    payload: FutureStackRunRequest,
    db: Session = Depends(get_db),
    student: User = Depends(get_current_student),
) -> FutureStackRunResponse:
    """FUTURE STACK 한 판 결과 저장 + P 적립.

    - fs_run: 일일 5회 한도 (한 판당 5P)
    - fs_new_title: 학생이 처음 발견한 칭호면 +10P (평생 1회 per 칭호)
    - fs_master: 마스터 파운더 첫 도달 시 +50P (평생 1회)
    """
    # 음수·말도 안 되는 값 차단 (정직성)
    def _clip(v: int) -> int:
        try:
            return max(0, min(999, int(v)))
        except (TypeError, ValueError):
            return 0

    title_key = payload.title_key if payload.title_key in _FS_VALID_TITLE_KEYS else None
    title_name = (payload.title_name or "")[:80] if title_key else None

    run = StudentGameFutureStackRun(
        user_id=student.id,
        score_ai=_clip(payload.score_ai),
        score_cash=_clip(payload.score_cash),
        score_stack=_clip(payload.score_stack),
        score_impact=_clip(payload.score_impact),
        title_key=title_key,
        title_name=title_name,
        duration_sec=payload.duration_sec,
        accuracy=payload.accuracy,
        max_combo=payload.max_combo,
    )
    db.add(run)
    db.flush()

    awarded = 0
    new_title_discovered = False
    master_first_time = False

    # 완주 P (일 5회)
    awarded += award_point(
        db, student.id, "fs_run",
        note=f"FUTURE STACK 완주 · {title_name or '도전 시작'}",
    )

    # 새 칭호 발견 — 학생의 과거 run 중 같은 title_key가 있었는지 확인
    if title_key:
        prior = db.execute(
            select(StudentGameFutureStackRun.id).where(
                StudentGameFutureStackRun.user_id == student.id,
                StudentGameFutureStackRun.title_key == title_key,
                StudentGameFutureStackRun.id != run.id,
            ).limit(1)
        ).first()
        if prior is None:
            # 이 학생에게는 새 칭호
            new_title_discovered = True
            awarded += award_point(
                db, student.id, "fs_new_title",
                note=f"새 칭호 발견: {title_name}",
            )
            if title_key == "master":
                master_first_time = True
                awarded += award_point(
                    db, student.id, "fs_master",
                    note="👑 마스터 파운더 첫 도달",
                )

    db.commit()
    return FutureStackRunResponse(
        run_id=run.id,
        awarded_p=awarded,
        new_title_discovered=new_title_discovered,
        master_first_time=master_first_time,
    )
