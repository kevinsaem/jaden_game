# 캐릭터 일러스트 드롭인 폴더

외부에서 만든 발로란트풍 캐릭터 PNG를 **여기에** 규칙대로 넣으면 자동으로 화면에 반영됩니다.
상세 규격: `docs/07_캐릭터아트_납품스펙.md` (외부 전달용).

## 폴더 구조 (id-영문이름)

```
01-mina/     full.png   portrait.png   ← 시안 적용(2026-05-20)
02-nova/     full.png   portrait.png   ← 시안 적용
03-luna/     full.png   portrait.png   ← 시안 적용
04-code/     full.png   portrait.png   ← 시안 적용
05-ray/      full.png   portrait.png   ← 시안 적용
06-fin/      full.png   portrait.png   ← 시안 적용
07-blaze/    full.png   portrait.png   ← 시안 적용
08-acy/      full.png   portrait.png   ← 시안 적용
09-momo/     full.png   portrait.png   ← 시안 적용
```

- `full.png`  : 전신/3-4신, 투명 PNG, 1200×1600+ — 로비 중앙용
- `portrait.png` : 버스트, 투명 PNG, 1024×1024 — 갤러리 타일·아바타용
- 둘 중 `portrait.png`만 있어도 됨(타일·아바타·프리뷰에 사용). `full.png`는 로비 중앙 전용.

## 매핑 (id → 캐릭터)

1 미나 · 2 노바 · 3 루나 · 4 코드 · 5 레이 · 6 핀 · 7 블레이즈 · 8 아씨 · 9 모모 (2026-05-20: 9종 확정)

## 연결 방법

파일을 넣은 뒤 알려주시면, `character.html`·`lobby.html`의 `KG_ROSTER` 각 항목에
`img:'assets/characters/01-mina/portrait.png'`, `full:'assets/characters/01-mina/full.png'`
경로만 채우면 끝(코드 훅은 이미 준비됨 — 이미지 있으면 SVG 대신 자동 사용, 없으면 SVG 폴백).

> 1종만 먼저 넣어 프레이밍·색감 확인 후 나머지 일괄 권장.
