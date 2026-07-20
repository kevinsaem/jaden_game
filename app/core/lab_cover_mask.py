"""나의 연구실 대문 이미지 — 검증 + 학원 톤 자동 마스크.

처리 순서:
  1. EXIF 자동 회전 + EXIF 메타 제거 (위치 정보 노출 차단)
  2. RGB 변환
  3. 4:1 강제 center crop (cover-fit 후 위·아래 잘라냄)
  4. 1440×360 리사이즈
  5. 위→아래 어둠 그라데이션 25%
  6. 좌하단 비네트 40% (검정 ellipse 알파)
  7. 하단 1px 시안 라인 (#3FD7C9, 알파 .55)
  8. JPEG 품질 85, optimize=True

Pillow만 사용. numpy 없음.
"""
from __future__ import annotations

import os
from typing import Tuple

from PIL import Image, ImageOps, ImageDraw, UnidentifiedImageError


# ── 정책 상수 ─────────────────────────────────────────────
TARGET_WIDTH = 1440
TARGET_HEIGHT = 360  # 4:1
ALLOWED_FORMATS = {"JPEG", "PNG", "WEBP"}
JPEG_QUALITY = 85

# 톤
CYAN = (0x3F, 0xD7, 0xC9)  # #3FD7C9
CYAN_LINE_ALPHA = int(0.55 * 255)  # 약 140
TOP_DARK_ALPHA_MAX = int(0.25 * 255)  # 위 25%
VIGNETTE_ALPHA_MAX = int(0.40 * 255)  # 좌하단 40%


# ── 검증 ─────────────────────────────────────────────────

def validate_image(file_path: str, max_bytes: int = 5 * 1024 * 1024) -> None:
    """업로드된 파일이 안전한 이미지인지 검증.

    크기 / 디코드 가능 / 포맷(jpg·png·webp) 모두 확인.
    실패 시 ValueError. 호출자가 사용자 메시지로 그대로 노출 가능.
    """
    # 크기 검증
    try:
        size = os.path.getsize(file_path)
    except OSError as exc:
        raise ValueError("이미지 파일을 읽을 수 없어요") from exc

    if size > max_bytes:
        raise ValueError("5MB 이하만 업로드 가능해요")
    if size <= 0:
        raise ValueError("빈 파일은 업로드할 수 없어요")

    # 디코드 가능한지 + 포맷 확인 (악성 파일 차단)
    try:
        with Image.open(file_path) as im:
            fmt = (im.format or "").upper()
            # verify()는 image 객체 소비 — 별도 컨텍스트로 다시 열어야 함
            im.verify()
    except (UnidentifiedImageError, OSError, ValueError) as exc:
        raise ValueError("이미지 파일이 아니에요") from exc

    if fmt not in ALLOWED_FORMATS:
        raise ValueError("JPG·PNG·WebP만 업로드 가능해요")


# ── 4:1 강제 center crop ─────────────────────────────────

def _crop_to_4_1(im: Image.Image) -> Image.Image:
    """cover-fit 후 위·아래 잘라 4:1 비율 강제."""
    w, h = im.size
    target_ratio = TARGET_WIDTH / TARGET_HEIGHT  # 4.0
    src_ratio = w / h

    if src_ratio >= target_ratio:
        # 가로가 더 김 → 높이를 기준으로 좌우 잘라냄
        new_w = int(round(h * target_ratio))
        left = (w - new_w) // 2
        box = (left, 0, left + new_w, h)
    else:
        # 세로가 더 김 → 너비를 기준으로 위·아래 잘라냄
        new_h = int(round(w / target_ratio))
        top = (h - new_h) // 2
        box = (0, top, w, top + new_h)

    return im.crop(box)


# ── 오버레이 빌더 ────────────────────────────────────────

def _build_top_dark_gradient(w: int, h: int) -> Image.Image:
    """위→아래로 검정 알파가 0→25%로 줄어드는 1폭 그라데이션 후 가로로 확장.

    "위에서 아래로 어둠 25%"는 위쪽이 어둡고 아래로 갈수록 옅어지는 패턴으로 해석.
    """
    grad = Image.new("L", (1, h), 0)
    for y in range(h):
        # y=0(맨 위)에서 가장 어둡고, y=h-1에서 0
        t = 1.0 - (y / max(h - 1, 1))
        grad.putpixel((0, y), int(TOP_DARK_ALPHA_MAX * t))
    grad = grad.resize((w, h))

    overlay = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    black = Image.new("RGB", (w, h), (0, 0, 0))
    overlay.paste(black, (0, 0), grad)
    return overlay


def _build_bottomleft_vignette(w: int, h: int) -> Image.Image:
    """좌하단을 어둡게 하는 ellipse 비네트. 최대 알파 40%."""
    # 알파 마스크 생성: 좌하단 중심 큰 ellipse 흰색 → 가우시안-스러운 페이드 효과
    alpha = Image.new("L", (w, h), 0)
    draw = ImageDraw.Draw(alpha)

    # 좌하단 중심에 두는 큰 타원. 점진적으로 줄여가며 알파를 쌓아 부드러운 페이드.
    # 화면 좌하단 약 360×140 영역(캐릭+이름)을 충분히 덮도록 ellipse 반지름 크게.
    cx, cy = 0, h
    rx, ry = int(w * 0.55), int(h * 1.4)

    steps = 18
    per_step_alpha = max(VIGNETTE_ALPHA_MAX // steps, 1)
    for i in range(steps):
        t = (i + 1) / steps  # 0~1
        # 안쪽일수록 작은 ellipse → 알파 누적되어 더 어두워짐
        cur_rx = int(rx * (1.0 - 0.55 * t))
        cur_ry = int(ry * (1.0 - 0.55 * t))
        bbox = (cx - cur_rx, cy - cur_ry, cx + cur_rx, cy + cur_ry)
        draw.ellipse(bbox, fill=per_step_alpha)

    # 알파가 한도(40%)를 넘지 않도록 clamp
    alpha = alpha.point(lambda v: min(v, VIGNETTE_ALPHA_MAX))

    overlay = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    black = Image.new("RGB", (w, h), (0, 0, 0))
    overlay.paste(black, (0, 0), alpha)
    return overlay


def _draw_bottom_cyan_line(im_rgba: Image.Image) -> None:
    """하단 1px 시안 라인 (#3FD7C9, 알파 .55) 인플레이스."""
    w, h = im_rgba.size
    overlay = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    draw = ImageDraw.Draw(overlay)
    draw.line([(0, h - 1), (w - 1, h - 1)], fill=(*CYAN, CYAN_LINE_ALPHA), width=1)
    im_rgba.alpha_composite(overlay)


# ── 메인 함수 ─────────────────────────────────────────────

def apply_mask(src_path: str, dst_path: str) -> Tuple[int, int]:
    """src 이미지를 검증된 톤으로 합성해 dst에 JPEG 저장.

    반환: (width, height) — 항상 (1440, 360)
    """
    with Image.open(src_path) as raw:
        # EXIF 회전 적용 후 데이터만 복사 → exif 메타 자연 제거
        rotated = ImageOps.exif_transpose(raw)
        # exif=None으로 다시 만들어 메타 확실히 제거
        im = rotated.convert("RGB")

    # 4:1 크롭 → 리사이즈
    cropped = _crop_to_4_1(im)
    resized = cropped.resize((TARGET_WIDTH, TARGET_HEIGHT), Image.LANCZOS)

    # RGBA 작업판
    canvas = resized.convert("RGBA")

    # 위→아래 어둠 25%
    canvas.alpha_composite(_build_top_dark_gradient(TARGET_WIDTH, TARGET_HEIGHT))

    # 좌하단 비네트 40%
    canvas.alpha_composite(_build_bottomleft_vignette(TARGET_WIDTH, TARGET_HEIGHT))

    # 하단 1px 시안 라인
    _draw_bottom_cyan_line(canvas)

    # JPEG는 알파 없음 → RGB 변환 후 저장. EXIF는 전달 X.
    final = canvas.convert("RGB")
    final.save(
        dst_path,
        format="JPEG",
        quality=JPEG_QUALITY,
        optimize=True,
        progressive=True,
    )
    return (TARGET_WIDTH, TARGET_HEIGHT)
