# 전달 문서 — 센터관리자용 "지식 탐험(나만의 미션)" 진행 관리 기능

> **작성일:** 2026-07-27 · **개정:** 2026-07-28 (만들기 모드·다국어·학습 시간 반영)
> **대상 독자:** 센터관리자(booking/admin) 시스템 개발 담당
> **목적:** 게임 사이트(game.kevinsaem.com)의 "지식 탐험 = 나만의 미션" 학습 진행 상황을
> 센터관리자가 **모니터링하고 관리**할 수 있는 기능을 만들기 위한 사양 전달.
>
> **⚠️ 2026-07-28 개정 핵심 (꼭 읽을 것):**
> 1. 미션에 **두 형식**이 생겼다 — `learn`(개념+문제) / `build`(만들기, 단계별 따라 만들기). → 3-4, 3-5b절
> 2. **만들기(build) 미션에서는 `response.is_correct=true`가 "정답"이 아니라 "그 단계 완료 체크"다.** 정답률 계산에서 반드시 구분. → 3-3, 5-2절
> 3. 미션 **콘텐츠 언어**가 한국어만이 아니다 — `journey.language`(ko/en/zh/vi). → 3-1절

---

## 0. 30초 요약 (관리자/기획자용)

- 학생들이 게임 사이트에서 **AI가 만들어주는 맞춤 학습 미션**을 진행 중이다. 대상은 **초1~고3 전 연령**,
  형식은 **개념 학습(설명+문제)** 과 **만들기(단계별 따라 만들기)** 두 가지, 언어는 **한/영/중/베** 선택 가능.
- 이 학습 데이터는 booking/admin과 **같은 PostgreSQL DB**에 이미 쌓이고 있다 (`student_game_explore_*` 3개 테이블).
- 센터관리자 화면에서 필요한 것 두 가지:
  1. **보기(모니터링)** — 우리 센터 학생별로 어떤 미션을, 어디까지, 얼마나 잘 하고 있는지 / 어디서 막혔는지 / AI 비용은 얼마인지.
  2. **관리(액션)** — 미션 보류·재개·정리, 부적절 콘텐츠 차단, (선택) 학생별 이용 한도 조정.
- **새 테이블 만들 필요 거의 없음.** 대부분 기존 테이블을 **읽기(SELECT)** 만 하면 된다.
- 관리 액션(상태 변경 등)은 **게임 서비스 API 호출** 또는 **DB 직접 쓰기** 두 방식 중 선택 (아래 6·8절).

---

## 1. 배경 — "지식 탐험 / 나만의 미션"이 뭔가

학생이 게임 사이트에서 배우고 싶은 것을 자유롭게 적으면 → AI(Claude)가 학습 계획과 차시별 교재를
만들어주고 → 학생이 문제를 풀면 채점·분석해서 다음 차시를 조정한다. (자기주도학습 AI 적응 교재)

**학생 화면 흐름:**
```
① 스크립트 입력 ("6학년 비와 비율이 헷갈려요")
   ↓
② AI가 "미션 계획" 제안 (제목 후보 3개 · 차시 구성)     → 이 단계 = status: draft
   ↓ 학생이 컨펌
③ 1차시 교재 생성 → 학생 풀이(객관식/숫자입력/서술형)  → status: active
   ↓ 차시 완료
④ AI 분석 + 다음 차시 자동 생성 (반복)
   ↓ 계획한 마지막 차시까지 완료
⑤ 미션 완주                                            → status: done
```

- 학생은 **여러 미션을 동시에 진행**할 수 있다 (동시 진행 = active 상태 **최대 3개** 제한).
- 학생용 관리 화면: `https://game.kevinsaem.com/missions.html` (참고용, 학생 본인 것만 보임)
- 학생용 학습 화면: `https://game.kevinsaem.com/explore-p0.html?journey={id}`
- 현재 **P0 프로토타입** 단계 — 실제 학생 소수가 사용 중, AI 원가를 실측하며 검증 중이다.

---

## 2. 데이터가 어디 있나

- **같은 카페24 서버, 같은 PostgreSQL DB** (booking/admin과 공유). 별도 DB 접속 불필요.
- 게임 전용 테이블 접두사: `student_game_*`.
- 이 기능에 필요한 테이블은 아래 **3개**뿐이고, 모두 `student_game_explore_` 접두사다.
- 학생/센터 정보는 이미 쓰고 있는 **공유 테이블**(`users`, `centers` 등)을 그대로 조인한다.

> ⚠️ **DB 규칙(절대 위반 금지):** 기존 테이블/컬럼 ALTER·DROP 금지. `student_game_explore_*` 테이블도
> 게임 서비스가 소유하므로, 스키마 변경이 필요하면 **게임팀과 먼저 협의**. 읽기(SELECT)는 자유.

---

## 3. 데이터 모델 (정확한 컬럼)

### 3-1. `student_game_explore_journey` — 미션 1개 = 1행

| 컬럼 | 타입 | 설명 |
|---|---|---|
| `id` | bigint PK | 미션 고유 번호 |
| `user_id` | bigint FK→`users.id` | 학생 (ON DELETE CASCADE) |
| `title` | varchar(120) | 미션 제목 (예: "비율 마스터 작전") |
| `subject` | varchar(30) | 과목. 현재 `custom`(자유 스크립트) 위주, `math` 등 |
| `grade_band` | varchar(20) | 학년대 (`초1`~`초6`, `중1`~`중3`, `고1`~`고3`) — 말투·난이도 자동 조정 |
| `language` | varchar(8) | **콘텐츠 언어** `ko`\|`en`\|`zh`\|`vi` (미션 만들 때 선택, 기본 ko). 이 미션의 교재·문제·힌트가 이 언어로 쓰여 있음 |
| `status` | varchar(20) | **`draft`·`active`·`paused`·`done`** (4절 참조) |
| `level_estimate` | jsonb null | AI 수준 추정 `{level:1~5, summary, focus:[]}` |
| `plan` | jsonb null | AI 미션 계획 (3-4절 구조) |
| `source_script` | text null | **학생이 입력한 원문** (무슨 걸 배우고 싶다고 썼는지) |
| `created_at` | timestamptz | 생성 시각 |

### 3-2. `student_game_explore_unit` — 차시 1개 = 1행

| 컬럼 | 타입 | 설명 |
|---|---|---|
| `id` | bigint PK | 차시 고유 번호 |
| `journey_id` | bigint FK→journey | 소속 미션 (ON DELETE CASCADE) |
| `seq` | int | 차시 순번 (1,2,3…). `0`=진단(레거시) |
| `kind` | varchar(20) | **`lesson`**(개념+문제) / **`build`**(만들기, 단계별) / `diagnostic`(진단, 미사용). ⚠️ `build`면 content·채점 방식이 다름 (3-5b) |
| `title` | varchar(160) | 차시 제목 |
| `content` | jsonb | **AI 생성 교재 전문 (⚠️ 정답 포함 — 3-5절, 주의사항 9절)** |
| `model` | varchar(40) | 사용 모델 (`claude-sonnet-5` 등) |
| `input_tokens` | int | 입력 토큰 (실측) |
| `output_tokens` | int | 출력 토큰 (실측) |
| `cost_krw` | numeric(10,2) | **이 차시 생성·채점·질문에 든 원가(원) 실측 누계** |
| `gen_ms` | int | 생성 소요 시간(ms) |
| `status` | varchar(20) | `ready`(풀이 대기) / `completed`(완료) |
| `active_ms` | int | **차시 전체 활동 시간(ms)** — 학생이 실제 집중한 시간(자리 비운 시간 제외). 0이면 미측정 |
| `analysis` | jsonb null | 완료 시 분석 결과 (3-4절 구조) |
| `created_at` | timestamptz | 생성 시각 |

### 3-3. `student_game_explore_response` — 문항 풀이·힌트·질문 기록

| 컬럼 | 타입 | 설명 |
|---|---|---|
| `id` | bigint PK | |
| `unit_id` | bigint FK→unit | 소속 차시 (ON DELETE CASCADE) |
| `item_index` | int | 차시 안 문항 순번 (0부터) |
| `answer` | text null | 학생 답 (보기 번호 or 입력값 or 서술 텍스트) |
| `is_correct` | bool null | 정답 여부. **null이면 이 행은 "궁금해 질문" 기록** |
| `hint_level` | int | 사용한 최대 힌트 단계 (0~3) |
| `elapsed_ms` | int null | **그 문항 활동 시간(ms)** — 처음 손댄 순간부터 답 제출까지, 자리 비운 시간 제외. null이면 미측정 |
| `question` | text null | "궁금해요"로 물어본 질문 |
| `question_answer` | text null | AI가 준 답 |
| `created_at` | timestamptz | |

> **중요:** `response` 행은 **세 종류**가 섞여 있다. 소속 차시의 `unit.kind`로 구분해야 한다.
> - **채점 응답** (`unit.kind='lesson'`): `is_correct` not null = 문제 정오답, `answer` 채워짐, `question` null.
> - **질문("궁금해요")** (모든 kind): `question`/`question_answer` 채워짐, `is_correct`는 null.
> - **⚠️ 만들기 단계 완료** (`unit.kind='build'`): `is_correct=true` + `item_index`=단계번호 = **"그 단계 완료 체크"**. 정답이 아니다!
>   `answer='done'`. 만들기 미션에서 `is_correct`를 "정답"으로 세면 안 된다 — "완료한 단계 수"다.
>
> 쿼리 시: `WHERE is_correct IS NOT NULL`(채점/완료) · `WHERE question IS NOT NULL`(질문).
> **정답률을 볼 때는 반드시 `unit.kind='lesson'`으로 좁혀라** (build는 정답 개념이 없다).

### 3-4. JSONB 상세 구조

**`journey.plan`** (미션 계획):
```json
{
  "refuse": false,
  "mode": "learn",              // ★ "learn"(개념+문제) 또는 "build"(만들기). 미션 형식 판정 = plan->>'mode'
  "comment": "학생에게 건네는 반응 1~2문장",
  "title_suggestions": ["제목후보1","제목후보2","제목후보3"],
  "format": "진행 방식 한 문장",
  "n_sessions": 5,
  "sessions": [ {"seq":1,"title":"차시 제목","goal":"이 차시 목표 한 줄"}, ... ],
  "_meta": {"model":"claude-sonnet-5","input_tokens":966,"output_tokens":4271,"cost_krw":18.98,"gen_ms":9900}
}
```
- 계획한 총 차시 수 = `plan->>'n_sessions'`. 진행률 계산의 분모로 사용.
- **미션 형식** = `plan->>'mode'` (`learn`/`build`). 없으면 `learn`. (unit.kind와 일치)

**`journey.level_estimate`** (수준 추정): `{"level":1~5, "summary":"한 줄 요약", "focus":["다질 개념", ...]}`

**`unit.analysis`** (차시 분석):
```json
{
  "summary": "오늘의 정리 2문장",
  "strengths": ["잘한 것", ...],
  "to_review": ["다시 다질 개념", ...],
  "next_direction": "다음 차시에서 할 것",
  "next_level_delta": -1,        // 난이도 조정: 내림(-1)/유지(0)/올림(1)
  "n_correct": 3,                // lesson: 맞힌 문항 수 / build: 완료한 단계 수
  "n_items": 4                   // lesson: 총 문항 수 / build: 총 단계 수
}
```
- **`lesson` 차시 정답률 = `n_correct / n_items`**. 관리자 대시보드 핵심 지표.
- **`build` 차시는 `n_correct/n_items` = "완료율"**(정답률 아님). `strengths`/`to_review`는 build에선 비어 있음.
- 라벨을 붙일 때 `unit.kind`로 "정답률(lesson)" vs "완료율(build)"을 구분해 표시할 것.

### 3-5. `unit.content` 구조 (문항·정답 포함)

```json
{
  "title": "차시 제목",
  "blocks": [
    {"type":"say","text":"교재 설명 문단"},
    {"type":"problem","item": { ...문항... }},
    ...
  ],
  "closing": "차시 마무리 격려"
}
```
문항(`item`) 구조:
```json
{
  "kind": "choice|input|explain",
  "q": "문제 텍스트",
  "choices": ["보기1","보기2","보기3"],   // choice일 때만
  "answer_index": 0,                       // ⚠️ 정답 (choice)
  "answer_numeric": 8,                     // ⚠️ 정답 (input)
  "solution_expression": "32/4",           // 정답 계산식
  "expected_points": ["핵심포인트"],        // explain일 때 채점 기준
  "concept": "이 문항이 확인하는 개념",       // ★ item_index 순서와 매칭
  "hints": ["힌트1","힌트2","힌트3"],
  "explain": "정답 해설",
  "visual_hint": {"type":"bar_split","total":12,"filled":9,"caption":"..."}  // 선택
}
```
- `content.blocks` 중 `type=="problem"` 인 것들의 **순서(0부터)** 가 `response.item_index`와 일치한다.
  → "몇 번 문항에서 틀렸나"를 개념명으로 바꾸려면 이 매칭을 이용한다.
- ⚠️ `answer_index`·`answer_numeric`·`solution_expression`·`explain`은 **정답**이다. 관리자는 봐도 되지만
  학생/학부모에게 노출되는 화면에는 넣지 말 것 (9절).

### 3-5b. `unit.content` — **만들기(build)** 차시 구조 (kind='build')

`kind='build'`이면 content가 위(3-5)와 **완전히 다르다.** `blocks`/`items`가 없고 `steps`가 있다:
```json
{
  "title": "차시 제목",
  "intro": "시작 인사",
  "steps": [
    {"title":"단계 제목","desc":"설명","code":"따라 칠 코드","lang":"python","success":"이렇게 되면 성공"},
    ...
  ],
  "full_code": "완성 코드 전체",
  "closing": "마무리"
}
```
- **정답·채점 없음.** 학생은 단계를 따라 만들고 "완료했어요"를 체크한다.
- **완료한 단계** = `response`에 `item_index`=단계번호, `is_correct=true`, `answer='done'` 행이 있음.
- 진행률 = 완료 단계 수 / `jsonb_array_length(content->'steps')`.
- `code`는 교재이므로 정답 취급 안 함(노출 OK). raw HTML은 없음(구조화 데이터만).

### 3-6. 관계도
```
users (공유) ─1:N─ student_game_explore_journey ─1:N─ student_game_explore_unit ─1:N─ student_game_explore_response
  │                     (미션)                          (차시)                        (풀이·질문)
  └─ center_id → centers (공유)   ← 센터 소속 판정
```

---

## 4. 미션 상태(status) 정의 — 수명주기

| status | 뜻 | 관리자에게 보이는 방식 |
|---|---|---|
| `draft` | AI가 계획만 제안, 학생이 아직 시작(컨펌) 안 함 | "계획 검토 중" |
| `active` | 진행 중 (차시 풀이 중). **동시 최대 3개** | "진행 중" — 모니터링 핵심 |
| `paused` | 학생/관리자가 보류 (진행 슬롯 반환) | "보류" |
| `done` | 계획한 차시 전부 완료 (완주) | "완주 보관함" |

- 진행률(%) = (완료된 unit 수 / `plan.n_sessions`) × 100. draft는 0%.
- "마지막 활동일" = 그 미션의 unit·response 중 가장 최근 `created_at`.

---

## 5. 관리자가 **볼 것** (모니터링 요구사항)

### 5-1. 센터 대시보드 (메인) — 우리 센터 학생 한눈에
학생별 1행 테이블. 컬럼 제안:
- 학생 이름 / 학년
- 진행 중 미션 수 · 완주 미션 수
- **마지막 활동일** (오래됐으면 이탈 신호)
- **막힘/개입 신호 뱃지** (5-3 정의)
- 누적 AI 원가(원)

### 5-2. 학생 상세 — 미션·차시 파고들기
- 미션 목록 (제목, **형식 배지 learn/build**, **언어 배지 ko/en/zh/vi**, 상태, 진행률, 원문 `source_script`)
- 미션 클릭 → 차시별: 순번·제목·상태·원가·AI 분석 요약(`analysis.summary`)
  - `lesson` 차시: **정답률(n_correct/n_items)** + 문항별 정오답·힌트·학생 답
  - `build` 차시: **완료율(완료 단계/전체 단계)** — 정답률 아님. 단계별 소요 시간으로 어디서 오래 걸렸는지 확인
- **"궁금해요" 질문 내역** — 학생이 뭘 궁금해했는지 (수업 개입에 유용). 다국어 미션이면 질문·답도 그 언어일 수 있음

### 5-3. "개입 신호" 정의 (자동 강조용, 사장님 승인 필요)
- **이탈**: 마지막 활동 N일(제안 7일) 경과 & 미완주 미션 존재
- **막힘**: 한 차시 정답률 < 50%, 또는 힌트 3단계까지 쓰고도 오답
- **방치**: `paused` 상태 장기(제안 14일)
- **비용 급증**: 학생 하루 원가가 임계(제안값 협의) 초과
- **시간 기반(신규)**: `elapsed_ms`/`active_ms` 활용
  - **한 문항에 너무 오래**(예: `elapsed_ms` > 3분) → 막힘 신호
  - **너무 짧게**(예: `elapsed_ms` < 3초인데 오답) → 찍기·집중 부족 의심
  - **차시 전체 시간**(`active_ms`) → 집중도·피로·난이도 적정성. 계획 15분 대비 지나치게 길거나 짧으면 주목
  - ⚠️ 값은 **활동 시간**(자리 비운 시간 제외)이므로 순수 학습 몰입 시간에 가깝다. 0/null은 미측정(구버전 데이터)

### 5-4. 비용 모니터링 (P0 실측 목적)
- 센터 전체 / 학생별 / 일자별 원가·토큰 누계. `cost_krw`는 **이미 실측 저장**돼 있어 SUM만 하면 됨.

---

## 6. 관리자가 **할 것** (관리 액션)

| 액션 | 내용 | 구현 |
|---|---|---|
| 미션 **보류/재개** | 진행 중 미션 잠시 멈춤/재개 (`active`↔`paused`) | 상태 변경 |
| 미션 **정리(삭제)** | 잘못 만든 미션 제거 | ⚠️ 삭제 시 unit·response **CASCADE 삭제**. 되도록 지양, 확인창 필수 |
| **부적절 콘텐츠 차단** | 학생이 이상한 주제로 만든 미션 정지 | 보류 처리 + (선택) 사유 기록 |
| (선택) **이용 한도 조정** | 학생별 동시 진행 개수·일일 생성 한도 변경 | 현재 코드 상수(아래) — P1에서 설정화 필요 |

- 현재 게임 코드 상수(참고): 동시 진행 `_ACTIVE_LIMIT = 3`, 하루 AI 생성 `_DAILY_GEN_CAP = 12`.
  학생별로 다르게 주려면 게임팀이 설정 테이블/컬럼을 추가해야 함 → **P1 협의 항목**.
- **권장:** 관리 액션 1차 범위는 **보류/재개 + 부적절 차단**까지. 하드 삭제·한도 조정은 신중히.

---

## 7. 권한 — 센터관리자는 "자기 센터 학생만"

- 미션(journey)에는 center_id가 **없다.** → **학생(`users.center_id`)을 조인해서 필터**한다.
  (게임 앱도 `users.center_id`로 센터 소속을 판정함 — 기존 booking/admin의 센터-학생 매핑 그대로 사용)
- 슈퍼관리자(본사)는 전체, 센터관리자는 `users.center_id = 본인 센터`로 스코프 제한.
- 관리 액션도 반드시 **대상 학생이 본인 센터 소속인지 검증** 후 수행.

---

## 8. 구현 방식 — 두 가지 옵션

### 옵션 A. DB 직접 접근 (권장: 조회 전부 + 단순 상태변경)
- **조회**: `student_game_explore_*` 테이블 SELECT (읽기 전용 — 100% 안전, 11절 SQL 참고).
- **상태 변경(보류/재개/차단)**: `UPDATE student_game_explore_journey SET status=... WHERE id=... AND user_id IN (본인 센터 학생)`.
  - 삭제는 CASCADE 주의. 되도록 상태(`paused`)로 처리하고 하드 삭제는 피한다.
- 장점: 별도 API 없이 바로 가능. 단점: 게임 쪽 비즈니스 로직(3개 제한 등)을 admin이 중복 관리하게 됨.

### 옵션 B. 게임 서비스 API 호출
- 게임 서비스에 **관리자 전용 엔드포인트**를 추가로 열어 admin이 호출 (예: `POST /api/admin/explore/journey/{id}/pause`).
- 현재 게임 explore API는 **학생 세션 인증** 기준이라, 관리자 호출용은 **새로 만들어야 함** (서비스 간 인증 키 필요).
- 장점: 제한·검증 로직 한 곳(게임)에 집중. 단점: 게임팀 개발 필요.
- **권장 조합:** 대시보드 **조회는 옵션 A(직접 SELECT)**, 관리 **쓰기 액션이 복잡해지면 옵션 B**로 게임팀과 협의.

> 게임 서비스 접속 정보: SSH 별칭 `kevinsaem`, 코드 `/opt/game/`, 포트 8700, 서비스명 `game`.
> 관리자 엔드포인트 신설이 필요하면 게임팀(이 저장소)에 요청.

---

## 9. 주의사항 (반드시 지킬 것)

1. **정답 노출 금지**: `unit.content` 안 `answer_index`/`answer_numeric`/`solution_expression`/`explain`은 정답.
   관리자 내부 화면엔 표시해도 되지만, 학생·학부모가 보는 화면엔 절대 넣지 말 것.
2. **정직성(사장님 원칙)**: 가짜·더미 숫자 금지. 데이터 없으면 "아직 없음/0"으로. 진행률·정답률은 실데이터로만.
3. **프라이버시**: `source_script`(학생 원문)·질문 내역은 개인 학습 데이터. 센터 범위 밖 노출 금지.
4. **DB 규칙**: 기존 테이블·컬럼 ALTER/DROP 금지. 새 테이블 필요 시 `student_game_*`/`game_*` 접두사 + 게임팀 협의.
5. **삭제 주의**: journey 삭제는 unit·response까지 CASCADE. 학생 학습 이력이 통째로 사라진다 — 확인창·보류 우선.
6. **비용**: 조회는 비용 0. **관리자가 미션을 새로 생성·재생성시키는 기능은 넣지 말 것** (AI 유료 호출 발생) —
   생성은 학생 행동으로만. 필요하면 사장님 승인 후 게임팀과 별도 설계.

---

## 10. 화면 제안 (이미 승인된 "선생님 대시보드" 방향과 일치)

기획 단계에서 사장님이 승인한 제안 #6 "선생님 대시보드 — 학생별 막힌 지점 표시, 수업 개입 포인트"와
시안 H "학생별 진행·막힌 지점·이탈 신호 테이블"을 관리자 버전으로 구현하는 것이다.

```
┌ 센터관리자 · 지식 탐험 현황 ─────────────────────────────┐
│  [센터: OO캠퍼스 ▾]   진행 중 12 · 완주 5 · 개입 필요 3   │
├──────────────────────────────────────────────────────────┤
│ 학생      학년  진행/완주  마지막활동   신호      원가     │
│ 김민준    초6    2 / 1     오늘         —        ₩420    │
│ 이서연    초5    1 / 0     8일 전   🔴이탈       ₩180    │
│ 박도현    초6    3 / 0     어제     🟡막힘(비율) ₩610    │
│ ...                                                        │
└──────────────────────────────────────────────────────────┘
  행 클릭 → 학생 상세 (미션→차시→문항, 궁금해 질문, AI 분석)
```
- 톤/디자인은 booking/admin 기존 디자인 시스템을 따르면 됨(게임 사이트 발로란트 톤과 별개).

---

## 11. 바로 쓸 수 있는 예시 SQL

> 파라미터: `:cid` = 센터 id, `:journey_id`, `:days` 등.

**(A) 센터 학생별 진행 현황 (대시보드 메인)**
```sql
-- ⚠️ unit과 조인하면 미션이 차시 수만큼 늘어난다(fan-out).
--    미션 개수는 반드시 count(DISTINCT j.id)로 세야 정확하다.
SELECT u.id, u.name, u.grade,
       count(DISTINCT j.id) FILTER (WHERE j.status = 'active') AS active_missions,
       count(DISTINCT j.id) FILTER (WHERE j.status = 'done')   AS done_missions,
       count(DISTINCT j.id) FILTER (WHERE j.status = 'paused') AS paused_missions,
       max(gu.created_at)                                      AS last_activity,
       coalesce(sum(gu.cost_krw), 0)                           AS total_cost_krw
FROM users u
LEFT JOIN student_game_explore_journey j ON j.user_id = u.id
LEFT JOIN student_game_explore_unit    gu ON gu.journey_id = j.id
WHERE u.center_id = :cid
GROUP BY u.id, u.name, u.grade
HAVING count(j.id) > 0
ORDER BY last_activity DESC NULLS LAST;
```

**(B) 한 학생의 미션 목록 (형식·언어·진행률 포함)**
```sql
SELECT j.id, j.title, j.status, j.source_script,
       coalesce(j.plan->>'mode','learn')                             AS mode,     -- learn | build
       j.language,                                                                 -- ko|en|zh|vi
       (j.plan->>'n_sessions')::int                                   AS planned,
       count(u.*) FILTER (WHERE u.status = 'completed')               AS completed,
       coalesce(sum(u.cost_krw), 0)                                   AS cost_krw,
       j.created_at
FROM student_game_explore_journey j
LEFT JOIN student_game_explore_unit u ON u.journey_id = j.id
WHERE j.user_id = :user_id
GROUP BY j.id
ORDER BY j.id DESC;
```

**(C) 한 미션의 차시별 결과** — lesson=정답률 / build=완료율(라벨을 kind로 구분)
```sql
SELECT u.seq, u.title, u.kind, u.status,
       (u.analysis->>'n_correct')::int AS done_or_correct,   -- lesson:맞힌 수 / build:완료 단계
       (u.analysis->>'n_items')::int   AS total,             -- lesson:문항 수 / build:단계 수
       u.analysis->>'summary'          AS ai_summary,
       round(u.active_ms/60000.0,1)    AS minutes,
       u.cost_krw, u.created_at
FROM student_game_explore_unit u
WHERE u.journey_id = :journey_id
ORDER BY u.seq;
```

**(D) 막힌 지점 — 문항별 정오답·힌트 (⚠️ lesson 차시만)**
```sql
SELECT u.seq, r.item_index, r.is_correct, r.hint_level, r.answer, r.created_at
FROM student_game_explore_response r
JOIN student_game_explore_unit u ON u.id = r.unit_id
WHERE u.journey_id = :journey_id
  AND u.kind = 'lesson'          -- ★ build 제외 (build의 is_correct는 '단계 완료'라 정답 아님)
  AND r.is_correct IS NOT NULL
ORDER BY u.seq, r.item_index;
-- "힌트 다 쓰고도 오답" = hint_level = 3 AND is_correct = false
-- 문항 개념명은 u.content->'blocks' 의 problem item 순서(item_index)와 매칭해 추출
```

**(E) "궁금해요" 질문 내역**
```sql
SELECT u.seq, r.question, r.question_answer, r.created_at
FROM student_game_explore_response r
JOIN student_game_explore_unit u ON u.id = r.unit_id
WHERE u.journey_id = :journey_id
  AND r.question IS NOT NULL
ORDER BY r.created_at;
```

**(F) 이탈 신호 — 오래 활동 없는 미완주 미션**
```sql
SELECT u2.id, u2.name, j.id AS journey_id, j.title, last_act
FROM (
  SELECT j.id, j.user_id, j.title,
         (SELECT max(created_at) FROM student_game_explore_unit WHERE journey_id = j.id) AS last_act
  FROM student_game_explore_journey j
  WHERE j.status IN ('active','paused')
) j
JOIN users u2 ON u2.id = j.user_id
WHERE u2.center_id = :cid
  AND (last_act IS NULL OR last_act < now() - (:days || ' days')::interval);
```

**(G) 센터 일자별 AI 원가·토큰 (비용 모니터링)**
```sql
SELECT date(u.created_at) AS d, count(*) AS units,
       sum(u.cost_krw) AS krw, sum(u.input_tokens) AS in_tok, sum(u.output_tokens) AS out_tok
FROM student_game_explore_unit u
JOIN student_game_explore_journey j ON j.id = u.journey_id
JOIN users us ON us.id = j.user_id
WHERE us.center_id = :cid
GROUP BY 1 ORDER BY 1 DESC;
```

**(I) 학습 소요 시간 — 문항별·차시별 (활동 시간)**
```sql
-- 문항별 소요 시간 (초) + 정오답 + 힌트: 오래 걸린 문항 = 막힌 지점
SELECT u.seq, r.item_index,
       round(r.elapsed_ms / 1000.0, 1) AS sec,
       r.is_correct, r.hint_level
FROM student_game_explore_response r
JOIN student_game_explore_unit u ON u.id = r.unit_id
WHERE u.journey_id = :journey_id
  AND r.is_correct IS NOT NULL
ORDER BY u.seq, r.item_index;

-- 차시별 총 학습 시간(분) — 계획 15분 대비 확인
SELECT u.seq, u.title,
       round(u.active_ms / 60000.0, 1) AS minutes,
       (u.analysis->>'n_correct')::int AS n_correct,
       (u.analysis->>'n_items')::int   AS n_items
FROM student_game_explore_unit u
WHERE u.journey_id = :journey_id AND u.status = 'completed'
ORDER BY u.seq;

-- 학생별 평균 문항 시간 (센터 전체) — 너무 길면 어려움, 너무 짧으면 찍기
SELECT us.id, us.name,
       round(avg(r.elapsed_ms) / 1000.0, 1) AS avg_sec_per_item,
       count(*) AS items
FROM student_game_explore_response r
JOIN student_game_explore_unit u ON u.id = r.unit_id
JOIN student_game_explore_journey j ON j.id = u.journey_id
JOIN users us ON us.id = j.user_id
WHERE us.center_id = :cid AND r.elapsed_ms IS NOT NULL
GROUP BY us.id, us.name
ORDER BY avg_sec_per_item DESC;
```

**(H) 관리 액션 — 보류 처리 (센터 소속 검증 포함)**
```sql
UPDATE student_game_explore_journey j
SET status = 'paused'
FROM users u
WHERE j.id = :journey_id
  AND j.user_id = u.id
  AND u.center_id = :cid       -- 본인 센터 학생만
  AND j.status = 'active';
```

---

## 12. 향후(P1) 협의 항목 — 지금은 몰라도 됨
- 학생별 이용 한도(동시 개수·일일 생성) 개별 설정 → 게임 쪽 설정 테이블 필요.
- 관리자 개입 메모/기록 저장이 필요하면 새 테이블 `student_game_explore_admin_note` 신설 (게임팀 협의).
- 수강권↔토큰 소진 수익모델 연동(별도 수강권 구매 → 토큰 충전 → 차시당 1개 소진)은 별도 설계 진행 중.

---

## 13. 문의
- 게임 서비스/DB 스키마 관련: 이 저장소(kevinsaem_students_gameweb) 게임팀.
- 참고 문서: `docs/PLAN_ai_explorer_textbook.md`(기획 전체), `docs/RESUME_HERE.md`(운영 현황).
</content>
