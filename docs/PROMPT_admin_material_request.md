# 관리자 프로젝트(/opt/admin) — 학생 재료 신청 처리 기능 작업 지시 프롬프트

> 게임 사이트(`/opt/game`)에서 학생이 재료를 신청하는 기능을 만들었음. 같은 DB에 `student_game_material_request` 테이블이 생성됨.
> admin 프로젝트에 처리 화면을 만들어 사장님·관리자가 신청을 확인·가격 입력·상태 변경할 수 있게 해야 함.

---

## ▶ 작업 지시 프롬프트 (그대로 복사해 사용)

```
케빈샘 admin 프로젝트(/opt/admin)에 "학생 재료 신청 처리 기능"을 추가해줘.

## 컨텍스트

- 게임 사이트(/opt/game, FastAPI)에서 학생이 학원에 필요한 재료를 신청하는 기능을 만들었음.
  - 학생 페이지: https://game.kevinsaem.com/wallet/materials.html
  - 신청 등록 시 사장님 슬랙으로 즉시 알림.
- 게임 사이트와 admin은 **같은 PostgreSQL DB를 공유**.
- 이미 생성된 신규 테이블 (게임 사이트의 alembic이 생성, revision=a2b7c4d9):

  테이블: `student_game_material_request`
  컬럼:
    - id            BIGINT PRIMARY KEY (autoincrement)
    - user_id       BIGINT NOT NULL, FK users(id) ON DELETE CASCADE
    - title         VARCHAR(200) NOT NULL          — 신청 제목 (예: "아두이노 우노 R3")
    - content       TEXT NOT NULL                  — 요청 상세 내용
    - shop_url      VARCHAR(500) NULL              — 학생이 첨부한 쇼핑몰 링크
    - qty           INT NULL                       — 학생이 입력한 수량 (선택 입력)
    - unit_price    INT NULL                       — admin이 채우는 단가(원)
    - total_price   INT NULL                       — admin이 채우는 총액(원) = qty × unit_price
    - status        VARCHAR(20) NOT NULL DEFAULT 'pending'
    - admin_note    TEXT NULL                      — 사장님 메모 (학생에게 노출됨)
    - created_at    TIMESTAMPTZ NOT NULL
    - updated_at    TIMESTAMPTZ NOT NULL
  인덱스: ix_sgmr_user_created (user_id, created_at)

  status enum 문자열: pending | in_progress | done | failed | rejected
    · pending      — 대기 (학생이 방금 신청, 사장님 확인 전)
    · in_progress  — 진행중 (주문·구매 진행 중)
    · done         — 완료 (재료 학생에게 전달·수업 반영)
    · failed       — 실패 (품절 등 외부 사유로 못 구함)
    · rejected     — 거절 (사장님 판단으로 신청 반려)

  테이블: `student_game_material_request_file`  (첨부 파일 · 3D 출력용 STL 등 다중 업로드)
  컬럼:
    - id             BIGINT PRIMARY KEY (autoincrement)
    - request_id     BIGINT NOT NULL, FK student_game_material_request(id) ON DELETE CASCADE
    - original_name  VARCHAR(300) NOT NULL   — 학생이 올린 원본 파일명
    - stored_path    VARCHAR(500) NOT NULL   — uploads 루트 기준 상대경로
                                              (예: "material-requests/12/uuid.stl")
    - size_bytes     BIGINT NOT NULL
    - mime_type      VARCHAR(120) NULL
    - created_at     TIMESTAMPTZ NOT NULL
  인덱스: ix_sgmrf_request (request_id)

  실제 파일 저장 위치: `/opt/game/uploads/{stored_path}`
  → admin에서 다운로드/미리보기 노출 시 절대 URL 예:
    `https://game.kevinsaem.com/uploads/material-requests/12/uuid.stl`
  → 게임 사이트 uvicorn이 `/uploads/*` 를 정적 서빙함.
  → 허용 확장자(참고): stl · obj · 3mf · step · stp · pdf · hwp · docx · xlsx ·
    pptx · txt · jpg · jpeg · png · gif · webp · bmp · svg · zip
  → 파일 크기 상한: 30MB / 파일, 신청당 최대 10개 (nginx client_max_body_size 50M 설정됨)

- 게임 사이트에서는 학생이 status와 admin_note를 **읽기 전용**으로만 확인 가능.
  admin이 이 두 필드를 업데이트하면 학생 페이지 재로드 시 반영됨.
- 관리자 권한 체크는 admin 기존 패턴 그대로 사용
  (예: `require_web_role("admin","super_admin","mentor","senior_mentor")`).
- 학생 정보(이름·닉네임·학년·소속 센터)는 `users` / `centers` 조인으로 불러옴.

## 만들어야 할 것

### 1. 모델 추가 (마이그레이션 X — 게임 사이트가 이미 테이블 생성)
- admin app 내 SQLAlchemy 모델 하나 추가: `StudentGameMaterialRequest`
- Base.metadata 로 자동 생성 안 되게 주의 (admin alembic 무시).

### 2. 관리자 라우터 / 페이지 추가

라우팅 예시:
  - GET  /admin/materials/requests          — 목록 페이지 (필터/페이징)
  - POST /admin/materials/requests/{id}     — 저장 (unit_price, total_price, status, admin_note)

목록 화면 요구사항:
  - 컬럼: 신청일, 학생(이름·소속센터), 제목, 수량, 단가, 총액, 상태, 사장님 메모, 쇼핑몰 링크(있으면 새 탭)
  - 필터: 상태(전체/대기/진행중/완료/실패/거절), 소속 센터, 학생 이름/제목 검색
  - 정렬: 최신순 기본, 상태별 그룹핑도 고려
  - 페이징: 20건/페이지
  - 각 행에 인라인 편집 또는 상세 페이지 링크 (아래 상세 참고)

상세/편집 화면 요구사항:
  - 학생 신청 원문 (title, content, shop_url, qty) 표시 — 읽기 전용
  - 첨부 파일 목록 — `student_game_material_request_file` 조인해서 조회
    · 이미지(jpg/png 등)는 썸네일 미리보기, 그 외는 파일명 + 다운로드 링크
    · URL 규칙: `https://game.kevinsaem.com/uploads/{stored_path}`
    · 3D 파일(stl/obj)이 많음 — 클릭 시 다운로드로 학생 주문 처리
  - admin 편집 가능 필드:
    · 상태(status) — 5단계 라디오 또는 셀렉트
    · 단가(unit_price) — 숫자 원
    · 총액(total_price) — 숫자 원 (자동계산 또는 수동, 편한 쪽으로)
    · 사장님 메모(admin_note) — 학생에게 보이는 짧은 답변
  - 저장 버튼 → POST 저장 → 목록으로 복귀
  - 취소 링크

### 3. 상태 변경 시 슬랙 알림 (선택)
- admin이 status를 pending → 다른 상태로 처음 바꿀 때 학생에게 카카오톡/전화로 안내해야 하므로
  사장님 슬랙에 요약 알림을 보내면 편함. (예: "🧾 학생 홍길동 재료 '아두이노 우노' → 진행중, 학생 연락 필요")
- 웹훅: https://hooks.slack.com/services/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
- 이 부분은 있으면 편하지만 MVP에서 스킵해도 됨. 사장님과 상의.

### 4. admin 사이드바 / 메뉴 진입점 추가
- 어디에 넣을지는 admin 기존 사이드바 구조 따라감.
  예: "학생 활동" 섹션 아래 "재료 신청 처리"
- 뱃지로 status='pending' 건수 노출하면 놓치지 않음. (선택)

### 5. 테스트
- 상태 변경/저장 후 게임 사이트에서 학생 재로드 시 반영되는지 확인
  (`curl -s https://game.kevinsaem.com/api/materials/requests/me` — 학생 세션 쿠키로 확인)

## 스타일·톤
- admin 기존 부트스트랩 톤 유지. 게임 쪽 시네마틱 톤 강요 X.
- 사장님이 모바일에서도 자주 볼 수 있게 반응형 고려.

## 완료 보고
- 배포 완료·모바일 확인 후 사장님께 슬랙(`✅`) 알림.
- 어디 URL로 접근하는지, pending 건수가 어디 뜨는지 한 줄 요약.
```

---

## 참고: 게임 사이트 쪽 관련 파일 (읽기용)

- 마이그레이션: `alembic/versions/2026_07_01_material_request.py`
- 모델: `app/models/material_request.py`
- 라우터(학생용): `app/routers/materials.py`
- 학생 페이지: `wallet/materials.html`
- 로비 카드: `lobby.html` (재료신청 카드 → `/wallet/materials.html` 링크)
