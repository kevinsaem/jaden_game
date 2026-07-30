"""지식 탐험 P0 — AI 생성 엔진.

원칙 (계획서 v2.2):
- AI는 구조화 JSON만 생성 → 화면은 우리 템플릿이 렌더 (raw HTML 생성 금지)
- 수학 정답은 코드로 재검증 (solution_expression 안전 평가) — 불합격 문항은 버림
- 생성=Sonnet 등급 / 채점·분석·질문답변=Haiku 등급 (비용 분담)
- 모든 호출의 토큰·비용(원)·소요시간을 실측해 반환 → DB 기록 (P0 목표)
"""
from __future__ import annotations

import ast
import json
import logging
import os
import re
import time
from typing import Any, Optional

from app.core.config import get_settings

logger = logging.getLogger(__name__)

# ── 모델·단가 (P0 실측용 — USD/1M tokens, 환율 1,400원/$) ──
GEN_MODEL = "claude-sonnet-5"     # 교재·문항 생성
FAST_MODEL = "claude-haiku-4-5"   # 채점·분석·궁금해 답변
_KRW_PER_USD = 1400.0
_PRICES = {  # model → (input $/1M, output $/1M)
    "claude-sonnet-5": (3.0, 15.0),
    "claude-haiku-4-5": (1.0, 5.0),
}


class ExploreAiError(RuntimeError):
    """AI 호출·파싱 실패 (호출측에서 502로 변환)."""


def _client():
    api_key = get_settings().anthropic_api_key or os.getenv("ANTHROPIC_API_KEY")
    if not api_key:
        raise ExploreAiError("ANTHROPIC_API_KEY 미설정")
    from anthropic import Anthropic
    return Anthropic(api_key=api_key, timeout=180.0)


def _cost_krw(model: str, in_tok: int, out_tok: int) -> float:
    p_in, p_out = _PRICES.get(model, (3.0, 15.0))
    usd = in_tok / 1_000_000 * p_in + out_tok / 1_000_000 * p_out
    return round(usd * _KRW_PER_USD, 2)


def _extract_json(text: str) -> dict:
    """응답 텍스트에서 JSON 오브젝트 추출 (코드펜스·앞뒤 잡담 허용)."""
    t = text.strip()
    m = re.search(r"```(?:json)?\s*(\{.*\})\s*```", t, re.S)
    if m:
        t = m.group(1)
    else:
        s, e = t.find("{"), t.rfind("}")
        if s >= 0 and e > s:
            t = t[s:e + 1]
    return json.loads(t)


def _call(model: str, prompt: str, max_tokens: int = 8000,
          language: str = "ko") -> tuple[dict, dict]:
    """1회 호출 → (파싱된 JSON, usage 메타). 파싱 실패 시 1회 재시도.

    language가 비한국어면 시스템 프롬프트로 출력 언어를 강제 (프롬프트 본문이 한국어라
    본문 콘텐츠가 한국어로 새는 것 방지 — 2026-07-28 사장님 버그 제보 대응).
    """
    client = _client()
    system = None
    if language and language != "ko" and language in _LANGS:
        nm = _LANGS[language]["name"]
        system = (
            f"You generate learning content as JSON. ABSOLUTE RULE: EVERY string value in the "
            f"JSON output — titles, intros, 'say'/explanation text, questions, answer choices, "
            f"hints, explanations, feedback, step titles/descriptions, code comments, closings — "
            f"MUST be written in {nm}. NEVER write any of these in Korean, even though the "
            f"instructions are in Korean. Keep JSON keys, numbers, math symbols and code exactly "
            f"as instructed. Keep the student's given name unchanged. If you are about to write "
            f"Korean in a value, translate it to {nm} instead."
        )
        prompt = prompt + f"\n\n⚠️ FINAL CHECK: Confirm every text value below is in {nm}, not Korean."
    t0 = time.monotonic()
    in_tok = out_tok = 0
    last_err: Exception | None = None
    for attempt in range(2):
        _kw = {"model": model, "max_tokens": max_tokens,
               "messages": [{"role": "user", "content": prompt}]}
        if system:
            _kw["system"] = system
        try:
            msg = client.messages.create(**_kw)
        except Exception as e:   # anthropic.APIError 등 — 500 대신 친절한 안내로
            detail = str(getattr(e, "message", "") or e)
            low = detail.lower()
            logger.warning("[explore_ai] Anthropic 호출 실패: %s", detail)
            if "credit balance" in low or "too low" in low or "billing" in low:
                raise ExploreAiError(
                    "지금은 AI 사용이 잠시 막혀 있어요(사용 한도). 담당 선생님·관리자에게 알려주세요.") from e
            if "rate limit" in low or "overloaded" in low or "429" in low:
                raise ExploreAiError("지금 AI 요청이 몰려 있어요. 잠시 뒤 다시 시도해주세요.") from e
            raise ExploreAiError("AI 연결이 잠시 불안정해요. 잠시 뒤 다시 시도해주세요.") from e
        in_tok += msg.usage.input_tokens
        out_tok += msg.usage.output_tokens
        text = "".join(b.text for b in msg.content if hasattr(b, "text"))
        try:
            data = _extract_json(text)
            meta = {
                "model": model,
                "input_tokens": in_tok,
                "output_tokens": out_tok,
                "cost_krw": _cost_krw(model, in_tok, out_tok),
                "gen_ms": int((time.monotonic() - t0) * 1000),
            }
            return data, meta
        except (json.JSONDecodeError, ValueError) as e:
            last_err = e
            prompt = prompt + "\n\n[재요청] 방금 출력이 JSON 파싱에 실패했어. 설명 없이 유효한 JSON 오브젝트 하나만 출력해."
    raise ExploreAiError(f"JSON 파싱 실패: {last_err}")


# ── 수학 정답 코드 검증 ──────────────────────────────────

_ALLOWED_AST = (
    ast.Expression, ast.BinOp, ast.UnaryOp, ast.Constant,
    ast.Add, ast.Sub, ast.Mult, ast.Div, ast.Pow, ast.USub, ast.UAdd,
)


def safe_eval_arith(expr: str) -> float:
    """순수 산술식만 평가 (+ - * / ** 괄호 숫자). 그 외 노드는 거부."""
    expr = expr.strip().replace("÷", "/").replace("×", "*").replace("^", "**")
    tree = ast.parse(expr, mode="eval")
    for node in ast.walk(tree):
        if not isinstance(node, _ALLOWED_AST):
            raise ValueError(f"허용되지 않는 식: {expr}")
        if isinstance(node, ast.Constant) and not isinstance(node.value, (int, float)):
            raise ValueError(f"숫자만 허용: {expr}")
    return float(eval(compile(tree, "<expr>", "eval")))  # noqa: S307 — AST 검증 후


_NUM_RE = re.compile(r"-?\d+(?:\.\d+)?(?:\s*/\s*\d+(?:\.\d+)?)?")


def _choice_numeric(choice: Any) -> Optional[float]:
    """보기에서 숫자 값 추출 — '12', '12개', '0.75', '3/4' 지원. 없으면 None."""
    m = _NUM_RE.search(str(choice).replace(",", ""))
    if not m:
        return None
    tok = m.group(0).replace(" ", "")
    try:
        if "/" in tok:
            a, b = tok.split("/", 1)
            return float(a) / float(b)
        return float(tok)
    except (ValueError, ZeroDivisionError):
        return None


def sanitize_visual(v: Any) -> Optional[dict]:
    """visual_hint 검증 — 형식·범위 벗어나면 None (문항은 유지, 그림만 제거)."""
    if not isinstance(v, dict):
        return None
    t = v.get("type")
    cap = str(v.get("caption") or "")[:120]
    try:
        if t == "bar_split":
            total, filled = int(v["total"]), int(v["filled"])
            if 2 <= total <= 24 and 0 <= filled <= total:
                return {"type": t, "total": total, "filled": filled, "caption": cap}
        elif t == "groups":
            total, per = int(v["total"]), int(v["per_group"])
            if 2 <= total <= 36 and 1 <= per <= total and total % per == 0:
                return {"type": t, "total": total, "per_group": per, "caption": cap}
        elif t == "number_line":
            mx, mark = int(v["max"]), int(v["mark"])
            if 2 <= mx <= 100 and 0 <= mark <= mx:
                return {"type": t, "max": mx, "mark": mark, "caption": cap}
    except (KeyError, TypeError, ValueError):
        return None
    return None


def verify_items(items: list[dict]) -> list[dict]:
    """문항 검증 — 통과한 문항만 반환.

    구조 검증(모든 문항): 보기 2~4개, answer_index 범위, 보기 중복 없음.
    계산 검증(numeric 문항): solution_expression 평가값 == answer_numeric.
      - 계산이 안 맞으면 **폐기** (AI 자기모순 = 오답 가르칠 위험).
      - 식이 파싱 불가면 numeric 주장만 버리고 구조 통과 문항으로 유지.
      - 정답 보기에서 숫자를 뽑을 수 있으면 그 값도 일치해야 함
        ('2:3' 같은 비 표기는 숫자 추출값이 다르므로 보기 대조는 건너뜀).
    """
    ok: list[dict] = []
    for it in items:
        try:
            kind = it.get("kind") or ("choice" if it.get("choices") else "input")
            it = {**it, "kind": kind}

            if kind == "explain":
                pts = it.get("expected_points")
                if not (isinstance(pts, list) and 1 <= len(pts) <= 3 and all(pts)):
                    continue
                it["visual_hint"] = sanitize_visual(it.get("visual_hint"))
                ok.append(it)
                continue

            if kind == "input":
                # 숫자 입력형 — 계산 검증이 반드시 성립해야 함 (아니면 폐기)
                if it.get("answer_numeric") is None or not it.get("solution_expression"):
                    continue
                val = safe_eval_arith(str(it["solution_expression"]))
                if abs(val - float(it["answer_numeric"])) > 1e-6:
                    continue
                it["visual_hint"] = sanitize_visual(it.get("visual_hint"))
                ok.append(it)
                continue

            # kind == "choice"
            choices = it["choices"]
            ai = int(it["answer_index"])
            if not (isinstance(choices, list) and 2 <= len(choices) <= 4):
                continue
            if not (0 <= ai < len(choices)):
                continue
            if len(set(map(str, choices))) != len(choices):
                continue
            if it.get("answer_numeric") is not None and it.get("solution_expression"):
                try:
                    val = safe_eval_arith(str(it["solution_expression"]))
                except (ValueError, SyntaxError, ZeroDivisionError):
                    # 식 자체가 산술식이 아님 → 계산 검증 불가, 구조 통과로 유지
                    it = {**it, "answer_numeric": None, "solution_expression": None,
                          "visual_hint": sanitize_visual(it.get("visual_hint"))}
                    ok.append(it)
                    continue
                target = float(it["answer_numeric"])
                if abs(val - target) > 1e-6:
                    continue  # AI 정답이 계산과 다름 → 문항 폐기 (오답 방지 핵심)
                cv = _choice_numeric(choices[ai])
                # 보기가 순수 숫자형일 때만 대조 ('2:3' 등 표기형은 건너뜀)
                if cv is not None and ":" not in str(choices[ai]) \
                        and abs(cv - target) > 1e-6:
                    continue
            it = {**it, "visual_hint": sanitize_visual(it.get("visual_hint"))}
            ok.append(it)
        except Exception:
            continue
    return ok


# ── 연령 5단계 화법·구성 (docs/SPEC_age_tiers.md 확정본) ──────

_TIER = {
    "T1": {  # 초1~2
        "voice": "다정한 반말로 아주 짧게. {name}(이)를 자주 부르며 한 번에 한 가지만. "
                 "예: '{name}아, 이것 봐! 참 쉽지?'",
        "lang": "한 문장 12자 안팎. 아주 쉬운 낱말만 (어려운 한자어 금지 — '비교'는 '견주어 보기'처럼 풀어서).",
        "examples": "사탕·장난감·동물·색깔·스티커",
        "say": 2, "prob": "2~3",
    },
    "T2": {  # 초3~4
        "voice": "친근한 반말로 짧게. {name}(이)를 부르며 격려. 예: '{name}아, 이건 게임처럼 재밌어!'",
        "lang": "한 문장 18자 안팎. 일상어 위주.",
        "examples": "학교·친구·게임·용돈·간식 나누기",
        "say": 3, "prob": "3",
    },
    "T3": {  # 초5~6 (기본)
        "voice": "또래 눈높이의 친근한 반말. 유치하지 않게, 살짝 도전 의식을 자극. "
                 "예: '{name}야, 하나만 잡으면 나머지는 술술 풀려.'",
        "lang": "표준 문장. 개념어는 쓰되 바로 쉬운 말로 풀어 설명.",
        "examples": "스포츠·유튜브·게임 아이템·비율·속도",
        "say": 3, "prob": "4",
    },
    "T4": {  # 중1~3
        "voice": "{name}님을 존중하는 해요체. 원리→응용 흐름으로 논리적으로.",
        "lang": "개념어를 정확히 사용. 문장이 조금 길어도 됨.",
        "examples": "통계·확률 감각·실생활 수학·과학·경제 기초",
        "say": 3, "prob": "4",
    },
    "T5": {  # 고1~3
        "voice": "{name}님을 존중하는 간결한 해요체. 군더더기 없이 핵심부터.",
        "lang": "학술어 사용 가능. 핵심을 빠르게.",
        "examples": "함수·확률·수열·실전·시험 연결",
        "say": 3, "prob": "4~5",
    },
}


# 수동 수준 선택(1~5) ↔ 대표 학년. tier_override 가 있으면 이 대표 학년으로 페르소나·난이도를 강제한다.
_LEVEL_TO_GRADE = {1: "초1", 2: "초3", 3: "초5", 4: "중1", 5: "고1"}
_TIER_TO_LEVEL = {"T1": 1, "T2": 2, "T3": 3, "T4": 4, "T5": 5}


def grade_band_for_level(level) -> Optional[str]:
    """수준(1~5) → 페르소나·난이도 계산용 대표 학년. 값이 없거나 범위 밖이면 None."""
    try:
        return _LEVEL_TO_GRADE.get(int(level))
    except (TypeError, ValueError):
        return None


def level_of_grade(grade_band: str) -> int:
    """학년 → 수준(1~5). 학년 기본값 계산·표시용."""
    return _TIER_TO_LEVEL[age_tier(grade_band)]


def age_tier(grade_band: str) -> str:
    """학년 문자열(초1~고3) → 5단계(T1~T5). 정보 없으면 T3(초5~6) 기본."""
    g = (grade_band or "").strip()
    if g.startswith("초"):
        d = g[-1:]
        if d in ("1", "2"):
            return "T1"
        if d in ("3", "4"):
            return "T2"
        return "T3"
    if g.startswith("중"):
        return "T4"
    if g.startswith("고"):
        return "T5"
    return "T3"


# ── 다국어 (미션 만들 때 선택) ────────────────────────────
_LANGS = {
    "ko": {"name": "한국어",     "native": "한국어",       "code": "ko-KR"},
    "en": {"name": "English",   "native": "English",     "code": "en-US"},
    "zh": {"name": "简体中文",    "native": "简体中文",     "code": "zh-CN"},
    "vi": {"name": "Tiếng Việt", "native": "tiếng Việt",  "code": "vi-VN"},
}

# 비한국어 단계별 어조(언어 중립 — AI가 해당 언어로 그 어조를 씀)
_TIER_REGISTER = {
    "T1": "very short sentences, very simple words, warm and gentle, lots of encouragement",
    "T2": "short friendly sentences, everyday words, encouraging",
    "T3": "friendly peer-level tone, not childish, with a light sense of challenge",
    "T4": "respectful and clear, logical explanations",
    "T5": "concise and respectful, efficient, gets straight to the point",
}


def _lang_code(language: str) -> str:
    return _LANGS.get(language, _LANGS["ko"])["code"]


def _lang_directive(language: str) -> str:
    """비한국어면 '이 언어로 써' 강한 지시. 한국어(기본)면 빈 문자열(기존 동작 그대로)."""
    l = _LANGS.get(language)
    if not l or language == "ko":
        return ""
    nm = l["name"]
    return (f"\n【IMPORTANT · LANGUAGE】 Write EVERY text value in the output JSON "
            f"(titles, explanations, questions, choices, hints, feedback, comments, step text, closings) "
            f"in {nm}. Keep JSON keys, math symbols, numbers, and code exactly as-is. "
            f"The student's name stays unchanged.\n")


def _persona(grade_band: str, name: str, language: str = "ko") -> str:
    """생성 프롬프트에 넣을 연령 맞춤 화법·어휘·예시 블록 (언어별)."""
    t = _TIER[age_tier(grade_band)]
    if language == "ko" or language not in _LANGS:
        return (f"말투: {t['voice'].replace('{name}', name)}\n"
                f"문장·어휘: {t['lang']}\n"
                f"예시 소재: {t['examples']}를(을) 활용해.")
    nm = _LANGS[language]["name"]
    return (f"Write all content in {nm}. Address the student by name ({name}).\n"
            f"Tone/register: {_TIER_REGISTER[age_tier(grade_band)]}.\n"
            f"Use relatable examples (translate the idea naturally into {nm}).")


def _problem_spec(grade_band: str) -> str:
    """단계별 차시 구성(설명·문항 수)."""
    t = _TIER[age_tier(grade_band)]
    return f"총 say(설명) {t['say']}개 내외 + problem(문항) {t['prob']}개."


# ── 생성 함수들 ──────────────────────────────────────────

_ITEM_SCHEMA_GUIDE = """각 문항(item) JSON 형식 — kind는 3종류를 섞어서 (choice 위주 + input 1개 이상, explain은 차시당 최대 1개):
{
  "kind": "choice" | "input" | "explain",
  "q": "문제 텍스트 (학생 이름을 부르며 상황형으로)",
  "choices": kind=choice일 때만 ["보기1","보기2","보기3"], 아니면 null,
  "answer_index": kind=choice일 때 정답 보기 번호(0부터), 아니면 null,
  "answer_numeric": 정답이 숫자면 그 값(숫자) — kind=input이면 필수, 아니면 null 가능,
  "solution_expression": answer_numeric이 있으면 그 값을 계산하는 파이썬 산술식 문자열(예: "2/3*6") — kind=input이면 필수,
  "expected_points": kind=explain일 때 학생 답에 들어가야 할 핵심 포인트 1~3개 배열, 아니면 null,
  "concept": "이 문항이 확인하는 개념 한 줄",
  "hints": ["힌트1(방향만)","힌트2(첫걸음)","힌트3(거의 다)"],
  "explain": "정답 해설 2~3문장 (학생 이름 부르며)"
}
kind 설명:
- choice: 객관식 (보기 3개)
- input: 학생이 숫자를 직접 계산해 입력 (보기 없음 — 답은 정수나 소수)
- explain: 학생이 자기 말로 설명 (예: "비와 분수는 뭐가 다를까? 네 말로 설명해봐") — AI가 읽고 피드백
규칙:
- 정답은 반드시 유일하고 choices 안에 정확히 하나만 존재. 보기는 그럴듯한 오답 포함 3개. 숫자 보기는 콤마 없이.
- **계산해서 숫자가 답인 문항**: answer_numeric(숫자)과 solution_expression 필수.
  solution_expression은 파이썬 산술식만 — 숫자와 + - * / ( ) 만 사용 (÷ × = 금지, 변수 금지).
  정답 보기의 숫자는 answer_numeric과 정확히 같아야 함.
- **'2:3' 같은 비 표기나 개념·설명이 답인 문항**: answer_numeric과 solution_expression은 null.
- **visual_hint (선택)**: 그림으로 보면 이해가 확 되는 문항에는 시각 힌트 1개를 붙여 (힌트 2단계부터 그림이 함께 보여짐).
  반드시 아래 3가지 중 하나, 숫자는 정수:
  {{"type":"bar_split","total":12,"filled":9,"caption":"12를 4칸으로 나누면 한 칸은 3이야"}}  ← 막대를 total칸으로 나누고 filled칸 색칠
  {{"type":"groups","total":12,"per_group":3,"caption":"12개를 3개씩 묶으면 4묶음"}}  ← 점 total개가 per_group개씩 묶임
  {{"type":"number_line","max":12,"mark":9,"caption":"0부터 12까지에서 9의 위치"}}  ← 수직선에서 mark 위치 표시
  그림이 어울리지 않는 문항은 visual_hint를 넣지 마."""


# '무언가를 직접 만들고 싶다'는 명확한 신호 — AI 추측에 맡기지 않고 mode=build 를 보장한다.
# 고정밀 문구만(오탐 방지). '만들기' 단독은 학습 표현("문장 만들기")과 겹쳐 제외.
_BUILD_SIGNALS = (
    "만드는 법", "만드는 방법", "만드는법", "만들고 싶", "만들고싶", "만들래", "만들어보", "만들어 보",
    "직접 만들", "직접 만드", "만들어줘", "제작하",
    "코드로 만들", "코드로 만드", "코딩으로 만들", "코딩으로 만드",
    "게임 만들", "게임 만드", "게임을 만들", "게임을 만드", "게임만들",
    "앱 만들", "앱 만드", "앱을 만들", "앱을 만드", "앱만들",
    "프로그램 만들", "프로그램 만드", "웹사이트", "사이트 만들", "사이트 만드",
    "봇 만들", "봇 만드", "툴 만들", "홈페이지 만들", "홈페이지 만드",
    "how to make", "how to build", "want to make", "want to build", "let's build",
)


def _looks_like_build(script: str) -> bool:
    s = (script or "").lower().replace(" ", "")
    return any(sig.lower().replace(" ", "") in s for sig in _BUILD_SIGNALS)


# 반대 안전망 — 교과 공부/복습을 build(코드 만들기)로 오분류하는 것 방지.
# 코딩 신호가 하나라도 있으면 발동 안 함(코딩 실습은 build일 수 있음).
_CODING_SIGNALS = (
    "파이썬", "python", "자바스크립트", "javascript", "자바", "java", "c언어", "c++", "코드", "코딩",
    "프로그래밍", "게임", "html", "css", "스크래치", "scratch", "앱", "웹", "사이트", "봇", "알고리즘",
    "프로그램", "지뢰찾기", "계산기만들",
)
_LEARN_SUBJECTS = (
    "수학", "산수", "과학", "영어", "국어", "사회", "역사", "한국사", "세계사", "도덕", "지리",
    "경제", "한문", "한자", "독해", "문법", "어휘", "받아쓰기", "교과서", "교과",
)
_STUDY_VERBS = ("공부", "복습", "예습", "배우", "이해", "정리", "문제풀", "시험", "익히", "외우")


def _looks_like_learn(script: str) -> bool:
    """교과 개념 공부/복습이 명백하고 코딩 신호가 전혀 없을 때 True → learn 강제."""
    s = (script or "").lower().replace(" ", "")
    if any(c.replace(" ", "") in s for c in _CODING_SIGNALS):
        return False
    has_subject = any(sub in s for sub in _LEARN_SUBJECTS)
    has_study = any(v in s for v in _STUDY_VERBS)
    return has_subject and has_study


def propose_plan(name: str, grade_band: str, script: str, language: str = "ko") -> tuple[dict, dict]:
    """수강생 스크립트 → 미션 계획 제안 (제목 후보·형식·차시 구성). 컨펌 전 단계."""
    build_hint = _looks_like_build(script)
    learn_hint = (not build_hint) and _looks_like_learn(script)
    build_directive = (
        "\n\n**중요**: 이 학생은 무언가를 '직접 만들고 싶다'고 명확히 밝혔어. "
        "그러니 mode는 반드시 \"build\"로 하고, 차시(sessions)는 단계별로 실제 결과물을 "
        "완성해가는 '따라 만들기' 과정으로 구성해줘 (개념 설명만 나열하지 마)."
        if build_hint else (
            "\n\n**중요**: 이 학생은 교과(수학·과학·국어 등) 개념을 공부/복습하려는 거야. "
            "그러니 mode는 반드시 \"learn\"으로 하고, 코드나 프로그램·게임을 만들라고 하지 마. "
            "차시는 개념 설명 + 문제 풀이로 구성해줘."
            if learn_hint else ""
        )
    )
    prompt = f"""너는 '나만의 미션'이라는 자기주도학습 서비스의 커리큘럼 설계자야.
학생: {name} ({grade_band})
{_persona(grade_band, name, language)}{_lang_directive(language)}

학생이 배우고 싶은 것을 자기 말로 적었어:
\"\"\"{script[:1200]}\"\"\"

이 글을 분석해서 미션 계획을 제안해줘. 학생이 이 계획을 보고 "좋아, 만들어줘"라고 컨펌하면 1차시 교재가 만들어져.
- 제목 후보 3개: 학생이 고를 수 있게, 설레는 이름으로
- 차시 수: **기본 20차시** (한 미션 = 20차시가 표준). 주제가 정말 좁으면 최소 16, 아주 넓으면 최대 24까지. 한 차시 = 15분.
- **난이도는 완만하게(급격한 점프 금지)**: 1차시는 누구나 할 수 있을 만큼 아주 쉽게 시작하고, 마지막 차시까지 한 단계에 조금씩만 어려워지게 배치해. 비슷한 난이도의 차시를 2~3개씩 묶어 충분히 익힌 뒤 다음 단계로 넘어가고, 각 차시는 바로 앞 차시 내용을 자연스럽게 이어받아 확장해. 20차시가 하나의 완만한 오르막이 되도록 해.
- 학교 교과 복습이면 1차시에 가벼운 준비운동(진단) 포함을 명시
- 부적절하거나 학습이 아닌 주제(게임 치트, 폭력 등)면 refuse:true
- **형식(mode) — 신중하게 판단**:
  · "build" = 학생이 **직접 만들 결과물**(코드·게임·앱·프로그램·웹사이트 같은 작품)이 분명히 있을 때만.
  · "learn" = 수학·과학·국어·영어·사회 등 **교과 개념을 공부/복습**하거나 지식을 배우려는 것. (코드·HTML을 절대 내지 마.)
  · 애매하면 "learn"이 기본. 예: "지뢰찾기 만드는 법"→build, "파이썬으로 계산기 만들기"→build, "6학년 수학 복습"→learn, "사회 교과서 재밌게 공부"→learn{build_directive}

출력(JSON만):
{{
  "refuse": false,
  "refuse_reason": null,
  "mode": "learn 또는 build",
  "comment": "{name}의 글을 읽고 건네는 반응 1~2문장 (설레게, 이름 부르며)",
  "title_suggestions": ["제목1","제목2","제목3"],
  "format": "이 미션이 어떤 방식으로 진행되는지 한 문장 (예: 설명+문제 / 단계별 따라 만들기)",
  "n_sessions": 차시 수(정수),
  "sessions": [
    {{"seq":1, "title":"차시 제목", "goal":"이 차시에서 배우거나 만드는 것 한 줄"}},
    ...
  ]
}}"""
    data, meta = _call(GEN_MODEL, prompt, max_tokens=3400, language=language)   # 20차시 목록 여유
    if data.get("refuse"):
        raise ExploreAiError(str(data.get("refuse_reason") or "이 주제로는 미션을 만들 수 없어요"))
    if not data.get("title_suggestions") or not data.get("sessions"):
        raise ExploreAiError("계획 형식 불완전")
    if data.get("mode") not in ("learn", "build"):
        data["mode"] = "learn"   # 안전 기본값
    # 안전망: 명확한 '만들기' 요청인데 AI가 learn으로 흘리면 build로 확정 교정
    if build_hint and data.get("mode") != "build":
        data["mode"] = "build"
    # 반대 안전망: 교과 공부인데 AI가 build(코드 만들기)로 흘리면 learn으로 교정
    elif learn_hint and data.get("mode") != "learn":
        data["mode"] = "learn"
    return data, meta


def generate_diagnostic(name: str, grade_band: str, topic: str, language: str = "ko") -> tuple[dict, dict]:
    """진단 유닛 생성 — 가벼운 5문항, 쉬움→어려움."""
    prompt = f"""너는 초등 수학 전문 교사이자 '지식 탐험'이라는 자기주도학습 교재의 저자야.
학생: {name} ({grade_band})
주제: {topic}
{_persona(grade_band, name, language)}{_lang_directive(language)}

이 학생의 현재 수준을 파악하는 **진단 탐험**을 만들어줘. 시험처럼 무섭지 않게, 탐험 출발 전 준비운동 느낌으로.
문항 5개: 1~2번은 선수 개념(분수·나눗셈), 3~4번은 기본, 5번은 응용. 쉬움→어려움 순서.

{_ITEM_SCHEMA_GUIDE}

출력(JSON만):
{{
  "title": "진단 탐험 제목 (짧고 설레게)",
  "intro": "{name}에게 건네는 시작 인사 2문장 (진단이라는 말 대신 '준비 운동' 느낌)",
  "items": [문항 5개]
}}"""
    data, meta = _call(GEN_MODEL, prompt, language=language)
    data["items"] = verify_items(data.get("items", []))
    if len(data["items"]) < 3:
        raise ExploreAiError("진단 문항 검증 통과 수 부족")
    return data, meta


def estimate_level(name: str, grade_band: str, topic: str,
                   diag_summary: str, language: str = "ko") -> tuple[dict, dict]:
    """진단 응답 → 수준 추정 (Haiku)."""
    prompt = f"""초등 수학 교사로서 진단 결과를 분석해.
학생: {name} ({grade_band}) / 주제: {topic}{_lang_directive(language)}
진단 결과: {diag_summary}

출력(JSON만):
{{
  "level": 1~5 정수 (1=선수개념 보강 필요, 3=학년 표준, 5=심화 가능),
  "summary": "학생 눈높이 한 줄 요약 ({name} 이름 부르며, 긍정적으로)",
  "focus": ["다음에 다질 개념 1", "개념 2"]
}}"""
    return _call(FAST_MODEL, prompt, max_tokens=800, language=language)


def generate_unit(name: str, grade_band: str, topic: str, seq: int,
                  level: dict | None, prior_analysis: dict | None,
                  plan: dict | None = None, script: str | None = None, language: str = "ko") -> tuple[dict, dict]:
    """수업 유닛(차시) 생성 — 설명 블록 + 검증된 문항. plan이 있으면 그 차시 계획을 따름."""
    level_txt = json.dumps(level, ensure_ascii=False) if level else "정보 없음(표준 수준 가정)"
    prior_txt = json.dumps(prior_analysis, ensure_ascii=False) if prior_analysis else "첫 차시"
    plan_txt = ""
    if plan:
        sess = next((s for s in plan.get("sessions", []) if int(s.get("seq", 0)) == seq), None)
        plan_txt = (f"\n미션 전체 계획: {json.dumps(plan.get('sessions', []), ensure_ascii=False)}"
                    f"\n이번 차시 계획: {json.dumps(sess, ensure_ascii=False) if sess else '계획의 흐름에 맞게'}")
    if script:
        plan_txt += f"\n학생이 처음 적은 요청 원문: \"{script[:600]}\""
    prompt = f"""너는 '나만의 미션' 교재의 저자이자 이 주제 전문 교사야.
학생: {name} ({grade_band})
주제: {topic} — {seq}번째 차시{plan_txt}
학생 수준 추정: {level_txt}
직전 차시 분석: {prior_txt}
{_persona(grade_band, name, language)}{_lang_directive(language)}

15분 분량의 차시 1개를 만들어. 구성: 설명(say) 블록과 문항(problem) 블록을 번갈아 배치.
- say 블록: {name}의 이름을 부르며, 아는 것에서 출발해 새 개념 하나를 실생활 비유로 설명 (3~5문장)
- problem 블록: 방금 설명한 개념 확인 문항
- {_problem_spec(grade_band)} 직전 분석의 '다질 개념'을 우선 다루기.

{_ITEM_SCHEMA_GUIDE}

출력(JSON만):
{{
  "title": "차시 제목",
  "blocks": [
    {{"type":"say", "text":"..."}},
    {{"type":"problem", "item": {{문항}} }},
    ...
  ],
  "closing": "차시 마무리 격려 한 문장"
}}"""
    data, meta = _call(GEN_MODEL, prompt, max_tokens=10000, language=language)
    blocks = []
    n_problems = 0
    for b in data.get("blocks", []):
        if b.get("type") == "problem":
            kept = verify_items([b.get("item", {})])
            if kept:
                blocks.append({"type": "problem", "item": kept[0]})
                n_problems += 1
        elif b.get("type") == "say" and b.get("text"):
            blocks.append({"type": "say", "text": b["text"]})
    data["blocks"] = blocks
    if n_problems < 2:
        raise ExploreAiError("차시 문항 검증 통과 수 부족")
    return data, meta


def generate_build_unit(name: str, grade_band: str, topic: str, seq: int,
                        level: dict | None, prior_analysis: dict | None,
                        plan: dict | None = None, script: str | None = None, language: str = "ko") -> tuple[dict, dict]:
    """만들기 차시 생성 — 단계별 따라 만들기(설명+코드+성공기준) + 완성 코드 전체.

    문제·채점이 아니라 '따라 만들고 완료 체크'하는 튜토리얼 형식.
    AI는 구조화 데이터(단계+코드)만 생성 — 우리가 안전하게 렌더한다(raw HTML 금지).
    """
    plan_txt = ""
    if plan:
        sess = next((s for s in plan.get("sessions", []) if int(s.get("seq", 0)) == seq), None)
        plan_txt = (f"\n미션 전체 계획: {json.dumps(plan.get('sessions', []), ensure_ascii=False)}"
                    f"\n이번 차시 계획: {json.dumps(sess, ensure_ascii=False) if sess else '계획 흐름에 맞게'}")
    if script:
        plan_txt += f"\n학생이 처음 적은 요청 원문: \"{script[:600]}\""
    prior_txt = json.dumps(prior_analysis, ensure_ascii=False) if prior_analysis else "첫 차시"
    prompt = f"""너는 '나만의 미션'의 만들기 교재 저자이자 친절한 코딩 교사야.
학생: {name} ({grade_band})
주제: {topic} — {seq}번째 차시(만들기){plan_txt}
직전 차시: {prior_txt}
{_persona(grade_band, name, language)}{_lang_directive(language)}

이 차시에서 '{topic}'을(를) 단계별로 **따라 만드는** 교재를 만들어. 셋업부터 차례차례, 학생이 그대로 따라 하면 완성되게.
규칙:
- 단계(step) 4~6개. 각 단계 = 무엇을 왜 하는지 설명 + 그대로 따라 칠 코드 + '이렇게 되면 성공' 기준
- 코드는 **실제로 동작하는 정확한 코드**. 단계들이 이어져서 최종 프로그램이 완성되도록 순서대로
- 이전 차시가 있으면 그 코드에 이어서 (처음부터 다시 X)
- full_code: 이 차시 단계들을 합친 **완성 코드 전체**(정리된 최종본)
- 코드는 한 언어로 일관되게. lang은 'python','html','javascript' 등 실제 언어명
- 학생 이름을 부르며 격려하는 화법. 너무 어렵지 않게, 이 학년 눈높이로

출력(JSON만, 코드 안의 줄바꿈은 \\n 으로):
{{
  "title": "차시 제목",
  "intro": "{name}에게 건네는 시작 인사 1~2문장",
  "steps": [
    {{"title":"단계 제목","desc":"왜·무엇을 하는지 설명","code":"따라 칠 코드","lang":"python","success":"이렇게 되면 성공이라는 확인 기준"}}
  ],
  "full_code": "이 차시 완성 코드 전체",
  "closing": "차시 마무리 격려 한 문장"
}}"""
    data, meta = _call(GEN_MODEL, prompt, max_tokens=12000, language=language)
    steps = []
    for s in data.get("steps", []):
        if s.get("title") and s.get("desc") and isinstance(s.get("code"), str):
            steps.append({
                "title": str(s["title"])[:120], "desc": str(s["desc"]),
                "code": str(s["code"]), "lang": str(s.get("lang") or "text")[:20],
                "success": str(s.get("success") or ""),
            })
    if len(steps) < 2:
        raise ExploreAiError("만들기 단계 생성 부족")
    data["steps"] = steps
    if not isinstance(data.get("full_code"), str) or not data["full_code"].strip():
        data["full_code"] = "\n\n".join(s["code"] for s in steps)
    data["title"] = str(data.get("title") or topic)[:160]
    return data, meta


def _merge_translation(orig: dict, trans: dict, kind: str) -> dict:
    """번역 결과에서 '사람이 읽는 텍스트'만 취하고, 정답·수학·코드·구조는 원본 유지.

    AI가 구조를 흐트러뜨려도 정답·계산식·코드가 절대 바뀌지 않게 보장한다.
    """
    def txt(t, o):
        return t if isinstance(t, str) and t.strip() else o

    if kind == "build":
        res = dict(orig)
        res["title"] = txt(trans.get("title"), orig.get("title"))
        res["intro"] = txt(trans.get("intro"), orig.get("intro"))
        res["closing"] = txt(trans.get("closing"), orig.get("closing"))
        osteps, tsteps = orig.get("steps", []), trans.get("steps", [])
        steps = []
        for i, s in enumerate(osteps):
            t = tsteps[i] if i < len(tsteps) and isinstance(tsteps[i], dict) else {}
            steps.append({**s,                     # code·lang 원본 유지
                          "title": txt(t.get("title"), s.get("title")),
                          "desc": txt(t.get("desc"), s.get("desc")),
                          "success": txt(t.get("success"), s.get("success"))})
        res["steps"] = steps                       # full_code 원본 유지 (코드 번역 X)
        return res

    def merge_item(oi, ti):
        ti = ti or {}
        r = dict(oi)                               # answer_*·solution_expression·kind·visual_hint 유지
        r["q"] = txt(ti.get("q"), oi.get("q"))
        r["concept"] = txt(ti.get("concept"), oi.get("concept"))
        r["explain"] = txt(ti.get("explain"), oi.get("explain"))
        for key in ("choices", "hints", "expected_points"):
            ov = oi.get(key)
            if isinstance(ov, list):
                tv = ti.get(key)
                if isinstance(tv, list) and len(tv) == len(ov):
                    r[key] = [txt(tv[i], ov[i]) for i in range(len(ov))]
                else:
                    r[key] = ov
        return r

    res = dict(orig)
    res["title"] = txt(trans.get("title"), orig.get("title"))
    if "intro" in orig:
        res["intro"] = txt(trans.get("intro"), orig.get("intro"))
    if "closing" in orig:
        res["closing"] = txt(trans.get("closing"), orig.get("closing"))
    if kind == "diagnostic":
        oitems, titems = orig.get("items", []), trans.get("items", [])
        res["items"] = [merge_item(oitems[i], titems[i] if i < len(titems) else {})
                        for i in range(len(oitems))]
    else:
        oblocks, tblocks = orig.get("blocks", []), trans.get("blocks", [])
        blocks = []
        for i, b in enumerate(oblocks):
            tb = tblocks[i] if i < len(tblocks) and isinstance(tblocks[i], dict) else {}
            if b.get("type") == "say":
                blocks.append({**b, "text": txt(tb.get("text"), b.get("text"))})
            else:
                blocks.append({**b, "item": merge_item(b.get("item", {}), tb.get("item", {}))})
        res["blocks"] = blocks
    return res


def translate_content(content: dict, kind: str, language: str) -> tuple[dict, dict]:
    """차시 내용을 다른 언어로 번역 (Haiku). 텍스트만 — 정답·수학·코드는 그대로."""
    nm = _LANGS.get(language, _LANGS["ko"])["name"]
    prompt = f"""아래는 학습 교재 JSON이야. 사람이 읽는 '텍스트'만 {nm}(으)로 번역해줘.
규칙:
- JSON 구조·키·배열 길이를 그대로 유지
- 숫자·수학 기호·코드(code/full_code)·answer_index·answer_numeric·solution_expression·lang·boolean 값은 절대 바꾸지 마
- 번역 대상: title, intro, text, q, choices(각 항목), concept, hints(각 항목), explain, expected_points, success, desc, closing
- 설명 없이 번역된 JSON 하나만 출력

원본 JSON:
{json.dumps(content, ensure_ascii=False)}"""
    data, meta = _call(FAST_MODEL, prompt, max_tokens=8000, language=language)
    return _merge_translation(content, data, kind), meta


def analyze_unit(name: str, grade_band: str, topic: str,
                 responses_summary: str, language: str = "ko",
                 questions: Optional[list] = None) -> tuple[dict, dict]:
    """차시 응답 → 분석 + 다음 방향 + 부모용 내러티브 (Haiku).

    questions: 아이가 스스로 던진 '궁금해요' 질문들 — 호기심·이해 욕구의 강력한 신호.
    이 질문을 근거로 parent_note(부모께 전하는 따뜻한 한~두 줄)를 생성한다.
    """
    q_block = ""
    if questions:
        qs = "; ".join(str(q).strip() for q in questions if str(q).strip())
        if qs:
            q_block = f"\n아이가 오늘 스스로 던진 '궁금해요' 질문: {qs}"
    prompt = f"""초등 교사로서 오늘 차시 결과를 분석해.
학생: {name} ({grade_band}) / 주제: {topic}
오늘 풀이 기록: {responses_summary}{q_block}

출력(JSON만):
{{
  "summary": "{name}에게 들려주는 오늘의 정리 2문장 (구체적 숫자 포함, 긍정 톤)",
  "strengths": ["잘한 것 1", "잘한 것 2"],
  "to_review": ["다시 다질 개념 (없으면 빈 배열)"],
  "next_direction": "다음 차시에서 할 것 한 줄",
  "next_level_delta": -1|0|1 (난이도 조정: 내림/유지/올림),
  "parent_note": "부모님께 전하는 따뜻한 한~두 줄. 점수 자랑이 아니라 아이의 태도·호기심·성장을 구체적 근거로 짚어줘 — 특히 아이가 스스로 던진 질문이 있으면 그 질문 내용을 인용해 '궁금해하는 힘'을 칭찬해. 과장·거짓 금지, 데이터에 없는 건 절대 지어내지 마. 순수하게 따뜻하고 담백하게."
}}"""
    return _call(FAST_MODEL, prompt, max_tokens=900, language=language)


def judge_answer(name: str, grade_band: str, question: str,
                 expected_points: list, student_text: str, language: str = "ko") -> tuple[dict, dict]:
    """서술형 응답 AI 판정 (Haiku) — verdict: pass|partial|miss + 피드백."""
    pts = "\n".join(f"- {p}" for p in expected_points)
    prompt = f"""초등 교사로서 학생의 서술 답을 판정해.
학생: {name} ({grade_band})
{_persona(grade_band, name, language)}{_lang_directive(language)}
문제: {question}
정답에 들어가야 할 핵심 포인트:
{pts}

학생의 답: \"\"\"{student_text[:500]}\"\"\"

판정 기준: 핵심 포인트가 대체로 담겼으면 pass, 일부만 담겼으면 partial, 빗나갔으면 miss.
말이 서툴러도 개념을 이해했으면 pass. 답을 베낀 듯 무성의(한두 글자, 무관한 말)면 miss.

출력(JSON만):
{{"verdict": "pass"|"partial"|"miss",
  "feedback": "{name}에게 주는 피드백 2~3문장 — 잘 짚은 것 먼저 칭찬, 빠진 포인트는 알려주되 답을 통째로 주진 말기"}}"""
    data, meta = _call(FAST_MODEL, prompt, max_tokens=700, language=language)
    if data.get("verdict") not in ("pass", "partial", "miss"):
        raise ExploreAiError("판정 형식 오류")
    return data, meta


def answer_question(name: str, grade_band: str, context: str,
                    question: str, language: str = "ko") -> tuple[str, dict]:
    """궁금해 버튼 — 즉답 (Haiku). 반환: (답변 텍스트, usage)."""
    prompt = f"""초등 수학 교사로서 학생의 질문에 답해.
학생: {name} ({grade_band})
지금 배우는 내용: {context}
{_persona(grade_band, name, language)}{_lang_directive(language)}

질문: {question}

3~4문장으로, 정답을 대신 알려주지는 말고 개념을 이해하게 도와줘. 질문한 것 자체를 칭찬 한마디로 시작해.
출력(JSON만): {{"answer": "..."}}"""
    data, meta = _call(FAST_MODEL, prompt, max_tokens=600, language=language)
    ans = str(data.get("answer", "")).strip()
    if not ans:
        raise ExploreAiError("빈 답변")
    return ans, meta
