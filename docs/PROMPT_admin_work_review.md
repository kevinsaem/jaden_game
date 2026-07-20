# 관리자 프로젝트(/opt/admin) — 작품 심사 기능 작업 지시 프롬프트

> 케빈샘 게임 사이트(`/opt/game`)에서 학생이 작품을 출품했고, 같은 DB에 `student_game_work_submission` / `student_game_work_review` 테이블이 이미 생성됨.
> 관리자 프로젝트에 심사 화면을 만들어 멘토·관리자가 같은 DB의 출품작을 심사·반려·승인할 수 있게 해야 함.

---

## ▶ 작업 지시 프롬프트 (그대로 복사해 사용)

```
케빈샘 admin 프로젝트(/opt/admin)에 "학생 작품 심사 기능"을 추가해줘.

## 컨텍스트

- 게임 사이트(/opt/game, FastAPI)에서 학생이 자기 작품을 출품하는 기능을 만들었음.
- 게임 사이트와 admin은 **같은 PostgreSQL DB를 공유**.
- 이미 생성된 신규 테이블 (게임 사이트의 alembic이 생성, head=f1a2b3c4):
  - `student_game_work_submission`
    컬럼: id, user_id (FK users), title, slug, summary, description,
           external_url, thumbnail_url (예: "/uploads/work-thumbs/u123_xxxx.jpg"),
           category, stack_tags(text[]), status, submitted_at, approved_at,
           rejected_at, rejection_reason, published_at,
           view_count, visit_count, total_active_seconds, likes_count,
           created_at, updated_at
    status enum 문자열: draft / submitted / under_review / approved / rejected / published / retired
  - `student_game_work_review`
    컬럼: id, submission_id (FK), reviewer_id (FK users),
           decision ("approved" / "rejected" / "requested_changes"),
           comment, created_at
- 썸네일 이미지 실제 파일은 게임 사이트의 `/opt/game/uploads/work-thumbs/` 에 있음.
  admin에서 표시할 때는:
    옵션 A) game.kevinsaem.com/uploads/work-thumbs/... 로 절대경로로 노출
    옵션 B) nginx에 alias 추가
  → 가장 단순한 A 옵션 권장.
- 관리자 권한 체크는 admin 기존 패턴(`require_web_role("admin","super_admin","mentor","senior_mentor")`) 그대로 사용.
- 심사자 user_id 는 `current_user.id`.

## 만들어야 할 것

### 1. 모델 추가 (마이그레이션 X — 게임 사이트가 이미 테이블 생성)
- /opt/admin/app/models/work.py 에 SQLAlchemy 모델 2개를 read-only 로 추가.
  주석에 "★ READ-ONLY — game 프로젝트가 마이그레이션 관리. 컬럼 추가/삭제 X" 명시.
- /opt/admin/app/models/__init__.py 에 import 등록 (Base.metadata 노출 X — autogen에서 제외 필요).
- alembic env.py 의 include_object 에 'student_game_work_submission', 'student_game_work_review' 를 game 프로젝트 소유로 제외(=관리 X) 처리.

### 2. 라우터 추가
파일: /opt/admin/app/routers/admin.py 안에 섹션 추가 (또는 별도 admin_works.py).

엔드포인트:
- GET  /admin/works                — 심사 목록 페이지 (HTML)
- GET  /admin/works/{id}           — 단일 심사 상세 페이지 (HTML)
- POST /admin/works/{id}/approve   — 승인 (폼 액션)
- POST /admin/works/{id}/reject    — 반려 (폼 액션, reason 필수)

권한: require_web_role("mentor","senior_mentor","admin","super_admin").

### 3. 비즈니스 규칙
- 승인 처리 시:
  - work.status = 'published'
  - work.approved_at = now, work.published_at = now
  - work.rejection_reason = NULL
  - student_game_work_review 에 (submission_id, reviewer_id=current_user.id, decision='approved', comment) INSERT
  - **출품자에게 보너스 P 100 적립** — student_game_point_log INSERT
    (user_id=work.user_id, activity_key='work_approved',
     delta_p=100, note=f"작품 승인 보너스: {work.title[:50]}")
- 반려 처리 시:
  - work.status = 'rejected'
  - work.rejected_at = now
  - work.rejection_reason = reason (입력 필수, 2~2000자)
  - student_game_work_review INSERT (decision='rejected', comment=reason)
- 멘토가 상세 페이지를 열면 work.status 가 'submitted' 였으면 'under_review' 로 자동 마킹.

### 4. 템플릿 (Jinja2)
admin 의 기존 디자인 톤(부트스트랩? Tailwind? — admin 기존 페이지 확인 후 동일) 따라 두 페이지:

#### /admin/works (목록)
- 상태 필터 탭: submitted | under_review | approved | rejected | published | (전체)
- 컬럼: 썸네일(80×50), 제목, 출품자(이름·학년), 카테고리, 제출일, 상태 배지, [열기] 링크
- 정렬: submitted_at ASC (오래된 순) — 심사 큐 워크플로
- 페이지네이션: 페이지당 30건

#### /admin/works/{id} (상세)
- 좌측 큰 썸네일 + 작품 메타 (제목, 소개, 상세 설명, 접속 URL → 새창 열림, 스택 태그, 카테고리)
- 우측 사이드패널:
  - 출품자 정보 (이름, 학년, 센터, 가입일)
  - 출품 이력 (몇 번째 제출인지, 이전 반려 사유)
  - 심사 폼: <textarea name="comment"> + [승인] [반려] 버튼
  - 심사 이력 테이블 (이전 심사 기록)
- 상단에 [↩ 큐로] 링크
- 외부 URL은 target="_blank" rel="noopener noreferrer" 필수.

### 5. 안전·UX
- 같은 작품을 두 명 멘토가 동시 처리 못하게: under_review 표시되면 노란 경고 "다른 멘토 N분이 심사 중일 수 있어요"
  (간단하게 status 만으로 표시. 락은 도입 X.)
- 반려 시 reason 비어있으면 폼 검증 실패 → 같은 화면에 에러 표시.
- 승인·반려 후엔 큐로 리다이렉트 (PRG 패턴).
- 모든 액션은 audit log 에 남김 (기존 admin 패턴 따라). 필드: 멘토ID, 작품ID, 결정, 시각, IP, UA.

### 6. 검증·테스트
- 권한 없는 사용자(=학생)는 /admin/works 접근 시 403.
- 학생이 제출한 작품이 즉시 admin 큐에 보여야 함.
- 승인 후 게임 사이트의 plaza.html(/api/game/plaza/items)에 노출되는지 확인.
- 승인 후 student_game_point_log 에 100P 행이 정확히 1건 INSERT 되는지 확인 (중복 금지).
- 반려 후 학생이 게임 사이트 lab.html "내 작품" 에서 빨간 사유 박스를 보고 수정·재출품 가능한지 확인.

### 7. 작업 완료 보고
- 추가/수정 파일 목록
- 새 라우트 경로
- 권한 동작 확인 결과
- 슬랙 웹훅으로 완료 알림
  https://hooks.slack.com/services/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

## 절대 하지 말 것

- ❌ student_game_work_submission · student_game_work_review · users · student_game_point_log 등의
  스키마를 ALTER/DROP/마이그레이션으로 건드리지 말 것. 모두 game 프로젝트가 마이그레이션 관리.
- ❌ alembic 마이그레이션 생성 금지 (지금은 admin 쪽에 자체 마이그 X).
- ❌ work.user_id 변경 같은 위험한 PATCH 금지. admin은 심사만.
- ❌ 학생 본명 노출은 admin 내부 화면이라 OK. 외부 노출 페이지로 가게 만들지 말 것.
```

---

## 보충 정보 (위 프롬프트 안에서 다시 강조해도 됨)

### 게임 사이트 라우터 참고 (같은 로직을 admin 쪽에서 다시 구현)
- 파일: `/opt/game/app/routers/work.py`
- 심사 API 부분 (approve / reject / list_pending / list_reviews) 의 동작이 정확히 admin 화면이 해야 할 일.
- 다만 게임 사이트의 `/api/lab/works/...` 엔드포인트를 admin 이 직접 호출해도 됨 (간단). 또는 DB 직접 다뤄도 됨.

### 권장 패턴 — DB 직접 다루기 vs API 호출
| 옵션 | 장점 | 단점 |
|---|---|---|
| A. admin 이 DB 직접 다룸 | game API 변경에 영향 없음 / 빠름 | 로직 중복 |
| B. admin 이 game API 호출 | 로직 한 곳 | 인증·네트워크 비용 / game 라우터에 admin 전용 키 필요 |

★ 권장: **옵션 A (DB 직접)**. game 사이트와 admin 의 권한 모델이 다르므로 admin 자체 권한으로 처리.

### 핵심 SQL 1줄 메모 (admin에서 그대로 써먹을 수 있음)
승인 후 100P 적립:
```sql
INSERT INTO student_game_point_log (user_id, activity_key, delta_p, note, occurred_at, created_at)
VALUES (:owner_id, 'work_approved', 100, :note, NOW(), NOW());
```
