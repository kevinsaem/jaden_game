# SPEC 02 — 작품 출품 + 외부 연동 백엔드 명세

> 작성자: backend-dev 에이전트
> 작성일: 2026-06-09
> 대상: 케빈샘AI코딩학원 게임 사이트 (`kevinsaem_students_gameweb`)
> 관련 문서: `docs/05_메이커광장_화면정의.md`, `docs/03_게임형_수강생플랫폼_계획서.md`
>
> 이 문서는 **백엔드 명세 단독**이며, 프런트엔드(나의 연구실 UI · 메이커 광장 UI)와 SDK 클라이언트 구현 명세는 별도 문서(`SPEC_submission_01_frontend.md`, `SPEC_submission_03_sdk.md`)에서 다룬다.

---

## 0. 한 줄 요약

- 학생이 **자기 작품(외부 URL)**을 등록하면 → **멘토가 심사** → 승인되면 **메이커 광장**에 노출.
- 광장에서 작품을 방문하면 외부 작품 페이지의 **SDK가 케빈샘 서버에 활동시간을 보고** → **방문자에게 자동으로 포인트(P) 적립**.
- 새 테이블 5종은 모두 `student_game_*` / `game_*` 접두사. 기존 booking/admin 테이블은 건드리지 않는다.

---

## 섹션 1. 신규 테이블 스키마 (제안)

> **왜 필요한가:** 작품을 데이터로 관리하고, 누가 언제 얼마나 머물렀는지 정확히 기록해야 자동 포인트 적립이 가능하다. 5개 테이블이 각각 한 가지 일만 한다.

기존 룰 재확인:
- 접두사: `student_game_*` (학생 개인 자료) 또는 `game_*` (게임 사이트 전역 자료)
- FK는 `users.id` (공유 unified 테이블) 또는 새 테이블끼리만
- alembic version_table: `alembic_version_game`

### 1-1. `student_game_work_submission` — 작품 마스터

**왜:** 학생이 등록한 작품 1건이 1행. 상태 전이가 핵심.

| 컬럼 | 타입 | NOT NULL | 기본값 | 인덱스 | 비고 |
|---|---|---|---|---|---|
| id | BigInteger PK | Y | autoincrement | PK | |
| owner_user_id | Integer | Y | — | ix_sgws_owner | FK → users.id (CASCADE) |
| title | String(120) | Y | — | — | 작품 제목 |
| slug | String(60) | Y | — | uq_sgws_slug (UNIQUE) | URL-safe. 광장 상세 페이지 키 |
| description | Text | N | NULL | — | 마크다운 짧은 소개 |
| external_url | String(500) | Y | — | — | 외부 작품 페이지 (https 필수, 서버 검증) |
| thumbnail_path | String(300) | N | NULL | — | `/static/uploads/works/{id}/thumb.jpg` 등 상대 경로 |
| cover_preset | SmallInteger | N | NULL | — | 썸네일 미업로드 시 폴백 (1~9) |
| tags | ARRAY(String) | Y | `{}` | GIN ix_sgws_tags | `['python','arcade','2d']` |
| status | String(20) | Y | `'draft'` | ix_sgws_status | 상태 enum (아래) |
| visit_count | Integer | Y | 0 | — | 누적 방문 세션 수 (캐시) |
| total_active_sec | BigInteger | Y | 0 | — | 누적 인정 활동초 (캐시) |
| points_paid_out | Integer | Y | 0 | — | 작품이 누적 지급한 P 합계 (캐시) |
| submitted_at | DateTime(tz) | N | NULL | — | submit 시 기록 |
| reviewed_at | DateTime(tz) | N | NULL | — | approve/reject 시 |
| published_at | DateTime(tz) | N | NULL | ix_sgws_published | 광장 노출 시작 |
| retired_at | DateTime(tz) | N | NULL | — | 회수·내림 |
| created_at | DateTime(tz) | Y | now() | — | |
| updated_at | DateTime(tz) | Y | now() onupdate now() | — | |

**상태 enum:** `draft | submitted | under_review | approved | rejected | published | retired`

상태 전이 (역방향 허용 X, 단 `rejected → draft`는 학생 재편집 허용):
```
draft → submitted → under_review → approved → published → retired
                                 ↘ rejected → draft (학생 수정 후 재출품)
```

**제약:**
- `CHECK status IN (...)` — 위 enum
- `CHECK external_url LIKE 'https://%'` — DB 레벨 1차 방어
- `UNIQUE (slug)` — 광장 라우팅 키
- `CHECK char_length(title) BETWEEN 2 AND 120`

**인덱스 요약:**
- `ix_sgws_owner (owner_user_id)`
- `ix_sgws_status (status)`
- `ix_sgws_published (published_at DESC) WHERE status='published'` (partial index, 광장 쿼리 가속)
- `ix_sgws_tags (tags GIN)` — 태그 필터링

**[사장님 결정]** slug는 학생이 직접 입력? 자동 생성(title 기반)? — *제안: 자동 생성 + 중복 시 `-2`, `-3` suffix*

---

### 1-2. `student_game_work_review` — 심사 기록

**왜:** 누가 언제 왜 통과/반려시켰는지 감사 추적(audit trail). 1작품 N심사 가능(재출품 시 N+1번째 row).

| 컬럼 | 타입 | NOT NULL | 기본값 | 인덱스 | 비고 |
|---|---|---|---|---|---|
| id | BigInteger PK | Y | autoincrement | PK | |
| work_id | BigInteger | Y | — | ix_sgwr_work | FK → student_game_work_submission.id (CASCADE) |
| reviewer_user_id | Integer | Y | — | ix_sgwr_reviewer | FK → users.id |
| result | String(12) | Y | — | — | `approved` / `rejected` |
| comment | Text | N | NULL | — | 반려 사유, 칭찬 메모 등 |
| reviewed_at | DateTime(tz) | Y | now() | — | |

**제약:**
- `CHECK result IN ('approved','rejected')`

**인덱스:**
- `(work_id, reviewed_at DESC)` — 작품별 심사 이력 시간순

---

### 1-3. `student_game_work_client_credentials` — SDK 인증 키

**왜:** 외부 작품 페이지가 우리 서버에 보고할 때 "어느 작품인지", "허가된 도메인인지" 확인.

| 컬럼 | 타입 | NOT NULL | 기본값 | 인덱스 | 비고 |
|---|---|---|---|---|---|
| id | BigInteger PK | Y | autoincrement | PK | |
| work_id | BigInteger | Y | — | uq_sgwcc_work (UNIQUE) | FK → student_game_work_submission.id (CASCADE) |
| publishable_key | String(48) | Y | — | uq_sgwcc_pub (UNIQUE) | 공개 키. `pk_live_xxx...` 형식. SDK에 노출됨 |
| secret_hash | String(128) | Y | — | — | bcrypt(시크릿). 평문 저장 금지 |
| allowed_origins | ARRAY(String) | Y | `{}` | — | `['https://example.com']`. `*`는 허용 안 함 |
| rotated_at | DateTime(tz) | N | NULL | — | 마지막 회전 시각 |
| revoked_at | DateTime(tz) | N | NULL | ix_sgwcc_revoked | 비활성화 |
| created_at | DateTime(tz) | Y | now() | — | |

**제약:**
- `UNIQUE (work_id)` — 작품 1개당 키 1세트 (회전 시 같은 row update)
- `UNIQUE (publishable_key)`

**키 생성 규칙:**
- `publishable_key`: `pk_live_` + 32자 base32 (URL-safe)
- `secret`: 48자 random hex → bcrypt 해시만 DB 저장. **생성 시 1회만 평문 반환**

---

### 1-4. `game_work_visit_session` — 방문 세션 (활동시간 추적)

**왜:** 외부 작품 페이지에 학생이 들어가서 머무는 동안 SDK가 N초마다 heartbeat. 이 테이블 1행이 1세션.

| 컬럼 | 타입 | NOT NULL | 기본값 | 인덱스 | 비고 |
|---|---|---|---|---|---|
| id | BigInteger PK | Y | autoincrement | PK | |
| session_token | String(48) | Y | — | uq_gwvs_token (UNIQUE) | 클라이언트가 보유. 위조 방지 |
| work_id | BigInteger | Y | — | ix_gwvs_work | FK → student_game_work_submission.id |
| visitor_user_id | Integer | N | NULL | ix_gwvs_visitor | FK → users.id. NULL=비로그인 방문 (포인트 적립 X) |
| started_at | DateTime(tz) | Y | now() | ix_gwvs_started | |
| last_heartbeat_at | DateTime(tz) | Y | now() | ix_gwvs_hb | 마지막 활성 시그널 |
| ended_at | DateTime(tz) | N | NULL | — | beacon 또는 자동 정산 시 기록 |
| active_sec | Integer | Y | 0 | — | 인정 활동초 (heartbeat 누적, idle 제외) |
| client_ip | String(45) | N | NULL | — | IPv6 길이 |
| user_agent | String(255) | N | NULL | — | |
| referrer | String(500) | N | NULL | — | 광장 페이지에서 왔는지 확인용 |
| origin | String(200) | N | NULL | — | 요청 Origin 헤더 (allowed_origins 검증 결과) |
| settled_at | DateTime(tz) | N | NULL | ix_gwvs_settled | 포인트 정산 완료 시각. NULL=미정산 |
| close_reason | String(20) | N | NULL | — | `beacon` / `idle_timeout` / `manual` / `expired` |

**제약:**
- `CHECK active_sec >= 0`
- `CHECK close_reason IN ('beacon','idle_timeout','manual','expired') OR close_reason IS NULL`

**인덱스 요약:**
- `(visitor_user_id, started_at DESC)` — 학생 본인 활동 내역
- `(work_id, started_at DESC)` — 작품 통계
- partial: `ix_gwvs_unsettled (ended_at, settled_at) WHERE settled_at IS NULL` — 정산 워커 큐 스캔

---

### 1-5. `game_work_visit_point_log` — 방문 → 포인트 적립 이벤트

**왜:** "이 세션은 정산해서 N P를 줬다"는 **유일한** 기록. 중복 적립 절대 방지.

| 컬럼 | 타입 | NOT NULL | 기본값 | 인덱스 | 비고 |
|---|---|---|---|---|---|
| id | BigInteger PK | Y | autoincrement | PK | |
| visit_session_id | BigInteger | Y | — | uq_gwvpl_session (UNIQUE) | FK → game_work_visit_session.id (CASCADE) |
| visitor_user_id | Integer | Y | — | ix_gwvpl_visitor_day | FK → users.id |
| work_id | BigInteger | Y | — | ix_gwvpl_work_day | FK → student_game_work_submission.id |
| visit_date | Date | Y | — | (복합 인덱스) | 일일 상한 계산용 (KST 기준) |
| awarded_p | Integer | Y | — | — | 이 세션이 지급한 P. 음수 불가 |
| awarded_sec | Integer | Y | — | — | 인정된 활동초 (active_sec 캡 적용 후) |
| point_log_id | BigInteger | N | NULL | — | FK → student_game_point_log.id (적립 row 참조) |
| idempotency_key | String(64) | Y | — | uq_gwvpl_idem (UNIQUE) | `visit_session_id:date` SHA1 해시 |
| created_at | DateTime(tz) | Y | now() | — | |

**제약 (anti-double-spend 핵심):**
- `UNIQUE (visit_session_id)` — 세션 1개 = 정산 1번
- `UNIQUE (idempotency_key)` — 어떤 경로로도 중복 적립 차단
- `CHECK awarded_p >= 0`
- `CHECK awarded_sec >= 0`

**복합 인덱스:**
- `(visitor_user_id, visit_date)` — "이 학생이 오늘 받은 P 합계" 빠른 계산
- `(work_id, visit_date)` — "이 작품이 오늘 지급한 P 합계"

**[사장님 결정]** 같은 방문자 + 같은 작품 + 같은 날짜에 여러 세션이 생기면 → **각 세션마다 적립?** 아니면 **하루 1세션만 인정?** *제안: 하루 1세션만 인정. `UNIQUE (visitor_user_id, work_id, visit_date)` 추가.*

---

### 1-6. (선택) `game_work_daily_stats` — 일일 집계 캐시

**왜:** 광장에서 인기 작품 정렬할 때 매번 visit_session 풀스캔하면 느림. 일배치(자정 KST)로 캐싱.

| 컬럼 | 타입 | NOT NULL |
|---|---|---|
| id | BigInteger PK | Y |
| work_id | BigInteger | Y (FK) |
| stat_date | Date | Y |
| visit_count | Integer | 기본 0 |
| unique_visitors | Integer | 기본 0 |
| total_active_sec | BigInteger | 기본 0 |
| awarded_p | Integer | 기본 0 |

`UNIQUE (work_id, stat_date)`. **Phase 4로 미뤄도 OK.**

---

## 섹션 2. Alembic 마이그레이션 골격

> **왜 필요한가:** 운영 DB에 안전하게 새 테이블을 만든다. 기존 테이블은 절대 수정하지 않고, 새 테이블만 멱등으로 만든다.

파일명: `alembic/versions/2026_06_10_works_submission.py`

```python
"""작품 출품 + 외부 연동 — 5개 테이블 멱등 생성

★ 멱등 마이그레이션. unified 운영 DB에 안전 적용.
★ 기존 테이블 ALTER/DROP 없음.

Revision ID: e8a1c2d3
Revises: d6f8b2a4  # point_log 다음
Create Date: 2026-06-10 09:00:00+09:00
"""
from __future__ import annotations
from typing import Sequence, Union
import sqlalchemy as sa
from alembic import op

revision: str = "e8a1c2d3"
down_revision: Union[str, None] = "d6f8b2a4"
branch_labels = None
depends_on = None


def _has_table(name: str) -> bool:
    insp = sa.inspect(op.get_bind())
    return name in insp.get_table_names()


def _has_index(table: str, name: str) -> bool:
    insp = sa.inspect(op.get_bind())
    if table not in insp.get_table_names():
        return False
    return any(ix["name"] == name for ix in insp.get_indexes(table))


def upgrade() -> None:
    # 1) student_game_work_submission
    if not _has_table("student_game_work_submission"):
        op.create_table(
            "student_game_work_submission",
            sa.Column("id", sa.BigInteger(), primary_key=True, autoincrement=True),
            sa.Column("owner_user_id", sa.Integer(),
                      sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False),
            sa.Column("title", sa.String(120), nullable=False),
            sa.Column("slug", sa.String(60), nullable=False),
            sa.Column("description", sa.Text(), nullable=True),
            sa.Column("external_url", sa.String(500), nullable=False),
            sa.Column("thumbnail_path", sa.String(300), nullable=True),
            sa.Column("cover_preset", sa.SmallInteger(), nullable=True),
            sa.Column("tags", sa.ARRAY(sa.String()), nullable=False,
                      server_default="{}"),
            sa.Column("status", sa.String(20), nullable=False,
                      server_default="draft"),
            sa.Column("visit_count", sa.Integer(), nullable=False, server_default="0"),
            sa.Column("total_active_sec", sa.BigInteger(), nullable=False,
                      server_default="0"),
            sa.Column("points_paid_out", sa.Integer(), nullable=False,
                      server_default="0"),
            sa.Column("submitted_at", sa.DateTime(timezone=True), nullable=True),
            sa.Column("reviewed_at", sa.DateTime(timezone=True), nullable=True),
            sa.Column("published_at", sa.DateTime(timezone=True), nullable=True),
            sa.Column("retired_at", sa.DateTime(timezone=True), nullable=True),
            sa.Column("created_at", sa.DateTime(timezone=True),
                      server_default=sa.func.now(), nullable=False),
            sa.Column("updated_at", sa.DateTime(timezone=True),
                      server_default=sa.func.now(), nullable=False),
            sa.UniqueConstraint("slug", name="uq_sgws_slug"),
            sa.CheckConstraint(
                "status IN ('draft','submitted','under_review','approved',"
                "'rejected','published','retired')",
                name="ck_sgws_status",
            ),
            sa.CheckConstraint(
                "external_url LIKE 'https://%'", name="ck_sgws_https",
            ),
            sa.CheckConstraint(
                "char_length(title) BETWEEN 2 AND 120", name="ck_sgws_title_len",
            ),
        )
        op.execute(
            "CREATE INDEX IF NOT EXISTS ix_sgws_owner "
            "ON student_game_work_submission (owner_user_id)"
        )
        op.execute(
            "CREATE INDEX IF NOT EXISTS ix_sgws_status "
            "ON student_game_work_submission (status)"
        )
        # partial index: 광장 노출용
        op.execute(
            "CREATE INDEX IF NOT EXISTS ix_sgws_published "
            "ON student_game_work_submission (published_at DESC) "
            "WHERE status='published'"
        )
        op.execute(
            "CREATE INDEX IF NOT EXISTS ix_sgws_tags "
            "ON student_game_work_submission USING GIN (tags)"
        )

    # 2) student_game_work_review
    if not _has_table("student_game_work_review"):
        op.create_table(
            "student_game_work_review",
            sa.Column("id", sa.BigInteger(), primary_key=True, autoincrement=True),
            sa.Column("work_id", sa.BigInteger(),
                      sa.ForeignKey("student_game_work_submission.id",
                                    ondelete="CASCADE"), nullable=False),
            sa.Column("reviewer_user_id", sa.Integer(),
                      sa.ForeignKey("users.id"), nullable=False),
            sa.Column("result", sa.String(12), nullable=False),
            sa.Column("comment", sa.Text(), nullable=True),
            sa.Column("reviewed_at", sa.DateTime(timezone=True),
                      server_default=sa.func.now(), nullable=False),
            sa.CheckConstraint(
                "result IN ('approved','rejected')", name="ck_sgwr_result",
            ),
        )
        op.execute(
            "CREATE INDEX IF NOT EXISTS ix_sgwr_work "
            "ON student_game_work_review (work_id, reviewed_at DESC)"
        )
        op.execute(
            "CREATE INDEX IF NOT EXISTS ix_sgwr_reviewer "
            "ON student_game_work_review (reviewer_user_id)"
        )

    # 3) student_game_work_client_credentials
    if not _has_table("student_game_work_client_credentials"):
        op.create_table(
            "student_game_work_client_credentials",
            sa.Column("id", sa.BigInteger(), primary_key=True, autoincrement=True),
            sa.Column("work_id", sa.BigInteger(),
                      sa.ForeignKey("student_game_work_submission.id",
                                    ondelete="CASCADE"), nullable=False),
            sa.Column("publishable_key", sa.String(48), nullable=False),
            sa.Column("secret_hash", sa.String(128), nullable=False),
            sa.Column("allowed_origins", sa.ARRAY(sa.String()), nullable=False,
                      server_default="{}"),
            sa.Column("rotated_at", sa.DateTime(timezone=True), nullable=True),
            sa.Column("revoked_at", sa.DateTime(timezone=True), nullable=True),
            sa.Column("created_at", sa.DateTime(timezone=True),
                      server_default=sa.func.now(), nullable=False),
            sa.UniqueConstraint("work_id", name="uq_sgwcc_work"),
            sa.UniqueConstraint("publishable_key", name="uq_sgwcc_pub"),
        )
        op.execute(
            "CREATE INDEX IF NOT EXISTS ix_sgwcc_revoked "
            "ON student_game_work_client_credentials (revoked_at) "
            "WHERE revoked_at IS NULL"
        )

    # 4) game_work_visit_session
    if not _has_table("game_work_visit_session"):
        op.create_table(
            "game_work_visit_session",
            sa.Column("id", sa.BigInteger(), primary_key=True, autoincrement=True),
            sa.Column("session_token", sa.String(48), nullable=False),
            sa.Column("work_id", sa.BigInteger(),
                      sa.ForeignKey("student_game_work_submission.id"),
                      nullable=False),
            sa.Column("visitor_user_id", sa.Integer(),
                      sa.ForeignKey("users.id"), nullable=True),
            sa.Column("started_at", sa.DateTime(timezone=True),
                      server_default=sa.func.now(), nullable=False),
            sa.Column("last_heartbeat_at", sa.DateTime(timezone=True),
                      server_default=sa.func.now(), nullable=False),
            sa.Column("ended_at", sa.DateTime(timezone=True), nullable=True),
            sa.Column("active_sec", sa.Integer(), nullable=False, server_default="0"),
            sa.Column("client_ip", sa.String(45), nullable=True),
            sa.Column("user_agent", sa.String(255), nullable=True),
            sa.Column("referrer", sa.String(500), nullable=True),
            sa.Column("origin", sa.String(200), nullable=True),
            sa.Column("settled_at", sa.DateTime(timezone=True), nullable=True),
            sa.Column("close_reason", sa.String(20), nullable=True),
            sa.UniqueConstraint("session_token", name="uq_gwvs_token"),
            sa.CheckConstraint("active_sec >= 0", name="ck_gwvs_active_sec"),
            sa.CheckConstraint(
                "close_reason IS NULL OR close_reason IN "
                "('beacon','idle_timeout','manual','expired')",
                name="ck_gwvs_close_reason",
            ),
        )
        op.execute(
            "CREATE INDEX IF NOT EXISTS ix_gwvs_work "
            "ON game_work_visit_session (work_id, started_at DESC)"
        )
        op.execute(
            "CREATE INDEX IF NOT EXISTS ix_gwvs_visitor "
            "ON game_work_visit_session (visitor_user_id, started_at DESC)"
        )
        op.execute(
            "CREATE INDEX IF NOT EXISTS ix_gwvs_unsettled "
            "ON game_work_visit_session (ended_at) "
            "WHERE settled_at IS NULL AND ended_at IS NOT NULL"
        )

    # 5) game_work_visit_point_log
    if not _has_table("game_work_visit_point_log"):
        op.create_table(
            "game_work_visit_point_log",
            sa.Column("id", sa.BigInteger(), primary_key=True, autoincrement=True),
            sa.Column("visit_session_id", sa.BigInteger(),
                      sa.ForeignKey("game_work_visit_session.id",
                                    ondelete="CASCADE"), nullable=False),
            sa.Column("visitor_user_id", sa.Integer(),
                      sa.ForeignKey("users.id"), nullable=False),
            sa.Column("work_id", sa.BigInteger(),
                      sa.ForeignKey("student_game_work_submission.id"),
                      nullable=False),
            sa.Column("visit_date", sa.Date(), nullable=False),
            sa.Column("awarded_p", sa.Integer(), nullable=False),
            sa.Column("awarded_sec", sa.Integer(), nullable=False),
            sa.Column("point_log_id", sa.BigInteger(),
                      sa.ForeignKey("student_game_point_log.id"), nullable=True),
            sa.Column("idempotency_key", sa.String(64), nullable=False),
            sa.Column("created_at", sa.DateTime(timezone=True),
                      server_default=sa.func.now(), nullable=False),
            sa.UniqueConstraint("visit_session_id", name="uq_gwvpl_session"),
            sa.UniqueConstraint("idempotency_key", name="uq_gwvpl_idem"),
            sa.CheckConstraint("awarded_p >= 0", name="ck_gwvpl_p_nonneg"),
            sa.CheckConstraint("awarded_sec >= 0", name="ck_gwvpl_sec_nonneg"),
        )
        op.execute(
            "CREATE INDEX IF NOT EXISTS ix_gwvpl_visitor_day "
            "ON game_work_visit_point_log (visitor_user_id, visit_date)"
        )
        op.execute(
            "CREATE INDEX IF NOT EXISTS ix_gwvpl_work_day "
            "ON game_work_visit_point_log (work_id, visit_date)"
        )


def downgrade() -> None:
    # 안전 순서: 자식 → 부모
    for tbl in (
        "game_work_visit_point_log",
        "game_work_visit_session",
        "student_game_work_client_credentials",
        "student_game_work_review",
        "student_game_work_submission",
    ):
        if _has_table(tbl):
            op.drop_table(tbl)
```

**적용 명령 (운영):**
```bash
ssh kevinsaem 'cd /opt/game && APP_ENV=prod .venv/bin/alembic upgrade head'
```

**[사장님 결정]** 운영 적용 전 `pg_dump` 백업을 권장. 작업창은 야간(00:00~06:00 KST).

---

## 섹션 3. API 엔드포인트 명세

> **왜 필요한가:** 학생이 작품을 올리고, 멘토가 심사하고, 광장에 노출되고, 외부 SDK가 보고하는 — 4개 흐름 모두 HTTP API로 연결한다.

공통:
- 베이스 URL: 케빈샘 게임 사이트 도메인
- 인증: 쿠키 세션 (`get_current_student` / `get_current_mentor`)
- 라우터 신규 파일: `app/routers/works.py` (학생·멘토용), `app/routers/visit.py` (SDK용)
- 응답 표준: 성공 시 `{"ok": true, "data": {...}}`, 오류 시 `{"ok": false, "error": {"code": "...", "message": "..."}}` — 단, 본 명세에선 `data` 내부만 표시
- 시간은 모두 ISO 8601 UTC. KST 변환은 프런트

### 3-A. 학생용 — 나의 연구실 (`/api/lab/works`)

#### POST `/api/lab/works` — 작품 출품 등록 (draft)

- **인증:** 학생 세션 필수
- **요청 (JSON):**
  ```json
  {
    "title": "내 첫 파이게임 — 우주선 슈팅",
    "description": "방향키로 움직이고 스페이스로 발사.",
    "external_url": "https://my-cool-game.netlify.app/",
    "tags": ["python","arcade","2d"],
    "cover_preset": 3
  }
  ```
- **응답 200:**
  ```json
  {
    "id": 42,
    "slug": "my-first-shooter",
    "status": "draft",
    "created_at": "2026-06-10T09:12:00Z"
  }
  ```
- **오류:**
  - `400 INVALID_URL` — https 아님, 길이 초과
  - `409 SLUG_CONFLICT` — 슬러그 충돌 (서버가 자동 suffix 시도 후 실패 시)
  - `429 TOO_MANY_DRAFTS` — 학생당 draft 5개 초과 (사장님 결정 항목)

#### GET `/api/lab/works` — 내 출품 목록

- **인증:** 학생 세션
- **쿼리:** `?status=draft|submitted|rejected|published|all` (기본: `all`)
- **응답:**
  ```json
  {
    "items": [
      {
        "id": 42, "title": "...", "slug": "...", "status": "published",
        "thumbnail_url": "/static/uploads/works/42/thumb.jpg",
        "visit_count": 38, "total_active_sec": 4290, "points_paid_out": 71,
        "submitted_at": "...", "published_at": "..."
      }
    ],
    "total": 3
  }
  ```

#### PATCH `/api/lab/works/{id}` — 수정

- **인증:** 학생 세션 (소유자만)
- **상태 제약:** `draft` 또는 `rejected`만 수정 가능. `under_review` / `published` 수정 시 `409 INVALID_STATE`
- **요청:** 부분 업데이트 — title, description, external_url, tags, cover_preset
- **응답:** 갱신된 작품 객체

#### DELETE `/api/lab/works/{id}` — 회수

- **인증:** 학생 세션 (소유자)
- **동작:**
  - `draft` / `rejected` → 물리 삭제 (review row CASCADE)
  - `published` → soft delete: `status='retired'`, `retired_at=now()`. 광장 노출 중단
  - `under_review` → `400 IN_REVIEW_CANNOT_DELETE`
- **응답 204**

#### POST `/api/lab/works/{id}/submit` — 심사 제출

- **인증:** 학생 세션 (소유자)
- **상태 전이:** `draft|rejected → submitted` (`submitted_at=now()`)
- **검증:** 필수 항목 (title, external_url, thumbnail_path 또는 cover_preset) 누락 시 `400 INCOMPLETE`
- **부수효과:** 멘토 슬랙 알림 (선택)

#### POST `/api/lab/works/{id}/thumbnail` — 썸네일 업로드

- **인증:** 학생 세션 (소유자)
- **요청:** `multipart/form-data` — `file` 필드
- **제약:**
  - 확장자: jpg/jpeg/png/webp만
  - 최대: 2MB
  - 서버에서 imghdr 또는 pillow로 실제 포맷 검증
  - 저장 경로: `/static/uploads/works/{work_id}/thumb_{rand8}.jpg`
- **응답:**
  ```json
  {"thumbnail_path": "/static/uploads/works/42/thumb_a3f9.jpg",
   "thumbnail_url": "https://.../static/uploads/works/42/thumb_a3f9.jpg"}
  ```

---

### 3-B. 심사자용 — 멘토/관리자 (`/api/lab/works/...`)

> 권한: `User.role IN ('mentor','admin')`. 새 의존성 `get_current_reviewer` 추가.

#### GET `/api/lab/works/pending` — 심사 대기 큐

- **인증:** 리뷰어
- **쿼리:** `?limit=20&cursor=<id>` — 커서 페이지네이션
- **응답:**
  ```json
  {
    "items": [
      {"id": 42, "title": "...", "owner": {"id": 7, "name": "윤지호"},
       "submitted_at": "...", "external_url": "..."}
    ],
    "next_cursor": 31
  }
  ```
- **정렬:** `submitted_at ASC` (오래된 것부터)

#### POST `/api/lab/works/{id}/approve` — 승인

- **인증:** 리뷰어
- **상태 전이:** `submitted|under_review → approved → 자동 published`
- **요청:** `{"comment": "콘셉트가 명확해서 통과"}`
- **부수효과:**
  - `student_game_work_review` row INSERT (`result=approved`)
  - 작품 row: `status='published'`, `reviewed_at=now()`, `published_at=now()`
  - SDK 키 자동 발급 (`student_game_work_client_credentials` row 생성. 평문 secret은 학생에게 1회 노출)
  - 학생에게 알림

#### POST `/api/lab/works/{id}/reject` — 반려

- **인증:** 리뷰어
- **요청:** `{"comment": "썸네일이 비어 있어요. 다시 올려 주세요."}` — comment 필수
- **상태 전이:** `submitted|under_review → rejected`. 학생이 수정 후 `submit` 재호출 가능
- **부수효과:** review row INSERT (`result=rejected`)

#### POST `/api/lab/works/{id}/claim` — 심사 착수 (옵션)

- 동시 심사 충돌 방지. `submitted → under_review`로 락. 30분 후 자동 해제.

#### GET `/api/lab/works/{id}/reviews` — 심사 이력

- **인증:** 리뷰어 또는 작품 소유자
- **응답:** review row 시간순

---

### 3-C. 광장 (공개) — `/api/plaza/items`

> 현재 더미 응답을 반환하는 엔드포인트가 있다면, **승인된(published) 작품**으로 교체.

#### GET `/api/plaza/items`

- **인증:** 선택 (비로그인도 조회 가능. 단, 적립은 로그인 필요)
- **쿼리:**
  - `?sort=latest|popular|trending` (기본 `latest`)
  - `?tag=python`
  - `?limit=24&offset=0`
- **응답:**
  ```json
  {
    "items": [
      {
        "id": 42, "slug": "my-first-shooter", "title": "...",
        "description_short": "...",
        "thumbnail_url": "...",
        "external_url": "https://.../",
        "owner": {"id": 7, "name": "윤지호", "avatar": "..."},
        "tags": ["python","arcade"],
        "stats": {"visit_count": 38, "total_active_sec": 4290},
        "published_at": "..."
      }
    ],
    "total": 12
  }
  ```
- **정렬 정의:**
  - `latest`: `published_at DESC`
  - `popular`: `visit_count DESC` (최근 30일 가중 옵션)
  - `trending`: 최근 7일 `awarded_p` SUM DESC

**[사장님 결정]** `external_url` 클릭 시 동작:
- (A) **새 탭에서 원본 페이지 열기** + SDK가 자체적으로 visit 시작 (외부 도메인에서 케빈샘 서버에 fetch)
- (B) **케빈샘 도메인의 iframe 래퍼 페이지(예: `/plaza/{slug}/play`)** 에 임베드 → 외부 페이지를 iframe으로 띄우고 부모 페이지가 heartbeat 관리
- *제안: B 하이브리드. SDK는 양쪽 모두 지원하되, 기본 임베드 모드는 B (인증 쿠키 활용 용이).*

---

### 3-D. SDK·외부 연동 — `/api/works/visit/...`

> 외부 도메인에서 호출되므로 **CORS 허용** + **publishable_key 검증** 필수.

공통 헤더:
- `X-Publishable-Key: pk_live_xxx...` (필수)
- `Origin: https://...` — 브라우저 자동
- 쿠키: SameSite=None; Secure 필요 (방문자 식별용)

CORS 정책:
- `Access-Control-Allow-Origin: <request Origin>` — `allowed_origins` 멤버일 때만 echo
- `Access-Control-Allow-Credentials: true`
- 허용 메서드: POST, OPTIONS

#### POST `/api/works/visit/start`

- **인증:** publishable_key + (학생 쿠키 OR Authorization Bearer)
- **요청:**
  ```json
  {
    "page_url": "https://my-game.netlify.app/",
    "client_ts": 1717987200000
  }
  ```
- **검증:**
  1. publishable_key → 작품 조회. revoked_at IS NULL
  2. Origin 헤더 ∈ allowed_origins
  3. 방문자 식별 (쿠키 세션 있으면 user_id, 없으면 NULL → 비적립 익명 세션)
- **응답 200:**
  ```json
  {
    "visit_session_id": 9001,
    "session_token": "vs_xxx32",
    "heartbeat_interval_sec": 30,
    "idle_timeout_sec": 60,
    "max_award_sec_per_day": 1800,
    "visitor": {"authenticated": true, "user_id": 7}
  }
  ```
- **오류:**
  - `401 INVALID_KEY` — publishable_key 없음/취소됨
  - `403 ORIGIN_NOT_ALLOWED`
  - `429 RATE_LIMIT` — IP당 분당 10건 초과

#### POST `/api/works/visit/heartbeat`

- **요청:**
  ```json
  {
    "session_token": "vs_xxx32",
    "active": true,
    "delta_sec": 30
  }
  ```
- **서버 검증:**
  - `delta_sec`는 `heartbeat_interval_sec * 1.5` 이하 (위조 방지)
  - 마지막 heartbeat에서 실제 경과 시간 ≥ 90% 일 때만 인정 (clock skew 허용)
  - 누적 active_sec이 `max_award_sec_per_day`(예 1800초 = 30분) 도달 시 cap
- **응답:**
  ```json
  {"active_sec": 90, "capped": false}
  ```

#### POST `/api/works/visit/end`

- **타입:** `navigator.sendBeacon` 호환 (Content-Type: `text/plain` 허용)
- **요청 (JSON 문자열):** `{"session_token":"vs_xxx32","reason":"beacon"}`
- **부수효과:**
  - `ended_at=now()`, `close_reason='beacon'`
  - **즉시 정산 트리거** (지연 없이 포인트 적립)
- **응답 202** (sendBeacon은 응답을 못 읽으니 fire-and-forget)

#### 내부 워커 — 자동 정산

엔드포인트가 아니라 **백그라운드 잡** (APScheduler 또는 cron):

- 5분마다 실행: `last_heartbeat_at < now() - 2 * idle_timeout` AND `ended_at IS NULL` → `ended_at=last_heartbeat_at`, `close_reason='idle_timeout'`로 종료
- 종료된 세션 중 `settled_at IS NULL` → 포인트 정산
  - `awarded_sec = LEAST(active_sec, max_award_sec_per_day - already_today)`
  - `awarded_p = floor(awarded_sec / 60 * P_PER_MINUTE)` (P_PER_MINUTE 기본 1)
  - 트랜잭션:
    1. `INSERT INTO game_work_visit_point_log (...)` — UNIQUE 충돌 시 SKIP
    2. `INSERT INTO student_game_point_log (activity_key='work_visit', delta_p=awarded_p, note='...')`
    3. `UPDATE game_work_visit_session SET settled_at=now()`
    4. `UPDATE student_game_work_submission SET visit_count+=1, total_active_sec+=, points_paid_out+=`

**관리자 수동 정산 엔드포인트 (옵션):** `POST /api/admin/visit/settle?session_id=...` — 디버깅·복구용.

---

## 섹션 4. SDK 인증·보안 흐름

> **왜 필요한가:** 외부 작품 페이지(=학생이 만든 사이트)에서 우리 서버에 보고하기 때문에, "진짜 그 작품인지", "방문자가 누구인지" 확인 + 위조 방지가 필수다.

### 4-1. 키 종류

| 키 | 노출 위치 | 권한 | 회전 |
|---|---|---|---|
| **publishable_key** | 외부 작품 페이지 JS에 노출 OK | visit/start, /heartbeat, /end 호출만 | 사장님/학생 요청 시 |
| **secret_key** | 절대 외부 노출 X. 서버↔서버 통신용 (향후 외부 백엔드 연동 시) | 통계 조회 등 | 분실 시 회전, 평문은 발급 시점에만 |

### 4-2. 방문자 인증

- **기본 모드 (B 권장):** 광장에서 `iframe`으로 외부 페이지 임베드. 부모 페이지(케빈샘 도메인)가 학생 세션 쿠키 보유. SDK는 `postMessage`로 부모에게 visitor_user_id 요청 → 부모가 `/api/works/visit/start`를 대신 호출 → session_token만 자식 iframe으로 전달.
- **대안 (A):** 외부 도메인 직접 호출. 케빈샘 쿠키는 `SameSite=None; Secure` + 학생이 미리 케빈샘 사이트 로그인되어 있어야 자동 전송. 비로그인이면 익명 세션 (포인트 적립 X).

### 4-3. CORS 정책

- `OPTIONS /api/works/visit/*` 프리플라이트:
  - 응답 헤더 `Access-Control-Allow-Origin: <Origin>` (echo, allowlist 멤버일 때만)
  - `Access-Control-Allow-Credentials: true`
  - `Access-Control-Allow-Headers: X-Publishable-Key, Content-Type`
  - `Access-Control-Max-Age: 86400`
- `*` 와일드카드 절대 금지.

### 4-4. 쿠키 정책

- 세션 쿠키: `SameSite=Lax` (기본) — 케빈샘 도메인 내부 흐름
- iframe 임베드(B 모드)에선 부모-자식이 같은 도메인이거나 postMessage로만 통신 → SameSite=Lax 유지 가능
- A 모드 사용 시에만 `SameSite=None; Secure` 별도 쿠키 발급

### 4-5. 시간 위조 방지

- 모든 시각은 **서버 NOW() 기준**. 클라이언트의 `client_ts`는 참고만 (로깅용).
- heartbeat의 `delta_sec`:
  - 클라이언트 보고 vs. 서버 측정(`now() - last_heartbeat_at`) 비교
  - 두 값 중 **작은 값 채택** (위조 시 클라이언트 값이 커도 무시)
  - 비활성(`active=false`)이면 0 인정
- **세션 최대 길이 cap:** 한 세션당 인정 활동 ≤ 3600초 (1시간)
- **일일 작품당 cap:** `max_award_sec_per_day` = 1800초 (30분)
- **일일 방문자 총합 cap:** 별도 일일 상한 — 섹션 5

### 4-6. 키 회전

- 멘토용 API `POST /api/lab/works/{id}/credentials/rotate`:
  - 새 publishable_key + 새 secret 발급
  - `rotated_at=now()`
  - 신규 secret 평문 1회 응답 후 폐기
- 회전 후 grace period 5분: 기존 키도 잠시 인정 (배포 누락 방지)

### 4-7. 부정 사용 시나리오 차단

| 공격 | 차단 |
|---|---|
| 같은 세션 반복 정산 | `UNIQUE (visit_session_id)` |
| 같은 학생 같은 작품 무한 방문 | 일일 작품당 cap (1800초) + 일일 총합 cap |
| 자기 작품 셀프 방문 | 섹션 5 — owner_user_id == visitor_user_id 시 적립 X |
| heartbeat 위조 | 서버 시간 기준 + delta_sec 검증 |
| publishable_key 도용 | allowed_origins 검증 + 회전 가능 |
| iframe 숨김 자동 재생 | active=true 시그널은 페이지 visibility/focus 기반 (SDK 책임). 서버는 active=true heartbeat만 인정 |

---

## 섹션 5. 포인트 적립 정책 (제안)

> **왜 필요한가:** "1분 머무르면 몇 P?", "하루에 얼마까지?" 같은 숫자가 명확해야 학생들이 광장을 이용하고, 작품 출품 동기도 생긴다.

### 5-1. 기본 환산율 (제안)

| 활동 | 환산 |
|---|---|
| **방문 활동시간** | **1분 = 1 P** (소수점 버림. `floor(active_sec/60)`) |
| 최소 적립 단위 | 60초 미만은 0 P (어뷰징 방지) |

**[사장님 결정]** 더 낮춰야 할까? 예: `1분 = 0.5 P`로 시작 → 분기 후 상향. 또는 작품 가중치 (인기 작품 ×2)?

### 5-2. 일일 상한 (제안)

| 항목 | 상한 |
|---|---|
| 방문자가 한 작품에서 하루 받을 수 있는 최대 P | **30 P** (=30분) |
| 방문자가 광장 전체에서 하루 받을 수 있는 최대 P | **100 P** (=100분) |
| 한 작품이 하루 지급할 수 있는 총 P | **무제한 (Phase 1)** — 추후 도입 가능 |

서버 측 계산:
```sql
-- 오늘 이 학생이 이 작품에서 이미 받은 P
SELECT COALESCE(SUM(awarded_p), 0)
FROM game_work_visit_point_log
WHERE visitor_user_id = :uid AND work_id = :wid AND visit_date = CURRENT_DATE;
```

상한 도달 시 `heartbeat` 응답에 `capped=true` 반환 → SDK가 사용자에게 "오늘 적립 상한 도달" 토스트 표시.

### 5-3. 자기 작품 방문 적립?

**[사장님 결정]** 제안: **자기 작품 방문은 P 적립 X.** 통계(visit_count, active_sec)에는 카운트하되 포인트만 0.

근거: 자기 작품 무한 새로고침으로 P 농사(farming) 방지.

### 5-4. 비활성 자동 종료

- SDK가 페이지 `visibilitychange` / `blur` 이벤트 감지 → heartbeat `active=false`
- 서버는 `active=false` heartbeat 시 시간을 누적하지 않음
- `last_heartbeat_at`이 `idle_timeout_sec` × 2 = 120초 이상 정지 → 자동 세션 종료 (`close_reason='idle_timeout'`)

### 5-5. 중복 적립 방지 다층

1. **DB 레벨:** `UNIQUE (visit_session_id)`, `UNIQUE (idempotency_key)`
2. **앱 레벨:** 정산 워커가 `settled_at IS NOT NULL`이면 SKIP
3. **트랜잭션:** 정산은 단일 트랜잭션으로 묶음 (실패 시 전체 롤백)
4. **idempotency_key:** `SHA1(visit_session_id || ':' || visit_date)` — 같은 세션을 다른 날짜로 재정산해도 차단

### 5-6. point_log 통합

방문 적립 시 `student_game_point_log`에도 row 작성하여 지갑(`/api/wallet/points`)에서 정상 표시됨:

```python
StudentGamePointLog(
    user_id=visitor_user_id,
    activity_key="work_visit",
    delta_p=awarded_p,
    note=f"광장 방문: {work.title} ({awarded_sec//60}분)",
)
```

→ `app/core/point_rules.py`의 `POINT_RULES`에 `work_visit` 추가 + `label_for()` 라벨 추가 (예: "메이커 광장 방문").

---

## 섹션 6. 마이그레이션·배포 순서

> **왜 필요한가:** 한꺼번에 다 배포하면 어디서 터졌는지 모른다. 단계별로 나누고, 각 단계에서 검증한다.

### Phase 1 — DB 스키마 (1일)

1. `app/models/work.py` 신규: 위 5개 모델 클래스
2. `app/models/__init__.py`에 등록
3. `alembic/versions/2026_06_10_works_submission.py` 작성
4. **로컬 검증:** `alembic upgrade head` → `\d student_game_work_submission` 등으로 컬럼 확인
5. **운영 백업:** `ssh kevinsaem 'pg_dump ... > backup_pre_works.sql'`
6. **운영 적용:** `ssh kevinsaem 'cd /opt/game && APP_ENV=prod .venv/bin/alembic upgrade head'`
7. 검증: 운영 psql로 `\dt student_game_work_*` `\dt game_work_*` 확인
8. 슬랙 ✅ 보고

**롤백:** `alembic downgrade -1` (멱등 downgrade 동작 확인 후만)

### Phase 2 — 학생 출품 API (1일)

1. `app/schemas/work.py` — Pydantic 스키마
2. `app/routers/works.py` — 학생용 엔드포인트 6개
3. `app/main.py`에 `include_router`
4. 단위 테스트 (`tests/test_works_lab.py`)
5. 운영 배포 + 슬랙 ✅

이 시점에는 UI 없어도 API로 흐름 검증 가능.

### Phase 3 — 심사 API + 광장 연결 (1일)

1. `get_current_reviewer` 의존성 추가 (role mentor/admin)
2. 심사 엔드포인트 5개
3. `/api/plaza/items` 실데이터 연결 (기존 더미 제거)
4. 키 발급 로직 (`work_credentials.py` 헬퍼)
5. E2E: draft → submit → approve → published → 광장 노출 흐름 Playwright 테스트
6. 슬랙 ✅

### Phase 4 — SDK·visit API (2일)

1. `app/routers/visit.py` — start / heartbeat / end
2. CORS 미들웨어 (origin 동적 검증)
3. 정산 워커 (`app/workers/visit_settler.py`) — APScheduler 5분 주기
4. `point_rules.py`에 `work_visit` 추가
5. JS SDK (별도 SPEC 03 문서)
6. **부정사용 시나리오 테스트:** 위조된 heartbeat, 셀프 방문, 상한 초과
7. 슬랙 ✅

### Phase 5 — 운영 모니터링·튜닝 (지속)

- 일일 통계 캐시 테이블 (선택)
- 어뷰징 대시보드 (관리자 페이지)
- 키 회전 정책 정착

### 전체 롤백 계획

| 단계 | 롤백 |
|---|---|
| 4 실패 | visit 라우터 비활성화 (작품 출품은 정상 동작) |
| 3 실패 | `/api/plaza/items` 더미 응답으로 복귀 |
| 2 실패 | works 라우터 비활성화 |
| 1 실패 | `alembic downgrade -1` + `pg_dump` 백업으로 복구 (drop은 자식 → 부모 순) |

---

## 부록 A — `app/core/point_rules.py` 수정 예

```python
POINT_RULES = [
    # 기존 룰들...
    {"activity_key": "work_visit", "label": "메이커 광장 방문",
     "delta_p": "+1/분", "note": "작품에서 머무른 시간만큼 적립 (작품당 일 30P, 총 100P 상한)"},
]
```

## 부록 B — 신규 의존성

- `bcrypt` — 이미 있음 (auth용)
- `secrets` — 표준 라이브러리 (키 생성)
- `apscheduler` — 정산 워커 (선택, FastAPI startup hook으로도 가능)

## 부록 C — 사장님 결정 필요 항목 정리

1. **slug 자동 생성 vs 학생 직접 입력** — *제안: 자동*
2. **하루 1세션만 인정 vs 모든 세션 인정** — *제안: 하루 1세션만 (`UNIQUE (visitor_user_id, work_id, visit_date)` 추가)*
3. **광장에서 외부 작품 열기 방식: 새 탭(A) vs iframe 임베드(B)** — *제안: B (iframe), A는 폴백*
4. **학생당 draft 동시 보유 개수 제한** — *제안: 5개*
5. **포인트 환산율: 1분=1P** — *제안: 초기 1분=1P*
6. **자기 작품 셀프 방문 P 적립 X** — *제안: 적립 X*
7. **일일 상한: 작품당 30P / 총 100P** — *제안 그대로*
8. **반려된 작품 재출품 횟수 제한?** — *제안: 무제한, 단 3회 이상 반려 시 멘토 알림*

## 부록 D — 미해결 이슈 / 추후 검토

- 작품 내 댓글·좋아요 — 별도 SPEC
- 학생 간 협업 작품 (공동 owner) — Phase 5+
- 작품 신고/모더레이션 — 광장 활성화 후 필요 시
- 외부 작품 페이지 다운 감지 (헬스체크) — 작품 카드에 "오프라인" 표시

---

**이 명세를 기준으로 사장님 결정 8개 항목 확정 후 Phase 1부터 순차 진행한다.**
