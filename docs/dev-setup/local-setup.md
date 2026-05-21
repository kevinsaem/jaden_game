# 로컬 개발 환경 셋업 가이드

> 사장님 Mac에서 코드를 수정·테스트하기 위한 설정. 한 번만 따라하면 됩니다.

---

## 1단계 — Python 설치 확인

터미널 열고:
```bash
python3 --version
```
**`Python 3.11.x` 또는 그 이상**이 나오면 OK. 없으면 [python.org](https://www.python.org/downloads/)에서 설치.

---

## 2단계 — 프로젝트 폴더로 이동

```bash
cd ~/project/kevinsaem_students_gameweb
```

---

## 3단계 — 가상환경 (venv) 만들기

가상환경 = 이 프로젝트만 쓸 파이썬 라이브러리 상자. Mac의 시스템 파이썬을 안 더럽힙니다.

```bash
python3 -m venv .venv          # .venv 폴더가 만들어집니다
source .venv/bin/activate      # 가상환경 활성화 (터미널 프롬프트 앞에 (.venv) 표시됨)
```

> **다음부터 작업 시작할 때마다 `source .venv/bin/activate` 한 번만 실행**하면 됩니다.

---

## 4단계 — 라이브러리 설치

```bash
pip install -r requirements.txt
```

설치 끝까지 1-2분 걸립니다.

---

## 5단계 — PostgreSQL 로컬 설치

**가장 쉬운 방법: [Postgres.app](https://postgresapp.com/)**

1. https://postgresapp.com/ 에서 다운로드 → 응용프로그램으로 드래그
2. Postgres.app 실행 → "Initialize" 클릭
3. 자동으로 `postgres://postgres@localhost:5432` 가 켜집니다
4. 메뉴 막대의 코끼리 아이콘 → "Open Psql" → 다음 SQL 실행:

```sql
CREATE DATABASE kevinsaem_game_local;
\q
```

---

## 6단계 — 환경변수 파일 만들기

```bash
cp .env.example .env.local
```

`.env.local` 파일을 텍스트 편집기로 열어 **`SECRET_KEY`만 한 줄 바꿔주세요**:

```
SECRET_KEY=여기에-아무거나-32자-넣으세요
```

(생성 명령어: `python3 -c "import secrets; print(secrets.token_urlsafe(32))"` — 출력 복사해서 붙여넣기)

나머지(DB 주소·이름·사용자)는 기본값으로 두면 Postgres.app과 자동 연결됩니다.

---

## 7단계 — 첫 실행

```bash
uvicorn app.main:app --reload --port 8000
```

브라우저에서:
- **http://localhost:8000/** — 학원 홈 (index.html)
- **http://localhost:8000/lobby.html** — 로비
- **http://localhost:8000/mission.html** — 미션
- **http://localhost:8000/api/health** — 백엔드 동작 확인 (`{"status":"ok","env":"local"}`이 나오면 정상)

> 코드를 수정하면 자동으로 다시 로딩됩니다 (`--reload` 옵션 덕분).

---

## 8단계 — DB 테이블 만들기 (다음 응답에서)

> 사장님이 카페24 PostgreSQL 접속 정보와 기존 `students` 테이블 구조를 알려주시면, 다음 응답에서 실제 마이그레이션을 만듭니다.

미리 보기 명령어:
```bash
# 새 마이그레이션 파일 생성
alembic revision --autogenerate -m "create game tables"

# 마이그레이션 적용 (로컬 DB에)
alembic upgrade head
```

---

## 자주 쓰는 명령어

```bash
# 작업 시작
cd ~/project/kevinsaem_students_gameweb
source .venv/bin/activate
uvicorn app.main:app --reload --port 8000

# 작업 종료
deactivate

# 라이브러리 추가했을 때
pip install <패키지명>
pip freeze > requirements.txt
```

---

## 문제 해결

| 증상 | 해결 |
|---|---|
| `command not found: python3` | https://www.python.org/downloads/ 에서 설치 |
| `error: could not connect to server` | Postgres.app 실행 확인 |
| `password authentication failed` | `.env.local`의 `DB_PASSWORD` 확인 |
| `Port 8000 already in use` | 다른 포트로 `--port 8001` |
| 가상환경 안 잡힘 (`.venv` 활성화 후에도) | `which python` → `.venv/bin/python` 나와야 정상 |
