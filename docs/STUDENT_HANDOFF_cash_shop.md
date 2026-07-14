# 수강생 개발 인수인계 — 캐쉬(W) 상점 구매 (PC + 모바일 웹)

> **대상:** 수강생 게임웹(game.kevinsaem.com) 프런트엔드를 개발하는 에이전트/개발자
> **작성:** 관리자(admin) 담당 · 2026-07-15
> **한 줄 요약:** 관리자에서 **상점 상품(마켓 아이템)을 CRUD·재고관리**하는 화면이 완성됐다. 이제 수강생이 **PC와 모바일 웹 모두에서 캐쉬(W)로 그 상품을 구매**할 수 있게 프런트를 맞춰야 한다. **백엔드 구매 API는 이미 완성**돼 있고, **PC 상점 페이지도 있으나, 모바일 웹에는 상점 화면이 아직 없다 → 이게 이번 작업의 핵심.**

---

## 0. 배경 — 무엇이 바뀌었나

- 관리자(booking/admin, `/admin/market-items`)에 **캐쉬 상점 상품 관리** 화면이 새로 생겼다. 슈퍼관리자가 상품을 **등록·수정·삭제·재고 보충·판매 켜기끄기** 할 수 있고, 값 변경은 **재배포 없이 즉시** 반영된다.
- 상품 데이터는 공유 테이블 **`game_market_item`** 에 있다(게임웹 alembic이 스키마 관리). 관리자는 이 테이블 **데이터만** 바꾼다.
- 따라서 수강생 상점 화면은 **절대 상품을 하드코딩하지 말고**, 반드시 API(`/api/market/items`)로 실시간 카탈로그를 받아 그려야 한다. 관리자가 오늘 새 상품을 올리면 학생 화면에 바로 떠야 한다.

---

## 1. 현재 상태 진단 (무엇이 되어 있고, 무엇이 없나) ⭐️

작업 전에 이 표를 먼저 이해할 것. **백엔드·PC는 대부분 되어 있고, 모바일이 비어 있다.**

| 영역 | 상태 | 해야 할 일 |
|---|---|---|
| **백엔드 마켓 API** (`app/routers/market.py`) | ✅ **완성** | 그대로 사용. 목록·구매·가방·장착·사용 전부 있음 |
| **백엔드 캐쉬 환전** (`app/routers/wallet.py`) | ✅ **완성** | 그대로 사용. 10P=1W 전환, 잔액 조회 |
| **관리자 상품 관리** (admin) | ✅ **완성**(별도 저장소) | 손댈 것 없음. 카탈로그 소스 |
| **PC 상점** (`market.html`) | 🟡 **있음·API 연동됨** | **검증·정비**. 관리자 카탈로그·모든 지급방식·반응형 재확인 |
| **PC 가방** (`inventory.html`) | 🟡 **있음** | 구매 후 흐름 검증 |
| **모바일 상점** (`prototype-mobile-v2/`) | ❌ **없음** | **신규 제작**(이번 작업의 핵심) |
| **모바일 가방/수령코드** | ❌ **없음** | **신규 제작** |
| **모바일 하단탭 '상점' 진입점** | ❌ **없음** | 탭바에 상점 추가 |

> 모바일 웹이 **수강생의 기본 접속 경로**다(`/` → `prototype-mobile-v2/login.html`). 현재 모바일 하단탭은 `홈 · 광장 · 연구실 · 성장 · 지갑` 5개뿐이고 **상점이 없어서, 학생이 캐쉬를 벌어도 모바일에서 쓸 데가 없다.** 여기를 채우는 게 목표.

---

## 2. 데이터 소스 — `game_market_item` (하드코딩 금지)

상품 1건의 필드(프런트가 쓰는 것 중심):

| 필드 | 의미 | 프런트 활용 |
|---|---|---|
| `id` | 상품 id | 구매 요청 `item_id` |
| `code` | 코드 식별자 | 내부 식별(스킨 적용 등 게임 연동 시) |
| `category` | `digital`(디지털) / `reward`(실물 보상) / `booster`(부스터) | 카테고리 탭·필터 |
| `title` | 상품명 | 카드 제목 |
| `description` | 설명 | 카드/상세 |
| `image_emoji` | 이모지 아이콘 | 이미지 없을 때 대체 |
| `image_url` | 이미지 URL | **있으면 썸네일, 없으면 이모지** |
| `price_w` | 정가(캐쉬 W) | 가격 표시 |
| `stock_total` / `stock_left` | 총재고 / 남은재고. **NULL=무제한** | 재고·품절 판단 |
| `season_start` / `season_end` | 판매 기간(선택) | "○일까지" 뱃지 |
| `is_active` | 판매중 여부 | **API가 false를 이미 걸러줌**(프런트 노출 안 됨) |
| `sort_order` | 정렬(작을수록 앞) | API가 정렬해서 줌 |
| `delivery_kind` | `instant` / `manual_approve` / `consumable` | **구매 후 처리·안내 분기(3장)** |

---

## 3. 백엔드 API 계약 (이미 구현됨 — 그대로 호출)

모든 엔드포인트는 **로그인한 수강생 세션** 필요(다른 학생 페이지와 동일한 인증).

### 3-1. 상품 목록 — `GET /api/market/items?category=all|digital|reward|booster`

응답:
```jsonc
{
  "items": [{
    "id": 1, "code": "skin_nova_violet", "category": "digital",
    "title": "🪐 NOVA 보라 스킨", "description": "...",
    "image_emoji": "🪐", "image_url": null,
    "price_w": 200,
    "effective_price_w": 140,      // 핫딜 할인 적용가 (없으면 price_w와 동일)
    "is_hot_deal": true, "discount_pct": 30,
    "stock_left": null,            // null=무제한
    "is_limited": false,           // stock_total 이 지정된 한정판인가
    "season_end": null,
    "delivery_kind": "instant",
    "sold_out": false,
    "owned": false                 // 디지털인데 이미 보유 중인가
  }],
  "balance_w": 350,                // 학생의 현재 캐쉬 잔액 (구매 가능 판단용)
  "hot_deal_id": 1,
  "hot_deal_discount_pct": 30
}
```
- **핫딜:** 매일 자정 자동 회전. 활성 상품 중 1개를 −30%. **실물(manual_approve)은 핫딜 제외.**
- **가격은 항상 `effective_price_w`로 결제**된다(핫딜이면 할인가). 정가는 취소선으로 함께 보여주면 좋다.

### 3-2. 구매 — `POST /api/market/purchase` body `{ "item_id": 1 }`

성공(201):
```jsonc
{
  "purchase_id": 12, "item_code": "...", "item_title": "...",
  "paid_w": 140, "balance_w": 210,        // 결제액·결제 후 잔액
  "delivery_kind": "instant",
  "pickup_code": null,                    // manual_approve 일 때만 6자리 코드
  "status": "approved",                   // manual_approve 는 "pending"
  "inventory_id": 5
}
```
실패(그대로 사용자에게 안내):
| HTTP | 상황 | 문구 예 |
|---|---|---|
| 404 | 없거나 판매중지된 상품 | "지금은 살 수 없는 상품이에요" |
| 410 | 품절(재고 0) | "품절된 상품이에요" |
| 409 | 캐쉬 부족 | 서버 detail에 `현재 xW, 필요 yW` 포함 |
| 409 | 이미 보유한 디지털 | "이미 가지고 있어요" |

### 3-3. 내 가방 — `GET /api/market/inventory`
```jsonc
{ "items": [{
  "id": 5, "item_id": 1, "code": "...", "category": "digital",
  "title": "...", "image_emoji": "🪐", "delivery_kind": "instant",
  "qty": 1, "is_equipped": false, "acquired_at": "...",
  "pickup_code": "7K9Q2M",          // manual_approve 미수령분의 코드
  "purchase_status": "pending"      // pending=수령 대기 / delivered=수령 완료
}]}
```

### 3-4. 장착/사용
- `POST /api/market/inventory/{inv_id}/equip` — 디지털(instant) **장착 토글**
- `POST /api/market/inventory/{inv_id}/use` — 부스터(consumable) **1개 소비**(qty−1)

### 3-5. 캐쉬(지갑) — 이미 모바일 `지갑` 탭에 구현됨
- `GET /api/wallet/cash` — 캐쉬 잔액·내역
- `POST /api/wallet/convert` — **포인트→캐쉬 전환(10P = 1W)**, 등급별 일일 한도 있음
- 상점에서 **캐쉬 부족 시** → 지갑의 "포인트를 캐시로 바꾸기"로 유도(딥링크)하면 UX가 매끄럽다.

---

## 4. 지급 방식 3종 — 구매 후 처리·안내 규칙 ⭐️

`delivery_kind` 에 따라 **구매 결과 화면과 가방 동작이 달라진다.** 반드시 분기할 것.

| delivery_kind | 뜻 | 구매 직후 | 가방에서 | 학생 안내 |
|---|---|---|---|---|
| **instant** | 디지털(스킨·프레임·뱃지) | 즉시 가방에 들어감. **중복 구매 불가**(owned=true면 '보유중') | **장착/해제**(equip) | "바로 사용할 수 있어요" |
| **consumable** | 부스터(소모품) | 즉시 가방. **여러 개 보유 가능**(qty↑) | **사용하기**(use, qty−1) | "가방에서 사용하세요" |
| **manual_approve** | 실물 보상(굿즈·멘토링권) | **6자리 수령코드** 발급, status=`pending` | 코드 표시 + '수령 대기' | "**학원 카운터에서 이 코드로 받으세요**" |

- **manual_approve 구매 결과 화면**에는 `pickup_code`(예: `7K9Q2M`)를 **크게** 보여주고, "학원에서 이 코드를 보여주면 실물을 드려요"라고 안내. 실제 지급(=delivered 처리)은 **관리자**가 한다.
- 가방에서 pending 코드는 눈에 띄게, delivered면 '수령 완료'로.

---

## 5. 만들어야 할 것 — 작업 체크리스트

### 5-A. PC 상점 (`market.html`, `inventory.html`) — 검증·정비
> 이미 `/api/market/*` 에 연결돼 있고 핫딜·재고·품절·보유·캐시부족·수령코드 모달까지 있음. 아래만 재확인:
- [ ] 관리자에서 **새 상품 추가/판매중지/재고변경** 후 새로고침하면 즉시 반영되는지
- [ ] 3종 `delivery_kind` 결과 화면이 각각 맞는지(특히 manual_approve 코드 표시)
- [ ] `image_url` 있는 상품은 썸네일, 없으면 이모지로 나오는지
- [ ] 태블릿~좁은 창까지 레이아웃 안 깨지는지(반응형)
- [ ] 구매 후 잔액·가방·품절 상태가 갱신되는지

### 5-B. 모바일 상점 — **신규 제작**(핵심)
`prototype-mobile-v2/` 디자인 시스템(`tokens.css`, `app.css`, `app.js`)과 **동일한 톤**으로 만들 것.
- [ ] **새 페이지**: `prototype-mobile-v2/market.html` (또는 팀 컨벤션에 맞는 이름)
  - [ ] 상단: **내 캐쉬(W) 잔액** 고정 표시 + '충전(포인트 전환)' 버튼 → 지갑 연결
  - [ ] 카테고리 탭(전체/디지털/부스터/실물보상) — `?category=` 로 필터
  - [ ] 상품 카드 그리드(모바일 2열 권장): 이미지/이모지, 제목, 가격(핫딜이면 정가 취소선+할인가), 뱃지(핫딜 −30%, 한정/품절임박, 시즌마감), 상태(품절/보유중/캐시부족/구매 버튼)
  - [ ] **구매 확인 → 구매 처리 → 결과** 흐름(모달/바텀시트). 결과에서 delivery_kind 분기(4장)
  - [ ] 실패(404/410/409) 메시지 처리, 캐시 부족은 지갑 전환으로 유도
- [ ] **가방(인벤토리)**: `prototype-mobile-v2/inventory.html` 또는 지갑 내 탭
  - [ ] 보유 목록, 디지털 장착/해제, 부스터 사용, manual_approve 수령코드·상태
- [ ] **하단 탭바에 '상점' 진입점 추가** — 현재 `홈·광장·연구실·성장·지갑`. 상점을 어디에 둘지(탭 추가 or 지갑 하위 진입)는 디자인 판단. 최소한 **지갑 화면에서 상점으로 가는 버튼**은 필수(지금 지갑엔 캐쉬 개념만 있고 쓸 곳 링크가 없음).
- [ ] 서버 라우트 추가 필요 시 `app/main.py` 에 정적 페이지 route 등록(기존 `/market.html` 패턴, no-cache 헤더 동일하게).

### 5-C. 공통
- [ ] 로그인 안 된 상태 접근 시 로그인으로(다른 페이지와 동일 처리)
- [ ] 숫자 천단위 콤마, W 단위 표기 통일
- [ ] 빈 상태(상품 0개/가방 비었을 때) 안내

---

## 6. 상태·엣지 케이스 (빠뜨리기 쉬움)

- **품절**: `sold_out=true` → 버튼 비활성 '품절'. (구매 시도해도 서버가 410)
- **보유중(디지털)**: `owned=true` → '보유중', 재구매 불가.
- **캐시 부족**: `balance_w < effective_price_w` → '캐시 부족' + 전환 유도.
- **재고 임박**: `is_limited && stock_left <= 10` → "N개 남음" 경고(PC가 이미 함).
- **핫딜**: `is_hot_deal` → 정가 취소선 + `effective_price_w` + `−discount_pct%` 뱃지. **결제는 effective_price_w**.
- **시즌 마감**: `season_end` 있으면 남은 기간 뱃지(만료 처리 로직은 서버 정책 따름).
- **구매 직후**: 목록의 `balance_w`·`stock_left`·`owned` 재요청 또는 응답값으로 로컬 갱신.

---

## 7. 절대 규칙 (공유 자원 — 반드시 준수)

- **상품 하드코딩 금지.** 무조건 `/api/market/items` 로 실시간 카탈로그 사용. 관리자 변경이 즉시 보여야 함.
- **`game_market_item` 스키마 변경 금지**(ALTER/DROP). 데이터는 관리자만 쓴다. 프런트는 읽고 구매 API만 호출.
- **가격·재고·중복·잔액 검증은 서버가 최종.** 프런트 검증은 UX용일 뿐, 서버 응답(409/410)을 신뢰.
- **결제 금액은 항상 `effective_price_w`** (핫딜 반영). 프런트에서 임의 계산 금지.
- 공유 DB(booking/admin과 동일). 게임 관련 신규 테이블은 `student_game_*` / `game_*` 접두사만.

---

## 8. 테스트 체크리스트 (완료 기준)

프런트 완료로 보고 전, **PC와 모바일 각각** 아래를 실제로 돌려볼 것:
- [ ] 목록이 관리자 카탈로그와 일치(추가/판매중지/재고변경 반영)
- [ ] 디지털 구매 → 즉시 가방 → 장착/해제 동작, 재구매 차단(409)
- [ ] 부스터 구매 → 여러 개 보유 → 사용 시 qty 감소
- [ ] 실물 구매 → 6자리 코드 표시 → 가방에 '수령 대기'로 보임
- [ ] 캐시 부족 시 구매 막힘 + 전환 유도
- [ ] 한정 상품 품절되면 '품절' 표시·구매 불가
- [ ] 핫딜 상품 할인가로 결제됨
- [ ] 모바일 좁은 화면(360px)·PC 넓은 화면 모두 레이아웃 정상
- [ ] 구매 후 캐쉬 잔액이 지갑과 상점에서 동일하게 갱신

---

## 9. 참고 파일 (게임웹 저장소)

- 백엔드 마켓 라우터: `app/routers/market.py` (목록·구매·가방·장착·사용)
- 백엔드 지갑/환전: `app/routers/wallet.py` (`/cash`, `/convert` 10P=1W, 등급별 한도)
- 모델: `app/models/cashmarket.py` (`GameMarketItem` / `StudentGamePurchase` / `StudentGameInventory` / `StudentGameCashLog`)
- PC 상점(참고·재사용): `market.html`, `inventory.html`
- 모바일 디자인 시스템: `prototype-mobile-v2/tokens.css`, `app.css`, `app.js`, `wallet.html`(지갑 참고)
- 정적 페이지 라우트 등록 위치: `app/main.py` (기존 `/market.html`, `/wallet/cash.html` 패턴)
- 관리자 상품 관리(참고): booking/admin `/admin/market-items` (상품 CRUD·재고 — 여기서 카탈로그가 만들어짐)

---

### 협의가 필요하면
- 새 지급방식·새 카테고리 추가, 상점 진입 위치(탭 추가 vs 지갑 하위), 시즌 만료 처리 정책 등은 관리자 담당과 협의.
