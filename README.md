# kevinsaem_students_gameweb

케빈샘AI코딩학원 **게임형 수강생 플랫폼** (학생 게임 웹) 기획·개발 저장소.

> 🪟 **윈도우에서 이어서 작업하려면 → [`00_윈도우에서_이어하기.md`](00_윈도우에서_이어하기.md) 먼저 읽으세요.**

> 단순 수강생 관리 사이트가 아니라, **학생이 지식·노력을 창작물로 바꾸고 그것을 공개·판매·개선하며
> 자기 재산을 키워가는 성장형 교육 게임**. 비주얼·UI 컨셉은 **발로란트(VALORANT)** 를 참고.

## 현재 상태 (2026-05-19)

- [x] 자료실(`kevinsaem_unified` 저장소) 분석 완료 → 수강생 웹 기능 정리
- [x] 발로란트 컨셉·UI·캐릭터 조사 → 적용안 도출
- [x] 깃허브 백업 (이 저장소)
- [x] **계획서(기획서) 작성 완료 → `docs/03_게임형_수강생플랫폼_계획서.md`** (AI 전문가 4인 팀, 윈도우 PC)
- [ ] MVP 화면 설계 (로비 / 오늘의 미션 / 연구서재) — 계획서 §4 기준 퍼블리싱
- [ ] 개발 착수 — 계획서 §9 주차별 일정 기준

## 폴더 구조

```
docs/                                  분석·기획 문서
  01_수강생웹_기능정리.md               자료실 분석 → 들어갈 기능 7개 묶음
  02_발로란트_조사_적용안.md            발로란트 조사 + 우리 플랫폼 적용안
  03_게임형_수강생플랫폼_계획서.md       ★ 메인 개발 계획서 (10개 섹션, AI 전문가 4인 팀)
references/                            계획서 작성용 참고자료 (자료실 발췌)
  게임_시안/                           이미 그려진 발로란트풍 화면 시안 3장
    01_로비.png  02_오늘의미션.png  03_연구서재.png
  valorant_shop_ref.jpg                실제 발로란트 상점 UI 참고
  game_platform_screen_design_supplement_plan.md   게임형 플랫폼 핵심 기획서
  kevin_student_platform_rebuild_plan.md           학생 플랫폼 리빌드 전체 기획
  student_features.md                  옛 수강생 기능 명세 (검증된 기능 흡수용)
  student-dashboard.html               PC 대시보드 프로토타입
  케빈샘_완전동작_프로토타입_v3.html    모바일 앱 프로토타입
```

## 기술 스택 (글로벌 규칙 기준)

Python · FastAPI · Jinja2 · HTMX · Alpine.js · Tailwind CSS · PostgreSQL · Flutter(앱)

## 다음 작업 (윈도우 PC)

`docs/`의 분석 2건 + `references/`를 바탕으로 **계획서(기획서)** 작성.
