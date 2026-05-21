# DB 스키마 제안서 — 게임 사이트

> **이 문서는 사장님 검토용 초안입니다.** 사장님이 기존 `students` 테이블 구조를 알려주시면 정확한 컬럼 매핑을 확정합니다.

---

## 설계 원칙

1. **기존 관리자 시스템 안 깨기** — `students` 테이블은 **컬럼 추가만** (기존 컬럼 삭제·변경 금지).
2. **게임 전용 테이블 분리** — `game_*` 접두사로 통일. 학생당 1:N 관계가 많은 데이터(자산·미션·퀘스트)는 별도 테이블.
3. **모든 게임 테이블은 students.id를 FK로 참조** — 한 학생 = 한 계정 원칙.
4. **모든 시간은 TIMESTAMPTZ (UTC)** — 클라이언트에서 KST 변환.

---

## 1. `students` (기존) — 게임용 컬럼 추가

```sql
-- 사장님 관리자 시스템에 이미 있는 컬럼은 그대로. 아래 4개만 ADD COLUMN.
ALTER TABLE students
  ADD COLUMN IF NOT EXISTS game_joined_at   TIMESTAMPTZ,            -- 게임 사이트 첫 가입일 (null이면 미가입)
  ADD COLUMN IF NOT EXISTS game_nickname    VARCHAR(20),            -- 게임 닉네임 (학원 본명과 별개)
  ADD COLUMN IF NOT EXISTS game_character_id SMALLINT,              -- 선택한 캐릭터 1~9 (MINA=1 ... MOMO=9)
  ADD COLUMN IF NOT EXISTS game_password_hash VARCHAR(255);         -- bcrypt 해시 (자가가입 후 로그인용)

CREATE UNIQUE INDEX IF NOT EXISTS uq_students_game_nickname
  ON students(game_nickname) WHERE game_nickname IS NOT NULL;
```

### 이유
- `game_joined_at`: 학원 등록 학생 중 게임 사이트에 실제 가입한 사람 구분
- `game_nickname`: 학생이 게임에서 쓸 별명 (학원 출석부 이름과 분리)
- `game_character_id`: 1~9 (MINA·NOVA·LUNA·CODE·RAY·FIN·BLAZE·ACY·MOMO)
- `game_password_hash`: 인증번호 + 비밀번호 2-factor로 본인 확인

### 회원가입 흐름
```
관리자 사이트         학생                  게임 사이트
   |                  |                       |
   ├─ 인증번호 발급 ──→│                       |
   |   (예: 4827)     ├─ game.kevinsaem.com 접속
   |                  ├─ "회원가입" 클릭     |
   |                  ├─ 이름 + 인증번호 입력→│
   |                  |                       ├─ students 테이블에서 검증
   |                  ├─ 닉네임·비밀번호 설정→│
   |                  ├─ 캐릭터 선택       →│
   |                  |                       ├─ game_* 컬럼 UPDATE
   |                  ←─ 가입 완료 ───────────┤
```

---

## 2. `game_wallets` (신규) — 학생별 자산 잔고

```sql
CREATE TABLE IF NOT EXISTS game_wallets (
  student_id  INTEGER PRIMARY KEY REFERENCES students(id) ON DELETE CASCADE,
  balance_p   INTEGER NOT NULL DEFAULT 0,   -- 활동 포인트 (Activity)
  balance_c   INTEGER NOT NULL DEFAULT 0,   -- 재료 (Crafting)
  balance_w   INTEGER NOT NULL DEFAULT 0,   -- 교환권 (Wallet)
  updated_at  TIMESTAMPTZ NOT NULL DEFAULT NOW()
);
```

- 학생당 1행 (1:1)
- 가입 시 0/0/0으로 초기화
- 미션 완료·퀘스트 보상 시 UPDATE
- 음수 방지: 차감 트랜잭션은 `CHECK (balance_p >= 0)` 추가 가능

---

## 3. `game_mission_plans` (신규) — 오늘의 미션 계획

```sql
CREATE TABLE IF NOT EXISTS game_mission_plans (
  id          BIGSERIAL PRIMARY KEY,
  student_id  INTEGER NOT NULL REFERENCES students(id) ON DELETE CASCADE,
  plan_date   DATE NOT NULL,                            -- 어느 날짜의 계획인지
  total_min   SMALLINT NOT NULL CHECK (total_min IN (90, 150)),
  alloc_py    SMALLINT NOT NULL DEFAULT 0,              -- Python 배분 분
  alloc_ty    SMALLINT NOT NULL DEFAULT 0,              -- 타자
  alloc_rb    SMALLINT NOT NULL DEFAULT 0,              -- Roblox
  picked_tiles TEXT[] NOT NULL DEFAULT '{}',            -- ['mine','build','train',...]
  seat_no     SMALLINT,                                 -- PC-01 ~ PC-24 (null=좌석 미배정)
  status      VARCHAR(20) NOT NULL DEFAULT 'planned',   -- planned | entered | completed | cancelled
  entered_at  TIMESTAMPTZ,
  completed_at TIMESTAMPTZ,
  created_at  TIMESTAMPTZ NOT NULL DEFAULT NOW(),
  updated_at  TIMESTAMPTZ NOT NULL DEFAULT NOW(),
  UNIQUE (student_id, plan_date)                        -- 학생당 하루 1개 계획
);
```

- 학생당 하루 1개 (`UNIQUE student_id, plan_date`)
- 계획 저장·미션 입장 시 UPDATE
- 일별 통계·랭킹 조회 빠름 (`WHERE plan_date = '2026-05-22'`)

---

## 4. `game_daily_quests` (신규) — 일일 퀘스트 진행

```sql
CREATE TABLE IF NOT EXISTS game_daily_quests (
  id          BIGSERIAL PRIMARY KEY,
  student_id  INTEGER NOT NULL REFERENCES students(id) ON DELETE CASCADE,
  quest_date  DATE NOT NULL,
  quest_key   VARCHAR(40) NOT NULL,         -- 'login' | 'pick_mission' | 'help_friend' | 'quiz' | ...
  done        BOOLEAN NOT NULL DEFAULT FALSE,
  reward_p    INTEGER NOT NULL,             -- 완료 시 지급할 P 양 (마스터 정보)
  claimed_at  TIMESTAMPTZ,                  -- 보상 수령 시각 (null = 미수령)
  UNIQUE (student_id, quest_date, quest_key)
);
```

- 매일 자정 또는 첫 접속 시 그날의 퀘스트 4종 INSERT
- 학생이 완료 액션 시 `done=true`
- 보상 수령 시 `claimed_at` 갱신 + `game_wallets.balance_p` 증가 (트랜잭션)

---

## 5. `game_notices` (신규, 선택) — 공지사항

```sql
CREATE TABLE IF NOT EXISTS game_notices (
  id          BIGSERIAL PRIMARY KEY,
  title       VARCHAR(200) NOT NULL,
  body        TEXT,
  pinned      BOOLEAN NOT NULL DEFAULT FALSE,
  start_at    TIMESTAMPTZ NOT NULL DEFAULT NOW(),
  end_at      TIMESTAMPTZ,                  -- null = 무기한
  created_by  INTEGER REFERENCES students(id),
  created_at  TIMESTAMPTZ NOT NULL DEFAULT NOW()
);
```

- 관리자 페이지에서 입력 (또는 직접 SQL)
- 학생 lobby 우측 "NOTICES" 박스에 노출

---

## ER 다이어그램

```
                  ┌────────────────────────────┐
                  │       students             │
                  │ (관리자 시스템 기존 + 게임 컬럼)│
                  │ id  PK                     │
                  │ name, phone, code...       │  ← 기존
                  │ game_joined_at             │  ← 신규
                  │ game_nickname              │  ← 신규
                  │ game_character_id          │  ← 신규
                  │ game_password_hash         │  ← 신규
                  └──────────┬─────────────────┘
                             │ 1
              ┌──────────────┼──────────────┬──────────────┐
              │              │              │              │
              │ 1            │ N            │ N            │ N
       ┌──────▼──────┐ ┌─────▼─────────┐ ┌──▼──────────┐ ┌─▼─────────┐
       │ game_wallets│ │game_mission_  │ │game_daily_  │ │  (향후)   │
       │             │ │ plans         │ │ quests      │ │           │
       │ balance_p   │ │ plan_date     │ │ quest_date  │ │           │
       │ balance_c   │ │ picked_tiles  │ │ quest_key   │ │           │
       │ balance_w   │ │ seat_no       │ │ done        │ │           │
       └─────────────┘ └───────────────┘ └─────────────┘ └───────────┘
```

---

## 사장님 확인 사항

1. **기존 `students` 테이블 컬럼** — 실제로 어떤 컬럼이 있나요? (id 타입, 이름·인증번호·전화 등). 관리자 페이지에서 한 학생 보여주신 스크린샷이나 `\d students` 결과 한 줄 부탁드립니다.
2. **인증번호 컬럼명·자료형** — 4자리 인증번호가 `students` 테이블의 어느 컬럼인가요? (예: `auth_code`, `signup_code` 등)
3. **컬럼 추가 OK** — 위 4개 게임용 컬럼을 `ALTER TABLE` 해도 관리자 시스템에 부작용 없는지 확인 부탁드립니다.
4. **자산 P/C/W** — 학원이 현재 학생별 포인트를 어딘가에 저장하고 있나요? 있다면 그 테이블을 재사용해야 함. 없다면 신규 `game_wallets`로.
