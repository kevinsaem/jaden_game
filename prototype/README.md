# MVP 3화면 시안 (정적 프로토타입)

계획서 `docs/03_게임형_수강생플랫폼_계획서.md` **§4 화면 설계 + §3 디자인 토큰**을 그대로 구현한 클릭 가능한 시안.

## 🌐 원격 확인 (GitHub Pages)

> **https://kevinsaem.github.io/kevinsaem_students_gameweb/**

`.github/workflows/deploy-pages.yml` 가 `prototype/` 를 자동 배포한다.
main 에 `prototype/` 변경이 푸시되면 Actions 가 실행되어 위 URL이 갱신된다.
배포 상태: 저장소 **Actions** 탭에서 확인.

## 열어보는 법

빌드 불필요 — **`index.html` 더블클릭**하면 바로 열립니다. (Pretendard·Teko·Alpine은 CDN)

```
index.html         로그인 → 서버접속 연출 → (캐릭터 미설정 시) 캐릭터 선택 → 로비
lobby.html          ① 로비 (§4.1) — 선택 캐릭터 반영, 프로필 '캐릭터 선택·변경'
character.html      캐릭터 갤러리 선택(10종) + 닉네임 (docs/06)
mission.html        ② 오늘의 미션 — 클래식 기준안 (§4.2)
mission-lockon.html ② A안 · 락온 손맛 선택 + 정밀 시간 틱 (docs/08)
range-challenge.html ② B안 · 30초 디버그 사격 챌린지(선택형 재미 모드)
compare.html        ★ A/B/클래식 비교 허브 — 여기서 시작 권장
maker.html          메이커 광장(남이 만든 게임·앱·웹·교재 장터, docs/05)
lab.html            ③ 나의 연구실·자산금고 (§4.3) — [리워드 상점] §7.1 모달
assets/app.css      §3.2 도형 + §3.1 색 토큰 (게임 HUD 시스템)
assets/characters/  캐릭터 일러스트 드롭인 폴더 (docs/07 스펙)
```

상단 GNB / 비교바로 화면을 오갈 수 있습니다. **A/B 비교는 `compare.html`** 부터.

## 반영된 R2 확정 사항

- 색감 §3.1 그대로: 배경 `#0C0E1C` / 보라 `#5A4FCF` / 청록 `#3FD7C9` / 포인트 4색
- 능력치 5종 = 사고력·창의력·실행력·표현력·**경제감각** (R2 #1)
- 명칭 **"나의 연구실"** (R2 #8)
- **현금 환전 폐지 → 리워드 상점 상품 교환** (R2 #9): 교환 상품 = 학원 굿즈·학습 재료 / 제작 재료 / 디지털 재투자, 외부 기프티콘 제외. 최소 3만P·월 1회·학부모 동의+관리자 승인 (R2 #3)
- 수업 시간 취미 90 / 진로 150분 (R2 #5)
- 폰트 Pretendard + 영문 장식 Teko (R2 #6)
- 3D 미사용, 캐릭터는 레벨 티어별 2D 일러스트 슬롯(플레이스홀더) (R2 #4 / §8-A)
- 비경쟁: 전체 랭킹 없음, "지난 나와 비교"만 (§2.4)

## 프로토타입 한계 (프로덕션과 차이)

- 정적 시안이라 Tailwind/Alpine은 **CDN** 사용. 프로덕션은 계획서 §8대로 **FastAPI + Jinja2 + HTMX + Tailwind 빌드**.
- 캐릭터는 파라메트릭 SVG(10종 갤러리). 발로란트급 일러스트는 §9.2 **S0 외주** — 드롭인 폴더·자동훅 준비됨(`docs/07`, `assets/characters/`).
- 데이터는 더미. 실제 연동은 §8.4 데이터 모델 기준.

## 사운드

`assets/sound.js` — 외부 음원 없이 **WebAudio 합성** SFX(click/lock/hit/reward/enter) + 잔잔한 앰비언트 BGM. **좌하단 음소거/배경음 토글**(영속). 브라우저 정책상 **첫 클릭/키 입력 후** 소리 시작.

## 다음 단계

`compare.html`에서 **오늘의 미션 A / B / 클래식**을 직접 비교 → 방향 확정 → 계획서 §9.2 S0 착수. 개선 내역은 `docs/09_개선로그.md`.
