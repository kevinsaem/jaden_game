# 수강생 화면 구축 지시서 — "포인트 적립 방법" 안내

> **대상:** 수강생 게임웹(game.kevinsaem.com) 프런트엔드 에이전트
> **작성:** 관리자(admin) 담당 · 2026-07-15
> **목표:** 수강생이 **"어떻게 하면 포인트(P)를 얻는지"** 스스로 찾아볼 수 있는 안내 화면을 만든다. **백엔드·데이터는 이미 완성**돼 있으니 프런트 화면만 만들면 된다.
>
> **한 줄 원칙:** 적립 규칙은 **하드코딩 금지**. 반드시 API(`GET /api/wallet/points`)의 `rules` 배열을 그려라. 본사가 정책을 바꾸면 재배포 없이 즉시 반영돼야 한다.

---

## 0. 배경

- 본사(관리자)가 포인트 적립 규칙(활동별 지급 P·하루 한도)을 **DB 테이블 `student_game_point_rule`**로 관리한다. 값 변경은 **재배포 없이 즉시** 게임웹에 반영된다(캐시 없음).
- 지금은 학생이 **자기 포인트 잔액·내역**은 지갑에서 보지만, **"무엇을 하면 포인트를 얼마 받는지"** 규칙 전체를 한눈에 보는 화면이 없다. → 그걸 만드는 게 이번 작업.
- 학생 경제 흐름: **활동으로 P 적립 → 캐시(W)로 환전(10P=1W) → 상점에서 사용.** 이 화면은 그 첫 단계(P 버는 법) 안내.

---

## 1. 데이터 소스 — `student_game_point_rule` (하드코딩 금지)

공유 DB(booking/admin과 동일). 스키마는 게임웹 alembic 관리. **프런트는 직접 건드리지 말고 API로만** 사용(참고용 스키마):

| 컬럼 | 타입 | NULL | 의미 |
|---|---|---|---|
| `id` | bigint PK | no | |
| `key` | varchar(40) **UNIQUE** | no | 활동 식별자(코드 연동, 화면 표시엔 불필요) |
| `label` | varchar(80) | no | **학생에게 보이는 한글 이름** (예: "매일 첫 로그인") |
| `delta` | integer | no | **지급 포인트(P)** (보통 양수) |
| `limit_per_day` | integer | yes | **하루 지급 횟수 한도. NULL = 무제한** |
| `sort_order` | integer | no | 노출 정렬(작을수록 위) |
| `is_active` | boolean | no | 판매중 여부. **false는 API가 이미 숨김** |
| `created_at`/`updated_at` | timestamptz | no | |

> 즉 화면에 필요한 건 **label(활동 이름) · delta(지급 P) · limit_per_day(하루 한도)** 세 개다.

---

## 2. 백엔드 API — 이미 구현됨 (그대로 호출) ⭐️

**규칙 전용 새 API를 만들 필요 없다.** 기존 지갑 포인트 API가 규칙을 함께 준다.

### `GET /api/wallet/points` (로그인한 수강생 세션 필요)

```jsonc
{
  "balance_p": 1200,                     // 내 포인트 잔액(참고용, 함께 보여주면 좋음)
  "rules": [                             // ← 이 배열을 그리면 됨 (활성 규칙만, 정렬순)
    { "key": "daily_login",  "label": "매일 첫 로그인",        "delta": 1,  "limit_per_day": 1 },
    { "key": "class_attend", "label": "학원 수업 출석",        "delta": 20, "limit_per_day": 1 },
    { "key": "mission_card", "label": "오늘의 미션 카드 완료",  "delta": 5,  "limit_per_day": 12 },
    { "key": "work_approved","label": "작품 승인",             "delta": 100,"limit_per_day": null }  // null=무제한
    // ... 활성 규칙 전부
  ],
  "items": [ /* 최근 적립·사용 내역 50건 */ ],
  "total_count": 37
}
```

- `rules` = `student_game_point_rule` 중 **is_active=true 만, sort_order 순**으로 이미 정렬돼 옴 (`app/core/point_rules.list_rules`).
- `limit_per_day`가 **null 이면 "무제한"**, 숫자면 "하루 N회까지".
- 폴백: DB에 규칙 행이 없으면 코드 기본값(`DEFAULT_POINT_RULES`)으로 채워 옴 → **어떤 경우든 rules는 비지 않는다.** 프런트는 그냥 API 결과만 믿고 그리면 됨.

---

## 3. 만들 화면 (프런트만)

### 배치 (택1 — 팀 판단)
- **지갑/쇼핑 화면 안의 "포인트 버는 법" 탭/버튼**, 또는
- 별도 안내 페이지 (예: `prototype-mobile-v2/point-guide.html` + 라우트), 지갑에서 링크.
- 최소한 **지갑(포인트) 화면에서 한 번에 들어갈 수 있는 진입점**은 있어야 함.

### 내용
- 제목: "포인트 버는 방법" / "이렇게 하면 포인트를 받아요" 등 학생 친화적으로.
- (선택) 상단에 **내 포인트 잔액**(`balance_p`) 표시.
- **규칙 리스트** — `rules` 배열을 순서대로 카드/행으로:
  - 활동 이름(`label`)
  - 지급 포인트 강조 (`+{delta} P`)
  - 하루 한도 (`limit_per_day` null → "무제한", 숫자 → "하루 N회")
- 하단 안내: "모은 포인트(P)는 캐시(W)로 바꿔(10P=1W) 상점에서 쓸 수 있어요." → 쇼핑/환전으로 링크하면 흐름이 매끄럽다.

### 요구사항
- **PC + 모바일 모두** (모바일 웹 `prototype-mobile-v2` 우선, 디자인 시스템 `tokens.css`/`app.css` 톤 유지).
- 로그인 안 된 상태 → 로그인으로.
- 빈 상태 처리(이론상 없지만 방어적으로).
- 숫자 표기 통일, 아이콘/이모지로 활동을 직관적으로 보여주면 좋음(선택).

---

## 4. 절대 규칙

1. **규칙 하드코딩 금지.** 반드시 `GET /api/wallet/points`의 `rules` 사용. 본사 변경이 즉시 보여야 함.
2. **새 API·새 테이블 만들지 말 것.** 규칙은 이미 노출됨. 화면만 추가.
3. `student_game_point_rule` **스키마 변경 금지**(ALTER/DROP). 읽기 전용.
4. `is_active=false`(중단된 규칙)는 API가 이미 걸러줌 — 별도 처리 불필요.

---

## 5. 완료 체크리스트

- [ ] 지갑/쇼핑에서 "포인트 버는 법" 화면으로 진입 가능
- [ ] `rules` 배열이 label·+P·하루한도로 정확히 표시(무제한/N회 구분)
- [ ] 본사에서 규칙 값·활성 변경 시 새로고침하면 즉시 반영(하드코딩 아님)
- [ ] 내 포인트 잔액(`balance_p`) 표시(선택)
- [ ] "P→W 환전→상점" 흐름으로 링크
- [ ] 모바일 360px·PC 넓은 화면 레이아웃 정상

---

## 6. 참고 파일 (게임웹 저장소)

- 포인트 API: `app/routers/wallet.py` → `GET /api/wallet/points` (`rules` 포함)
- 규칙 읽기 계층: `app/core/point_rules.py` (`list_rules` / `get_rule` / `label_for` / `DEFAULT_POINT_RULES` 폴백)
- 모델: `app/models/point_rule.py` (`StudentGamePointRule`)
- 스키마 응답: `app/schemas/wallet.py` (`PointRule`, `WalletPointsResponse`)
- 모바일 디자인 시스템: `prototype-mobile-v2/tokens.css`, `app.css`, `app.js`, `wallet.html`(지갑 참고)
- 정적 페이지 라우트 등록: `app/main.py` (기존 `/wallet/points.html` 등 패턴)

> 참고: 관리자 쪽에도 같은 정책을 보는 화면이 있음 — 본사=편집(`/admin/point-rules`), 센터관리자·멘토=읽기전용(`/admin/point-rules/guide`). 학생 화면은 그 "학생용 버전"이라 보면 된다.

---

### 협의 필요 시
새 적립 활동(신규 key) 추가, 화면 배치(탭 vs 별도 페이지) 등은 관리자 담당과 협의.
