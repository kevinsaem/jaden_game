# 캐릭터 아트 AI 생성 프롬프트 — 나머지 8종

> **케빈샘 AI코딩학원 게임형 플랫폼 캐릭터 8종**(노바·루나·코드·레이·핀·블레이즈·아씨·모모)을 Midjourney / Nano Banana / Flux / SDXL / ChatGPT-DALL·E 등으로 생성할 때 그대로 복사해 쓰는 프롬프트 모음.
>
> **기준선은 미나 시안** (`prototype/assets/characters/01-mina/portrait.png|full.png`, 원본 `references/mina_*.png`). 모든 캐릭터는 미나와 **동일 카메라 각도·조명·인물 비율·그림체**를 따라야 "한 로스터"로 보임 — 이게 가장 중요한 제약.
>
> 본 문서는 [docs/07_캐릭터아트_납품스펙.md](07_캐릭터아트_납품스펙.md)의 디지털 외주 보완본. 둘이 충돌하면 07이 우선.

---

## 0. 사용법 (3단계)

1. **미나 시안 1~2장을 reference 이미지로 첨부**한다 (필수).
   - Midjourney: `/imagine prompt: <reference URL> <프롬프트> --cref <reference URL> --cw 80 --ar 3:4 --style raw --v 6.1`
   - Nano Banana (Google Gemini 2.5 Flash Image): 채팅창에 미나 PNG 업로드 후 "이 캐릭터와 동일한 그림체·라이팅·각도로 …" 시작
   - Flux Kontext / SDXL + IPAdapter: 미나 이미지를 IPAdapter 입력으로
   - ChatGPT (GPT-4o/DALL·E 3): 미나 이미지 업로드 후 "이 그림체로" 지시
2. **§2 마스터 템플릿**(공통 부분) + **§3 캐릭터별 가변 부분**을 합쳐서 한 번에 입력.
3. **§5 후처리**(누끼·리사이즈) → `prototype/assets/characters/<NN-en>/portrait.png|full.png`에 드롭. 코드는 자동 사용.

---

## 1. 절대 금지 사항 (negative prompt — 모든 캐릭터 공통)

```
NEGATIVE: gun, firearm, pistol, rifle, holster, weapon, knife, blade, blood, violence,
red color scheme, bright red highlights, sexualized outfit, exposed skin (chest/midriff),
adult content, photorealistic skin, real photo, 3d render, sticker, watermark, signature,
text on image, logo, multiple characters, group shot, background scenery, props on floor,
shadow on ground, cluttered background
```

- **총기·홀스터 형태 금지** (미나 시안에서 권총형 가젯이 발견된 사고 재발 방지). "무기/장비"는 노트북·홀로 패드·드론·스타일러스·데이터 큐브 같은 **창작 도구**로만.
- **빨강 금지** — 보라+청록 네온 베이스 (#5A4FCF~#7C7DE8 + #3FD7C9) + 캐릭터 테마색 액센트만.
- **선정성 금지** — 초·중·고 학생 대상. 노출·과장된 신체 금지.
- **배경 깔끔** — 단색 또는 누끼 가능한 그라데이션. 장면 배경 금지(우리 UI가 깔음).

---

## 2. 마스터 템플릿 (모든 캐릭터에 공통으로 들어감)

### 영문 본문 (그대로 복사)

```
A single full-body character illustration of a young AI coding academy cadet,
Valorant agent-select style, 3/4 front view with eyes looking at camera,
clean cel-shaded painterly art with soft volumetric rim light,
top-left primary light source, neon rim light in purple (#7C7DE8) and cyan (#3FD7C9),
tech-wear outfit: techwear hoodie or jacket with subtle paneling,
holographic AR visor or headset detail,
educational coding gadget in hand or holstered (laptop, holographic pad, stylus, mini drone)
— NO firearms, NO holster pistols,
youthful friendly expression suitable for elementary to high school audience,
proportions: head occupies upper 8-12% of canvas with headroom,
character centered, full body framed with feet visible or softly faded,
plain flat solid background in dark teal (#0c1426), no scenery, no shadow on ground,
matching art style and lighting and palette of provided reference image (Mina, character 01),
{CHARACTER_SPECIFIC_BLOCK_HERE},
aspect ratio 3:4, ultra detailed, single subject only.
```

### 핵심 토큰 (SDXL/짧은 프롬프트용 압축본)

```
1girl/1boy, valorant agent select style, AI coding cadet, 3/4 front view, looking at camera,
cel-shaded painterly, purple cyan neon rim light, techwear jacket, AR visor,
holographic coding gadget, friendly youthful face, full body, headroom top,
plain dark teal background, {character traits}, 3:4
```

### 카메라·라이팅 잠금 문구 (세트 일관성 확보용)

생성한 결과가 미나와 톤이 어긋나면 아래 문구를 강조 가중치(`(token:1.3)` 또는 Midjourney `::` 가중치)로 추가:

- `same camera framing as reference`
- `same hairline height and shoulder line as reference`
- `same rim light direction (top-left) as reference`
- `same painterly stylization, no photo realism`

---

## 3. 캐릭터별 가변 블록 (8명)

> 각 캐릭터의 `{CHARACTER_SPECIFIC_BLOCK_HERE}` 자리에 그대로 끼워 넣으면 됨. 한글 설명은 디자이너가 톤 잡을 때 참고.

---

### 02. 노바 (NOVA) — 에너지·돌파, 타격대, 보라

**컨셉 한 줄**: 에너지가 넘치는 돌격형. 사이드 번 헤어 + 네온 보라 하이라이트, 어깨엔 작은 부스터 드론.

**가변 블록 (영문)**:
```
female cadet "NOVA", dynamic energetic vibe,
short side bun hairstyle with neon purple highlights, no glasses, wireless earbud accent,
sleeveless techwear jacket over fitted long-sleeve top, purple (#7C7DE8) neon trim and panels,
fingerless gloves, slight forward lean stance suggesting motion,
small booster drone hovering by her left shoulder (rounded, friendly, no weapons),
medium skin tone, confident smirk, energetic taekwondo-fighter silhouette
```

**Midjourney 추가 파라미터**: `--style raw --chaos 5 --ar 3:4`
**Nano Banana 보조 문구**: "같은 그림체로, 미나 옆에 나란히 세웠을 때 같은 학원 동료처럼 보이도록"

---

### 03. 루나 (LUNA) — 탐구·관찰, 감시자, 로즈

**컨셉 한 줄**: 차분한 관찰자. 긴 핑크 머리 + 안경, 손엔 홀로 렌즈.

**가변 블록 (영문)**:
```
female cadet "LUNA", calm observant vibe,
long straight pink hair past shoulders, round thin-frame glasses with subtle cyan reflection,
hooded techwear jacket with rose (#FF7DA0) neon line accents along seams,
holding a small holographic magnifier lens in right hand emitting cyan glow,
light skin tone, gentle thoughtful expression, slight head tilt,
data pad clipped to left hip (rectangular tablet-like, NOT a holster)
```

**Midjourney 추가 파라미터**: `--style raw --chaos 3 --ar 3:4`

---

### 04. 코드 (CODE) — 설계·전략, 전략가, 블루

**컨셉 한 줄**: 설계자. 숏 검정 머리 + 하프마스크, 손엔 청사진 홀로그램.

**가변 블록 (영문)**:
```
male cadet "CODE", strategist architect vibe,
short clean-cut black hair, lower-face half mask (cloth tech mask, not medical) in dark navy,
architect-style techwear coat with blueprint grid pattern subtly etched on chest panel,
blue (#5AA8FF) neon edge lines, both hands holding a glowing holographic blueprint sheet,
medium skin tone, focused calm eyes, analytical pose
```

**Midjourney 추가 파라미터**: `--style raw --chaos 2 --ar 3:4`

---

### 05. 레이 (RAY) — 창의·표현, 척후대, 골드

**컨셉 한 줄**: 예술가형. 플래티넘 언더컷 + 멋부린 안경, 디지털 스타일러스.

**가변 블록 (영문)**:
```
non-binary cadet "RAY", artistic expressive vibe,
platinum white undercut hairstyle with one side swept long, stylish square sunglasses pushed up on head,
sleeveless artist's vest over techwear long-sleeve, gold (#F4C430) neon accents on collar and cuffs,
holding a digital stylus pen with glowing gold tip, holographic canvas floating beside left arm,
light skin tone, playful confident smile, relaxed creative pose
```

**Midjourney 추가 파라미터**: `--style raw --chaos 6 --ar 3:4`

---

### 06. 핀 (FIN) — 꾸준·완성, 감시자, 그린

**컨셉 한 줄**: 성실한 완주자. 캡 모자 + 갈색 단발, 손목엔 트래커.

**가변 블록 (영문)**:
```
male cadet "FIN", steady reliable vibe,
brown short hair under a backwards-worn techwear cap with cyan visor brim,
wireless earbud in one ear, friendly easygoing expression,
zipped track jacket with green (#5FE08A) neon stripes down the sleeves,
chunky wrist tracker device on left wrist (display showing pulse waveform, NOT a weapon),
deep skin tone, small smile, calm grounded stance
```

**Midjourney 추가 파라미터**: `--style raw --chaos 3 --ar 3:4`

---

### 07. 블레이즈 (BLAZE) — 대담·추진, 타격대, 주황

**컨셉 한 줄**: 대담한 추진력. 라임/주황 모호크, 등에 점프 부스터.

**가변 블록 (영문)**:
```
female cadet "BLAZE", bold adventurer vibe,
short mohawk hairstyle with neon lime to orange gradient color,
no glasses, single asymmetric earring, deep skin tone,
sleeveless cropped techwear vest over fitted athletic top (modest coverage, no midriff exposure),
orange (#FF9E3D) neon glow on shoulder pads and belt,
small jetpack-style coding-booster device strapped to back (rounded sci-fi shape, no nozzles that look like weapons),
strong determined expression, hands on hips power stance
```

**Midjourney 추가 파라미터**: `--style raw --chaos 5 --ar 3:4`
**주의**: 베스트가 너무 짧게 그려지면 노출 위반 — `modest coverage, no midriff exposure` 반드시 포함.

---

### 08. 아씨 (ACY) — 침착·통찰, 전략가, 라벤더

**컨셉 한 줄**: 침묵의 통찰가. 긴 흑발 + AR 바이저, 손엔 분석 큐브.

**가변 블록 (영문)**:
```
female cadet "ACY", quiet insightful sage vibe,
long straight black hair with subtle lavender highlights,
sleek horizontal AR visor across eyes glowing soft cyan,
hooded techwear cloak with lavender (#B19BFF) neon under-lining visible at hood opening,
holding a small holographic data cube in cupped hands emitting soft purple glow,
deep skin tone, serene closed-lip expression, contemplative stance
```

**Midjourney 추가 파라미터**: `--style raw --chaos 3 --ar 3:4`

---

### 09. 모모 (MOMO) — 기획·조율, 척후대, 민트

**컨셉 한 줄**: 팀 조율가. 사이드 번 + 핑크 하이라이트, 어깨엔 코디네이터 드론.

**가변 블록 (영문)**:
```
female cadet "MOMO", warm coordinator vibe,
side bun hairstyle with pastel pink streaks woven in,
lower-face soft cloth mask in mint (cloth tech mask, not medical),
techwear jacket with mint (#3FE0B8) neon piping along zipper line,
small round coordinator drone hovering by right shoulder (different silhouette than Nova's drone — slimmer, taller, friendly),
medium skin tone, warm crinkled-eye smile,
slight wave gesture with one hand
```

**Midjourney 추가 파라미터**: `--style raw --chaos 4 --ar 3:4`
**주의**: 어깨 드론이 노바와 같은 형태면 안 됨. 노바=둥근 부스터형, 모모=슬림한 코디네이터형으로 차별화.

---

## 4. 도구별 사용 가이드

### Midjourney v6 / v7

**전체 명령 예시 (노바)**:
```
/imagine prompt: <미나 portrait.png URL>
A single full-body character illustration of a young AI coding academy cadet,
Valorant agent-select style, 3/4 front view with eyes looking at camera,
clean cel-shaded painterly art with soft volumetric rim light,
top-left primary light source, neon rim light in purple and cyan,
techwear hoodie, holographic AR visor, plain dark teal background,
matching art style and lighting of provided reference,
female cadet "NOVA", dynamic energetic vibe, short side bun hairstyle with neon purple highlights,
sleeveless techwear jacket, purple neon trim, fingerless gloves,
small booster drone hovering by left shoulder,
medium skin tone, confident smirk
--cref <미나 portrait.png URL> --cw 80 --ar 3:4 --style raw --v 6.1
--no gun, firearm, holster, weapon, blood, red, sexualized, sticker, watermark, text
```

- `--cref`(character reference)에 미나 흉상 URL을 넣어 인물 일관성 유지. `--cw 80`은 의상까진 안 따라 하고 얼굴/스타일만 참조하는 적정값.
- 출력이 만족스러우면 같은 시드(`--seed <num>`)로 흉상 컷(1024×1024 정사각)을 따로 한 번 더 — 아래 §5에서 변환할 수도 있음.

### Nano Banana (Google Gemini 2.5 Flash Image)

1. 채팅창에 미나 portrait.png 업로드.
2. 본문:
   ```
   업로드한 미나 캐릭터와 같은 학원에 다니는 동료 캐릭터 "노바"를 그려줘.
   같은 그림체·조명·각도·비율을 유지해. 캐릭터가 미나 옆에 나란히 섰을 때
   같은 일러스트레이터가 그린 한 세트로 보여야 해.

   노바 특징:
   - 짧은 사이드 번 헤어 + 네온 보라 하이라이트
   - 슬리브리스 테크 재킷 + 보라 네온 트림, 핑거리스 글러브
   - 왼쪽 어깨 옆에 작은 부스터 드론(둥근 형태, 무기 아님)
   - 자신감 있는 미소, 살짝 앞으로 기울어진 동적 자세

   전신, 정면에서 살짝 3/4 각도, 시선 정면, 머리 위 여백 8~12%,
   배경은 진한 청록 단색(#0c1426).

   금지: 총기·홀스터·빨강·노출, 사진 사실주의, 텍스트/로고.
   ```
3. character consistency 모드(있으면) 켜기.

### Flux Kontext / Flux Pro

- 영문 본문 그대로 + 미나 이미지를 IPAdapter/Reference 입력으로.
- `aspect_ratio: 3:4`, `style: anime` 또는 `style: painterly`.

### SDXL (ComfyUI / Automatic1111)

- §2 "핵심 토큰" + §3 캐릭터 가변 블록을 토큰화해서 짧게 입력.
- IPAdapter Plus로 미나 이미지 가중치 0.6~0.8.
- LoRA로 "valorant agent select" 또는 "techwear character" 계열 0.5 가중.
- 해상도: 768×1024 → Hires Fix 1.5x → 1152×1536. 그 후 §5에서 1200×1600+로 업스케일.

### ChatGPT (GPT-4o + DALL·E 3 또는 GPT-Image-1)

1. 미나 portrait.png 첨부.
2. 본문: "이 캐릭터와 동일한 그림체·조명·각도·비율의 캐릭터 [노바] 한 명을 전신으로 그려줘. 다음 명세를 그대로 따라:" + §2 영문 본문 + §3 가변 블록.
3. DALL·E 3는 비율 제약이 있어 1024×1024로만 나오면 §5에서 3:4 크롭/캔버스 확장.

---

## 5. 후처리 (생성 후 → 우리 폴더에 드롭)

### 5-1. 배경 누끼

배경이 단색이면 그대로 두고, 투명 PNG로 변환:

```bash
# Python rembg (이미 사장 컴퓨터에 설치됨, 미나 작업 시 사용한 방법)
python -c "
from rembg import remove
from PIL import Image
for src, dst in [
  ('생성결과_노바.png', 'prototype/assets/characters/02-nova/full.png'),
]:
    Image.open(src).convert('RGBA').save(dst)
    out = remove(Image.open(src))
    out.save(dst)
"
```

### 5-2. 흉상 컷 만들기

전신 생성본에서 어깨~머리 영역을 1024×1024로 크롭:

```bash
python -c "
from PIL import Image
img = Image.open('prototype/assets/characters/02-nova/full.png')
w, h = img.size
# 머리~어깨: 위쪽 30% + 여백
crop = img.crop((0, 0, w, int(h*0.35)))
crop = crop.resize((1024, 1024))
crop.save('prototype/assets/characters/02-nova/portrait.png')
"
```

### 5-3. 코드 연결

각 캐릭터 폴더에 `portrait.png`·`full.png`를 넣으면, `prototype/character.html`과 `prototype/lobby.html`의 `KG_ROSTER`에 다음 두 줄 추가만 하면 됨:

```js
img:'assets/characters/02-nova/portrait.png',
full:'assets/characters/02-nova/full.png',
```

(이미 코드 훅은 준비돼 있어, 이미지가 있으면 SVG 폴백 대신 자동 사용)

---

## 6. 납품 체크리스트 (캐릭터 1명 완성 시)

- [ ] 미나와 **같은 카메라 각도·인물 비율·림라이트 방향**
- [ ] 머리 위 여백 8~12%, 전신 또는 무릎까지 (발은 잘려도 됨)
- [ ] **총기·홀스터 없음** (있으면 다시 생성)
- [ ] 빨강·노출·실사 아님
- [ ] 배경 단색 또는 누끼 가능
- [ ] 전신 ≥ 1200×1600px, 흉상 1024×1024px
- [ ] 캐릭터 테마색 액센트가 보라+청록 베이스를 깨지 않음
- [ ] PNG 투명배경 (`rembg` 후처리 완료)
- [ ] 폴더·파일명 규칙 준수 (`prototype/assets/characters/<NN-en>/portrait.png|full.png`)
- [ ] 코드 `KG_ROSTER`에 `img`·`full` 경로 추가

---

## 7. 캐릭터 매핑 (id ↔ 폴더 ↔ 영문)

| id | 한글 | 영문 | 폴더 | 상태 |
|----|------|------|------|------|
| 1 | 미나 | MINA | `01-mina/` | ✅ 완료 |
| 2 | 노바 | NOVA | `02-nova/` | ⏳ |
| 3 | 루나 | LUNA | `03-luna/` | ⏳ |
| 4 | 코드 | CODE | `04-code/` | ⏳ |
| 5 | 레이 | RAY  | `05-ray/`  | ⏳ |
| 6 | 핀   | FIN  | `06-fin/`  | ⏳ |
| 7 | 블레이즈 | BLAZE | `07-blaze/` | ⏳ |
| 8 | 아씨 | ACY  | `08-acy/`  | ⏳ |
| 9 | 모모 | MOMO | `09-momo/` | ⏳ |

> 9명 확정 시: `KG_ROSTER`(character.html + lobby.html)·docs/06·07·README·메모리에 7·8·9번 추가 갱신 필요.

---

## 8. 권장 진행 순서

1. **노바 1종만 먼저** 생성 → 미나 옆에 나란히 놓고 톤 일치 확인.
2. OK면 같은 도구·같은 시드·같은 reference로 **나머지 7종 일괄**.
3. 7종 다 그린 뒤 톤이 한 세트로 안 보이면 → 단계 1로 돌아가 reference 가중치 조정.
4. 톤 통과한 8종을 §5 후처리 → 폴더에 드롭 → 코드 매니페스트 갱신 → 커밋·푸시.

*문서 작성: 2026-05-20. 변경 시 [docs/07_캐릭터아트_납품스펙.md](07_캐릭터아트_납품스펙.md)와 정합 유지.*
