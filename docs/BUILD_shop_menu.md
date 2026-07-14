# 쇼핑(SHOP) 메뉴 구축 지시서 — 한 방에 만들기

> **대상:** 수강생 게임웹(game.kevinsaem.com) 프런트엔드 에이전트
> **작성:** 관리자(admin) 담당 · 2026-07-15
> **목표:** 하단 메뉴를 **`지갑` → `쇼핑`** 으로 바꾼 데 맞춰, **쇼핑 메뉴 화면 전체를 신규로 구축**한다. 백엔드(마켓·지갑 API)와 DB는 **이미 완성**돼 있으니, 이 문서 하나로 프런트를 한 번에 만들 수 있다.
>
> **한 줄 원칙:** 상품·잔액·재고는 **전부 API로 실시간** 받는다. 하드코딩 금지. 관리자가 상품을 바꾸면 즉시 반영돼야 한다.

---

## 0. 컨텍스트 — 지금 상황

- 관리자(admin)에 **캐쉬 상점 상품 관리** 화면이 생겼다. 슈퍼관리자가 상품을 등록·수정·삭제·재고보충·판매토글 하며, **재배포 없이 즉시** 게임웹에 반영된다.
- 학생 경제: **활동 포인트(P)** 를 벌어 → **캐시(W)** 로 전환(10P=1W) → **상점에서 W로 상품 구매**.
- 백엔드 API(마켓·지갑)는 **전부 구현 완료**. 프런트만 만들면 된다.
- 기존 `지갑` 은 포인트/재료비/캐시 **잔액·내역 보기** 중심이었다. 이제 `쇼핑` 은 여기에 **상점(구매) + 가방(보유)** 을 더한 **소비 허브**가 된다.

---

## 1. 쇼핑 메뉴 정보구조 (화면 구성)

쇼핑 메뉴 하나에 아래 3개 화면(탭 또는 서브페이지)을 담는다:

```
쇼핑(SHOP)
├─ ① 상점(Store)      ← 메인. 카테고리별 상품 + 캐시 잔액 + 구매
├─ ② 내 캐시(Cash)     ← 잔액 + 포인트→캐시 전환 + 캐시 내역
└─ ③ 내 가방(Bag)      ← 보유 아이템 + 장착/사용 + 실물 수령코드
```

- **진입 시 기본 화면 = ① 상점.**
- 상단에 **내 캐시(W) 잔액**을 항상 고정 노출(어느 탭에서든 보이게).
- 캐시 부족 → ② 전환으로 자연스럽게 유도.
- (선택) 포인트/재료비 잔액·내역은 기존 지갑 API가 있으니 ② 안에 서브탭으로 유지해도 됨.

---

## 2. DB 테이블 (실서버 PostgreSQL 스키마 그대로) ⭐️

> **공유 DB**(booking/admin과 동일). 스키마는 게임웹 alembic이 관리. **프런트는 아래 테이블을 직접 건드리지 말고 API로만** 접근(참고용으로만 첨부). ALTER/DROP 절대 금지.

### 2-1. `game_market_item` — 상점 상품 마스터 (관리자가 CRUD)

| 컬럼 | 타입 | NULL | 기본값 | 의미 |
|---|---|---|---|---|
| `id` | bigint PK | no | auto | 상품 id (구매 시 `item_id`) |
| `code` | varchar(60) **UNIQUE** | no | | 코드 식별자(게임 연동용) |
| `category` | varchar(20) | no | | `digital` / `reward` / `booster` |
| `title` | varchar(120) | no | | 상품명 |
| `description` | varchar(400) | yes | | 설명 |
| `image_emoji` | varchar(8) | yes | | 이모지 아이콘 |
| `image_url` | varchar(400) | yes | | 이미지 URL(있으면 썸네일, 없으면 이모지) |
| `price_w` | integer | no | | 정가(캐시 W) |
| `stock_total` | integer | yes | | 총재고. **NULL=무제한** |
| `stock_left` | integer | yes | | 남은재고. **NULL=무제한**, 0이하=품절 |
| `season_start` | timestamptz | yes | | 판매 시작(선택) |
| `season_end` | timestamptz | yes | | 판매 종료(선택) |
| `is_active` | boolean | no | true | 판매중 여부. **false는 API가 이미 숨김** |
| `sort_order` | integer | no | 100 | 정렬(작을수록 앞). API가 정렬해서 줌 |
| `delivery_kind` | varchar(20) | no | | `instant` / `manual_approve` / `consumable` |
| `meta` | jsonb | yes | | 확장용(현재 미사용) |
| `created_at`/`updated_at` | timestamptz | no | now() | |

- 인덱스: `code` UNIQUE, `(category, is_active, sort_order)`
- 참조됨: `student_game_purchase.item_id`, `student_game_inventory.item_id` (둘 다 **ON DELETE RESTRICT** — 구매/보유 이력 있으면 상품 삭제 불가)

### 2-2. `student_game_purchase` — 구매 내역

| 컬럼 | 타입 | NULL | 기본값 | 의미 |
|---|---|---|---|---|
| `id` | bigint PK | no | auto | |
| `user_id` | bigint → users.id | no | | 구매자 (CASCADE) |
| `item_id` | bigint → game_market_item.id | no | | 상품 (RESTRICT) |
| `price_w_paid` | integer | no | | 실제 결제 W (핫딜가 반영) |
| `status` | varchar(20) | no | 'approved' | `approved`/`pending`/`delivered`/`refunded` |
| `pickup_code` | varchar(6) | yes | | manual_approve 6자리 수령코드 |
| `approved_by` | bigint | yes | | (관리자 처리자) |
| `approved_at` / `delivered_at` | timestamptz | yes | | |
| `note` | varchar(300) | yes | | |
| `created_at` | timestamptz | no | now() | |

### 2-3. `student_game_inventory` — 내 가방(보유)

| 컬럼 | 타입 | NULL | 기본값 | 의미 |
|---|---|---|---|---|
| `id` | bigint PK | no | auto | (장착/사용 시 `inv_id`) |
| `user_id` | bigint → users.id | no | | (CASCADE) |
| `item_id` | bigint → game_market_item.id | no | | (RESTRICT) |
| `qty` | integer | no | 1 | 보유 수량(부스터는 누적) |
| `is_equipped` | boolean | no | false | 디지털 장착 여부 |
| `acquired_at` | timestamptz | no | now() | |

- **UNIQUE (user_id, item_id)** — 같은 상품은 한 행에 qty로 누적.

### 2-4. `student_game_cash_log` — 캐시(W) 증감 로그

| 컬럼 | 타입 | NULL | 의미 |
|---|---|---|---|
| `id` | bigint PK | no | |
| `user_id` | bigint → users.id | no | (CASCADE) |
| `kind` | varchar(20) | no | `convert`(전환) / `purchase`(구매) / `refund` / `bonus` |
| `delta_w` | integer | no | 증감(양수=적립, 음수=사용) |
| `ref_purchase_id` | bigint | yes | 구매와 연결 |
| `note` | varchar(160) | yes | |
| `occurred_at` / `created_at` | timestamptz | no | |

> **캐시 잔액 = `SUM(delta_w)`** (이 테이블 합계). 별도 잔액 컬럼 없음. → 잔액은 API가 계산해서 준다.

### 2-5. `student_game_point_log` — 활동 포인트(P) 로그 (전환의 재원)

| 컬럼 | 타입 | 의미 |
|---|---|---|
| `id` bigint PK / `user_id` int→users.id | | |
| `activity_key` varchar(40) | 적립 활동 키(전환 차감은 `cash_convert`) |
| `delta_p` integer | 양수=적립, 음수=사용 |
| `note` varchar(120) / `occurred_at` timestamptz | |

> **포인트 잔액 = `SUM(delta_p)`.** 전환하면 여기 음수 로그 + cash_log 양수 로그가 같이 쌓인다.

### 2-6. `student_game_point_rule` — 포인트 적립 규칙(관리자 관리, 참고)

`key`(UNIQUE) / `label` / `delta` / `limit_per_day`(NULL=무제한) / `sort_order` / `is_active`. 상점과 직접 관련은 없지만, "적립 방법 안내"에 쓰인다.

---

## 3. 백엔드 API (이미 구현됨 — 그대로 호출) ⭐️

모두 **로그인한 수강생 세션** 필요(다른 학생 페이지와 동일). base는 게임웹 도메인 상대경로.

### 3-1. 상점 목록 — `GET /api/market/items?category=all|digital|reward|booster`
```jsonc
{
  "items": [{
    "id":1, "code":"skin_nova_violet", "category":"digital",
    "title":"🪐 NOVA 보라 스킨", "description":null,
    "image_emoji":"🪐", "image_url":null,
    "price_w":200, "effective_price_w":140,   // 결제는 항상 effective_price_w
    "is_hot_deal":true, "discount_pct":30,
    "stock_left":null, "is_limited":false,     // null=무제한
    "season_end":null, "delivery_kind":"instant",
    "sold_out":false, "owned":false            // owned: 디지털 중복 보유 여부
  }],
  "balance_w":350, "hot_deal_id":1, "hot_deal_discount_pct":30
}
```

### 3-2. 구매 — `POST /api/market/purchase` body `{"item_id":1}` → 201
```jsonc
{ "purchase_id":12,"item_code":"...","item_title":"...",
  "paid_w":140,"balance_w":210,
  "delivery_kind":"instant","pickup_code":null,  // manual_approve면 "7K9Q2M"
  "status":"approved","inventory_id":5 }         // manual_approve면 "pending"
```
| 실패 | HTTP | 처리 |
|---|---|---|
| 없음/판매중지 | 404 | "지금은 살 수 없어요" |
| 품절 | 410 | "품절이에요" |
| 캐시 부족 | 409 | detail에 `현재 xW, 필요 yW` |
| 이미 보유 디지털 | 409 | "이미 가지고 있어요" |

### 3-3. 내 가방 — `GET /api/market/inventory`
```jsonc
{ "items":[{ "id":5,"item_id":1,"code":"...","category":"digital",
  "title":"...","image_emoji":"🪐","delivery_kind":"instant",
  "qty":1,"is_equipped":false,"acquired_at":"...",
  "pickup_code":"7K9Q2M","purchase_status":"pending" }] }  // pending=수령대기, delivered=완료
```

### 3-4. 장착 / 사용
- `POST /api/market/inventory/{inv_id}/equip` — 디지털(instant) **장착 토글**
- `POST /api/market/inventory/{inv_id}/use` — 부스터(consumable) **1개 사용**(qty−1)

### 3-5. 캐시 잔액·전환 — `GET /api/wallet/cash`
```jsonc
{ "balance_w":350, "balance_p":1200,
  "rate_p_to_w":10, "daily_convert_limit_w":300, "today_converted_w":50,
  "items":[{ "id":9,"kind":"convert","delta_w":10,"note":"...","occurred_at":"..." }],
  "total_count":12 }
```

### 3-6. 포인트→캐시 전환 — `POST /api/wallet/convert` body `{"amount_p":100}` → 201
```jsonc
{ "converted_p":100,"received_w":10,"balance_p":1100,"balance_w":360,"today_converted_w":60 }
```
| 실패 | HTTP | 뜻 |
|---|---|---|
| 10P 단위 아님 | 400 | 10 배수만 |
| 포인트 부족 | 409 | detail에 현재/필요 P |
| 오늘 한도 초과 | 429 | detail에 남은 한도 |

### 3-7. (선택) 포인트/재료비 — `GET /api/wallet/points`, `GET /api/wallet/materials`
기존 지갑 화면 그대로 재사용 가능(잔액·내역·적립규칙).

---

## 4. 경제 규칙 (숫자 확정값)

- **환율:** `10 P = 1 W` (고정)
- **전환 단위:** 10P 단위만(예: 100P→10W)
- **일일 전환 한도(등급별, 2026-07-14 확정):**

| 등급 | 씨앗 seed | 브론즈 bronze | 실버 silver | 골드 gold | 플래티넘 platinum | 다이아 diamond |
|---|---|---|---|---|---|---|
| 하루 전환 한도 | 100W | 100W | 200W | 300W | 400W | 500W |

- **등급 기준(평생 번 P):** 씨앗 0 / 브론즈 100 / 실버 500 / 골드 1500 / 플래티넘 3500 / 다이아 7000
- **핫딜:** 매일 자정 자동 회전, 활성 상품 1개 −30%(실물 제외). 결제는 `effective_price_w`.

---

## 5. 지급 방식 3종 — 구매 후 분기 규칙 ⭐️

| delivery_kind | 뜻 | 구매 직후 | 가방 동작 | 안내 문구 |
|---|---|---|---|---|
| **instant** | 디지털(스킨·프레임·뱃지) | 즉시 가방, **중복 불가**(owned=true→'보유중') | **장착/해제**(equip) | "바로 사용 가능" |
| **consumable** | 부스터(소모품) | 즉시 가방, **여러 개 누적**(qty↑) | **사용하기**(use, qty−1) | "가방에서 사용하세요" |
| **manual_approve** | 실물 보상(굿즈·멘토링권) | **6자리 코드** 발급, status=`pending` | 코드 표시 + '수령 대기' | "**학원 카운터에서 이 코드로 받으세요**" |

- 실물 구매 결과 화면엔 `pickup_code`를 **크게**. 실제 지급(delivered)은 관리자가 처리.

---

## 6. 화면별 상세 스펙

> 모바일(`prototype-mobile-v2/`)이 **주 사용처**다. `tokens.css`·`app.css`·`app.js` 디자인 시스템과 동일 톤으로. PC용(`market.html`, `inventory.html`)은 이미 있으니 **모바일을 새로 만들고, PC는 검증·정비**.

### ① 상점(Store) — 메인
- 상단 고정: **내 캐시 W 잔액** + '충전(전환)' 버튼(→ ② 이동)
- 카테고리 탭: 전체 / 디지털 / 부스터 / 실물보상 (`?category=`)
- 핫딜 배너(있으면): 정가 취소선 + 할인가 + −30%
- 상품 카드(모바일 2열 권장): 썸네일(image_url) 또는 이모지 / 제목 / 가격(핫딜이면 정가 취소선+`effective_price_w`) / 뱃지(한정·품절임박 `stock_left<=10`·시즌마감) / 버튼 상태:
  - `sold_out` → '품절'(비활성)
  - `owned`(디지털) → '보유중'(비활성)
  - `balance_w < effective_price_w` → '캐시 부족'(→전환 유도)
  - 그 외 → '구매'
- 구매: **확인 → POST /purchase → 결과**(모달/바텀시트). 결과에서 delivery_kind 분기(5장). 성공 시 잔액·재고·owned 갱신.

### ② 내 캐시(Cash) — 잔액·전환·내역
- 큰 잔액 카드: **W 잔액** + (P 잔액 함께)
- 전환 폼: 슬라이더/입력(10P 단위) → 예상 W 표시 → `POST /convert`. 한도/부족 에러(400/409/429) 안내. 오늘 전환량/한도 표시.
- 캐시 내역 리스트(`items`): kind 라벨(전환/구매/환불/보너스) + 증감.

### ③ 내 가방(Bag) — 보유·장착·사용·수령
- `GET /inventory` 목록.
- 디지털: **장착/해제** 토글(equip). 부스터: **사용**(use, qty 표시). 실물: **수령코드**(pending) 크게 + '수령 완료'(delivered) 구분.

---

## 7. 상태·엣지·에러 (빠짐 방지)

- 품절/보유중/캐시부족/재고임박/핫딜/시즌마감 → 6장 카드 상태대로.
- 서버가 최종 검증자: 프런트 판단과 별개로 409/410/429 응답을 **신뢰하고 그대로 안내**.
- 구매/전환 직후: 잔액·재고·가방 **재조회 또는 응답값으로 갱신**(두 탭 잔액 일치).
- 로그인 안 됨 → 로그인으로.
- 빈 상태(상품 0 / 가방 빔 / 내역 없음) 안내 문구.
- 숫자 천단위 콤마, 'W'·'P' 단위 통일.

---

## 8. 절대 규칙 (공유 자원)

1. **상품·잔액·재고 하드코딩 금지.** 무조건 API 실시간.
2. **결제 금액은 항상 `effective_price_w`** (핫딜 반영). 프런트 임의 계산 금지.
3. **DB 스키마 변경 금지**(ALTER/DROP). 프런트는 읽기+구매/전환 API만.
4. `is_active=false` 상품은 API가 이미 숨김 — 별도 처리 불필요.
5. 게임 신규 테이블은 `student_game_*`/`game_*` 접두사만.

---

## 9. 현재 상점 시드 (실서버 9개 — 참고)

| 코드 | 카테고리 | 지급방식 | 가격W | 재고 | 이모지·이름 |
|---|---|---|---:|---|---|
| skin_nova_violet | digital | instant | 200 | 무제한 | 🪐 NOVA 보라 스킨 |
| cockpit_neon_cyan | digital | instant | 150 | 무제한 | 💠 콕핏 네온 시안 |
| frame_gold | digital | instant | 100 | 무제한 | 🏆 골드 프로필 프레임 |
| trail_rainbow | digital | instant | 250 | 무제한 | 🌈 무지개 트레일 |
| badge_pioneer | digital | instant | 80 | 한정 100 | 🏅 개척자 뱃지 |
| boost_autolock | booster | consumable | 50 | 무제한 | 🎯 Auto-Lock 1회권 |
| boost_double_coin | booster | consumable | 80 | 무제한 | 💰 Double Coin |
| reward_sticker_pack | reward | manual_approve | 300 | 한정 50 | 🎴 스티커 팩 |
| reward_mentor_30m | reward | manual_approve | 1000 | 한정 20 | 🤝 1:1 멘토링 30분 |

> 관리자가 언제든 추가/변경하므로 이 목록은 **예시일 뿐**. 화면은 항상 API 결과로 그린다.

---

## 10. 완료 체크리스트 (PC·모바일 각각)

- [ ] 상점 목록이 관리자 카탈로그와 일치(추가/판매중지/재고변경 반영)
- [ ] 디지털 구매 → 즉시 가방 → 장착/해제, 재구매 차단(409)
- [ ] 부스터 구매 → qty 누적 → 사용 시 qty 감소
- [ ] 실물 구매 → 6자리 코드 표시 → 가방 '수령 대기'
- [ ] 캐시 부족 시 구매 막힘 + 전환 유도
- [ ] 전환: 10P 단위/부족/한도초과 에러 정상, 오늘 한도 표시
- [ ] 한정 상품 품절 시 '품절' 표시·구매 불가
- [ ] 핫딜 상품 할인가로 결제
- [ ] 모바일 360px·PC 넓은 화면 레이아웃 정상
- [ ] 구매/전환 후 잔액이 상점·캐시 탭에서 동일 갱신

---

## 11. 참고 파일 (게임웹 저장소)

- 마켓 API: `app/routers/market.py` · 지갑/전환 API: `app/routers/wallet.py`
- 스키마: `app/schemas/wallet.py` · 모델: `app/models/cashmarket.py`, `app/models/wallet.py`
- PC 상점(재사용): `market.html`, `inventory.html`
- 모바일 디자인시스템: `prototype-mobile-v2/tokens.css`, `app.css`, `app.js`, `wallet.html`(기존 지갑)
- 정적 페이지 라우트 등록: `app/main.py`(기존 `/market.html`, `/wallet/cash.html` 패턴, no-cache 헤더)
- 참고 문서: `docs/STUDENT_HANDOFF_cash_shop.md`(같은 내용의 인수인계 버전)
- 관리자 상품관리(카탈로그 소스): booking/admin `/admin/market-items`

---

### 협의 필요 시
새 카테고리·지급방식, 쇼핑 탭 구조(3탭 vs 별도 페이지), 시즌 만료 처리 정책 등은 관리자 담당과 협의.
