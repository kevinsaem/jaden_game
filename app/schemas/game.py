"""게임 관련 Pydantic 스키마."""
from __future__ import annotations

from datetime import date, datetime
from typing import Literal, Optional

from pydantic import BaseModel, Field, field_validator


# ── 캐릭터 선택 ───────────────────────────────────────────

class CharacterPickRequest(BaseModel):
    character_id: int = Field(..., ge=1, le=9, description="1~9 (MINA=1 ... MOMO=9)")
    starter_skin: Optional[str] = Field(None, max_length=40)


class GameProfileResponse(BaseModel):
    user_id: int
    character_id: int
    starter_skin: Optional[str] = None
    onboarded_at: datetime
    last_played_at: Optional[datetime] = None


# ── 로비 데이터 (다음 응답에서 확장) ─────────────────────────

class TodaySession(BaseModel):
    """오늘 수업 한 건 (class_sessions 1행). 없으면 LobbyData.today_session=None."""
    session_id: int
    start_time: str             # "HH:MM"
    end_time: str               # "HH:MM"
    status: str                 # scheduled | completed | makeup | pre_absent | absent
    is_active: bool             # True면 미션 만들기 CTA 활성


class TodaySessionSlot(BaseModel):
    """오늘 수업 한 회차. 하루 N회 수업 대응 — 회차별 미션 만들기 진입에 사용."""
    session_id: int
    start_time: str             # "HH:MM"
    end_time: str               # "HH:MM"
    status: str
    is_active: bool             # True면 진입 가능
    has_mission: bool = False   # 이 회차에 이미 미션 등록 완료했나
    has_report: bool = False    # 이 회차 모든 미션에 본문 작성 완료했나


# ── 게임 종료 시 일괄 저장 (Q3/Q4/Q5 통합) ────────────────

class MissionStats(BaseModel):
    """MISSION DOGFIGHT 세션 통계 (Q4=b)."""
    total_shots: int = Field(0, ge=0)
    hits: int = Field(0, ge=0)
    max_combo: int = Field(0, ge=0)
    duration_sec: int = Field(0, ge=0)


class MissionTodayRequest(BaseModel):
    """게임 종료 → 등록한 미션 + 통계 일괄 저장."""
    mission_refs: list[str] = Field(default_factory=list, max_length=30,
                                     description="['activity:py-basic','textbook:155',...]")
    minutes_map: dict[str, int] = Field(default_factory=dict,
                                         description="ref → minutes (선택)")
    mode: str = Field("regular", pattern="^(regular|free)$")
    stats: Optional[MissionStats] = None
    # 하루 N회 수업 — 어느 회차에 등록할지. 미지정 시 가장 이른 활성 회차로 폴백 (기존 동작)
    session_id: Optional[int] = Field(default=None, ge=1)

    @field_validator("mission_refs")
    @classmethod
    def _sanitize_refs(cls, v: list[str]) -> list[str]:
        # 길이·형식 검증 + 중복 제거 (순서 보존)
        seen: set[str] = set()
        out: list[str] = []
        for ref in v:
            if not isinstance(ref, str):
                continue
            if not (1 < len(ref) <= 80) or ":" not in ref:
                continue
            if ref in seen:
                continue
            seen.add(ref)
            out.append(ref)
        return out

    @field_validator("minutes_map")
    @classmethod
    def _sanitize_minutes(cls, v: dict[str, int]) -> dict[str, int]:
        # 키 길이·값 범위(1~600) 검증. 잘못된 항목은 silently drop.
        out: dict[str, int] = {}
        for k, n in (v or {}).items():
            if not isinstance(k, str) or not (1 < len(k) <= 80):
                continue
            try:
                m = int(n)
            except (TypeError, ValueError):
                continue
            if 1 <= m <= 600:
                out[k] = m
        return out


class MissionTodayResponse(BaseModel):
    saved: int
    today_session_id: Optional[int] = None
    stats_id: Optional[int] = None
    mode: str


# ── REPORT DOGFIGHT — 오늘 리포트 (Q-Report) ────────────────

class ReportMission(BaseModel):
    """오늘 등록한 미션 한 건 (리포트 게임에서 키워드 추출 원본)."""
    ref: str             # activity:py-basic 등
    name: str            # 미션 표시 이름
    cat: str             # c-code / c-textbook / ...
    minutes: Optional[int] = None
    url: Optional[str] = None   # plaza 작품의 external_url 같은 외부 링크 (있을 때만)


class ReportItem(BaseModel):
    """미션별 리포트 1개 (기존 작성본 있으면 함께 반환)."""
    mission_ref: str
    mission_name: Optional[str] = None
    mission_cat: Optional[str] = None
    shot_words: list[str] = []
    ai_draft: Optional[str] = None
    body: Optional[str] = None
    image_urls: list[str] = []        # 첨부 이미지 (/uploads/report-images/...)
    ai_calls: int = 0
    ai_calls_remaining: int = 3
    seq: int = 0


class ReportTodayData(BaseModel):
    can_play: bool
    reason: Optional[str] = None
    report_date: str              # YYYY-MM-DD
    missions: list[ReportMission] = []   # 오늘 등록 미션 (순서대로)
    items: list[ReportItem] = []         # 미션별 작성본
    reward_claimed: bool = False
    # 실제 수업 시작·종료 시각 (학생 그날 활동 추적) — UTC ISO 문자열
    actual_start_at: Optional[str] = None
    actual_end_at: Optional[str] = None


class AiDraftRequest(BaseModel):
    mission_ref: str               # 어떤 미션의 초안인지
    shot_words: list[str] = Field(default_factory=list, max_length=30)


class AiDraftResponse(BaseModel):
    ok: bool = True
    draft: str
    is_stub: bool = False
    mission_ref: str
    regen_left: int = 0


class ReportSubmitRequest(BaseModel):
    """미션 1건의 리포트 저장 (item 단위)."""
    mission_ref: str
    shot_words: list[str] = Field(default_factory=list, max_length=30)
    ai_draft: Optional[str] = None
    body: str
    image_urls: list[str] = Field(default_factory=list, max_length=3)  # 미션당 최대 3장
    seq: int = 0
    session_id: Optional[int] = None   # 회차 지정 (하루 N회 수업 분리용)


# ── 리포트 추천단어 (PC main-report.js와 동일 정책, 백엔드 단일 소스) ──

class SuggestWordsRequest(BaseModel):
    mission_refs: list[str] = Field(default_factory=list, max_length=20)


class MissionSuggestWords(BaseModel):
    mission_ref: str
    keyword: list[str] = []     # 미션 키워드 (이름 토큰 + 토픽 + 카테고리)
    emotion: list[str] = []     # 감정 (학년별 시드)
    activity: list[str] = []    # 활동·태도 (학년별 시드)


class SuggestWordsResponse(BaseModel):
    items: list[MissionSuggestWords] = []
    labels: dict[str, str] = {}   # keyword/emotion/activity → 한글 라벨


class NoticeBrief(BaseModel):
    """로비 공지 목록 1줄 — 클릭하면 상세 API 호출."""
    id: int
    title: str
    notice_type: Optional[str] = None
    created_at: Optional[datetime] = None


class NoticeDetail(BaseModel):
    """공지 상세 모달용."""
    id: int
    title: str
    content: Optional[str] = None
    notice_type: Optional[str] = None
    created_at: Optional[datetime] = None
    view_count: int = 0  # 본인 조회 횟수 (이 학생이 몇 번 봤는지)


class PointTierInfo(BaseModel):
    """누적 P 기반 티어 — 로비 AGENT 카드에 노출."""
    key: str            # seed | bronze | silver | gold | platinum | diamond
    label: str          # "🥉 BRONZE"
    name_ko: str        # "브론즈"
    min_p: int          # 이 티어 진입 임계치
    next_key: Optional[str] = None
    next_label: Optional[str] = None
    next_min_p: Optional[int] = None
    to_next: int = 0    # 다음 티어까지 남은 P


class EquippedSkinInfo(BaseModel):
    """현재 장착 중인 스킨 — 로비 3D 캐릭터 오라 색 적용용."""
    code: str
    title: str
    color_hex: str
    skin_target: str    # 'all' | 'nova' | ... — 어떤 캐릭터 대상 스킨인지


class LobbyData(BaseModel):
    user_name: str
    nickname: Optional[str]
    grade: Optional[str]
    character_id: Optional[int]
    balance_p: int = 0
    balance_c: int = 0
    balance_w: int = 0
    lifetime_p: int = 0        # 평생 번 P (양수 적립 누적) — 티어 산정 기준
    # ── 게이미피케이션 (Phase 3) ─────────────────────
    today_p: int = 0           # 오늘 적립한 양수 P 합계
    streak_days: int = 0       # 연속 daily_login 일수 (오늘 포함)
    tier: Optional[PointTierInfo] = None
    equipped_skin: Optional[EquippedSkinInfo] = None   # 장착 스킨 (없으면 None)
    daily_goal_p: int = 50     # 오늘의 목표 P (진행바 분모)
    # ── 수업 분 결정 (사장님 정책 2026-06-25) ──
    # career=150, hobby=90, 폴백은 학년 기준
    class_minutes: int = 90
    class_type: Optional[str] = None     # 'career' | 'hobby' | None
    unread_notifications: int = 0     # 학생 개인 알림함 안읽음 수 (홈 배지용)
    notices: list[NoticeBrief] = []   # 클릭 시 /api/game/notices/{id} 로 상세 fetch
    today_session: Optional[TodaySession] = None      # 호환성: 첫 회차
    today_sessions: list[TodaySessionSlot] = []       # 오늘 모든 회차 (1개 이상)
    free_practice_allowed: bool = False  # Q5=a: 수업 없는 날 OR 수업 종료 후
    # 상태 종합 (사장님 U.2 — 로비 CTA 상태 머신)
    has_mission_today: bool = False    # 오늘 정규 미션 등록했나
    has_report_today: bool = False     # 오늘 리포트 모두 작성됐나
    session_ended: bool = False        # 오늘 수업 종료 시각 지났나


# ── 메이커 광장 (MAKER PLAZA) ────────────────────────────

class PlazaItem(BaseModel):
    id: int
    title: str
    category: str               # game | web | app | code
    author_name: str            # nickname 우선, 없으면 name (학원 신뢰 환경)
    author_grade: Optional[str] = None
    # 학년대 영문 코드 (사장님 결정): elem | mid | high | adult | None
    author_grade_band: Optional[str] = None
    # 학생 캐릭터 1~9. 없으면 None (캐릭터 미선택 학생)
    author_character_id: Optional[int] = None
    description: str
    stack: Optional[str] = None       # 사용 기술 (예: "Python", "Vue · FastAPI")
    days_ago: Optional[int] = None    # 며칠 전 게재됐나 (approved_at 기준)
    likes: int = 0
    views: int = 0
    is_hot: bool = False              # 최근 7일 좋아요 ≥ 5
    is_new: bool = False              # approved_at 14일 이내
    is_top: bool = False              # 전체 likes 상위 3
    is_liked_by_me: bool = False      # 로그인 학생이 이미 ♡ 눌렀나
    is_mine: bool = False              # 본인 작품이면 true (프런트가 ♡ 숨김)
    url: Optional[str] = None         # external_url (체험 링크)
    thumbnail_url: Optional[str] = None


class PlazaResponse(BaseModel):
    items: list[PlazaItem]


class PlazaItemDetail(PlazaItem):
    """상세 모달용 — description 풀버전 + 신고 카운트."""
    # description은 이미 부모에 있음 — 상세에서는 더 긴 본문(원문)이 들어감
    reports_count: int = 0   # open 상태 신고 누적 (관리자·본인만 의미 있음)


class LikeToggleResponse(BaseModel):
    liked: bool
    likes_count: int


# ── 작품 피드백 (수강생 상호 피드백) ─────────────────────

class WorkFeedbackCreateRequest(BaseModel):
    kind: Literal["praise", "bug", "idea"]
    body: str = Field(..., min_length=2, max_length=300)


class WorkFeedbackItem(BaseModel):
    id: int
    kind: str                       # praise | bug | idea
    body: str
    author_name: str                # 닉네임 우선, 없으면 실명
    is_mine: bool = False           # 내가 쓴 피드백 (삭제 버튼 노출용)
    reply: Optional[str] = None     # 작품 주인이 단 답글
    awarded_p: int = 0              # 작성 직후 응답에서만 의미 (지급된 P, 한도 초과면 0)
    created_at: datetime


class ReactionKindState(BaseModel):
    kind: str                       # cool | wow | help
    count: int = 0
    mine: bool = False              # 로그인 학생이 이미 눌렀나


class WorkFeedbackListResponse(BaseModel):
    items: list[WorkFeedbackItem]
    total_count: int = 0
    is_owner: bool = False          # 뷰어가 이 작품 주인 (답글 버튼 노출용)
    reactions: list[ReactionKindState] = []   # 빠른 반응 요약


class WorkReactionResponse(BaseModel):
    reactions: list[ReactionKindState]
    mine_on: bool = False           # 방금 토글 후 내 상태
    awarded_p: int = 0


class FeedbackReplyRequest(BaseModel):
    body: str = Field(..., min_length=1, max_length=200)


# ── 학생 개인 알림함 ──────────────────────────────────────

class NotificationItem(BaseModel):
    id: int
    kind: str                     # plaza_featured | plaza_rank_up | plaza_best
    title: str
    body: Optional[str] = None
    link_url: Optional[str] = None
    is_read: bool = False
    created_at: datetime


class NotificationsResponse(BaseModel):
    items: list[NotificationItem]
    unread_count: int = 0


class MarkReadResponse(BaseModel):
    unread_count: int = 0


class ViewResponse(BaseModel):
    view_count: int   # 작품 전체 누적 (work.view_count)


class VisitResponse(BaseModel):
    visit_count: int  # 외부 URL 클릭 누적 (work.visit_count)


# 신고 사유 코드 5종 (사장님 확정)
ReportReasonCode = Literal[
    "inappropriate", "copycat", "broken_link", "external_changed", "other",
]


class ReportRequest(BaseModel):
    reason_code: ReportReasonCode
    reason_text: Optional[str] = Field(None, max_length=200)


class ReportResponse(BaseModel):
    ok: bool = True


# ── 교재 (booking/admin 공유 테이블 textbooks) ─────────────

class TextbookPlaceholder(BaseModel):
    first: str          # 제목 첫 글자
    color: str          # hex 배경색 (booking 관리자 화면과 동일)


class TextbookItem(BaseModel):
    id: int
    title: str
    summary: Optional[str] = None
    thumbnail_url: Optional[str] = None
    placeholder: Optional[TextbookPlaceholder] = None  # thumbnail_url 없을 때만
    online_url: Optional[str] = None
    level: Optional[str] = None                # basic | intermediate | advanced
    target_age: Optional[str] = None

    # 미션 만들기 게임용 추천값 (level 기반)
    suggested_minutes: int = 25
    suggested_difficulty: int = 1              # ★(1~3)
    suggested_reward: int = 25


class TextbookListResponse(BaseModel):
    items: list[TextbookItem]
    count: int


# ── REPORT CUSTOM WORDS — 학생이 직접 추가한 단어 (재사용) ────────
class ReportCustomWordItem(BaseModel):
    id: int
    kind: str   # emotion | situation | keyword
    word: str


class ReportCustomWordsResponse(BaseModel):
    items: list[ReportCustomWordItem] = []


class ReportCustomWordAddRequest(BaseModel):
    kind: str   # emotion | situation | keyword
    word: str   # 1~40자
