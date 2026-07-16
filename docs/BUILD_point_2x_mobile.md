# 게임웹 수정 지시서 — 모바일 작성 시 포인트 2배 (미션만들기·리포트작성)

> **대상:** 수강생 게임웹(game.kevinsaem.com) 백엔드 에이전트
> **작성:** 관리자(admin) 담당 · 2026-07-16
> **요청(사장님):** 학생이 **모바일 웹에서** 미션을 만들거나 리포트를 작성하면 그 포인트를 **2배** 지급.
> **확정 범위(사장님):** **미션카드(`mission_card` 5P→10P)** 와 **리포트/노트(`note_write` 10P→20P)** 의 **기본 포인트만** 2배. (출석 `class_attend`·첫작성 보너스 `first_note` 등은 **제외**, 그대로.)
> **하루 횟수 한도는 그대로**, **1건당 값만 2배** (예: 미션카드 여전히 하루 12장 한도, 각 10P).

---

## 0. 왜 이렇게 하나 (핵심)

- `award_point()` 는 룰의 `delta` 를 그대로 적립한다. **배수(multiplier) 개념이 없다** → 여기에 배수 인자를 추가한다.
- 한도(`limit_per_day`)는 **적립 "횟수"** 로 카운트되므로, 한 번에 `delta*2` 를 적립해도 **횟수는 1** 로 세어져 한도가 그대로 유지된다(값만 2배).
- "모바일 여부" 는 게임웹에 **이미 있는 User-Agent 판별**(`app/main.py` 의 `_MOBILE_UA_RE` / `_is_mobile_ua`)을 재사용한다. 단, `main.py` 를 라우터에서 import 하면 **순환 import** 가 되므로 **작은 공용 헬퍼**로 분리한다.

---

## 1. 변경 파일 (3곳 + 신규 1)

### ① 신규 `app/core/useragent.py` — 모바일 판별 공용 헬퍼

`main.py` 에 있던 정규식·함수를 공용 모듈로 옮겨 라우터에서도 쓸 수 있게 한다.

```python
# app/core/useragent.py
"""User-Agent 기반 모바일 판별 공용 헬퍼."""
from __future__ import annotations
import re
from fastapi import Request

_MOBILE_UA_RE = re.compile(
    r"Mobi|Android|iPhone|iPod|iPad|BlackBerry|IEMobile|Opera Mini|Windows Phone",
    re.IGNORECASE,
)

def is_mobile_ua(request: Request) -> bool:
    """요청 User-Agent 가 모바일 기기이면 True."""
    return bool(_MOBILE_UA_RE.search(request.headers.get("user-agent", "")))
```

그리고 `app/main.py` 는 중복 제거를 위해 이 헬퍼를 재사용(선택이지만 권장):
```python
# app/main.py — 기존 _MOBILE_UA_RE / _is_mobile_ua 정의를 아래로 교체
from app.core.useragent import is_mobile_ua as _is_mobile_ua
```
(다른 곳에서 `_is_mobile_ua` 를 쓰고 있으면 그대로 동작하도록 alias 유지.)

### ② `app/core/point_award.py` — `award_point` 에 배수 인자 추가

```python
def award_point(
    db: Session,
    user_id: int,
    key: str,
    *,
    note: Optional[str] = None,
    multiplier: int = 1,        # ← 추가 (기본 1배)
) -> int:
    """POINT_RULES 기준 적립. limit_per_day 자동 체크. 적립한 delta 반환 (0이면 적립 안 됨)."""
    rule = get_rule(db, key)
    if rule is None:
        return 0
    limit = rule.get("limit_per_day")
    if limit is not None:
        if _today_count(db, user_id, key) >= limit:
            return 0
    delta = int(rule["delta"]) * int(multiplier)   # ← delta 에 배수 적용
    db.add(StudentGamePointLog(
        user_id=user_id,
        activity_key=key,
        delta_p=delta,                              # ← 배수 적용된 값 저장
        note=(note or None),
    ))
    return delta
```
> 한도 체크(`_today_count >= limit`)는 **적립 전 횟수** 기준 그대로 → 값만 2배, 횟수 한도 유지. ✅

### ③ `app/routers/game.py` — 두 지급 지점에 모바일 2배 적용

**(a) import 추가** — 파일 상단 fastapi import 에 `Request` 추가 + 헬퍼 import:
```python
from fastapi import (
    APIRouter, BackgroundTasks, Cookie, Depends, File, HTTPException,
    Query, Request, Response, UploadFile, status,   # ← Request 추가
)
from app.core.useragent import is_mobile_ua          # ← 추가
```

**(b) 미션만들기 — `submit_mission_today` (현재 ~1409행)**
엔드포인트에 `request: Request` 파라미터 추가 후, `mission_card` 적립에만 배수 적용:
```python
def submit_mission_today(
    payload: MissionTodayRequest,
    request: Request,                # ← 추가
    db: Session = Depends(get_db),
    student: User = Depends(get_current_student),
) -> MissionTodayResponse:
    ...
    if payload.mode == "regular" and saved > 0:
        award_point(db, student.id, "class_attend", note="오늘 수업 출석 ✓")   # 그대로 (출석은 제외)
        _mult = 2 if is_mobile_ua(request) else 1                              # ← 추가
        for _ in range(saved):
            award_point(db, student.id, "mission_card", multiplier=_mult,      # ← 2배
                        note=("미션 등록 (모바일 2배)" if _mult == 2 else None))
        db.commit()
```

**(c) 리포트작성 — `report_submit` (현재 ~2085행)**
엔드포인트에 `request: Request` 추가 후, `note_write` 에만 배수 적용:
```python
def report_submit(
    payload: ReportSubmitRequest,
    request: Request,                # ← 추가
    background_tasks: BackgroundTasks,
    db: Session = Depends(get_db),
    student: User = Depends(get_current_student),
) -> ReportTodayData:
    ...
    if payload.body and payload.body.strip():
        _mult = 2 if is_mobile_ua(request) else 1                              # ← 추가
        awarded_now = award_point(db, student.id, "note_write", multiplier=_mult,   # ← 2배
                                  note=(f"노트: {name[:40]}" + (" (모바일 2배)" if _mult == 2 else "")))
        # 첫 노트 보너스 — 그대로 1배 (범위 제외)
        if awarded_now > 0 and not has_ever_awarded(db, student.id, "first_note"):
            award_point(db, student.id, "first_note", note="첫 연구노트 작성 축하 💎")
        db.commit()
```
> `awarded_now > 0` 조건은 배수와 무관하게 유지됨(2배여도 >0). 첫노트 보너스 판정 정상.

---

## 2. 손대지 말 것 (범위 밖)

- `class_attend`(출석 20P), `like_friend`·`work_*`·`streak_*`·`fs_*` 등 **다른 모든 키는 그대로 1배.**
- `first_note` 등 **첫작성/보너스 키도 1배 그대로.** (사장님 확정: 기본 포인트만 2배)
- PC(비모바일) 는 기존과 100% 동일(배수 1).

---

## 3. 검증 체크리스트

- [ ] **모바일 UA**(아이폰/안드로이드)로 미션 등록 → `student_game_point_log` 에 `mission_card` **delta_p=10** (기존 5의 2배), 하루 12장 한도 그대로.
- [ ] **모바일 UA**로 리포트 본문 저장 → `note_write` **delta_p=20** (기존 10의 2배), 하루 5건 한도 그대로.
- [ ] **PC UA**로 동일 동작 → mission_card 5P / note_write 10P (변화 없음).
- [ ] 출석(class_attend)·첫노트(first_note)는 모바일에서도 **그대로**(20P / 20P).
- [ ] 지갑 포인트 잔액·내역에 2배 값이 정상 반영, "(모바일 2배)" 노트 표시.
- [ ] 하루 한도 도달 후에는 모바일에서도 더 안 쌓임(한도 정상).

---

## 4. 참고 (현재 코드 위치)

- 적립 헬퍼: `app/core/point_award.py` (`award_point`, `_today_count`)
- 미션 등록 지급: `app/routers/game.py` `submit_mission_today` (mission_card, class_attend)
- 리포트 지급: `app/routers/game.py` `report_submit` (note_write, first_note)
- 기존 모바일 판별: `app/main.py` `_MOBILE_UA_RE` / `_is_mobile_ua`
- 룰 값(관리자 관리): `student_game_point_rule` (mission_card delta 5, note_write delta 10) — **룰은 그대로 두고 코드에서 2배**. (룰 자체를 10/20으로 바꾸면 PC도 2배가 되니 안 됨.)

---

### 협의 필요 시
"모바일 웹" 을 UA(기기) 대신 특정 페이지(모바일 버전) 기준으로 하고 싶거나, 2배 대상 키를 늘리고 싶으면 관리자 담당과 협의.
