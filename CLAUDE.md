# kevinsaem_students_gameweb — 프로젝트 규칙

> 글로벌 `~/.claude/CLAUDE.md` 룰을 우선하되, 이 프로젝트에만 적용되는 규칙.
> 새 채팅 시작 시 Claude Code가 자동으로 이 파일을 로드합니다.

---

## ★ "이어서 실행해" 명령 처리

사용자가 **"이어서 실행해"** 또는 동의어 명령(예: `이어서 작업해 / 계속해 / 재개해 / 다시 시작`)을 입력하면:

1. **즉시** `docs/RESUME_HERE.md` 읽기 — 현재 운영 상태, 결정 사항, 다음 옵션
2. 가장 최근 옵시디언 노트 읽기:
   - `/Users/kevin/Documents/project/kevinsaem_students_gameweb/YYYY-MM-DD.md` 중 가장 최신
3. **상태 한 줄로 보고** + 사용 가능한 다음 작업 옵션 제시 + 사장님 결정 대기
4. 사장님 답을 받기 전까지 코드 변경 X

---

## 배포·DB 규칙 (절대 위반 금지)

- 같은 카페24 서버에서 booking·admin과 **DB 공유** 중. 기존 테이블/컬럼 절대 ALTER/DROP X
- 새 테이블 접두사: `student_game_*` 또는 `game_*` 만 허용
- alembic 마이그레이션은 멱등 패턴: `_has_table()` / `_has_column()` 체크
- alembic version_table 분리: `alembic_version_game` (unified와 충돌 방지)
- 운영 DB 작업 전 백업 권장 (`pg_dump`)
- `.env.local`, `.env.prod`는 절대 git에 X (`.gitignore` 확인)

### 🚨 prod 배포 절대 규칙 (2026-06-23 사고 후 강화)
**학생 데이터 손실 재발 방지 — 절대 위반 금지**

1. **prod 배포는 무조건 `./scripts/deploy.sh` 만 사용한다.** 직접 `rsync` 명령 금지.
2. **`uploads/` 폴더는 절대 sync 대상에서 제외.** (학생 업로드 썸네일·대문 등 영구 보존)
3. **`rsync --delete` 단독 사용 금지.** 반드시 `--exclude='uploads/'` 와 함께 사용.
4. **prod uploads/ 백업 매일 02:00 자동 실행** (`/usr/local/bin/game-backup-uploads.sh`, cron `/etc/cron.d/game-backup`). 복구 시: `rsync -a /opt/game-backup/uploads-YYYY-MM-DD/ /opt/game/uploads/`
5. **DB 작업 시 thumbnail_url 등 학생 데이터 참조 컬럼은 함부로 NULL 처리 금지.** 파일 실존 검증 후에만.

> 사고 이력: 2026-06-23 deploy 도중 `rsync --delete` 가 prod `uploads/work-thumbs/` 폴더 통째로 삭제. 학생 9건 썸네일 파일 영구 손실. DB url만 남아 깨진 이미지로 표시.

---

## 디자인 톤 (사장님 결정 누적)

- 컨셉: **발로란트(VALORANT) 풍 시네마틱**
- 배경: 다크 (`#070a10` ~ `#0a0d14`)
- 액센트: 시안 `#3FD7C9` (메인) + 골드 `#F4C430` (보조)
- 폰트: **Pretendard** (본문) · **Teko** (디스플레이) · **JetBrains Mono** (HUD·숫자)
- **정직성 우선**: 가짜 숫자·디폴트 더미 데이터 표시 금지. 0이면 0으로
- **단순함 우선**: 사장님이 "AI 같다"고 자주 지적 → 요소 최소화, 한 화면 한 기능
- 사장님은 코드를 안 작성. 결정 사항만 짧게 제시 + 사장님 OK 받고 진행

---

## 보고·알림 (글로벌 룰 따름)

- 의미 있는 완료 시 → 슬랙 `✅`
- 사장님 결정 분기점 → 슬랙 `❓`
- 장애 → 슬랙 `🚨`
- 매 응답 후 옵시디언 노트에 시간순 누적

웹훅: `https://hooks.slack.com/services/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`

---

## 카페24 SSH 자동화

- SSH config 별칭: `kevinsaem` (`/Users/kevin/.ssh/config`)
- 키 등록 완료 — 비번 없이 접속
- 즉시 사용:
  ```bash
  ssh kevinsaem 'cd /opt/game && APP_ENV=prod .venv/bin/alembic upgrade head'
  rsync -az ./ kevinsaem:/opt/game/
  ```

---

## 자세한 상태는 → `docs/RESUME_HERE.md`
