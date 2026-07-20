# 케빈샘AI코딩학원 — 모바일 사이트 신규 프로젝트 핸드오프

> 이 문서 하나로 새 프로젝트를 시작할 수 있도록 모든 필수 컨텍스트를 담음.
> 새 모바일 사이트는 **별도 도메인 + 별도 리포지토리 + 별도 코드베이스**.
> 백엔드 API와 DB는 기존 PC 사이트(`game.kevinsaem.com`)와 **공유**.
>
> 작성: 2026-06-23 · 소스: `/Users/kevin/project/kevinsaem_students_gameweb` (PC 게임형 사이트)

---

## 1. 프로젝트 한 줄

**케빈샘AI코딩학원 수강생(초·중·고·성인) 전용 학습 관리 모바일 사이트.**
초·중학생이 주 사용자. 자기 학습 활동을 기록·확인·자랑하는 일상용 사이트.

PC 사이트는 시네마틱 게임 톤(미션 만들기·FUTURE STACK 등 비행 슈팅 게임), 모바일은 그 게임 페이지는 **제외**하고 **컨텐츠·기록·소통 위주**로 가볍게 간다.

---

## 2. 도메인·인프라

| 항목 | 값 |
|---|---|
| 새 모바일 도메인 (예시) | `m.kevinsaem.com` 또는 `app.kevinsaem.com` (사장님 결정) |
| 백엔드 API 도메인 | `game.kevinsaem.com` (기존 — 공유) |
| 학원 본원 사이트 | `www.kevinsaem.com` |
| 카페24 SSH 별칭 | `kevinsaem` (key 등록 완료) |
| 운영 서버 코드 위치 | `/opt/game/` (FastAPI, port 8700) |
| systemd 서비스 | `systemctl status game` |
| DB | 카페24 PostgreSQL (booking·admin·game 모두 공유) |

새 모바일 프로젝트는 **자체 백엔드 없이** 기존 `game.kevinsaem.com/api/*` 만 호출하는 **순수 프론트엔드**로 구현 가능. CORS 설정만 추가하면 됨.

---

## 3. 권장 기술 스택 (모바일 신규)

### 옵션 A — 가벼운 PWA (추천)
- **Vite + Vanilla JS + Alpine.js + Tailwind** (기존 PC 사이트와 동일 단순함)
- **PWA manifest + service worker** — 홈 화면 설치, 오프라인 대응
- 백엔드 fetch로 같은 API 호출

### 옵션 B — Flutter (사장님 글로벌 CLAUDE.md 권장 스택)
- Dart + Flutter
- iOS·Android 단일 코드
- 카페24 API 호출만 하면 됨
- 푸시 알림·앱스토어 가능

**추천**: 일단 **A (PWA)** 로 시작 → 사용량 늘어나면 B로 전환. PWA는 1~2주, Flutter는 4~6주.

---

## 4. 디자인 시스템 (사장님 결정 누적)

### 컨셉
- **단순·깔끔·고급** (사장님이 매번 강조)
- **이모지 컬러풀 아이콘 금지** — 시안 단색 SVG 라인 아이콘만
- **영어 약자 최소화** — 한글 우선, 영문은 부제로

### 컬러 토큰 (다크 톤 기준)
```
--bg-primary:     #070a10   /* 메인 배경 */
--bg-secondary:   #0a0d14   /* 카드·헤더 */
--bg-tertiary:    rgba(18,24,32,.85)  /* 카드 그라데이션 */
--ink-hi:         #F5F7FA   /* 큰 글자 */
--ink:            #B0B6C5   /* 본문 */
--ink-low:        #6E7385   /* 보조 */
--ink-dim:        #4A4F60   /* 흐린 보조 */
--cyan:           #3FD7C9   /* 메인 액센트 (밝은 시안) */
--cyan-soft:      #9BE8E0
--cyan-deep:      #1A8B82
--gold:           #F4C430   /* 보조 액센트 (골드) */
--danger:         #FF6B6B
```

라이트 톤 (지갑·연구실 등):
```
--paper:          #FFFFFF
--paper-warm:     #FBF8F1
--line:           #ECE6D6
--gold-deep:      #B8943C
```

### 폰트
- **Pretendard** (한글 본문, weight 400~900)
- **JetBrains Mono** (숫자·HUD·코드 표시)
- iOS Safari 폴백: `Apple SD Gothic Neo` → `Malgun Gothic` → `Noto Sans KR`

### 아이콘 원칙
- **모든 아이콘은 단색 SVG line icon** (Phosphor / Lucide / Heroicons 스타일)
- stroke-width 1.6, currentColor 사용
- 카테고리 구분은 색 도트(시안/골드/핑크) 또는 한글 라벨로

---

## 5. 인증·세션 정책

### 로그인
- **이름 + 4자리 PIN** (전화·이메일·SNS X)
- 동명이인은 PIN으로 자동 구분
- 5회 실패 잠금 정책 **없음** (학생들 잠금 풀어달라 자주 요청 → 사장님 제거 결정)
- `POST /api/auth/login` → `{name, pin}` → 세션 쿠키 발급

### 세션
- Cookie 기반 (`SESSION_COOKIE_NAME`, 28일 max-age)
- 모든 학생 보호 API는 `Depends(get_current_student)` 통해 인증
- 모바일에서도 `credentials: 'same-origin'` 으로 호출 (다른 도메인이면 `'include'` + 백엔드 CORS 설정 필요)

### 회원가입
- `POST /api/auth/signup` — 이름·닉네임·휴대폰·PIN·학년·학교·학부모 전화
- `enrollment_status='waiting'` 으로 생성 → 사장님이 결제 확인 후 `'active'`

### 테스트 계정 (개발용)
- 이름: `테스트학생` · PIN: `1234` · user_id #75

---

## 6. P/C/W 자산 시스템

### 활동 포인트 P (학습 활동 적립)
- `student_game_point_log` 테이블에 양수/음수 로그 누적
- 잔액 = `SUM(delta_p)`
- 적립 룰 14종 — `/api/wallet/points` 응답의 `rules` 또는 `app/core/point_rules.py`
  - 매일 첫 로그인 +1 (일 1)
  - 학원 수업 출석 +20 (일 1)
  - 미션 카드 1개 완료 +5 (일 12)
  - 연구노트 작성 +10 (일 5)
  - 작품 업로드 +50 (일 3) / 첫 작품 +30 (1회)
  - 작품 승인 +100
  - 친구 작품 좋아요 +1 (일 5) / 첫 좋아요 +10
  - 좋아요 받음 +2 (일 10)
  - 7일/30일 연속 출석 +50/+300
  - 주간 100P 달성 보너스 +50
  - FUTURE STACK 한 판 +5 / 새 칭호 +10 / 마스터 +50

### 재료비 C (학원 재료 잔액 — 원 단위)
- `users.material_balance` (unified DB 공유)
- 충전·차감 로그 `material_ledger` — booking/admin이 INSERT
- 모바일에서는 **읽기만** 가능 (충전은 학원 카운터)

### 캐시 W (P를 변환한 게임 머니)
- `student_game_cash_log` 테이블, `SUM(delta_w)` = 잔액
- 환율: **10P = 1W**, 일 한도 200W
- `POST /api/wallet/convert {amount_p}` 로 변환
- 마켓 구매에 사용

### 티어 (누적 P 기반)
- 씨앗(0) · 브론즈(100) · 실버(500) · 골드(1500) · 플래티넘(3500) · 다이아(7000)
- `/api/game/lobby` 응답의 `tier` 필드 (key·label·next_label·to_next)

---

## 7. 5개 핵심 메뉴 기능 정의서

### 메뉴 ① 로비 (Lobby) — 일일 진입점

**핵심 가치**: "오늘 뭐 했는지 / 뭐 해야 하는지" 한눈에.

**구성 요소**:
1. **상단 헤더** — 학원 로고·이름·로그아웃
2. **에이전트 카드** — 9 캐릭터 중 선택한 본인 캐릭터·닉네임·티어·연속 출석
3. **티어 진행바** — 다음 티어까지 남은 P
4. **오늘 활동 목표 진행바** — 오늘 적립 P / 일일 목표(50)
5. **자산 카드 4종** — P(활동 포인트)·C(재료비)·W(캐시)·미래 스택 게임 진입
6. **오늘의 작전 카드** — 시간표대로 미션 출력. 작품(plaza) 미션은 외부 URL로 새창 진입
7. **공지(NOTICES)** — 클릭 시 모달 (모바일에선 자동 팝업 X — 본문 가림 방지)
8. **하단 탭바** (모바일 한정) — 로비·광장·연구실·지갑

**API**:
- `GET /api/auth/me` — 본인 정보
- `GET /api/game/lobby` — 자산·티어·streak·오늘 미션·세션 상태·공지 통합
- `GET /api/game/notices/{id}` — 공지 상세

**모바일 결정 사항**:
- 게임 진입 CTA (미션 만들기·FUTURE STACK) **차단** — "PC에서 플레이" 안내 또는 비활성 회색
- 캐릭터 9명 가로 스크롤 / 본인 캐릭터 큰 사진
- 헤더 P/C/W 칩은 숨김 (자산 큰 카드가 본문에 있으니 중복)

---

### 메뉴 ② 미션 만들기 (Mission) — **모바일 1단계 제외**

**현재 PC**: 1인칭 비행 슈팅 게임 (`mission-dogfight.html`) + 카드 선택형 `mission-pick.html`. 마우스·키보드 필수.

**모바일 1단계**: 진입 자체 차단, "PC에서 플레이" 안내만.

**모바일 2단계(향후)**: 별도 터치 UX 게임 또는 가벼운 카드 선택 폼.

**참고 API** (모바일 진입 시 필요 시):
- `GET /api/game/textbooks` — 학원 채택 교재 목록
- `POST /api/game/mission/today` — 오늘 미션 등록 (mode='regular'|'free')

---

### 메뉴 ③ 오늘의 리포트 (Today Report) — **모바일 핵심 기능**

**핵심 가치**: 학생이 오늘 자기가 한 일을 한 줄씩 적고 AI가 정리.

**구성 요소**:
1. **오늘 등록 미션 목록** — 각 미션별로 본문 작성 칸
2. **단어 슈팅 결과** (PC 게임에서 격추한 키워드) — 모바일에선 빈 상태 또는 직접 입력
3. **AI 코파일럿 초안** — `POST /api/game/report/ai-draft` (Claude API)
4. **사용자 직접 작성·수정**
5. **저장·완료** → 일일 노트 1건 완성

**API**:
- `GET /api/game/report/today` — 오늘 등록 미션 + 기존 작성본
- `POST /api/game/report/ai-draft` — 키워드 → AI 한 문단
- `POST /api/game/report/today` — 미션별 본문 저장
- `GET /api/game/report/custom-words` / `POST` — 학생 추가 단어 재사용

**모바일 디자인**:
- 미션 카드 1개씩 풀스크린 작성
- 키워드 칩 탭으로 단어 슈팅 대체
- AI 초안 버튼 한 번 누르면 자동 채워줌
- 저장 후 연구실 노트로 이동

**적립**: 본문 작성 시 +10P (일 5회) · 첫 노트 +20P (평생 1회)

---

### 메뉴 ④ 나의 연구실 (My Lab) — **모바일 핵심 기능**

**핵심 가치**: 학생 개인 공간. 노트·작품·꾸미기·공유.

**구성 요소**:
1. **대문(cover)** — 9개 프리셋 + 학생 직접 업로드(승인제)
2. **프로필** — 닉네임·캐릭터·소개·학년 칩·연구실 슬러그
3. **공개/비공개 토글** + 공유 URL (`/lab/{slug}`)
4. **탭 4종**:
   - **연구노트** — 회차별 노트 (수강권 그룹화)
   - **내 작품** — 작품 CRUD + 심사 제출 (외부 URL + 썸네일)
   - **자료 보관함** — 준비중 (Phase 2)
   - **자산 금고** — P/C/W 통합 표시
5. **공유 버튼** — 카톡·URL 복사 (공개 채널만)

**API**:
- `GET /api/lab/me` — 본인 채널 정보
- `PATCH /api/lab/me` — 슬러그·이름·소개·대문·공개 변경
- `POST /api/lab/me/cover-upload` — 대문 이미지 업로드 (5MB 이내 JPG/PNG/WEBP)
- `POST /api/lab/me/check-slug` — 슬러그 사전 검증
- `GET /api/lab/research-notes/recent` — 최근 노트
- `GET /api/lab/research-notes/by-session/{id}` — 회차 상세
- `GET /api/lab/research-notes/list` — 전체 (수강권 그룹화)
- `GET /api/lab/works` — 본인 작품 목록
- `POST /api/lab/works` — 새 작품 등록 (draft)
- `PATCH /api/lab/works/{id}` — 수정 (draft·rejected만)
- `DELETE /api/lab/works/{id}` — 회수
- `POST /api/lab/works/{id}/submit` — 심사 제출
- `POST /api/lab/works/upload-thumbnail` — 썸네일 업로드

**모바일 결정 사항**:
- 탭은 가로 스크롤
- 작품 카드 2열 그리드
- 대문 이미지 1:4 → 모바일은 1:2 정도로 줄임
- 공유 시 system share sheet 사용 (navigator.share)

**적립**: 작품 업로드 +50P (일 3) · 첫 작품 +30P · 작품 승인 +100P

---

### 메뉴 ⑤ 메이커 광장 (Maker Plaza) — **모바일 핵심 기능**

**핵심 가치**: 친구들의 작품을 보고 좋아요·체험하는 공간.

**구성 요소**:
1. **상단 BEST 스포트라이트** — 좋아요 수 1위 작품 자동 부각
2. **필터** — 카테고리(전체·game·web·app·code) · 학년대(초·중·고·성인) · 정렬(latest·popular·hot)
3. **그리드** — 작품 카드 (썸네일·제목·작가·좋아요·조회수·체험하기 버튼)
4. **체험하기** — 외부 URL 새창 진입 (visit_count +1)
5. **좋아요** — 토글 (본인 작품 차단, 분당 30회 rate-limit)
6. **상세 모달** — 작품 상세·작가 정보·신고 버튼
7. **신고** — 5건 누적 시 자동 under_review + 슬랙 알림

**API**:
- `GET /api/game/plaza/items?cat=&grade=&sort=` — 목록
- `GET /api/game/plaza/items/{id}` — 상세
- `POST /api/game/plaza/items/{id}/like` — 좋아요 토글
- `POST /api/game/plaza/items/{id}/view` — 조회 기록 (UPSERT)
- `POST /api/game/plaza/items/{id}/visit` — 외부 URL 클릭 시
- `POST /api/game/plaza/items/{id}/report` — 신고

**모바일 결정 사항**:
- 그리드 2열
- 좋아요 버튼 큼직하게 (44px touch target)
- BEST 슬라이드는 1장씩 (현재 PC도 모바일 reflow 잘 됨)
- 신고는 햄버거 메뉴 안에 숨김

**적립**:
- 좋아요 누른 학생 +1P (일 5) · 첫 좋아요 +10P
- 좋아요 받은 학생 +2P (일 10)

---

## 8. 추가 메뉴 (모바일에 함께 옮길 것)

### ⑥ 지갑 — 활동 포인트 / 재료비 / 캐시 전환
- `/wallet/points.html` — 적립 룰표 + 누적 내역 + 티어
- `/wallet/materials.html` — 재료비 잔액 + 충전·사용 내역 (Phase 2)
- `/wallet/cash.html` — P→W 전환 폼 + 마켓·가방 진입

API: `/api/wallet/points`, `/api/wallet/materials`, `/api/wallet/cash`, `/api/wallet/convert`

### ⑦ 학원 마켓 + 내 가방
- `/market.html` — 카테고리 탭(캐릭터 꾸미기·게임 부스터·학원 굿즈) + 오늘의 할인 + 구매 모달
- `/inventory.html` — 보유 아이템 + 장착/사용/픽업 코드

API: `/api/market/items`, `/api/market/purchase`, `/api/market/inventory`, `/api/market/inventory/{id}/equip|use`

시드 아이템 9개:
- 디지털 5: NOVA 보라 스킨(200W), 콕핏 네온 시안(150W), 골드 프레임(100W), 무지개 트레일(250W), 개척자 뱃지(80W·100개 한정)
- 부스터 2: Auto-Lock(50W), Double Coin(80W)
- 학원 굿즈 2: 학원 스티커 팩(300W·50개), 1:1 멘토링 30분(1000W·20개)

### ⑧ 캐릭터 선택 (온보딩)
- 9 캐릭터 중 1명 선택. `POST /api/game/profile/character`

---

## 9. DB 공유 정책 (절대 위반 금지)

같은 카페24 PostgreSQL을 booking·admin·game이 공유.

**금지**:
- 기존 unified 테이블 (`users`, `centers`, `textbooks`, `class_sessions`, `point_transactions` 등) ALTER/DROP/INSERT(공유 정책 외) **절대 X**
- 모바일은 **읽기만**. 학생 데이터 수정·삽입은 모두 기존 백엔드 API 통해서.

**허용**:
- 새 테이블 신설 시 접두사 `student_game_*` 또는 `game_*` 만
- alembic version_table = `alembic_version_game` (booking과 충돌 방지)
- 멱등 마이그레이션 패턴 (`_has_table()` / `_has_column()`)

**현재 game 사이트 신설 테이블 17개**:
```
student_game_profile          — 캐릭터·온보딩
student_game_mission_plan     — 미션 계획
student_game_daily_quest      — 일일 퀘스트
student_game_mission_log      — 등록 미션 로그
student_game_session_stats    — 세션 통계(명중률·콤보)
student_game_mission_report   — 일일 리포트 1행
student_game_mission_report_item — 미션별 본문
student_game_report_word      — 학생 추가 단어
student_game_session_actual_time — 실제 수업 시작·종료
student_game_work_submission  — 작품 출품 마스터
student_game_work_review      — 심사 이력
student_game_work_like        — 좋아요
student_game_work_view        — 조회
student_game_work_report      — 신고
student_game_point_log        — P 증감
student_game_cash_log         — W 증감
student_game_purchase         — 구매
student_game_inventory        — 보유 아이템
student_game_future_stack_run — FS 게임 한 판
student_lab_channel           — 연구실 채널
game_notices                  — 공지
game_notice_views             — 공지 조회
game_market_item              — 마켓 상품
material_ledger               — 재료비 거래
```

---

## 10. 백엔드 API 전체 목록 (모바일에서 호출 가능)

### 인증
- `POST /api/auth/signup` · `POST /api/auth/login` · `POST /api/auth/logout` · `GET /api/auth/me`

### 게임/로비
- `GET /api/game/lobby` · `GET /api/game/profile` · `POST /api/game/profile/character`
- `POST /api/game/class-actual/start`
- `GET /api/game/textbooks`
- `GET /api/game/notices/{id}`

### 미션/리포트 (모바일 일부 사용)
- `POST /api/game/mission/today`
- `GET /api/game/report/today` · `POST /api/game/report/today`
- `POST /api/game/report/ai-draft`
- `GET|POST /api/game/report/custom-words` · `DELETE /api/game/report/custom-words/{id}`

### FUTURE STACK 게임 (모바일 1단계 제외)
- `POST /api/game/future-stack/run`

### 메이커 광장
- `GET /api/game/plaza/items` · `GET /api/game/plaza/items/{id}`
- `POST /api/game/plaza/items/{id}/like|view|visit|report`

### 나의 연구실
- `GET|PATCH /api/lab/me` · `POST /api/lab/me/check-slug` · `POST|DELETE /api/lab/me/cover-upload`
- `GET /api/lab/public/{slug}` · `GET /api/lab/public/{slug}/works`
- `GET /api/lab/research-notes/recent` · `/list` · `/by-session/{id}` · `/neighbors/{id}`
- `GET|POST /api/lab/works` · `PATCH|DELETE /api/lab/works/{id}` · `POST /api/lab/works/{id}/submit`
- `POST /api/lab/works/upload-thumbnail`

### 지갑
- `GET /api/wallet/points` · `GET /api/wallet/materials` · `GET /api/wallet/cash`
- `POST /api/wallet/convert`

### 마켓
- `GET /api/market/items` · `POST /api/market/purchase`
- `GET /api/market/inventory` · `POST /api/market/inventory/{id}/equip` · `/use`

### 인프라
- `GET /api/health`

---

## 11. 모바일 신규 프로젝트 — 시작 시 결정 필요 사항

| 결정 | 옵션 | 추천 |
|---|---|---|
| 도메인 | `m.kevinsaem.com` / `app.kevinsaem.com` / `study.kevinsaem.com` | `m.kevinsaem.com` |
| 기술 | PWA(Vanilla+Alpine+Tailwind) / Flutter / React Native | **PWA 먼저** (1~2주) |
| CORS 정책 | API 도메인과 다르면 백엔드에 도메인 추가 필요 | `m.*` 추가 |
| 게임 페이지 | 1단계 제외 / 2단계 터치 UX 신규 / Flutter 네이티브 | **1단계 제외** |
| 푸시 알림 | 1단계 없음 / FCM 적용 / 카톡 알림톡 | **2단계 FCM** |
| 오프라인 모드 | 정적 캐싱 / 풀 API 캐싱 | **정적만 (서비스워커)** |

---

## 12. 모바일 1단계 우선순위 페이지 (추천 작업 순서)

1. **로그인 / 회원가입** — 가장 먼저
2. **로비** — 자산·티어·오늘 미션·공지 한 화면
3. **나의 연구실** — 노트·작품·자산
4. **오늘의 리포트 작성** — AI 초안 + 본문 저장
5. **메이커 광장** — 친구 작품 + 좋아요·체험
6. **지갑 (P·C·W)** + **캐시 전환**
7. **학원 마켓 + 내 가방**
8. **캐릭터 선택** (온보딩)

**제외**: 미션 만들기 게임, FUTURE STACK 게임 (모바일 2단계)

---

## 13. 디자인 레퍼런스

### PC 사이트 (현재) — 시네마틱 다크
- https://game.kevinsaem.com
- 발로란트 풍, 시안 + 골드 액센트, 빅 타이포

### 모바일 신규 — 가벼운 다크 (게임 톤 일부 유지)
- Riot Mobile App · Genshin Impact 모바일 · Apex Legends Mobile
- 또는 더 친근한 톤: 듀오링고 · 클래스팅 (초·중학생 타깃이라 너무 무겁지 않게)

**사장님 강조 사항**:
- 화려한 컬러풀 이모지 아이콘 **절대 X**
- 단색 SVG 라인 아이콘
- 한글 우선, 영어는 부제로
- 단순·고급·정직 (가짜 데이터 X, 0이면 0으로)

---

## 14. 운영·배포 정보

### 배포 통로
- **반드시 `./scripts/deploy.sh` 만 사용** (PC 사이트 기준)
- rsync `--exclude='uploads/'` 강제 — 학생 데이터 보호
- 새 모바일 사이트도 동일 패턴의 deploy 스크립트 작성 권장

### 백업
- prod `/opt/game/uploads/` 매일 02:00 자동 백업 (7일치)
- `/usr/local/bin/game-backup-uploads.sh` + `/etc/cron.d/game-backup`
- DB는 `game_*` / `student_game_*` 테이블만 dump

### 슬랙 알림 (Webhook)
```
https://hooks.slack.com/services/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
```
- 의미 있는 완료: ✅
- 사장님 결정 분기점: ❓
- 장애: 🚨

### 옵시디언 노트 위치
- 원본: `/Users/kevin/Documents/project/{프로젝트명}/YYYY-MM-DD.md`
- Vault: `/Users/kevin/Documents/Obsidian Vault/03-Dev-Stack/{프로젝트명}/YYYY-MM-DD.md`

---

## 15. 사고 이력 (반드시 숙지)

### 2026-06-23 학생 썸네일 손실 사고
**원인**: rsync `--delete` 옵션 + `uploads/` exclude 누락. 로컬에 `work-thumbs/` 폴더 없는 상태에서 sync → prod 폴더 통째 삭제.
**손실**: 학생 작품 썸네일 9건 영구 손실. DB url만 남아 깨진 이미지.
**조치**: deploy.sh 스크립트 강제, 일일 백업 cron, CLAUDE.md 절대 규칙 추가.

→ 새 모바일 프로젝트에서 동일 사고 재발 방지를 위해 **uploads·user-generated 폴더는 절대 sync 대상에서 제외**.

---

## 16. 새 프로젝트 시작 체크리스트

다음 순서로 시작:

```
[ ] 도메인 결정 (m.kevinsaem.com 등)
[ ] 카페24에 새 vhost 또는 별도 서버 결정
[ ] CORS 정책 — 기존 game.kevinsaem.com API에 새 도메인 origin 추가
[ ] 새 리포지토리 생성 (예: kevinsaem_students_mobile)
[ ] 기본 페이지 5종 골격 (로그인·로비·연구실·광장·지갑)
[ ] 디자인 토큰 CSS 파일 (이 문서의 §4 컬러·폰트)
[ ] 공통 컴포넌트 — 하단 탭바, 헤더, 카드, 모달
[ ] API 클라이언트 — fetch wrapper (credentials, 에러 핸들링)
[ ] 인증 flow — 로그인 후 세션 쿠키로 모든 페이지 접근
[ ] 첫 화면 (인덱스) — 시네마틱 hero + 큰 CTA
[ ] PWA manifest + service worker (옵션 A 선택 시)
[ ] deploy.sh 스크립트 (uploads exclude 강제)
[ ] 백업 cron (혹시 user-generated 파일 있으면)
[ ] 첫 페이지 deploy + 사장님 확인
```

---

## 17. 핵심 참고 파일 (현재 PC 사이트)

다음 파일들이 모바일 신규 작업에 직접 참고 됨:

| 파일 | 용도 |
|---|---|
| `app/core/point_rules.py` | P 적립 룰 14종 그대로 사용 |
| `app/core/point_award.py` | award_point 헬퍼 — 백엔드 공유 |
| `app/routers/*.py` | 모든 API 엔드포인트 정의 |
| `app/models/*.py` | DB 스키마 (모바일은 읽기만) |
| `assets/mobile.css` | 현재 PC 사이트의 모바일 반응형 룰 — 참고용 |
| `assets/mobile.js` | 하단 탭바 컴포넌트 — 새 프로젝트로 가져가 가공 |
| `docs/RESUME_HERE.md` | PC 사이트 운영 상태 |
| `docs/SPEC_submission_*.md` | 작품 출품 흐름 명세 |
| `docs/MISSION_DOGFIGHT_GDD.md` | 미션 게임 기획 (모바일 1단계 제외) |
| `CLAUDE.md` (글로벌 + 프로젝트) | 절대 규칙 — 동일하게 모바일에도 적용 |

---

## 18. 모바일 신규에서 사용 안 할 PC 전용 페이지

다음은 PC 사이트에 있지만 모바일에서는 **제외**:
- `/mission-dogfight.html` (1인칭 비행 슈팅 게임)
- `/future-stack.html` (90초 한 판 게임)
- `/mission-pick.html` (카드 잡기 미션 선택)
- `/mission-report-dogfight.html` (단어 격추 리포트)
- `/admin-work-review.html` (작품 심사 — 사장님 PC 전용)

대신 모바일에서는:
- 게임 진입 카드 자체를 노출하지 않거나 "PC에서 플레이" 안내

---

## 19. 새 프로젝트 첫 대화 시작 프롬프트 (예시)

새 프로젝트 폴더에서 첫 대화 시작할 때:

> "케빈샘AI코딩학원 수강생 모바일 사이트 새 프로젝트야.
> `docs/MOBILE_HANDOFF.md` 읽고 컨텍스트 파악해줘.
> 도메인은 m.kevinsaem.com 이고, 기존 game.kevinsaem.com API를 호출하는 PWA로 시작할 거야.
> 첫 작업: 로그인 페이지부터 시작하자."

이 한 문장으로 새 에이전트가 전체 시스템 이해하고 시작 가능.

---

**문서 끝.** 이 문서를 새 프로젝트 폴더의 `docs/` 또는 루트에 복사해 두고 첫 대화부터 활용.
