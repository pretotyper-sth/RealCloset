"""AI 착장용 의류 판별과 상품 색상 지시. 착장 생성 시에만 사용한다."""
import io
import re
from statistics import median

from PIL import Image


def _description(item):
    meta = item.get("metadata")
    style = meta.get("style") if isinstance(meta, dict) else None
    if not isinstance(style, dict):
        style = {}
    return " ".join(str(part or "") for part in (
        item.get("name"), item.get("material"), item.get("subtype"), style.get("material"), style.get("subtype"),
    )).lower()


def is_denim(item):
    text = _description(item)
    return bool(re.search(
        r"데님|청\s*(?:바지|자켓|재킷|남방|셔츠|치마|반바지|원피스)|(?:흑청|진청|중청|연청)\s*(?:와이드|팬츠|진|바지)|"
        r"(?:와이드|스키니|스트레이트|부츠컷|슬림|배기|테이퍼드|레귤러|워싱)\s*진(?:\s|$)|"
        r"(?<![a-z])(?:denim|jeans?)(?![a-z])", text,
    ))


def long_pants(item):
    return not re.search(r"반바지|숏팬츠|쇼츠|숏츠|버뮤다|크롭|칠부|7부|shorts|short pants|cropped|bermuda", _description(item))


def pose_direction(reference):
    # 포즈 사진의 바지와 밑단은 복사하지 않고 기존 포즈 순환은 유지한다.
    if reference.get("alternate"):
        return reference["pose_note"]
    stance = reference.get("pose")
    if stance == "hands in pockets":
        return ("Face the viewer. Let one thumb rest lightly at the front pocket with the other arm hanging loose. "
                "Weight on the right leg, left shoe a half step forward, feet hip-width apart, toes nearly forward.")
    if stance == "ankles crossed":
        return "Face the viewer. Rest both arms slightly behind the hips. Stagger the feet, turn the front toe out, keep the hems separate."
    return reference["pose_note"]


def denim_color(product, number):
    """투명 상품 컷에만 색상값을 쓴다. 불투명 배경을 옷 색으로 해석하지 않는다."""
    note = (f"Copy the denim in image {number}. Match the exact base color, fabric grain and placement and "
            "strength of its wash. No added bleaching, stripes, whiskers or faded streaks. ")
    with Image.open(io.BytesIO(product)) as im:
        thumb = im.convert("RGBA").resize((128, 128), Image.Resampling.BOX)
    if thumb.getchannel("A").getextrema()[0] > 0:
        return note
    data = thumb.get_flattened_data() if hasattr(thumb, "get_flattened_data") else thumb.getdata()
    pixels = sorted((p[:3] for p in data if p[3] > 240), key=sum)
    if len(pixels) < 128:
        return note

    def swatch(q):
        sample = pixels[int(len(pixels) * (q - .03)):int(len(pixels) * (q + .03))]
        return "#%02x%02x%02x" % tuple(int(median(ch)) for ch in zip(*sample))

    return (note + f"Main cloth {swatch(.50)}, brighter areas {swatch(.90)}. "
            "Keep the product exposure under studio lights. Do not print text or swatches.")
