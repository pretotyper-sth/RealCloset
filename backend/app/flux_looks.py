"""REALCLOSET 대표 모델 착장과 추천 의류 생성. FLUX 운영 중 유지, 대체 시 제거."""
import base64
import io
import os
import random
import time
from dataclasses import dataclass
from pathlib import Path
from urllib.parse import urlsplit

import requests
from PIL import Image

MODEL = "flux-3-image-klein"
ROOT = Path(__file__).resolve().parents[1] / "assets" / "look-models"
CAST = {gender: (ROOT / f"{gender}1.png", ROOT / f"{gender}2.png") for gender in ("f", "m")}


def configured():
    return bool(os.getenv("BFL_API_KEY", "").strip())


def random_gender():
    return random.choice(tuple(CAST))


def choose_model(gender):
    return random.choice(CAST[gender])


def prompt(gender, inventory, cast_id=None, pose_note=""):
    identity_note = ""
    person = "adult man" if gender == "m" else "adult woman"
    if gender == "m":
        identity_note = (
            "Keep the natural build of image 1: original head size, shoulder width, "
            "waistline and leg-to-torso ratio. Aim for 7 to 7.5 head heights. "
            "Keep the camera level at mid-torso, with no leg elongation or waist slimming. "
        )
        if cast_id == "m2":
            identity_note += (
                "Preserve the jet-black loose waves and hair at the nape. Keep the solid, balanced "
                "build of image 1, with relaxed broad shoulders, a straight substantial torso, "
                "natural hips and full thighs. Take trouser rise and leg width from the product."
            )
    return f"""One full-length editorial photograph of the same {person} as image 1.
Image 1 alone defines the face, hairstyle, proportions and skin texture. Preserve the precise identity. {identity_note}
Use image 2 for posture only. Follow its arm bends, hands and weight distribution, ignoring
its face, styling, text, bags and backdrop. Do not repeat the pose of image 1.
The following pose direction takes priority: {pose_note or "Follow the stance of image 2."}
Keep hands apart on opposite sides of the body, even if either reference shows otherwise.
No clasped or overlapping hands, folded arms, cuff adjustments or reaching across the torso.
Images 3 onward are the only clothing and footwear references. Ignore ALL clothes and shoes
on the people in images 1 and 2. Match each product photograph exactly, including the collar,
placket, pocket shape, buttons, weave, color, garment length, trouser rise, leg width and hem.
Show both shoes clearly under natural hems. Copy the toe shape, upper construction, straps,
stitching, tread and sole thickness from the footwear photo. Keep the same heel height and
profile. No invented hardware, laces, platform soles or layers. Keep the studio totally blank,
without text, numbers, measurement marks, borders or graphics.
Match image 1’s smooth light neutral grey seamless studio and matte floor, broad soft frontal diffusion,
faint contact at the soles only, subtle fine grain on skin and fabrics. Center the full figure
with about a head of space above the hair and slightly less below the shoes.
{inventory}"""


@dataclass
class Result:
    png: bytes
    id: str
    usage: dict


def generate(images, prompt):
    if not 2 <= len(images) <= 10:
        raise ValueError("Missing FLUX configuration or references")
    return _generate(images, prompt, 928, 1152)


def generate_wish(name, color, category, light):
    """원본 상품이 없는 추천 의류만. 사용자 사진이나 옷장 데이터는 보내지 않는다."""
    bg = "medium neutral gray #BBBBBB" if light else "pure white"
    prompt = (
        f"Studio product photograph of {color} {name} ({category}). "
        "Single complete garment laid flat, front facing, sleeves fully visible. "
        "Natural fabric texture, accurate construction and realistic stitching. "
        f"Uniform solid {bg} background edge to edge, shadowless diffuse light. "
        "Center the whole silhouette with a clear margin on every side. "
        "No people, hanger, mannequin, props, extra garments, text or logos."
    )
    return _generate([], prompt, 1024, 1024)


def mark_product(image, prompt, width, height):
    """상품 경계를 찾기 위한 표식용 한 장. 이 응답을 상품 사진으로 저장하지 않는다."""
    return _generate([image], prompt, width, height)


def unfold_product(image, prompt):
    """착장 사진 한 장에서 의류 정면 또는 신발 한 쌍의 상품컷을 만든다."""
    return _generate([image], prompt, 1024, 1024)


def _generate(images, prompt, width, height):
    key = os.getenv("BFL_API_KEY", "").strip()
    if not key:
        raise ValueError("Missing FLUX configuration")
    headers = {"x-key": key}
    payload = dict(prompt=prompt, width=width, height=height, output_format="jpeg")
    if images:
        payload["images"] = [base64.b64encode(b).decode() for b in images]
    try:
        response = requests.post(f"https://api.bfl.ai/v1/{MODEL}", headers=headers,
                                 json=payload, timeout=45, allow_redirects=False)
        response.raise_for_status()
        job = response.json()
        poll = urlsplit(job["polling_url"])
        if poll.scheme != "https" or not (poll.hostname or "").endswith(".bfl.ai"):
            raise ValueError("Invalid FLUX polling address")
        # Never repeat the paid POST, even if polling fails.
        deadline = time.monotonic() + 100
        while time.monotonic() < deadline:
            time.sleep(1)
            response = requests.get(job["polling_url"], headers=headers, timeout=15,
                                    allow_redirects=False)
            if response.status_code in (429, 502, 503, 504):
                continue
            response.raise_for_status()
            data = response.json()
            if data["status"] == "Ready":
                break
            if data["status"] not in ("Pending", "Processing", "Queued", "Generating"):
                raise RuntimeError("FLUX generation stopped")
        else:
            raise TimeoutError("FLUX polling timed out")
        sample = data["result"]["sample"]
        if urlsplit(sample).scheme != "https":
            raise ValueError("Invalid FLUX result address")
        image = requests.get(sample, timeout=30, allow_redirects=False)
        image.raise_for_status()
        with Image.open(io.BytesIO(image.content)) as im:
            if im.size != (width, height):
                raise ValueError("Unexpected FLUX image size")
            buf = io.BytesIO()
            im.convert("RGB").save(buf, format="PNG")
        return Result(buf.getvalue(), job["id"], {"credits": job.get("cost")})
    except requests.RequestException:
        # Avoid logging signed result addresses.
        raise RuntimeError("FLUX request failed") from None
