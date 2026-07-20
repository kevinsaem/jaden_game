"""연구노트 (Research Notes) 라우터 — "나의 연구실" 노트 영역.

연구노트 1개 = class_sessions 1개 묶음.
  · 그 세션의 미션 로그(student_game_mission_log) 여러 건
  · 그 세션의 리포트 1건 + 미션별 항목들

엔드포인트
  GET /recent                       — 가장 최근 세션 노트 1회분 (없으면 note=null)
  GET /by-session/{session_id}      — 특정 세션 노트 1회분 (본인만)
  GET /neighbors/{session_id}       — 직전·다음 회차 session_id
  GET /list                         — 본인의 모든 노트 (수강권별 그룹화)
"""
from __future__ import annotations

from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import text
from sqlalchemy.orm import Session

from app.core.db import get_db
from app.core.dependencies import get_current_student
from app.models.user import User
from app.schemas.research_note import (
    MissionLogRow,
    NeighborInfo,
    NeighborsResponse,
    NoteListGroup,
    NoteListItem,
    NoteListResponse,
    ReportItemRow,
    ReportRow,
    ResearchNoteDetail,
    ResearchNoteRecentResponse,
)


router = APIRouter()


# ── 내부 헬퍼 ─────────────────────────────────────────────

def _fmt_time(t) -> Optional[str]:
    """time/timedelta/str 어떤 형태든 'HH:MM' 5자리 문자열로."""
    if t is None:
        return None
    s = str(t)
    return s[:5] if len(s) >= 5 else s


def _load_session_row(db: Session, session_id: int, student_id: int):
    """본인 세션 1행 + 멘토 이름. 없거나 남의 세션이면 None."""
    row = db.execute(
        text(
            """
            SELECT cs.id              AS session_id,
                   cs.student_id      AS student_id,
                   cs.enrollment_id   AS enrollment_id,
                   cs.mentor_id       AS mentor_id,
                   cs.session_date    AS session_date,
                   cs.start_time      AS start_time,
                   cs.end_time        AS end_time,
                   cs.status          AS status,
                   cs.session_number  AS session_number,
                   cs.mentor_feedback AS mentor_feedback,
                   u.name             AS mentor_name
            FROM class_sessions cs
            LEFT JOIN users u ON u.id = cs.mentor_id
            WHERE cs.id = :sid
              AND cs.student_id = :uid
              AND cs.deleted_at IS NULL
            """
        ),
        {"sid": session_id, "uid": student_id},
    ).fetchone()
    return row


# mission_kind 사람 라벨
_MISSION_KIND_LABEL = {
    "typing": "타자 연습",
    "review": "개념 복습",
    "quiz": "미니 퀴즈",
    "autotyping": "자동 타자",
    "autoreview": "자동 복습",
    "free": "자유 연습",
}
# mission_ref 라벨 (auto kind 등)
_MISSION_AUTO_REF_LABEL = {
    "research-note": "연구노트 작성",
    "free-practice": "자유 연습",
}


def _load_missions(db: Session, student_id: int, session_id: int) -> list[MissionLogRow]:
    rows = db.execute(
        text(
            """
            SELECT mission_kind, mission_ref, minutes, created_at
            FROM student_game_mission_log
            WHERE user_id = :uid AND session_id = :sid
            ORDER BY created_at ASC, id ASC
            """
        ),
        {"uid": student_id, "sid": session_id},
    ).fetchall()
    if not rows:
        return []

    def _ref_int(ref: str | None) -> int | None:
        """`textbook:33` 또는 `33` → 33 (실패 시 None)."""
        if not ref:
            return None
        tail = ref.split(":", 1)[1] if ":" in ref else ref
        try:
            return int(tail)
        except (TypeError, ValueError):
            return None

    def _ref_tail(ref: str | None) -> str:
        """`auto:research-note` → `research-note`."""
        if not ref:
            return ""
        return ref.split(":", 1)[1] if ":" in ref else ref

    # textbook mission_ref들 → titles 한 번에 조회
    tb_ids: set[int] = set()
    for r in rows:
        if r.mission_kind == "textbook":
            tid = _ref_int(r.mission_ref)
            if tid is not None:
                tb_ids.add(tid)
    tb_title_map: dict[int, str] = {}
    if tb_ids:
        tb_rows = db.execute(
            text("SELECT id, title FROM textbooks WHERE id = ANY(:ids)"),
            {"ids": list(tb_ids)},
        ).fetchall()
        tb_title_map = {r.id: r.title for r in tb_rows}

    # plaza 작품 id 모음 → title 일괄 조회 (메이커 광장 작품 미션의 실제 이름)
    pl_ids: set[int] = set()
    for r in rows:
        if r.mission_kind == "plaza":
            pid = _ref_int(r.mission_ref)
            if pid is not None:
                pl_ids.add(pid)
    pl_title_map: dict[int, str] = {}
    if pl_ids:
        pl_rows = db.execute(
            text("SELECT id, title FROM student_game_work_submission WHERE id = ANY(:ids)"),
            {"ids": list(pl_ids)},
        ).fetchall()
        pl_title_map = {r.id: r.title for r in pl_rows}

    # 같은 세션의 report_item 매칭 (mission_ref 기준)
    item_rows = db.execute(
        text(
            """
            SELECT i.mission_ref, i.mission_name, i.body, i.ai_draft, i.shot_words
            FROM student_game_mission_report_item i
            JOIN student_game_mission_report r ON r.id = i.report_id
            WHERE r.user_id = :uid AND r.session_id = :sid
            ORDER BY i.seq ASC, i.id ASC
            """
        ),
        {"uid": student_id, "sid": session_id},
    ).fetchall()
    item_by_ref: dict[str, dict] = {}
    for ir in item_rows:
        if ir.mission_ref and ir.mission_ref not in item_by_ref:
            item_by_ref[str(ir.mission_ref)] = {
                "name": ir.mission_name,
                "body": ir.body,
                "ai_draft": ir.ai_draft,
                "shot_words": list(ir.shot_words or []),
            }

    out: list[MissionLogRow] = []
    for r in rows:
        kind = r.mission_kind or ""
        ref = str(r.mission_ref or "")
        # 같은 mission_ref가 mission_log에 여러 번 있어도(같은 미션 반복 수행)
        # 매칭되는 report_item 본문은 똑같이 보여줘야 함 — used_refs 제거 (2026-06-10 수정)
        item = item_by_ref.get(ref)
        # 미션 이름 결정:
        # - textbook/plaza는 DB title 우선 (작품·교재 이름은 admin이 바꿀 수 있으니 항상 최신값)
        # - auto는 라벨 매핑
        # - 그 외 (활동 등)는 report_item에 저장된 이름 사용
        if kind == "textbook":
            tid = _ref_int(ref)
            mission_name = tb_title_map.get(tid) if tid is not None else None
            if not mission_name and item and item.get("name"):
                mission_name = item["name"]
        elif kind == "plaza":
            pid = _ref_int(ref)
            mission_name = pl_title_map.get(pid) if pid is not None else None
            if not mission_name:
                mission_name = (item and item.get("name")) or (f"광장 작품 #{pid}" if pid else "광장 작품")
        elif kind == "auto":
            tail = _ref_tail(ref)
            mission_name = _MISSION_AUTO_REF_LABEL.get(tail, tail or "자동 미션")
        elif item and item.get("name") and not str(item["name"]).startswith(("textbook:", "auto:", "plaza:")):
            mission_name = item["name"]
        else:
            mission_name = _MISSION_KIND_LABEL.get(kind, kind or None)

        out.append(MissionLogRow(
            mission_kind=kind,
            mission_ref=ref,
            mission_name=mission_name,
            minutes=r.minutes,
            created_at=r.created_at,
            report_body=(item or {}).get("body") if item else None,
            report_ai_draft=(item or {}).get("ai_draft") if item else None,
            report_shot_words=(item or {}).get("shot_words", []) if item else [],
        ))
    return out


def _load_report(db: Session, student_id: int, session_id: int) -> Optional[ReportRow]:
    rep = db.execute(
        text(
            """
            SELECT id, body, shot_words, ai_draft, reward_claimed, updated_at
            FROM student_game_mission_report
            WHERE user_id = :uid AND session_id = :sid
            ORDER BY id DESC
            LIMIT 1
            """
        ),
        {"uid": student_id, "sid": session_id},
    ).fetchone()
    if rep is None:
        return None

    items_rows = db.execute(
        text(
            """
            SELECT mission_ref, mission_name, mission_cat,
                   shot_words, body, ai_draft, seq
            FROM student_game_mission_report_item
            WHERE report_id = :rid
            ORDER BY seq ASC, id ASC
            """
        ),
        {"rid": rep.id},
    ).fetchall()

    items = [
        ReportItemRow(
            mission_ref=r.mission_ref,
            mission_name=r.mission_name,
            mission_cat=r.mission_cat,
            shot_words=list(r.shot_words or []),
            body=r.body,
            ai_draft=r.ai_draft,
            seq=r.seq,
        )
        for r in items_rows
    ]

    return ReportRow(
        id=rep.id,
        body=rep.body,
        shot_words=list(rep.shot_words or []),
        ai_draft=rep.ai_draft,
        reward_claimed=bool(rep.reward_claimed),
        updated_at=rep.updated_at,
        items=items,
    )


def _build_detail(db: Session, student_id: int, session_row) -> ResearchNoteDetail:
    """세션 row 1개를 받아 ResearchNoteDetail 조립."""
    missions = _load_missions(db, student_id, session_row.session_id)
    report = _load_report(db, student_id, session_row.session_id)
    return ResearchNoteDetail(
        session_id=session_row.session_id,
        session_date=session_row.session_date,
        session_number=session_row.session_number,
        start_time=_fmt_time(session_row.start_time),
        end_time=_fmt_time(session_row.end_time),
        mentor_name=session_row.mentor_name,
        enrollment_id=session_row.enrollment_id,
        status=session_row.status or "",
        mentor_feedback=session_row.mentor_feedback,
        missions=missions,
        report=report,
    )


# ── GET /recent ───────────────────────────────────────────

@router.get("/recent", response_model=ResearchNoteRecentResponse)
def get_recent_note(
    db: Session = Depends(get_db),
    student: User = Depends(get_current_student),
) -> ResearchNoteRecentResponse:
    """가장 최근 *오늘 이전* 세션의 노트 1회분. 노트(세션) 자체가 없으면 note=null.
    2026-06-10: 오늘 세션 제외 — 오늘 미션·리포트는 로비/리포트 화면에서.
    """
    row = db.execute(
        text(
            """
            SELECT cs.id              AS session_id,
                   cs.enrollment_id   AS enrollment_id,
                   cs.mentor_id       AS mentor_id,
                   cs.session_date    AS session_date,
                   cs.start_time      AS start_time,
                   cs.end_time        AS end_time,
                   cs.status          AS status,
                   cs.session_number  AS session_number,
                   cs.mentor_feedback AS mentor_feedback,
                   u.name             AS mentor_name
            FROM class_sessions cs
            LEFT JOIN users u ON u.id = cs.mentor_id
            WHERE cs.student_id = :uid
              AND cs.deleted_at IS NULL
              AND cs.session_date <= CURRENT_DATE
            ORDER BY cs.session_date DESC,
                     cs.start_time DESC NULLS LAST,
                     cs.id DESC
            LIMIT 1
            """
        ),
        {"uid": student.id},
    ).fetchone()

    if row is None:
        return ResearchNoteRecentResponse(note=None)

    return ResearchNoteRecentResponse(note=_build_detail(db, student.id, row))


# ── GET /by-session/{session_id} ──────────────────────────

@router.get("/by-session/{session_id}", response_model=ResearchNoteDetail)
def get_note_by_session(
    session_id: int,
    db: Session = Depends(get_db),
    student: User = Depends(get_current_student),
) -> ResearchNoteDetail:
    """특정 세션의 노트. 본인 세션 아니면 404."""
    row = _load_session_row(db, session_id, student.id)
    if row is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="해당 회차 노트를 찾을 수 없어요",
        )
    return _build_detail(db, student.id, row)


# ── GET /neighbors/{session_id} ───────────────────────────

@router.get("/neighbors/{session_id}", response_model=NeighborsResponse)
def get_neighbors(
    session_id: int,
    db: Session = Depends(get_db),
    student: User = Depends(get_current_student),
) -> NeighborsResponse:
    """같은 학생의 직전·다음 회차.

    정렬 기준: session_date ASC, start_time ASC NULLS FIRST, id ASC.
    기준 세션은 본인 세션이어야 함 — 아니면 404.
    """
    base = db.execute(
        text(
            """
            SELECT session_date, start_time, id
            FROM class_sessions
            WHERE id = :sid
              AND student_id = :uid
              AND deleted_at IS NULL
            """
        ),
        {"sid": session_id, "uid": student.id},
    ).fetchone()

    if base is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="해당 회차를 찾을 수 없어요",
        )

    # NULL-safe 비교를 위해 COALESCE로 start_time을 '00:00:00'으로 대체.
    # (NULL일 때 정렬 우선이라는 의미: 동일 날짜 + 시간 NULL이면 가장 이른 것으로 취급)
    common_params = {
        "uid": student.id,
        "sid": session_id,
        "d": base.session_date,
        "t": base.start_time,
    }

    # NOTE: prod에서 class_sessions.start_time은 VARCHAR ('HH:MM' 문자열).
    # text 비교가 시간 순서와 일치하므로 text 캐스팅으로 통일. NULL은 빈 문자로 폴백.
    prev_row = db.execute(
        text(
            """
            SELECT id, session_date, session_number
            FROM class_sessions
            WHERE student_id = :uid
              AND deleted_at IS NULL
              AND session_date <= CURRENT_DATE
              AND id <> :sid
              AND (
                session_date < :d
                OR (session_date = :d
                    AND COALESCE(start_time::text, '')
                          < COALESCE(CAST(:t AS text), ''))
                OR (session_date = :d
                    AND COALESCE(start_time::text, '')
                          = COALESCE(CAST(:t AS text), '')
                    AND id < :sid)
              )
            ORDER BY session_date DESC,
                     COALESCE(start_time::text, '') DESC,
                     id DESC
            LIMIT 1
            """
        ),
        common_params,
    ).fetchone()

    next_row = db.execute(
        text(
            """
            SELECT id, session_date, session_number
            FROM class_sessions
            WHERE student_id = :uid
              AND deleted_at IS NULL
              AND session_date <= CURRENT_DATE
              AND id <> :sid
              AND (
                session_date > :d
                OR (session_date = :d
                    AND COALESCE(start_time::text, '')
                          > COALESCE(CAST(:t AS text), ''))
                OR (session_date = :d
                    AND COALESCE(start_time::text, '')
                          = COALESCE(CAST(:t AS text), '')
                    AND id > :sid)
              )
            ORDER BY session_date ASC,
                     COALESCE(start_time::text, '') ASC,
                     id ASC
            LIMIT 1
            """
        ),
        common_params,
    ).fetchone()

    prev_info = (
        NeighborInfo(
            session_id=prev_row.id,
            session_date=prev_row.session_date,
            session_number=prev_row.session_number,
        )
        if prev_row
        else None
    )
    next_info = (
        NeighborInfo(
            session_id=next_row.id,
            session_date=next_row.session_date,
            session_number=next_row.session_number,
        )
        if next_row
        else None
    )

    return NeighborsResponse(prev=prev_info, next=next_info)


# ── GET /list ─────────────────────────────────────────────

def _make_excerpt(body: Optional[str], limit: int = 60) -> Optional[str]:
    if not body:
        return None
    t = body.strip().replace("\n", " ")
    if len(t) <= limit:
        return t
    return t[:limit] + "…"


@router.get("/list", response_model=NoteListResponse)
def list_notes(
    db: Session = Depends(get_db),
    student: User = Depends(get_current_student),
) -> NoteListResponse:
    """본인 모든 노트(세션) 목록 — 수강권별 그룹화.

    - 그룹 정렬: end_date DESC NULLS LAST
    - 그룹 안 세션 정렬: session_date DESC
    - 삭제 세션 제외
    - report.body 60자 미리보기, mission_count 포함
    - 미션·리포트 모두 없는 회차도 목록에 포함
    """
    sid = student.id

    # 1) 세션 + 멘토 이름 + 미션 카운트 + 리포트 본문 (전체)
    rows = db.execute(
        text(
            """
            SELECT cs.id              AS session_id,
                   cs.enrollment_id   AS enrollment_id,
                   cs.session_date    AS session_date,
                   cs.start_time      AS start_time,
                   cs.session_number  AS session_number,
                   u.name             AS mentor_name,
                   COALESCE(ml.cnt, 0) AS mission_count,
                   rep.body           AS report_body,
                   rep.id             AS report_id
            FROM class_sessions cs
            LEFT JOIN users u ON u.id = cs.mentor_id
            LEFT JOIN (
                SELECT session_id, COUNT(*) AS cnt
                FROM student_game_mission_log
                WHERE user_id = :uid AND session_id IS NOT NULL
                GROUP BY session_id
            ) ml ON ml.session_id = cs.id
            LEFT JOIN LATERAL (
                SELECT id, body
                FROM student_game_mission_report
                WHERE user_id = :uid AND session_id = cs.id
                ORDER BY id DESC
                LIMIT 1
            ) rep ON TRUE
            WHERE cs.student_id = :uid
              AND cs.deleted_at IS NULL
              AND cs.session_date <= CURRENT_DATE
            ORDER BY cs.session_date DESC,
                     cs.start_time DESC NULLS LAST,
                     cs.id DESC
            """
        ),
        {"uid": sid},
    ).fetchall()

    # 2) enrollments 메타 (start_date, end_date) — 한 번에 조회
    enr_ids = sorted({r.enrollment_id for r in rows if r.enrollment_id is not None})
    enr_meta: dict[int, tuple] = {}
    if enr_ids:
        enr_rows = db.execute(
            text(
                """
                SELECT id, start_date, end_date
                FROM enrollments
                WHERE id = ANY(:ids)
                """
            ),
            {"ids": enr_ids},
        ).fetchall()
        for er in enr_rows:
            enr_meta[er.id] = (er.start_date, er.end_date)

    # 3) 그룹별 total/completed 카운트 — 삭제 세션 제외
    #    학생이 그 enrollment에 속한 모든 세션 기준
    totals: dict[Optional[int], tuple[int, int]] = {}
    cnt_rows = db.execute(
        text(
            """
            SELECT enrollment_id,
                   COUNT(*) AS total_count,
                   SUM(CASE WHEN status = 'completed' THEN 1 ELSE 0 END) AS completed_count
            FROM class_sessions
            WHERE student_id = :uid
              AND deleted_at IS NULL
              AND session_date <= CURRENT_DATE
            GROUP BY enrollment_id
            """
        ),
        {"uid": sid},
    ).fetchall()
    for cr in cnt_rows:
        totals[cr.enrollment_id] = (int(cr.total_count or 0), int(cr.completed_count or 0))

    # 4) 그룹 조립 — enrollment_id별 dict
    groups_by_id: dict[Optional[int], NoteListGroup] = {}

    def _get_group(eid: Optional[int]) -> NoteListGroup:
        if eid in groups_by_id:
            return groups_by_id[eid]
        start_date, end_date = (None, None)
        if eid is not None and eid in enr_meta:
            start_date, end_date = enr_meta[eid]
        total_count, completed_count = totals.get(eid, (0, 0))
        g = NoteListGroup(
            enrollment_id=eid,
            package_name=None,  # packages 매핑은 향후 작업
            start_date=start_date,
            end_date=end_date,
            total_count=total_count,
            completed_count=completed_count,
            items=[],
        )
        groups_by_id[eid] = g
        return g

    total_notes = 0
    for r in rows:
        item = NoteListItem(
            session_id=r.session_id,
            session_date=r.session_date,
            session_number=r.session_number,
            mentor_name=r.mentor_name,
            mission_count=int(r.mission_count or 0),
            has_report=r.report_id is not None,
            report_excerpt=_make_excerpt(r.report_body),
        )
        _get_group(r.enrollment_id).items.append(item)
        total_notes += 1

    # 5) 그룹 정렬: end_date DESC NULLS LAST, 그 다음 enrollment_id DESC
    def _group_sort_key(g: NoteListGroup):
        # NULLS LAST: end_date 없으면 정렬상 가장 뒤
        ed = g.end_date
        return (
            0 if ed is not None else 1,
            # date를 음수화 못하므로 toordinal 사용
            -(ed.toordinal()) if ed is not None else 0,
            -(g.enrollment_id or 0),
        )

    sorted_groups = sorted(groups_by_id.values(), key=_group_sort_key)

    return NoteListResponse(groups=sorted_groups, total_notes=total_notes)
