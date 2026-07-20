# MISSION DOGFIGHT — 미션 만들기 v2 통합 게임기획서

> 작성: 2026-06-06 · 기획팀 4인(게임 코어 / 콕핏·HUD / 적기 매핑 / 기술 아키텍트) 병렬 결과 통합  
> 상태: **사장님 5가지 결정 확정 (2026-06-06)** — M1 착수 대기

---

## 1. 한 줄 컨셉

**"오늘 배울 것들이 적기로 날아온다. 격추하면 내 작전이 된다."**

1~2분짜리 1인칭 결정 게임. 미션 카드 ≈ 적기. 격추 = 오늘의 작전 등록.

---

## 2. 코어 게임플레이 루프

```
SCAN          LOCK          FIRE          LOG           NEXT
(적기 등장) → (조준 0.4초) → (좌클릭 발사) → (트레이 등록) → (다음 웨이브)
```

5단계 사이클이 평균 6초 주기로 반복. 한 세션 = 평균 90~120초.

### 3웨이브 구조

| 웨이브 | 분위기 | 적기 종 위주 | 동시 화면 |
|---|---|---|---|
| W1 워밍업 | "아 이렇게 하는 거구나" | DRILL-TRAIN / SCOUT-CODE | 1~2대, 6~8초 간격 |
| W2 본론 | 선택 압박 시작 | CODEX-BOOK / MUSE-CREAT / FORGE-BUILD | 2~3대, 4~5초 간격 |
| W3 마무리 | "여기서 끊을지 더 채울지" | WING-TEAM / GUIDE-MENTOR / STAR-PLAZA | 트레이 거의 찼을 때 결정 압박 |

---

## 3. 조작 (10초 안에 익힘)

- **PC**: 마우스 = 조준, **좌클릭 = 발사**. 이동·회피 X
- **모바일**: 추후 M4. M1~M3는 "PC에서 즐겨주세요" 안내
- **무기 1종**: 시안 펄스 캐논, 0.6초 쿨다운, 소프트 락온 0.4초
- **튜토리얼**: 첫 진입 시 적기 1대 + "탭 해서 격추" 한 줄, 그게 끝

---

## 4. 콕핏 & HUD — 9-Zone 레이아웃

```
┌────────────────────────────────────────────────────┐
│  KEVIN-07          72/150 MIN          ♪ BGM ON   │
│  ─────                                        ──── │
│                                                    │
│  HEAT▓░░          ┌─ ◇ ─┐          RADAR ⊙        │
│                   └─────┘            2 BOGEYS      │
│                   LOCK ◔ 38%                       │
│  ─────                                        ──── │
│  RADAR SWEEP    ▣ ▣ ▣ ▣ ▢           PY-BASIC      │
│   ⊙ ⌖ ●          Σ 72 MIN            25′ ★★      │
└────────────────────────────────────────────────────┘
```

### 패널별 명세

- **TL CALLSIGN** — 캐릭터 영문명 (예: KEVIN-07)
- **TC 수업 시간 게이지** — 가로 얇은 바 + `used/total`. 0~60% 시안 / 60~80% 골드 / 80~100% 레드 (펄스)
- **TR BGM 토글** — 기존 `assets/bgm.js` 좌하단 모듈 재활용
- **ML 발사 쿨다운** (HEAT BAR) — 0.6초 발사 후 차오름
- **MC 십자선 + 락온 링** — 4방향 브래킷 + 다이아 `◇`. 적기 위에 0.4초 머물면 락온 게이지 100% 채워짐. LOCK ACQUIRED 시 0.15초 화이트 플래시 + 골드 펄스
- **MR 인커밍 카운터** — 레이더에 잡힌 미등장 적기 수
- **BL 레이더 모니터** — 15° 사선 누운 원반. 점 색=난이도(시안/골드/레드), 크기=등장 임박도. 우측에 "NEXT IN 8s · 카드명" 미리보기
- **BC 미션 큐** — 5칸 슬롯 `▣ ▣ ▣ ▣ ▢`. 마지막 1칸은 **골드 = 연구노트 5분 자동**. 우측 `Σ 72 MIN` 누적
- **BR 타겟 정보** — 락온 시에만 활성. 카드명 + 분 + ★

### 콕핏 프레임

- 6각형 사다리꼴 시야창 (위 넓고 아래 좁음), 좌우 사선 보강
- 재질: 무광 다크 메탈 `#0E1218` + 시안 발광 1px 모서리 라인 + 골드 리벳 점광 (α20%)
- 시야창 안쪽: 미세 헥사 그리드 α6% — AR 캐노피임을 암시
- 발광 절제 (사장님 "AI 같음" 회피): 시안 1색 + 골드 포인트 + 레드 경고만

### 콕핏 외부 (사장님 결정 Q1=a)

- **추상 우주 + 별먼지**
- 정면 시야창 너머는 깊은 다크 그라데이션 (`#070A10` → `#040608`)
- 느린 파티클 별먼지 50개 내외 (α20%)
- 적기 등장 시 그 영역만 시야창 너머에서 시안 윤곽으로 솟아오름
- 좌우 사이드 시야창은 거의 검정 + 10초 1회 시안 광선 1줄

---

## 5. 적기 종 8개 (카테고리 매핑)

| 카테고리 | 종 | 실루엣 | 색 | 행동 | 체력 (난이도 1/2/3) |
|---|---|---|---|---|---|
| c-code | **SCOUT-CODE** | 얇고 긴 인터셉터, V날개 | 시안 코어, 청록 트레일 | 직진 후 마지막 1초 좌우 페이크 | 1/2/3 hit |
| c-build | **FORGE-BUILD** | 육중한 사각 동체 | 골드 외피, 앰버 점멸 | 느린 직선, 회피 X | 2/3/4 hit |
| c-creat | **MUSE-CREAT** | 곡선 델타, 비대칭 꼬리 | 보라 코어, 라일락 잔광 | 부드러운 사인파 | 1/2 hit |
| c-train | **DRILL-TRAIN** | 표준 소형 박스+삼각 | 민트 그린, 일정 깜빡임 | 빠른 직진, 회피 X | 1 hit |
| c-mentor | **GUIDE-MENTOR** | 둥근 동체 + 보호막 링 | 핑크 글로우 + 흰 코쿤 | 멈춤·재가속 | 2 hit |
| c-team | **WING-TEAM** | 2~3대 편대 묶음 | 블루, 동기 펄스 | V자 편대 비행 | 각 1 hit, 동시 격추 보너스 |
| c-textbook | **CODEX-BOOK** | 책 박스 (두께=level) | 인디고, level 색띠 | basic=빠름 / advanced=느리고 큼 | 1/2/3 hit (level 매핑) |
| c-plaza | **STAR-PLAZA** | 다이아몬드 | 오렌지 + 무지개 림 | 측면 곡선 진입 | 3 hit (엘리트) |

### 개체 정체성 (같은 종 안에서 구분)

같은 SCOUT-CODE라도 "Python 기초"와 "JavaScript"는 구별되어야 한다. 4단 레이어:

1. **이름 패널** — 동체 옆면 작은 직사각. Teko 폰트, 카드 제목 2~6자 (예: "PY-BASIC", "ARDUINO")
2. **분 데칼** — 꼬리에 `25'`, `45'`
3. **★ 난이도** — 콕핏 위 ★ / ★★ / ★★★
4. **아이콘 글리프** — mission.html 기존 SVG를 코어에 작은 홀로그램으로 투영

**거리 레이어링**: 멀면 종 색만 → 중간 거리 이름 패널 → 근접 별·분도 함께. 정보 폭주 방지.

### 엘리트 / 보스

- **STAR-PLAZA**: 측면 진입, 3hit, 격추 시 오렌지 플래시 + "친구의 작품을 확인했다" 토스트, 점수 2배
- **CODEX-BOOK advanced**: 두께 1.5배, 인디고 띠가 자홍색, 격추 시 "심화 교재 잠금 해제" 사운드
- 한 세션 최대 1대만 등장

### 장기 확장성

새 교재가 `textbooks` DB에 추가되면 자동으로 CODEX-BOOK 종에 편입:
- `subject` → 이름 패널 자동 축약(앞 6자)
- `level` → 동체 두께·색띠·체력 자동
- `minutes` → 꼬리 데칼 자동

새 카테고리가 mission.html에 추가되면 species registry JSON에 한 줄 추가만으로 신규 종 편입.

---

## 6. 격추 → 등록 메커니즘

- **격추 즉시** 트레이 슬라이드인 + 시간 게이지 +N분
- **중복 차단**: 같은 카드 두 번째 적기엔 "OWNED" 라벨, 락온 거부
- **시간 초과**: 트레이 총합이 수업 시간 초과하면 "OVERLOAD" 적색 경고. 적기는 파괴되지만 트레이 등록 X (정직성)
- **취소 안전망 (EJECT)**: 트레이 카드 클릭 → "EJECT" 확인 (웨이브 사이 0.8초 갭에서만). 30초 후 후방에서 재진입
- **놓친 적기**: 페널티 X. 다음 세션에 재출현 가능
- **연속 격추 콤보**: 3대 연속 시 점수 1.2배, 트레이 효과는 동일

---

## 7. 종료 조건

- 게이지 **80% 이상** → "RTB" 버튼 활성 (학생이 능동 결정)
- **100% 도달** → 자동 RTB
- "전멸/패배" 화면 X — 학습 게임이므로 부정적 종료 X

---

## 8. 자유 연습 모드 (`?mode=free`)

### 활성 조건 (사장님 결정 Q5=a)

`today_session == null OR now > today_session.end_time`

= 수업 없는 날 OR 오늘 수업 종료 후

### 동작 차이

- 트레이·시간 풀·저장 X
- 모든 종 무한 리스폰, 광장+교재 위주
- 격추해도 등록 X — 순수 조작 연습
- HUD 라벨 그대로 (학습 효과는 유지)
- BGM 볼륨 ↓, 폭발 이펙트 절제

---

## 9. 기술 아키텍처

### 실현 가능성

학원 데스크탑(GTX 750 / Intel HD 4000~UHD 620, RAM 8GB, Chrome 최신) 기준:
- **적기 동시 12대 + 발사체 20개 + 60fps** 가능
- Three.js 이미 lobby.html에서 사용 중. 추가 라이브러리 X
- M2부터 `EffectComposer` 옵션 (저사양에선 끔)
- 물리엔진 X — 직접 벡터 계산

### 씬 구성

- **카메라**: PerspectiveCamera FOV 75, near 0.1, far 500. 콕핏 안 고정. 마우스 yaw/pitch ±15° (시선만)
- **콕핏**: GLTF X. **반투명 PlaneGeometry 4~5장 + SVG 텍스처** 합성. 카메라 자식
- **적기 (M1)**: BoxGeometry + Canvas로 동적 생성한 카드 텍스처. 동시 12대 한도. 인스턴싱 X (개별 텍스처 차별화)
- **적기 (M2 사장님 결정 Q2=b)**: 진짜 GLTF 모델 9~10종으로 교체
- **배경**: ShaderMaterial 단색 그라데이션 + 별먼지 파티클 50개
- **발사체**: 사전 풀 20개, SphereGeometry r=0.15 + Emissive 시안
- **이펙트 (M2~)**: Sprite 기반 폭발 8프레임 시트

### 충돌 검출

- Raycaster X (적기/발사체 둘 다 움직여 ray 비효율)
- **AABB sphere distance 비교**: 적기 r=0.6, 발사체 r=0.15 → `distSq < (0.75)²`
- 매 프레임: 20 × 12 = 240 check, < 0.05ms (60fps 예산 16ms 중)
- 충돌 시: 적기 풀 반환 + 발사체 풀 반환 + 이펙트 spawn → **카드 등록 트리거**

### 카드 데이터 흐름

게임 진입 시 3개 API 병렬 fetch:
- `/api/game/lobby` (오늘 세션·grade)
- `/api/game/textbooks` (학생 센터별 발행)
- `/api/game/plaza/items`

활동 14는 클라이언트 상수, 자동 슬롯 1개는 grade 기반 클라 계산. 총 풀 ~180개 → 30개 랜덤 샘플 → 12개씩 wave. localStorage 30분 캐시.

### 파일 구조 (ES 모듈)

`mission.html`은 셸만 남기고 분리. 카페24 정적 호스팅이므로 번들러 없이 import map.

```
assets/mission-game/
  main.js          # 진입점·루프
  scene.js         # camera/renderer/skybox
  cockpit.js       # HUD 프레임·계기
  enemies.js       # 적기 풀·웨이브
  bullets.js       # 발사체 풀
  collision.js     # 거리 비교
  input.js         # 마우스·키보드
  api.js           # fetch·캐시
  config.js        # 상수 (FOV, 풀 사이즈, 속도)
```

각 200~300줄 한도. `mission.html`은 캔버스 + 시작 버튼 + Alpine 결과 모달만.

### 성능 가드레일

- `renderer.setPixelRatio(Math.min(devicePixelRatio, 1.5))`
- antialias: `navigator.hardwareConcurrency <= 4 → false`
- shadowMap 전체 OFF (조명 = ambient + directional 1개, 그림자 X)
- 적기 텍스처 Canvas 256×256 한도
- FPS 카운터 < 45fps 3초 지속 → 적기 8대로 자동 다운
- 탭 비활성화 시 `requestAnimationFrame` pause

---

## 10. 백엔드 신설 (M3)

### `POST /api/game/mission/today`

게임 종료 시 일괄 저장. 드래프트 누적 X, 한 번에 commit.

```jsonc
요청: {
  "mission_ids": ["activity:py-basic", "textbook:155", "plaza:7", "auto:research-note"],
  "played_at": "2026-06-06T14:32:11+09:00"
}
응답: {
  "saved": 4,
  "today_session_id": 35553
}
```

### 신규 테이블

#### `student_game_mission_log` (등록 로그)
```
id            BIGINT PK
user_id       INT FK→users.id
session_id    INT FK→class_sessions.id (NULL=자유연습)
mission_kind  VARCHAR  -- 'activity' | 'textbook' | 'plaza' | 'auto'
mission_ref   VARCHAR  -- 'py-basic' | '155' | '7' | 'research-note'
created_at    TIMESTAMPTZ
```

#### `student_game_session_stats` (Q4=b, 통계 누적)
```
id              BIGINT PK
user_id         INT FK→users.id
session_id      INT FK→class_sessions.id (NULL=자유연습)
mode            VARCHAR  -- 'regular' | 'free'
total_shots     INT
hits            INT
accuracy        NUMERIC(5,2)  -- hits/total_shots
max_combo       INT
duration_sec    INT
played_at       TIMESTAMPTZ
```

### 마이그레이션

- 멱등 패턴 `_has_table()` 체크
- `alembic_version_game` (booking과 분리 유지)
- 새 테이블 접두사 `student_game_*` 규칙 준수

---

## 11. 점진 구현 — 3 마일스톤

| 단계 | 기간 | 산출물 | 배포 가능 시점 |
|---|---|---|---|
| **M1 — 코어 동작** | 1주 | 정적 스카이 + 박스 적기 6대 1웨이브 + 마우스 조준·클릭 발사 + 충돌 + 콘솔에 미션 ID 로그 | ✅ 베타 토글로 prod 배포 (기존 카드잡기 유지) |
| **M2 — HUD·완성도** | 1~2주 | 콕핏 프레임 + 레이더 + 카드 텍스처 + **진짜 GLTF 적기 모델 (Q2=b)** + 폭발 이펙트 + BGM 연동 + 3웨이브 + 결과 모달 | ✅ 메인 진입점 교체 |
| **M3 — 백엔드·자유연습** | 1주 | `POST /api/game/mission/today` + 마이그레이션 2개 + 자유연습 모드 (Q5=a 조건) + 통계 저장 + **카드잡기 완전 제거 (Q3=a)** | ✅ 완성 |

---

## 12. 사장님 결정 누적 (2026-06-06)

| Q | 결정 | 영향 |
|---|---|---|
| Q1 | **(a) 추상 우주 + 별먼지** | 콕핏 너머 거의 검정 + 별먼지 50개. 미래도시 X (lobby와 톤 분리) |
| Q2 | **(b) M2부터 진짜 GLTF 모델** | M1은 박스+카드텍스처. M2 시작 전까지 모델 소스 결정 필요 (M2-a 외주 / M2-b CC0 검색 / M2-c AI 생성) |
| Q3 | **(a) 카드잡기 M3에서 완전 제거** | 깔끔한 컷오버, `/mission-legacy` 보존 X |
| Q4 | **(b) 명중률·콤보 백엔드 저장** | `student_game_session_stats` 신설 |
| Q5 | **(a) 자유연습: 수업 없는 날 OR 수업 종료 후** | 백엔드 조건 `today_session==null OR now > today_session.end_time` |

---

## 13. 삭제할 기존 요소

- mission.html의 **클릭형 카드 그리드 전체** — 도그파이트로 대체
- "트레이로 드래그" UX, "카드 뒤집기" 모션
- 활동/교재/광장 **탭 분리 UI** — 적기로 섞여 등장하므로 불필요
- 카드 셔플·재배치 버튼
- "연구노트 자동 슬롯" UI 노출 — 큐 마지막 골드칸으로 통합

---

## 14. 참고

- **기획팀 4인 원본 결과**: 채팅 로그 (2026-06-06 13:xx) 보관됨
- **현재 미션 페이지 코드**: `mission.html` (~700줄, ES 모듈화 대상)
- **현재 lobby Three.js 셋업**: `lobby.html` line 1083~ (참고 모범 사례)
- **공용 디자인 토큰**: `assets/shell.css` `:root`
- **BGM**: `assets/audio/bgm.mp3` (Mechanolith, CC-BY)

---

## 15. 다음 액션 — M1 착수 대기

M1.0~M1.5 단계 (총 ~1주):
- M1.0 베타 토글 + 새 진입점 (30분)
- M1.1 ES 모듈 골격 (1시간)
- M1.2 1인칭 카메라 + 스카이박스 + 콕핏 셸 (2시간)
- M1.3 박스 적기 6대 + 조준 + 발사 + 충돌 (3시간)
- M1.4 카드 ID 콘솔 로그 + 시간 게이지 임시 (1시간)
- M1.5 prod 배포 + 사장님 검토 (30분)

**M2 모델 소스 결정 ('M2-b CC0 검색'으로 가시면 M1 진행 동시에 후보 8~10개 픽업) 후 "M1 시작해" 한 마디 주시면 들어갑니다.**
