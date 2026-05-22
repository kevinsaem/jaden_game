# DB 스키마 — 게임 사이트 ↔ kevinsaem_unified 통합

> **이 문서는 v2입니다.** v1(`students` 테이블 가정)은 폐기되었고, 카페24 DB의 실제 구조에 맞춰 재작성됨. 출처: `kevinsaem_gameweb_handoff_2026-05-21.md` + `kevinsaem_unified` 모델 직독.

---

## 핵심 원칙

1. **카페24 PostgreSQL은 booking/admin/game이 공유**하는 단일 운영 DB. 기존 테이블·컬럼 절대 안 건드림.
2. **`students` 테이블은 없다** — 학생은 `users` 테이블의 `primary_role='student'` 행.
3. **게임 시스템의 80%가 unified에 이미 있다** — 자산·레벨·XP·출석·배지·연구노트 전부 재사용.
4. **게임 사이트 신규 테이블은 `student_game_*` 또는 `game_*` 접두사**로 충돌 회피.
5. **모든 마이그레이션은 멱등(idempotent)** — `_has_column()` / `_has_table()` 체크 후 ADD.
6. **alembic version table 분리** — `alembic_version_game` 사용해 unified와 revision history 충돌 회피.

---

## 1. 기존 unified 시스템 재사용 매핑

| 게임 UI 데이터 | unified 테이블 | 비고 |
|---|---|---|
| 학생 인증 (이름·전화·PIN·역할) | `users` + `user_roles` | `primary_role='student'` |
| 학년 (초1~고3·성인) | `users.grade` | 자동 진급 컬럼 `grade_year_updated` 이미 있음 |
| 닉네임 (게임명) | `users.nickname` | 이미 있음 — 재사용 |
| 학부모 연결 | `parent_student_links` | 이미 있음 |
| **자산 P** (활동 포인트) | `point_transactions` `point_type='activity'` | 누적 잔액은 SUM(amount) |
| **자산 C** (재료) | `users.material_balance` (원 단위) 또는 `point_transactions` `point_type='material'` | 사장님 확인 필요 |
| **자산 W** (교환·수익) | `point_transactions` `point_type='revenue'` | |
| **레벨·XP** | `user_levels`, `xp_transactions` | 정확히 매칭 |
| **연속 출석** (퀘스트 '로그인하기') | `streaks` | 정확히 매칭 |
| **배지** (성취) | `badges`, `user_badges` | 게임 UI에서 표시할 때 사용 |
| **연구노트** (lobby '나의 연구실') | `research_notes` | 이미 풍부한 기능 |
| **SMS 인증** (가입 시 전화 검증) | `sms_log` | 기존 발송 시스템 활용 |

→ **이 모든 데이터는 unified 관리 책임**. 게임 사이트는 **읽기 중심**으로 사용. 자산 적립은 unified의 PointTransaction API 호출.

---

## 2. 게임 사이트 신규 테이블 (4개)

### 2.1 `student_game_profile` — 학생당 1:1 게임 메타데이터

```sql
CREATE TABLE IF NOT EXISTS student_game_profile (
    user_id          INTEGER PRIMARY KEY REFERENCES users(id) ON DELETE CASCADE,
    character_id     SMALLINT NOT NULL CHECK (character_id BETWEEN 1 AND 9),
    -- 1=MINA, 2=NOVA, 3=LUNA, 4=CODE, 5=RAY, 6=FIN, 7=BLAZE, 8=ACY, 9=MOMO
    starter_skin     VARCHAR(40),               -- 'CRT MONITOR' 등 (캐릭터별 기본 스킨)
    onboarded_at     TIMESTAMPTZ NOT NULL DEFAULT NOW(),  -- 게임 사이트 첫 가입일
    last_played_at   TIMESTAMPTZ,
    created_at       TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at       TIMESTAMPTZ NOT NULL DEFAULT NOW()
);
```

- 학생당 1행 (PK = user_id)
- 게임 사이트에서 자가가입할 때 INSERT
- 캐릭터 변경 시 UPDATE

### 2.2 `student_game_mission_plan` — 오늘의 미션 계획

```sql
CREATE TABLE IF NOT EXISTS student_game_mission_plan (
    id           BIGSERIAL PRIMARY KEY,
    user_id      INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    plan_date    DATE NOT NULL,
    total_min    SMALLINT NOT NULL CHECK (total_min IN (90, 150)),
    alloc_py     SMALLINT NOT NULL DEFAULT 0,
    alloc_ty     SMALLINT NOT NULL DEFAULT 0,
    alloc_rb     SMALLINT NOT NULL DEFAULT 0,
    picked_tiles TEXT[] NOT NULL DEFAULT '{}',  -- {'mine','build','train',...}
    seat_no      SMALLINT,                       -- 1~24 (NULL=미배정)
    status       VARCHAR(20) NOT NULL DEFAULT 'planned',
    -- planned | entered | completed | cancelled
    entered_at   TIMESTAMPTZ,
    completed_at TIMESTAMPTZ,
    created_at   TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at   TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    UNIQUE (user_id, plan_date)
);

CREATE INDEX IF NOT EXISTS ix_sgmp_date ON student_game_mission_plan (plan_date);
```

### 2.3 `student_game_daily_quest` — 일일 퀘스트 진행

```sql
CREATE TABLE IF NOT EXISTS student_game_daily_quest (
    id          BIGSERIAL PRIMARY KEY,
    user_id     INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    quest_date  DATE NOT NULL,
    quest_key   VARCHAR(40) NOT NULL,
    -- 'login' | 'pick_mission' | 'help_friend' | 'quiz' | 'streak_keep' | ...
    done        BOOLEAN NOT NULL DEFAULT FALSE,
    reward_p    INTEGER NOT NULL,           -- 완료 시 활동 포인트 보상
    claimed_at  TIMESTAMPTZ,                -- 보상 수령 시각 (NULL=미수령)
    created_at  TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    UNIQUE (user_id, quest_date, quest_key)
);
```

- 보상 수령 시 unified의 `point_transactions` INSERT (activity 적립) + 이 행 `claimed_at` 갱신 — 한 트랜잭션 안에서

### 2.4 `student_game_seat_lock` — 좌석 실시간 점유 (선택, 추후)

```sql
-- 좌석 동시 점유 방지용. 단기 락 (TTL 1~2시간)
CREATE TABLE IF NOT EXISTS student_game_seat_lock (
    seat_no     SMALLINT PRIMARY KEY CHECK (seat_no BETWEEN 1 AND 24),
    user_id     INTEGER REFERENCES users(id) ON DELETE SET NULL,
    locked_at   TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    expires_at  TIMESTAMPTZ NOT NULL
);
```

→ MVP는 `student_game_mission_plan.seat_no`만으로 충분. 동시성 이슈 발견 시 추가.

---

## 3. 회원가입·로그인 흐름 (PIN 인증)

unified가 이미 PIN 로그인을 지원하므로 **같은 방식**으로 통합.

### 신규 학생 자가가입
```
1. 학생이 game.kevinsaem.com 접속 → "회원가입"
2. 이름 + 전화 + 학년 + 학교(선택) + 학부모 전화 입력
3. 본인 전화로 4자리 SMS 인증코드 발송 (unified.sms_log 활용)
4. 학생이 인증코드 입력 → 검증 성공
5. INSERT users (...):
   - primary_role='student', is_active=true
   - enrollment_status='waiting' (관리자 결제 확인 후 'active')
   - pin_hash = bcrypt(인증코드)  ← 인증코드를 그대로 첫 PIN으로 사용
6. INSERT user_roles (user_id, role='student')
7. 캐릭터 선택 화면 → INSERT student_game_profile (user_id, character_id)
8. 세션 쿠키 발급 → lobby 이동
```

### 기존 학생 로그인
```
1. 학생이 전화 + 4자리 PIN 입력
2. unified.verify_pin() 검증 → 성공
3. user_roles에 'student' 또는 'parent' 권한 확인
4. 세션 쿠키 발급
5. student_game_profile 조회:
   - 있음 → lobby (캐릭터 정보 로드)
   - 없음 → 캐릭터 선택 화면으로 안내
```

### 기존 booking/admin 학생과 통합
- 이미 booking-student로 가입한 학생: game 첫 접속 시 캐릭터 선택만 하면 됨 (가입 X)
- 즉 `student_game_profile` row만 추가하면 게임 시작

---

## 4. 자산 P/C/W 처리 패턴

게임 UI에서 학생 현재 자산 표시:

```python
# P (활동 포인트) 잔액
balance_p = db.query(func.sum(PointTransaction.amount))\
              .filter(PointTransaction.user_id==uid,
                      PointTransaction.point_type=='activity')\
              .scalar() or 0
```

미션 완료·퀘스트 보상 → unified의 PointTransaction INSERT:

```python
tx = PointTransaction(
    user_id=uid,
    point_type='activity',
    amount=+150,
    balance_after=balance_p + 150,
    reason='일일 퀘스트 완료: 로그인',
    created_by=uid,  # 시스템 자동
)
db.add(tx)
```

→ **트랜잭션 한 번**으로 quest.claimed_at 갱신 + point_transactions INSERT 같이.

---

## 5. 마이그레이션 전략

### 분리된 alembic version table
unified와 game이 같은 DB에서 alembic을 쓰면 version history 충돌. **별도 테이블** 사용:

`alembic/env.py`에 추가:
```python
context.configure(
    connection=connection,
    target_metadata=target_metadata,
    version_table="alembic_version_game",  # ← 추가
    include_schemas=False,
)
```

### 멱등 패턴 (unified 따라서)
```python
def _has_table(name: str) -> bool:
    bind = op.get_bind()
    insp = sa.inspect(bind)
    return name in insp.get_table_names()

def _has_column(table: str, column: str) -> bool:
    bind = op.get_bind()
    insp = sa.inspect(bind)
    return column in {c["name"] for c in insp.get_columns(table)}

def upgrade():
    if not _has_table("student_game_profile"):
        op.create_table("student_game_profile", ...)
```

### include_object 필터 (선택)
game alembic이 unified 테이블을 잘못 건드리지 않도록:

```python
def include_object(obj, name, type_, reflected, compare_to):
    if type_ == "table" and not (
        name.startswith("student_game_") or name.startswith("game_")
    ):
        return False  # unified 테이블 무시
    return True
```

---

## 6. ER 요약

```
                    ┌──────────────────────┐
                    │   users (unified)    │
                    │  + user_roles        │
                    │  + parent_student_   │
                    │    links             │
                    └────────┬─────────────┘
                             │
                             │ 1:1                    1:N
        ┌──────────┬─────────┼─────────┬──────────────┬────────────┐
        │          │         │         │              │            │
        ▼          ▼         ▼         ▼              ▼            ▼
  ┌──────────┐ ┌──────┐ ┌──────────┐ ┌──────────────┐ ┌───────────────────────┐
  │student_  │ │user_ │ │ streaks  │ │point_trans   │ │student_game_mission_  │
  │game_     │ │levels│ │          │ │ actions      │ │plan / daily_quest     │
  │profile   │ │      │ │          │ │ (P/C/W 적립) │ │ (게임 신규)            │
  │ (게임 신규)│ │(기존)│ │ (기존)   │ │ (기존)        │ │                       │
  └──────────┘ └──────┘ └──────────┘ └──────────────┘ └───────────────────────┘
                                          │
                                          ▼
                                ┌──────────────────┐
                                │ research_notes   │
                                │ (lobby '나의 연구실')│
                                │ (기존)            │
                                └──────────────────┘
```

---

## 7. 사장님 확인 사항

1. **`material_balance` vs `point_transactions point_type='material'`** — 재료비를 어느 쪽에 기록하나요? (둘 다 있어서 정합성 확인 필요)
2. **'활동 P' = `point_type='activity'` 맞나요?** unified의 point_type 정의를 다시 확인 부탁드립니다.
3. **자가가입 시 SMS 인증** — 기존 unified의 SMS 발송 API/모듈을 game 프로젝트에서도 호출 가능한가요? 또는 별도로 가입해야 하나요?
4. **booking-student와 game 통합** — 기존 booking-student로 PIN 가입한 학생이 game에 처음 접속하면, 캐릭터 선택만 하고 바로 입장하는 게 맞나요?
