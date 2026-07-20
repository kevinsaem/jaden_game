# [PROMPT] booking/admin — 학생 작품 심사 관리 화면

> 이 문서를 booking/admin 프로젝트의 AI 또는 개발자에게 **그대로 붙여넣어** 사용하세요.
> 게임 사이트(game.kevinsaem.com)와 같은 PostgreSQL DB를 공유합니다.
> 작성: 2026-06-10 (게임 사이트 측 컨텍스트 기준)

---

## 0. 한 줄 요약

학생이 게임 사이트(game.kevinsaem.com)에서 자기 작품을 **출품(submitted)** 하면, 학원 관리자(센터 관리자·멘토)가 **booking/admin에서 그 목록을 보고 승인·반려**한다. 승인된 작품만 **메이커 광장(/plaza.html)** 에 노출된다.

---

## 1. 작품 라이프사이클 (상태 머신)

| 상태 | 의미 | 누가 전이 |
|---|---|---|
| `draft` | 학생이 작성 중 (미제출) | 학생 |
| `submitted` | 학생이 심사 요청 함 → **대기열** | 학생 → 관리자 |
| `under_review` | 관리자가 상세를 열어봤다 (선택적, 동시 작업 방지용) | 관리자 |
| `approved` | 승인됨. 광장 게재 가능 | 관리자 |
| `rejected` | 반려됨. 학생이 수정 후 재출품 가능 | 관리자 |
| `published` | 광장에 실제 게재 중 | 시스템 또는 학생 |
| `retired` | 회수됨 (학생/관리자가 내림) | 학생 또는 관리자 |

기본 전이 흐름:
```
draft → submitted → (under_review →) approved → published
                                  ↘ rejected → (학생 수정) → submitted ...
                          published → retired
```

---

## 2. 공유 DB 테이블 (PostgreSQL, schema=public)

> 두 테이블 모두 게임 사이트가 alembic으로 관리. booking/admin은 **조회 + UPDATE만 권장** (INSERT는 학생이 게임 사이트에서). 컬럼·테이블 추가 변경은 게임 사이트 측에 알릴 것.

### 2-A. `student_game_work_submission` — 작품 마스터

| 컬럼 | 타입 | 비고 |
|---|---|---|
| `id` | bigint PK | |
| `user_id` | int FK→users.id | 출품 학생 |
| `title` | varchar(120) NOT NULL | |
| `slug` | varchar(80) UNIQUE NULL | 공개 URL용 |
| `summary` | varchar(200) NULL | 광장 카드 한 줄 |
| `description` | text NULL | 상세 |
| `external_url` | varchar(500) NULL | 작품 접속 URL (Replit·Vercel 등) |
| `thumbnail_url` | varchar(500) NULL | `/uploads/works/...` 또는 외부 |
| `category` | varchar(20) NULL | `game` / `web` / `app` / `code` |
| `stack_tags` | text[] NULL | `["Python","Three.js"]` 같은 배열 |
| `status` | varchar(20) NOT NULL DEFAULT `'draft'` | 위 7개 enum 중 하나 |
| `submitted_at` | timestamptz NULL | submitted 전이 시각 |
| `approved_at` | timestamptz NULL | |
| `rejected_at` | timestamptz NULL | |
| `rejection_reason` | text NULL | 학생에게 보여줄 사유 |
| `published_at` | timestamptz NULL | |
| `view_count` `visit_count` `total_active_seconds` `likes_count` | int / bigint | Phase 2 통계용 — 관리자 화면에선 read-only로만 |
| `created_at` `updated_at` | timestamptz | server_default now() / onupdate now() |

### 2-B. `student_game_work_review` — 심사 이력 (한 작품 N건)

| 컬럼 | 타입 | 비고 |
|---|---|---|
| `id` | bigint PK | |
| `submission_id` | bigint FK→student_game_work_submission.id ON DELETE CASCADE | |
| `reviewer_id` | int FK→users.id ON DELETE RESTRICT | 심사한 멘토/관리자 |
| `decision` | varchar(20) NOT NULL | `approved` / `rejected` / `requested_changes` |
| `comment` | text NULL | 학생·기록용 코멘트 |
| `created_at` | timestamptz NOT NULL DEFAULT now() | |

→ 한 작품에 여러 행이 누적된다(재출품 흐름 추적). 학생이 마지막으로 본 사유는 보통 마지막 review.comment 또는 submission.rejection_reason.

---

## 3. 권한 정책

- **센터 관리자**(`user_roles`에 'admin'·'mentor' 또는 그에 준하는 역할)는 자신의 `center_id`에 속한 학생의 작품만 조회·심사한다.
- 본사 슈퍼관리자가 있다면 모든 센터 작품 조회 가능 (booking/admin의 기존 권한 모듈 사용).
- 학생(`student_id`)의 `center_id` 매칭은 `users.center_id` 기준.
- **`reviewer_id`** 컬럼은 무조건 현재 로그인한 관리자의 `users.id`로 채울 것.

---

## 4. 만들 화면 — 2개

### 화면 ① 목록 (`/admin/works/review` 같은 경로 추천)

**상단 필터·정렬 바**
- 상태 탭: `대기 (submitted)` · `심사 중 (under_review)` · `승인됨 (approved)` · `반려 (rejected)` · `게재 중 (published)` · `전체`
  - 기본 진입: `대기 (submitted)`
- 센터 선택 (슈퍼관리자에게만 노출)
- 검색: title / 학생 이름 부분 일치
- 정렬: `submitted_at` DESC (대기 탭) / `updated_at` DESC (기타)

**리스트 항목 1행**
- 썸네일 (없으면 카테고리 색 placeholder)
- 제목 + 학생 이름·학년 + 센터명 (슈퍼관리자만 표시)
- 카테고리 칩 / 스택 칩 (최대 3개)
- 출품일 / 마지막 변경일 (상대 시간 + tooltip ISO)
- 상태 칩 (색: pending=옐로, review=시안, approved=그린, rejected=레드)
- 액션 버튼: `상세 보기 →` 또는 `검토 시작 →` (status가 submitted면 클릭 시 under_review로 전이)

**Empty state**
- "심사 대기 중인 작품이 없어요" + 일러스트

### 화면 ② 상세 + 심사 (`/admin/works/review/[id]` 같은 경로)

**좌측 (작품 정보, 읽기 전용)**
- 제목
- 학생 정보 (이름·학년·센터)
- 카테고리 / 스택 태그
- 작품 접속 URL — **새 탭으로 열어 실제 작품 확인 버튼** 큰 것
- 썸네일 (있으면 큰 이미지)
- 한 줄 소개 (summary)
- 상세 설명 (description, pre-wrap)
- 출품일 / 마지막 수정일 / 현재 상태 칩

**우측 (심사 액션, 큰 카드)**
- **승인** 버튼 (그린) → confirm → DB UPDATE
- **수정 요청** 버튼 (옐로) → 사유 textarea(필수) → DB UPDATE
- **반려** 버튼 (레드) → 사유 textarea(필수) → DB UPDATE
- 코멘트 textarea (선택, 학생에게 전달)

**하단 (심사 이력)**
- `student_game_work_review` rows DESC
- 각 행: 심사자 이름 + 결정 칩 + 시각 + 코멘트

---

## 5. 액션별 DB 작업 (트랜잭션 1개로 묶을 것)

### ① 상세 진입 (submitted → under_review)
```sql
UPDATE student_game_work_submission
SET status='under_review', updated_at=NOW()
WHERE id=:id AND status='submitted';
-- 이미 under_review/approved/rejected면 건드리지 않음
```

### ② 승인 (approved)
```sql
INSERT INTO student_game_work_review (submission_id, reviewer_id, decision, comment)
VALUES (:id, :admin_id, 'approved', :comment_nullable);

UPDATE student_game_work_submission
SET status='approved', approved_at=NOW(), rejection_reason=NULL, updated_at=NOW()
WHERE id=:id AND status IN ('submitted','under_review','rejected');
```
※ **승인 = 광장 게재 즉시인지 별도 단계인지**는 사장님 결정(아래 7번 Q1 참고). 본 문서는 **승인 = 즉시 광장 노출**을 기본으로 함 → 게임 사이트 광장 쿼리가 `status IN ('approved','published')` 모두 노출하도록 합의되어 있음.

### ③ 수정 요청 (requested_changes)
```sql
INSERT INTO student_game_work_review (submission_id, reviewer_id, decision, comment)
VALUES (:id, :admin_id, 'requested_changes', :reason);

UPDATE student_game_work_submission
SET status='rejected', rejected_at=NOW(), rejection_reason=:reason, updated_at=NOW()
WHERE id=:id;
```
※ 수정 요청은 status를 `rejected`로 두어 학생이 수정 후 다시 `submitted`로 올릴 수 있게 함. (별도 `changes_requested` 상태를 두지 않는 단순 모델.)

### ④ 반려 (rejected)
```sql
INSERT INTO student_game_work_review (submission_id, reviewer_id, decision, comment)
VALUES (:id, :admin_id, 'rejected', :reason);

UPDATE student_game_work_submission
SET status='rejected', rejected_at=NOW(), rejection_reason=:reason, updated_at=NOW()
WHERE id=:id;
```

### ⑤ 회수 (retired) — 이미 게재된 작품 내리기
```sql
UPDATE student_game_work_submission
SET status='retired', updated_at=NOW()
WHERE id=:id AND status IN ('approved','published');
```

---

## 6. 권한 룰 적용 SQL (센터 관리자 기준)

목록 쿼리 예시:
```sql
SELECT w.*, u.name AS student_name, u.grade AS student_grade, u.center_id
FROM student_game_work_submission w
JOIN users u ON u.id = w.user_id
WHERE
  ( :is_super = true OR u.center_id = :admin_center_id )
  AND ( :status_filter IS NULL OR w.status = :status_filter )
  AND ( :search IS NULL OR w.title ILIKE '%' || :search || '%' OR u.name ILIKE '%' || :search || '%' )
ORDER BY
  CASE WHEN w.status='submitted' THEN COALESCE(w.submitted_at, w.updated_at) ELSE w.updated_at END DESC
LIMIT 50;
```

---

## 7. 사장님께 확인할 결정 분기점

booking/admin 작업 시작 전 사장님께 다시 확인:

### Q1. 승인 = 즉시 광장 노출?
- A) **승인 = 즉시 광장 노출** (단순). 본 문서 기본값.
- B) 승인 후 별도 "게재" 토글 — 학생 또는 관리자가 published로 한 번 더 누름.

### Q2. 반려 시 사유 학생에게 어떻게 전달?
- A) `rejection_reason`을 학생 화면(나의 연구실)에 그대로 노출.
- B) 슬랙·문자 알림 별도 시스템.
- C) A + B.

### Q3. 썸네일 업로드 — booking/admin이 직접 변경 가능?
- A) 학생이 올린 것 그대로만 표시. 관리자는 못 바꿈.
- B) 관리자가 부적절한 경우 교체 가능 (업로드 API 필요).

### Q4. 외부 URL 안전 점검
- 외부 URL이 동작하는지(HTTP 200?) booking/admin이 매번 head check를 하는가, 아니면 관리자가 직접 새 탭으로 확인하는 게 전부인가? 후자가 단순함.

### Q5. 슈퍼관리자 vs 센터 관리자 권한 매핑
- `users.center_id` / `user_roles` 테이블 사용. booking/admin 기존 모듈에 맞춰 구현.

---

## 8. 게임 사이트(game.kevinsaem.com) 측 책임 — booking/admin이 신경 쓸 필요 X

- **광장(plaza)에서 노출**: 게임 사이트가 `status IN ('approved','published')` 필터로 조회.
- **학생에게 결과 표시**: 학생이 `/lab.html`(나의 연구실)에서 `rejection_reason`을 봄.
- **재출품**: 학생이 `status='draft' / 'rejected'`인 작품을 다시 `submitted`로 올릴 수 있게 게임 사이트가 처리.
- **공유 테이블 ALTER/DROP은 게임 사이트 alembic만** — booking/admin이 컬럼 추가 필요하면 사장님 통해 게임 사이트에 알릴 것.

---

## 9. 디자인 가이드

- booking/admin의 기존 라이트 톤(베이지 #F7F4EC + 골드 액센트 등)에 맞출 것.
- 상태 칩 색은 일관: submitted=옐로, under_review=시안, approved=그린, rejected=레드, published=옅은 시안, retired=그레이.
- 액션 버튼(승인·반려)은 큰 사이즈 + confirm 모달 — 실수 방지.
- 모바일에서 사장님이 자주 봄. 한 화면 안에 상세+심사 영역 모두 들어가도록 가로폭 절약.

---

## 10. 테스트 시나리오 (booking/admin 개발 검증용)

1. 게임 사이트에서 학생 1명이 작품 1개 출품(status=submitted) — 사장님이 게임 사이트에서 만들어 둠.
2. booking/admin 관리자 로그인 → 목록 진입 → 그 작품 보임.
3. 상세 클릭 → under_review로 전이됨(목록 새로고침해서 확인).
4. 외부 URL 새 탭 열어 작품 확인.
5. 승인 → status=approved, approved_at=now, review row 1건 추가됨.
6. 게임 사이트 광장(`/plaza.html`)에 그 작품이 즉시 노출됨.
7. 반려 시나리오: 다른 작품으로 반려 → rejection_reason 저장 확인.
8. 권한 누수 점검: 다른 센터 관리자로 로그인 시 다른 센터 학생 작품 안 보임.

---

## 11. 추가 안내 (참고)

- 게임 사이트 코드 위치: `/Users/kevin/project/kevinsaem_students_gameweb/app/models/work.py` (스키마 원본)
- 게임 사이트 alembic version_table: `alembic_version_game` (booking/admin과 분리)
- 작품 ID로 광장 노출 미리보기: `https://game.kevinsaem.com/plaza.html` (관리자도 학생 모드로 볼 수 있음 — 필요하면 별도 admin 미리보기 API 따로 작성)
- 게임 사이트 측 의문이 생기면 게임 사이트 담당(Claude) 채팅으로 사장님께 다시 확인.

---

**위 내용을 그대로 booking/admin 프로젝트의 AI 에이전트 또는 개발자에게 전달하시면 됩니다.**
