# 케빈샘 AI 코딩학원 — 학생 게임 사이트

> 학생들이 학원에 도착하면 게임처럼 미션을 받고 캐릭터를 키우는 학습 플랫폼.

**도메인 (예정):** https://game.kevinsaem.com
**학원 본원:** https://www.kevinsaem.com
**비주얼 컨셉:** 발로란트(VALORANT) 풍 시네마틱 톤

---

## 현재 상태 (2026-05-21)

### ✅ Phase 0 — 분석·기획 (완료)
- 자료실(`kevinsaem_unified`) 분석 → 수강생 웹 기능 정리
- 발로란트 컨셉·UI·캐릭터 조사 → 적용안
- 메인 계획서 `docs/03_게임형_수강생플랫폼_계획서.md` (AI 전문가 4인 팀)
- §10 미결정 11건 사장 결재 완료 → 계획서 R2 반영

### ✅ Phase 1 — 프로토타입 → 정식 사이트 졸업
- 8개 시안 페이지 → 3개 핵심으로 압축 (`index`·`lobby`·`mission`)
- 풀 시네마틱 톤 통일 (시안 + Pretendard·Teko·JetBrains Mono)
- 공용 디자인 시스템 `assets/shell.css`
- 학원 공식 정보(주소·전화·이메일) footer 통일
- favicon (kevinsaem.com에서 가져옴)
- GitHub Pages 자동 배포 (개발 미리보기용)

### 🚧 Phase 2 — FastAPI 백엔드 본격 도입 (진행 중)
- ✅ 프로젝트 구조 + 환경 분리 (`.env.local` / `.env.prod`)
- ✅ FastAPI 골격 + SQLAlchemy + Alembic 셋업
- ✅ DB 스키마 설계 문서 (`docs/db-schema.md`) — 사장님 검토 대기
- ⏳ 카페24 PostgreSQL 접속 정보 수령 후 마이그레이션
- ⏳ 회원가입·로그인 API (인증번호 검증 + bcrypt 비밀번호)
- ⏳ 캐릭터·미션·자산·퀘스트 API
- ⏳ 정적 페이지에서 API 호출 (fetch)
- ⏳ 카페24 가상서버 배포 (`game.kevinsaem.com`)

---

## 프로젝트 구조

```
kevinsaem_students_gameweb/
│
├── 정적 페이지 (학생이 보는 UI)
│   ├── index.html          학원 홈 (로그인 모달)
│   ├── lobby.html          메인 허브
│   ├── mission.html        오늘의 미션
│   └── assets/
│       ├── favicon/        kevinsaem.com 파비콘
│       ├── shell.css       공용 디자인 시스템
│       ├── characters/     9명 캐릭터 풀바디·포트레이트
│       └── sound.js
│
├── 백엔드 (FastAPI)
│   ├── app/
│   │   ├── main.py         FastAPI 진입점 + 정적 라우팅
│   │   ├── core/
│   │   │   ├── config.py   환경변수 로드 (Pydantic Settings)
│   │   │   └── db.py       SQLAlchemy 엔진·세션
│   │   ├── models/         DB 모델 (다음 단계)
│   │   ├── schemas/        Pydantic 검증 (다음 단계)
│   │   └── routers/        API 엔드포인트 (다음 단계)
│   ├── alembic/            DB 마이그레이션
│   ├── alembic.ini
│   ├── tests/
│   ├── requirements.txt
│   └── .env.example        환경변수 예제 (실제 값은 .env.local/.env.prod)
│
├── 문서
│   ├── docs/
│   │   ├── 01~09_*.md      Phase 0 분석·기획 문서
│   │   ├── 캐릭터아트_*.md
│   │   ├── db-schema.md             ★ DB 스키마 제안서 (사장님 검토용)
│   │   ├── dev-setup/local-setup.md ★ 로컬 개발 환경 가이드
│   │   └── dev-setup/prod-deploy.md ★ 카페24 배포 가이드
│   ├── README.md (이 파일)
│   └── 00_윈도우에서_이어하기.md
│
├── 참고 자료
│   ├── prototype/          예전 시안 8개 (참고용 보존, 배포 제외)
│   └── references/         캐릭터 원본 이미지 + 발로란트 시안
│
└── 배포 설정
    └── .github/workflows/deploy-pages.yml   GitHub Pages 자동 배포
```

---

## 환경 분리 구조

| 환경 | 위치 | DB | URL |
|---|---|---|---|
| **로컬 개발** | 사장님 Mac | `kevinsaem_game_local` (Postgres.app) | http://localhost:8000 |
| **실서비스** | 카페24 가상서버 | 기존 PostgreSQL + 게임용 테이블 추가 | https://game.kevinsaem.com |

코드는 동일. `APP_ENV` 환경변수로 `.env.local` / `.env.prod` 자동 분리.

---

## 빠른 시작 (로컬 개발)

### 처음 한 번 (셋업)
```bash
cd ~/project/kevinsaem_students_gameweb
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
cp .env.example .env.local
# .env.local의 SECRET_KEY만 수정 (생성: python3 -c "import secrets; print(secrets.token_urlsafe(32))")
```

상세 가이드: **[`docs/dev-setup/local-setup.md`](docs/dev-setup/local-setup.md)** (사장님용 친절 버전)

### 매번 작업 시작
```bash
cd ~/project/kevinsaem_students_gameweb
source .venv/bin/activate
uvicorn app.main:app --reload --port 8000
```

브라우저: http://localhost:8000

---

## 기술 스택

| 역할 | 기술 |
|---|---|
| 백엔드 | Python 3.11+ · FastAPI · Uvicorn |
| DB | PostgreSQL · SQLAlchemy · Alembic |
| 프론트엔드 | HTML · Alpine.js · Tailwind CSS (CDN) |
| 디자인 | Pretendard · Teko · JetBrains Mono · Cyan #3FD7C9 |
| 인증 | bcrypt 비밀번호 + 학원 인증번호 검증 + 세션 쿠키 |
| 배포 (prod) | 카페24 가상서버 · nginx · systemd · Let's Encrypt SSL |

---

## 회원가입·로그인 흐름 (계획)

```
1. 학원 등록     →  관리자 사이트가 학생 정보 + 4자리 인증번호 발급
2. 학생에게 인증번호 전달 (오프라인)
3. 학생이 game.kevinsaem.com 접속 → "회원가입"
4. 이름 + 인증번호 입력 → students 테이블에서 검증
5. 닉네임·비밀번호·캐릭터 선택 → students의 game_* 컬럼 UPDATE
6. 자동 로그인 → 로비 진입
```

자세한 DB 설계: **[`docs/db-schema.md`](docs/db-schema.md)**

---

## 사장님께 부탁드릴 정보 (Phase 2 진행을 위해)

비밀 정보는 채팅창에 적지 마시고 **`.env.prod` 파일에만 저장**해 주세요. 그 파일은 git에 안 올라갑니다.

1. **기존 `students` 테이블 컬럼 목록** (관리자 페이지 스크린샷 또는 `\d students` 결과)
2. **카페24 PostgreSQL 접속 정보**: host·port·DB명·사용자·비밀번호
3. **카페24 가상서버 SSH 정보**: IP·포트·사용자·비밀번호(또는 키)
4. **`game.kevinsaem.com` DNS 설정 권한** (어디서 관리하는지)
5. **회원가입에서 받을 학생 정보 필드** (이름·전화·학년 등 — 사장님이 운영상 필요한 것)

---

## 관련 문서

- 📋 [메인 계획서](docs/03_게임형_수강생플랫폼_계획서.md)
- 🎨 [캐릭터 아트 디렉션](docs/04_게임UI_아트디렉션.md)
- 🗄️ [DB 스키마 제안서](docs/db-schema.md)
- 💻 [로컬 개발 가이드](docs/dev-setup/local-setup.md)
- 🚀 [카페24 배포 가이드](docs/dev-setup/prod-deploy.md)
- 🪟 [윈도우 PC 작업 가이드](00_윈도우에서_이어하기.md)
