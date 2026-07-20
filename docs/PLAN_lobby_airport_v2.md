# 로비 3D 배경 고도화 계획 (Airport v2)

> 작성일: 2026-06-10
> 대상 파일: `/Users/kevin/project/kevinsaem_students_gameweb/lobby.html`
> 작성자: Claude Code 플래너

---

## 1. 현재 진단 (왜 어색한가)

**한 줄 요약**: 배경(하늘+지평선)은 "들판 일출 사진"인데, 그 위에 회색 활주로 직사각형이 떠 있어 사진과 박스 두 세계가 따로 놀고 있습니다.

핵심 원인:
1. **배경 불일치**: `spruit_sunrise_1k.hdr` 는 풀밭+나무가 있는 시골 일출. 공항이 아님
2. **활주로 plane 부유감**: HDRI 지평선과 활주로 plane 의 색·톤 단절
3. **저폴리 박스 전투기 4대**: 사진 환경 + 박스 모델은 시각 격차 가장 큼
4. **이중 조명**: HDR IBL + 11개 추가 라이트 → 그림자 방향 혼란

---

## 2. 고도화 옵션 비교

| 옵션 | 핵심 자산 | 예상 효과 | 작업 시간 | 파일 용량 | 라이선스 |
|---|---|---|---|---|---|
| **A. 진짜 공항 HDRI + plane 제거** | Poly Haven `aviation_museum` 등 | ★★★★☆ | 2~3시간 | 1.5~4MB | CC0 |
| **B. CC0 공항 GLB 환경 모델** | Sketchfab CC0 / Quaternius | ★★★★★ | 6~10시간 | 5~15MB | CC0/CC-BY |
| **C. 절차 + PBR 텍스처 강화** | Poly Haven PBR + GLB 비행기 | ★★★☆☆ | 4~6시간 | 2~4MB | CC0 |
| **D. 사진 배경 + 캐릭터만 3D** | Unsplash 1장 CSS | ★★★★☆ | 1~2시간 | 200~500KB | 사진별 확인 |
| **E. 후처리 시네마틱** | three.js postprocessing | ★★☆☆☆ | 3~4시간 | +50KB | MIT |

---

## 3. 추천안 ★

**A + 부분 C 의 하이브리드**

**왜**:
- A (공항 HDRI)만으로도 "공항 분위기" 요구의 80% 즉시 해결 (360° 사진 자체가 진짜 공항)
- 박스 전투기 4대 → 진짜 GLB 1~2대로 줄이면 품질·용량 둘 다 이득
- B (전체 공항 GLB)는 작업 시간/모바일 RAM/라이선스 검증 부담 — v3로 미룸

**한계**:
- HDR 360° 사진은 고정 시점. 사장님 회전해도 사진이 따라옴 (시차 없음)
- HDR 의 지면(아래쪽) 부분 품질이 종종 낮음 → 무대 디스크가 가리도록 유지

---

## 4. 실행 단계 (Step 1~7)

### Step 1. 활주로/잔디/조명탑/박스 전투기 제거 — 5분
- L1711~1736 활주로+차선+풀밭, L1784~1796 조명탑, L1798~1862 전투기 4대 + `makeJet()`
- L1864~1886 구름, L1900~1916 `kgUpdateFlyingJets` 호출부
- 유지: `floor`, `stageRing`, 캐릭터, 일부 라이트

### Step 2. HDR을 공항 계열로 교체 — 15분
- L1605~1610 `HDR_URLS` 배열
- 후보 (우선순위):
  1. `aviation_museum_1k.hdr` (Poly Haven — 비행기 박물관, **최적**)
  2. `kloofendal_43d_clear_1k.hdr` (트인 활주로형 평지, 푸른 하늘)
  3. `meadow_2_1k.hdr` (폴백)
- URL 패턴: `https://dl.polyhaven.org/file/ph-assets/HDRIs/hdr/1k/aviation_museum_1k.hdr`

### Step 3. 라이트 다이어트 11개 → 4개 — 20분
- 유지: HDR IBL(자동), `keyLight` (1.2), `rimLight`, 약한 `Ambient` (0.3)
- 제거: `fillFront`, `fillSide`, `bounceLight`, `accent`, `spot`, 중복 sun/skyAmb/hemi
- `toneMappingExposure` 0.95 → 1.0

### Step 4. 안개 톤을 HDR에 맞춤 — 5분
- L1588 fog 색을 HDR 지평선과 맞춤. 밀도 0.022 → 0.012

### Step 5. 진짜 비행기 GLB 1~2대 — 60분
- **Quaternius "Ultimate Aircraft Pack"** (CC0): https://quaternius.com/packs/ultimateaircraft.html
- 저장: `assets/lobby/` 신규
- GLTFLoader 임포트, 활주로 좌·우(`x: ±9, z: -8`) 배치

### Step 6. HDR 로딩 인디케이터 — 20분
- 로딩 중 절차적 sky shader 표시 → HDR 완료 시 fade-in

### Step 7. 모바일 분기 — 30분
- `navigator.deviceMemory` 또는 `innerWidth < 768` 감지
- 모바일: HDR 1k + 비행기 생략 / 데스크탑: HDR 2k + 비행기

**총: 3~4시간** (Step 1~5 핵심) + 추가 1시간

---

## 5. 자산 출처

### HDRI (CC0)
- **Poly Haven airport 검색**: https://polyhaven.com/hdris?s=airport
- `aviation_museum` (비행기 박물관): https://polyhaven.com/a/aviation_museum
  - 1k 직링크: `https://dl.polyhaven.org/file/ph-assets/HDRIs/hdr/1k/aviation_museum_1k.hdr`
  - 2k 직링크: `https://dl.polyhaven.org/file/ph-assets/HDRIs/hdr/2k/aviation_museum_2k.hdr`
- `kloofendal_43d_clear` (트인 잔디+파란 하늘)
- `qwantani_dawn` (트인 호수가 평지)

### 비행기 GLB (CC0)
- **Quaternius Ultimate Aircraft Pack**: https://quaternius.com/packs/ultimateaircraft.html

### 라이선스
| 출처 | 라이선스 | 표시 |
|---|---|---|
| Poly Haven | CC0 | 불필요 |
| Quaternius | CC0 | 불필요 |
| Sketchfab(모델별) | 확인 필수 | CC-BY 면 footer 표시 |

---

## 6. 사장님 결정 분기점

### 6-1. 분위기 톤 (필수 결정)
| 톤 | HDR 후보 | 느낌 |
|---|---|---|
| **밝은 낮 (정오)** | `kloofendal_43d_clear_1k` | 푸른 하늘, 명료, 게임적 |
| **흐림 (낮)** | `airport_overcast` | 차분, 실사, 시네마틱 |
| **일출** | 현재 `spruit_sunrise` | 따뜻, 감성 (공항감 약함) |
| **야간** | `dikhololo_night_1k` | 분위기 있음, 캐릭터 어두울 수 있음 |
| **격납고 내부** | `aviation_museum_1k` | 가장 공항스러움, 광활감 약함 |

### 6-2. 모바일 성능
- HDR 1k: 1.5MB / GPU 16MB / 디코딩 1초
- HDR 2k: 4MB / GPU 64MB / 디코딩 2~3초
- 권장: 데스크탑 2k, 모바일 1k

### 6-3. 라이선스
- 가장 안전: Poly Haven HDR(CC0) + Quaternius GLB(CC0) → 표시 불필요

---

## 7. Quick Wins (지금 즉시 5분)

1. **활주로/잔디/조명탑 plane 제거** — 2분
2. **박스 전투기 4대 제거** — 1분
3. **`toneMappingExposure` 0.95 → 1.05** — 30초
4. **HDR URL을 `aviation_museum_1k`로 교체** — 1분
5. **폴백 URL 추가**

**효과**: 5분 만에 "회색 박스 사라지고 비행기 박물관 안에 캐릭터" 그림 완성. 이걸 먼저 보시고 Step 5(진짜 비행기 GLB) 진행 여부 결정.
