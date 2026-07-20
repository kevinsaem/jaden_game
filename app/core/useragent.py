"""User-Agent 기반 모바일 판별 공용 헬퍼.

`app/main.py` 에 있던 정규식·함수를 공용 모듈로 옮겨 라우터에서도 쓸 수 있게 한다.
(main.py 를 라우터에서 import 하면 순환 import 가 되므로 분리)
"""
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
