# 캐릭터 일러스트 드롭인 폴더

외부에서 만든 발로란트풍 캐릭터 PNG를 **여기에** 규칙대로 넣으면 자동으로 화면에 반영됩니다.
상세 규격: `docs/07_캐릭터아트_납품스펙.md` (외부 전달용).

## 폴더 구조 (id-영문이름)

```
01-zero/     full.png   portrait.png
02-nova/     full.png   portrait.png
03-blaze/    full.png   portrait.png
04-luna/     full.png   portrait.png
05-code/     full.png   portrait.png
06-fin/      full.png   portrait.png
07-acy/      full.png   portrait.png
08-ray/      full.png   portrait.png
09-momo/     full.png   portrait.png
10-kit/      full.png   portrait.png
```

- `full.png`  : 전신/3-4신, 투명 PNG, 1200×1600+ — 로비 중앙용
- `portrait.png` : 버스트, 투명 PNG, 1024×1024 — 갤러리 타일·아바타용
- 둘 중 `portrait.png`만 있어도 됨(타일·아바타·프리뷰에 사용). `full.png`는 로비 중앙 전용.

## 매핑 (id → 캐릭터)

1 제로 · 2 노바 · 3 블레이즈 · 4 루나 · 5 코드 · 6 핀 · 7 아씨 · 8 레이 · 9 모모 · 10 키트

## 연결 방법

파일을 넣은 뒤 알려주시면, `character.html`·`lobby.html`의 `KG_ROSTER` 각 항목에
`img:'assets/characters/01-zero/portrait.png'`, `full:'assets/characters/01-zero/full.png'`
경로만 채우면 끝(코드 훅은 이미 준비됨 — 이미지 있으면 SVG 대신 자동 사용, 없으면 SVG 폴백).

> 1종만 먼저 넣어 프레이밍·색감 확인 후 나머지 일괄 권장.
