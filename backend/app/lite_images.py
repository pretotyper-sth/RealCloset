"""REALCLOSET 이미지 생성용 Google Lite. 검증된 기능에서만 한 번씩 요청한다."""
import base64
import io
import os
from dataclasses import dataclass

import requests
from PIL import Image

MODEL = "gemini-3.1-flash-lite-image"
_ENDPOINT = f"https://generativelanguage.googleapis.com/v1beta/models/{MODEL}:generateContent"


def configured():
    return bool(os.getenv("GEMINI_API_KEY", "").strip())


@dataclass
class Result:
    png: bytes
    usage: dict


def _png(raw: bytes, ratio: str) -> bytes:
    """모델이 반환한 근사 비율에서 수 픽셀만 잘라 정확한 비율을 맞춘다."""
    a, b = map(int, ratio.split(":"))
    with Image.open(io.BytesIO(raw)) as im:
        unit = min(im.width // a, im.height // b)
        dx, dy = im.width - a * unit, im.height - b * unit
        if min(im.size) < 720 or dx > im.width * 0.02 or dy > im.height * 0.02:
            raise ValueError("Unexpected Lite dimensions")
        x, y = dx // 2, dy // 2
        out = io.BytesIO()
        im.crop((x, y, x + a * unit, y + b * unit)).convert("RGB").save(out, format="PNG")
        return out.getvalue()


def _quota_reason(response) -> str:
    """로그에는 제공자 응답 원문이나 식별자를 남기지 않는다."""
    try:
        payload = response.json()
    except ValueError:
        return "unknown"
    error = payload.get("error") if isinstance(payload, dict) else None
    if not isinstance(error, dict):
        return "unknown"
    details = error.get("details")
    hints = [str(error.get("message", ""))]
    for detail in details if isinstance(details, list) else ():
        if not isinstance(detail, dict):
            continue
        hints.append(str(detail.get("reason", "")))
        violations = detail.get("violations")
        for violation in violations if isinstance(violations, list) else ():
            if isinstance(violation, dict):
                hints.append(str(violation.get("quotaId", "")))
    hint = "".join(c for c in " ".join(hints).lower() if c.isalpha())
    for token, reason in (
        ("spend", "spend_limit"), ("billing", "billing"), ("perday", "daily"),
        ("perminute", "minute"), ("capacity", "capacity"), ("ratelimit", "rate_limit"),
    ):
        if token in hint:
            return reason
    return "unknown"


def generate(images: list[bytes], prompt: str, ratio: str) -> Result:
    key = os.getenv("GEMINI_API_KEY", "").strip()
    if not key or not images:
        raise ValueError("Missing Lite configuration or reference")
    parts = []
    for img in images:
        # 그대로 전달한 프로필 원본은 WebP 또는 JPEG일 수 있다.
        mime = "image/png"
        if img.startswith(b"RIFF") and img[8:12] == b"WEBP":
            mime = "image/webp"
        elif img.startswith(b"\xff\xd8\xff"):
            mime = "image/jpeg"
        parts.append({"inlineData": {"mimeType": mime, "data": base64.b64encode(img).decode()}})
    parts.append({"text": prompt})
    body = {"contents": [{"role": "user", "parts": parts}], "generationConfig": {
        "responseModalities": ["IMAGE"], "imageConfig": {"aspectRatio": ratio, "imageSize": "1K"},
    }}
    try:
        response = requests.post(_ENDPOINT, headers={"x-goog-api-key": key}, json=body,
                                 timeout=(15, 180), allow_redirects=False)
        if response.status_code != 200:
            error = RuntimeError("Lite generation failed")
            error.status_code = response.status_code
            if response.status_code == 429:
                print(f"[lite] http=429 reason={_quota_reason(response)}", flush=True)
            raise error
        data = response.json()
    except requests.RequestException:
        raise RuntimeError("Lite request failed") from None
    for candidate in data.get("candidates", []):
        for part in candidate.get("content", {}).get("parts", []):
            payload = part.get("inlineData", {}).get("data")
            if payload and not part.get("thought"):
                return Result(_png(base64.b64decode(payload, validate=True), ratio),
                              data.get("usageMetadata", {}))
    raise RuntimeError("No Lite image returned")


TRYON_PROMPT = """Full length straight-on studio photograph of the exact adult in image 1 in an extra long plain matte black short-sleeved crew-neck T-shirt reaching down past the hips to the upper thighs, and solid azure blue straight-leg cotton twill jeans, white low-top sneakers. Black longline T-shirt hangs freely over the pants to the fingertips, fully hiding waistband, pockets and fly with a horizontal hem at 52% of frame height. Shirt is loose and straight. Both pant legs are a single vivid pure medium blue color (RGB 35 125 215) from under the shirt down to the shoes, flat even color, unwashed, no fading, no streaks, no highlights or deep creases. Simple solid colors, no logos.
Natural 8-head adult proportions. Vertical 2:3 portrait, whole person centered, hair at 6%, chin 17%, level shoulders at 21%, waist 44%, crotch 53%, ankles 88%, shoe soles at 94%. Face looking straight into the lens, level eyes. Symmetric relaxed standing stance, legs straight, feet parallel slightly apart, toes forward. Straight arms very slightly out from sides so that a narrow gap of background is visible between each hand and the pants. Fingers relaxed. No overlap between hands and garments.
Use image 1 only for facial identity. Recreate their exact features, hair, age, skin texture and expression from a level frontal angle. Level camera, soft shadowless light, seamless solid warm white #F2F1EE backdrop and floor, faint contact shadows under shoes. No other objects or text."""
