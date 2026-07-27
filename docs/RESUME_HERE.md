# 케빈샘 게임 사이트 — 작업 재개 가이드

> 새 채팅에서 **"이어서 실행해"** 명령 받으면 이 파일과 가장 최근 옵시디언 노트를 함께 읽고 컨텍스트 복원.  
> 마지막 갱신: 2026-06-05

---

## 🧭 진행 중: "지식 탐험" P0 개발 (2026-07-27 기준 — prod 운영 중)

자기주도학습 AI 적응 교재. 기획서·제안보드는 `docs/PLAN_ai_explorer_textbook.md` 참조 (아티팩트 링크 포함).
확정: 이름 지식탐험(메뉴명 "나만의 미션") · 초5~6 수학 · 별도 수강권+토큰 소진 수익모델.
**개발 완료·배포**: AI 엔진(생성 Sonnet5·채점 Haiku) · 시각 힌트 · 상호작용 3종 · **관리 허브 `/missions.html`(2026-07-27)**.
- 관리 허브: 상단메뉴 "나만의 미션" → 미션 목록 관리(새로 만들기·진행 중·완주 보관함·나의 기록·일일 한도)
- 학습 실행: `/explore-p0.html?journey=id` (허브에서 진입). **동시 진행 3개 제한**, 계획 마지막 차시 완주 처리
- 향후 결정(P0 실측 후): 토큰 가격·팩 구성·무료체험 차시 수·포인트 액수. 상호작용 P1 후보(OX·빈칸·순서·대화형·실생활)

---

## 1️⃣ 한 줄 요약

케빈샘AI코딩학원 수강생용 **게임형 학습 플랫폼**. **운영 중**: https://game.kevinsaem.com  
미션 만들기 = **카드 잡기 게임** (사장님이 직접 디자인한 메인 컨셉).

---

## 2️⃣ 운영 상태 (모두 prod 작동 중)

| 페이지 | URL | 상태 |
|---|---|---|
| 학원 홈 (로그인 모달) | https://game.kevinsaem.com/ | ✅ |
| 로비 (메인 허브) | https://game.kevinsaem.com/lobby.html | ✅ DB notices 실데이터 + AGENT 교체 모달 + **3D 티어 연출·스킨 장착 반영**(2026-07-22) |
| **미션 만들기 (비행 슈팅)** | https://game.kevinsaem.com/mission-dogfight.html | ✅ M1·M2·E1·E2·E3·W·R·M3 완성 — 3웨이브, 8 GLB 적기, 콕핏 HUD, 레이더, 백엔드 저장, 자유연습 |
| **오늘 리포트 (REPORT DOGFIGHT)** | https://game.kevinsaem.com/mission-report-dogfight.html | ✅ 단어 격추 → AI 코파일럿 회고 작성. **ANTHROPIC_API_KEY 미설정 → stub 모드** |
| ~~mission.html (카드잡기)~~ | 제거됨 (2026-06-08) → 301 redirect | M3에서 완전 제거 |
| 메이커 광장 | https://game.kevinsaem.com/plaza.html | ✅ 12 더미 부스 |
| 나의 연구실 | https://game.kevinsaem.com/lab.html | ✅ 골격 + 테마 |

- 카페24 prod 배포 완료
- Let's Encrypt SSL (만료 2026-08-28, 자동 갱신)
- systemd `game.service` (port 8700)
- 카페24 PostgreSQL booking/admin과 같은 DB 공유

---

## 3️⃣ 테스트 로그인

- 이름: `테스트학생`
- PIN: `1234`
- user_id: #75
- 학원 학생 총 751명 등록 (admin에서 import), 그 중 PIN 발급은 테스트학생 1명만

---

## 4️⃣ 사장님 결정 누적 (반드시 지킬 것)

### 디자인
- 발로란트 풍 시네마틱 다크 + 시안 `#3FD7C9` + 골드 `#F4C430`
- Pretendard / Teko / JetBrains Mono
- **정직성**: 가짜 데이터 표시 금지 (0이면 0)
- **단순함**: 사장님이 자주 "AI 같다·복잡하다" 지적 → 요소 최소화

### 인증
- 이름 + 4자리 PIN (전화 X)
- 잠금 기능 X (5회 실패 잠금 제거 완료)
- 디폴트값(`테스트학생`/`1234`)는 운영 사이트에 박혀있음 (사장님 OK)

### 미션 만들기 v2 — MISSION DOGFIGHT (2026-06-06 GDD 확정)
- **컨셉**: 1인칭 비행 슈팅. 적기 = 미션 카드. 격추 = 오늘 작전 등록
- **세션 90~120초**, 3웨이브 (워밍업/본론/마무리)
- **조작**: PC 마우스 조준 + 좌클릭 발사 (이동·회피 X). 모바일은 M4
- **무기**: 시안 펄스 캐논 1종, 0.6초 쿨다운, 소프트 락온 0.4초
- **콕핏**: 6각형 사다리꼴 시야창 + 9-zone HUD (게이지 TC·레이더 BL·미션큐 BC·타겟정보 BR·십자선 MC)
- **적기 종 8개**: SCOUT-CODE / FORGE-BUILD / MUSE-CREAT / DRILL-TRAIN / GUIDE-MENTOR / WING-TEAM / CODEX-BOOK / STAR-PLAZA. 종 안에서 이름 패널·분 데칼·★로 개체 구분
- **종료**: 시간 게이지 80%부터 RTB 선택 가능, 100%면 자동
- **사장님 결정 (2026-06-06)**:
  - Q1=(a) **콕핏 외부 = 추상 우주 + 별먼지** (미래도시 X)
  - Q2=(b) **M2부터 진짜 적기 GLTF 모델** (M1은 박스+카드텍스처)
  - Q3=(a) **카드잡기 M3에서 완전 제거**
  - Q4=(b) **명중률·콤보 백엔드 저장** (`student_game_session_stats` 신설)
  - Q5=(a) **자유 연습**: 수업 없는 날 OR 수업 종료 후 (`now > today_session.end_time`)
- **3 마일스톤**: M1(1주 코어) · M2(2주 HUD+모델) · M3(1주 백엔드+자유연습+카드잡기 제거)
- **새 API**: `POST /api/game/mission/today` + `student_game_mission_log` + `student_game_session_stats`

### 페이지별 핵심 규칙
- **로비**: 자산 P/C/W 실데이터 from `/api/game/lobby`, NOTICES `game_notices` 테이블에서
- **메이커 광장**: 부스 카드 그리드, BEST 배너(자동 픽), 학년 색상 칩(초/중/고/성인), 작품별 hue 변주, 출품 버튼은 점선 "준비중"
- **나의 연구실**: 빠른 액션 3카드 + 자산금고 + 6색 테마, 노트/업로드 placeholder
- **미션 만들기 = 카드 잡기 게임**:
  - 카드 자유 부유 (9~14초)
  - 클릭으로 잡으면 트레이로 슬라이드
  - BGM placeholder (사장님 mp3 받으면 교체)
  - 카드 풀 ~180장 = 학원 활동 14 + 교재 156 + 친구작품 12
  - **삭제됨**: 좌석, 시그니처 콤보, 콤보·다양성 보너스, 출격 카운트다운, 90/150 토글 버튼, 시간 슬라이더
  - 90분/150분은 학생 학년에 따라 자동 (초/중=90, 고/성인=150)

### DB
- booking/admin과 공유 DB → 기존 테이블 절대 안 건드림
- 새 테이블: `student_game_*` 또는 `game_*` 접두사만
- alembic 멱등 (`_has_table`)
- alembic version_table = `alembic_version_game` (분리)

---

## 5️⃣ 코드 구조

```
/Users/kevin/project/kevinsaem_students_gameweb/
├── index.html, lobby.html, mission.html, plaza.html, lab.html  ← 정적 페이지
├── assets/
│   ├── shell.css (공용 디자인 시스템)
│   ├── characters/ (9캐릭 이미지)
│   ├── favicon/favicon.png
│   └── audio/bgm.mp3 (placeholder)
├── app/
│   ├── main.py (FastAPI + 정적 라우트)
│   ├── core/{config,db,session,security,dependencies}.py
│   ├── models/{user,textbook,game}.py
│   ├── schemas/{auth,game}.py
│   └── routers/{auth,game}.py
├── alembic/versions/
│   ├── 2026_05_21_1800-game_initial_tables.py (sgp/sgmp/sgdq)
│   └── 2026_06_01_game_notices.py
├── docs/
│   ├── RESUME_HERE.md ← 이 파일
│   ├── db-schema.md
│   └── dev-setup/
├── CLAUDE.md ← 프로젝트 규칙
└── prototype/ (참고용 보존)
```

---

## 6️⃣ DB 테이블 (game이 직접 만든 것만)

| 테이블 | 설명 |
|---|---|
| `student_game_profile` | 학생당 1:1 캐릭터·온보딩 |
| `student_game_mission_plan` | 오늘의 미션 계획 (지금은 미사용) |
| `student_game_daily_quest` | 일일 퀘스트 (지금은 미사용) |
| `game_notices` | 공지사항 (lobby NOTICES 실데이터) |
| `alembic_version_game` | 마이그레이션 추적 (booking과 분리) |

booking/admin과 공유 (조회만):
- `users`, `user_roles`, `centers`, `textbooks`, `point_transactions` 등
- **`class_sessions`** (오늘 수업 판정) — `student_id`, `session_date`, `start_time`, `end_time`, `status`
  - status enum: `scheduled` / `completed` / `pre_absent` / `makeup` / `absent`
  - 활성(미션 가능): `scheduled` · `makeup` · `completed`
  - 비활성: `pre_absent` · `absent` · 행 없음

---

## 7️⃣ 카페24 서버 정보

| 항목 | 값 |
|---|---|
| SSH 별칭 | `kevinsaem` (key 등록 완료, 비번 없이) |
| 코드 위치 | `/opt/game/` |
| 서비스 | `systemctl status game` (port 8700) |
| 로그 | `journalctl -u game -f` |
| DB 접속 정보 | `/opt/game/.env.prod` (서버 안에만, 절대 채팅 X) |
| 보안 핸드오프 | `/Users/kevin/Desktop/kevinsaem_gameweb_handoff_2026-05-21.md` |

---

## 8️⃣ 자주 쓰는 명령어

### 배포
```bash
cd /Users/kevin/project/kevinsaem_students_gameweb
rsync -az --delete \
  --exclude='.venv' --exclude='__pycache__' --exclude='*.pyc' \
  --exclude='.env.local' --exclude='.env.dev' --exclude='.env.prod' \
  --exclude='node_modules' --exclude='_site' --exclude='.DS_Store' \
  --exclude='references' \
  ./ kevinsaem:/opt/game/
ssh kevinsaem 'systemctl restart game' && sleep 5
```

### 검증
```bash
curl -s https://game.kevinsaem.com/api/health
curl -s -c /tmp/c.txt -X POST https://game.kevinsaem.com/api/auth/login \
  -H 'Content-Type: application/json' -d '{"name":"테스트학생","pin":"1234"}' >/dev/null
curl -s -b /tmp/c.txt https://game.kevinsaem.com/api/game/lobby | python3 -m json.tool
```

### 마이그레이션 (prod)
```bash
ssh kevinsaem 'cd /opt/game && APP_ENV=prod .venv/bin/alembic upgrade head'
```

### 슬랙 보고
```bash
curl -s -X POST -H 'Content-Type: application/json' \
  -d '{"text":"메시지"}' \
  https://hooks.slack.com/services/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
```

### 로그·DB 빠른 점검
```bash
ssh kevinsaem 'journalctl -u game --no-pager -n 30'
ssh kevinsaem 'cd /opt/game && APP_ENV=prod .venv/bin/python -c "
import psycopg2
c = psycopg2.connect(host=\"127.0.0.1\",port=5432,dbname=\"kevinsaem\",user=\"kevinsaem\",password=\"...\")
cur = c.cursor()
cur.execute(\"SELECT count(*) FROM game_notices WHERE is_active\")
print(cur.fetchone())
"'
```

---

## 9️⃣ 미해결 / 답변 대기 중

| 항목 | 상태 |
|---|---|
| BGM mp3 파일 | ✅ **확정**: Mechanolith — Kevin MacLeod (CC-BY 4.0). 사장님 OK (2026-06-05). 변경 원하면 `assets/audio/bgm.mp3` 교체 + `assets/audio/CREDITS.md` 갱신 |
| 미션 게임 미세 조정 | 사장님 "거의 비슷하게 만들어졌어" → 의견 더 있을 수 있음 |
| 메이커 광장 자기 작품 노출 (Q2) | 본인 작품 제외 적용됨, 추가 의견 X |
| 학생별 오늘 수업 시간 | ✅ `class_sessions` (공유 DB) 직접 조회로 해결. `/api/game/lobby.today_session` 노출. 로비 CTA 활성/비활성 + 시간 표시 |

---

## 🔟 다음 작업 옵션 (사장님 선택 시)

| 옵션 | 내용 |
|---|---|
| **A** | 🎵 BGM mp3 받아서 교체 (`assets/audio/bgm.mp3` 한 줄) — 30초 |
| **B** | 🎮 메이커 광장 Phase 2 — `student_plaza_item` DB + 좋아요 영구 저장 + 댓글 + 학생 업로드 폼 |
| **C** | 📓 나의 연구실 — unified `research_notes` 연결해 진짜 노트 작성·조회 |
| **D** | 🏠 로비 자산 실데이터 — `point_transactions` 합산해 P/C/W 진짜로 |
| **E** | 🎴 미션 만들기 미세 조정 (사장님 추가 의견 받으면) |
| **F** | 📊 admin에 `game_notices` CRUD 페이지 (사장님이 SQL 안 치고 관리) |

추천 우선순위: **A → D → B → C → F → E**

---

## 1️⃣1️⃣ 옵시디언 노트 위치

- 원본: `/Users/kevin/Documents/project/kevinsaem_students_gameweb/YYYY-MM-DD.md`
- 볼트: `/Users/kevin/Documents/Obsidian Vault/03-Dev-Stack/kevinsaem_students_gameweb/YYYY-MM-DD.md`
- 가장 최근: `2026-06-03.md`

---

## 1️⃣2️⃣ 새 세션 시작 시 첫 응답 템플릿

```
✅ 컨텍스트 복원 완료 (RESUME_HERE.md + 옵시디언 2026-06-03.md)

현재 상태: prod 운영 중 (https://game.kevinsaem.com)
마지막 작업: 미션 만들기 카드 잡기 게임 + BGM placeholder 적용
대기 중: 사장님 미세 조정 의견 또는 다음 옵션 선택

다음 옵션:
- A. BGM mp3 받기
- B. 메이커 광장 Phase 2 (학생 업로드)
- D. 로비 자산 실데이터
- ... (사장님 결정 대기)
```
