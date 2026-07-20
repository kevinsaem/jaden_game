# 관리자 개발 인수인계 — 포인트 지급정책 (DB 관리)

> **대상:** 관리자(admin) 화면을 개발하는 에이전트/개발자
> **작성:** 게임웹(수강생 사이트) 담당 · 2026-07-14
> **한 줄 요약:** 활동 포인트 지급 규칙을 코드 하드코딩 → **DB 테이블(`student_game_point_rule`)** 로 이관 완료. 관리자 화면에서 이 테이블을 CRUD 하면 **재배포 없이 즉시** 게임웹에 반영된다.

---

## 0. 배경 (왜 이 작업이 필요한가)

- 기존엔 포인트 값·하루 한도가 게임웹 코드(`app/core/point_rules.py`)에 박혀 있어, 값 하나 바꾸려면 개발자가 코드 수정 + 재배포를 해야 했다.
- 사장님 결정으로 규칙을 **DB 테이블**에 넣었고, 게임웹은 이제 **매 요청마다 DB에서 규칙을 읽는다(캐시 없음)**.
- 따라서 관리자 화면에서 이 테이블의 값을 바꾸면 **게임웹 재배포/재시작 없이 다음 적립부터 바로 적용**된다.
- **관리자 화면(편집 UI)은 아직 없음** → 그걸 만드는 게 이 인수인계의 목표.

---

## 1. 대상 테이블 — `student_game_point_rule`

- **DB:** 카페24 공유 PostgreSQL (`kevinsaem`). booking/admin과 **같은 DB를 공유**한다.
- **마이그레이션:** 게임웹 alembic로 이미 생성·시드됨 (revision `d3e4f5a6`). 게임웹 alembic version_table은 `alembic_version_game`(별도) — **admin이 이 테이블을 alembic으로 다시 만들 필요 없음. 이미 존재함.**

### 스키마

| 컬럼 | 타입 | 제약 | 의미 |
|---|---|---|---|
| `id` | BIGINT | PK, auto | 내부 id |
| `key` | VARCHAR(40) | **UNIQUE**, NOT NULL, index | 활동 식별자(아래 유효 key 목록). **코드가 이 key로 조회** — 함부로 새 key 만들지 말 것 |
| `label` | VARCHAR(80) | NOT NULL | 학생에게 보이는 한글 이름 (지갑 "적립 방법" 목록) |
| `delta` | INTEGER | NOT NULL | 지급 포인트(P). 음수도 기술적으론 가능하나 지급 용도이니 보통 양수 |
| `limit_per_day` | INTEGER | NULL 허용 | 하루 지급 **횟수** 한도. `NULL = 무제한` |
| `sort_order` | INTEGER | default 0 | 지갑 "적립 방법" 목록 정렬 순서(오름차순) |
| `is_active` | BOOLEAN | default true | **false면 이 활동은 포인트 지급 중단** (규칙을 "끄는" 방법) |
| `created_at` | TIMESTAMPTZ | default now | |
| `updated_at` | TIMESTAMPTZ | default now, onupdate now | 게임웹 ORM은 자동 갱신하나, admin이 직접 UPDATE 시엔 **`updated_at = now()`도 같이 세팅 권장** |

---

## 2. 현재 시드된 규칙 19개 (편집 대상)

> 2026-07-15 업데이트: 소개(추천) 보상 2건 추가 → 총 **19개**.

| sort | key | label | delta(P) | 하루한도 |
|--:|---|---|--:|:--|
| 0 | `daily_login` | 매일 첫 로그인 | 1 | 1 |
| 1 | `class_attend` | 학원 수업 출석 | 20 | 1 |
| 2 | `mission_card` | 오늘의 미션 카드 1개 완료 | 5 | 12 |
| 3 | `note_write` | 연구노트 작성 | 10 | 5 |
| 4 | `work_upload` | 작품 업로드 | 50 | 3 |
| 5 | `work_approved` | 작품 승인 (메이커 광장 노출) | 100 | 무제한 |
| 6 | `like_friend` | 친구 작품 좋아요 | 1 | 5 |
| 7 | `streak_7` | 7일 연속 출석 보너스 | 50 | 무제한 |
| 8 | `streak_30` | 30일 연속 출석 보너스 | 300 | 무제한 |
| 9 | `first_work` | 첫 작품 업로드 보너스 | 30 | 1 |
| 10 | `first_note` | 첫 연구노트 작성 보너스 | 20 | 1 |
| 11 | `first_like` | 첫 친구 작품 좋아요 보너스 | 10 | 1 |
| 12 | `like_received` | 내 작품이 좋아요 받음 | 2 | 10 |
| 13 | `weekly_bonus` | 주간 100P 달성 보너스 | 50 | 무제한 |
| 14 | `fs_run` | 미래 스택 게임 한 판 완주 | 5 | 5 |
| 15 | `fs_new_title` | 새 미래 칭호 첫 발견 | 10 | 무제한 |
| 16 | `fs_master` | 마스터 파운더 첫 도달 | 50 | 무제한 |
| 17 | `referral_signup` | 내 소개로 친구 가입 | 10 | 무제한 |
| 18 | `referral_enroll` | 소개한 친구 정식 등록 | 300 | 무제한 |

> `referral_enroll`(+300)은 소개로 가입한 학생의 `users.enrollment_status`가 `active`로 바뀔 때(=관리자가 정식 등록 확정) 소개한 학생에게 지급된다. 즉 **관리자의 등록 확정 액션이 이 보상의 트리거**다(게임웹이 소개자 다음 로그인 때 자동 지급·중복방지).

> 위 17개 `key`가 **현재 게임웹 코드가 실제로 지급 이벤트를 발생시키는** 전부다. 이 목록에 없는 key로 행을 추가해도 **아무도 그 key로 적립하지 않으므로 무의미**하다(새 지급 이벤트는 게임웹 코드 수정이 필요).

---

## 3. 게임웹이 규칙을 읽는 방식 (계약)

게임웹은 `app/core/point_rules.py`의 함수로 DB를 읽는다:

- `get_rule(db, key)` → 적립 시 이 규칙(delta·limit) 사용. `is_active=false`거나 행이 없으면 처리 방식은 아래 폴백 참고.
- `list_rules(db)` → 학생 지갑 "적립 방법" 목록(활성 규칙만, `sort_order` 순).
- `label_for(db, key)` → 적립 내역 라벨.

**중요 특성:**
- **캐시 없음.** DB 값을 바꾸면 **다음 적립/다음 지갑 조회부터 즉시** 반영. 게임웹 재시작 불필요.
- **`is_active=false` → 그 활동은 포인트 0 지급** (조회 함수가 None 반환).

### ⚠️ 폴백 동작 (반드시 이해할 것)

게임웹에는 코드 상수 `DEFAULT_POINT_RULES`(17개 기본값)가 남아 있고, **DB에 해당 key 행이 없으면 이 기본값으로 폴백**한다. 안전장치이지만, 관리자 UI 설계에 함정이 하나 있다:

- ❌ **규칙을 "끄려고 행을 DELETE 하면 안 된다.** 행이 사라지면 코드가 기본값으로 폴백 → **오히려 원래 값으로 되살아난다.**
- ✅ **규칙을 끄려면 반드시 `is_active = false`로 UPDATE.** (delete 대신 soft-off)
- 즉 관리자 UI는 **삭제 대신 "켜기/끄기 토글"** 을 제공할 것. (행 삭제 기능은 아예 노출하지 않길 권장)

---

## 4. 관리자 화면이 해야 할 일 (기능 스펙 제안)

**최소 기능(MVP):**
1. **목록** — 17개 규칙을 `sort_order` 순으로 표시: label / key / delta / limit_per_day / is_active.
2. **편집** — 각 규칙의 `delta`(정수), `limit_per_day`(정수 또는 "무제한"=NULL), `is_active`(토글), `label`(선택) 수정.
3. **저장** — 해당 행 UPDATE (+ `updated_at = now()`).

**있으면 좋은 것:**
- 변경 이력 로그(누가 언제 무엇을 얼마→얼마) — 감사/롤백용.
- `sort_order` 드래그 정렬.
- 값 변경 시 "학생 지갑에 즉시 반영됩니다" 안내 문구.

**하지 말 것:**
- 임의 `key` 추가/삭제 UI (위 폴백 함정 + 코드 미연동). key는 고정 목록으로 취급.

---

## 5. 검증 규칙 (관리자 입력값)

- `delta`: 정수. (권장 범위 예: 0~1000 — 정책상 상한은 팀 합의)
- `limit_per_day`: 빈칸=NULL(무제한), 아니면 1 이상 정수.
- `key`: `^[a-z0-9_]{2,40}$` 형식이며 **위 17개 유효 목록 안에서만**. (신규 key는 게임웹 개발자와 협의)
- `label`: 1~80자.
- `is_active`: boolean.

---

## 6. 공유 DB 안전 규칙 (게임웹 프로젝트 규칙 — 반드시 준수)

- 이 DB는 booking/admin과 **공유**된다. **기존 테이블/컬럼 ALTER·DROP 금지.**
- 새 게임 관련 테이블은 접두사 `student_game_*` 또는 `game_*` 만.
- `student_game_point_rule`은 **이미 게임웹 alembic(`alembic_version_game`)이 관리** → admin은 이 테이블을 **데이터만 CRUD**하고 스키마는 건드리지 말 것.
- 운영 DB 쓰기 전 백업 권장.

---

## 7. 향후 확장 후보 (참고 — 지금은 하드코딩, 요청 시 같은 방식으로 DB화 가능)

관리자에서 함께 다루고 싶을 수 있는, **아직 코드에 하드코딩된** 정책들:

| 정책 | 현재 위치 | 내용 |
|---|---|---|
| **티어 기준** | `app/core/point_award.py` `_TIERS` | 씨앗0/브론즈100/실버500/골드1500/플래티넘3500/다이아7000 (평생 번 P 기준) |
| **캐시 교환비·등급별 한도** | `app/routers/wallet.py` | 10P=1W, 일일한도 씨앗/브론즈100·실버200·골드300·플래티넘400·다이아500 W |

> 이 둘도 DB화를 원하면 게임웹 쪽에서 동일 패턴(테이블+읽기계층)으로 작업 가능. 관리자 UI에서 함께 관리할지 팀에서 정하면 됨.

---

## 8. 참고 파일 (게임웹 저장소)

- 모델: `app/models/point_rule.py` (`StudentGamePointRule`)
- 읽기 계층: `app/core/point_rules.py` (`get_rule` / `list_rules` / `label_for` / `DEFAULT_POINT_RULES`)
- 적립 엔진: `app/core/point_award.py` (`award_point`)
- 마이그레이션: `alembic/versions/2026_07_14_point_rule.py` (revision `d3e4f5a6`)
- 학생 지갑 노출: `app/routers/wallet.py` `GET /api/wallet/points` (`rules` 배열)
- 적립 로그(집계·표시용, **규칙 아님**): `student_game_point_log`

---

### 질문/협의가 필요하면
- 새 지급 이벤트(신규 key) 추가, 티어·캐시 정책 DB화, 게임웹 쪽 API 제공 여부 등은 게임웹 담당과 협의.
