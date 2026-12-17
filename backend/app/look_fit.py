"""AI 착장용 의류 판별과 상품 색상 지시. 착장 생성 시에만 사용한다."""
import io
import re
from statistics import median

from PIL import Image


# 기본 모델과 개인화 모두 같은 구도, 조명, 상품 기준으로 촬영한다.
SNAP_FILL = 0.89
SNAP_FRAME = f"""Full-length portrait, centered head to toe. The whole figure fills {SNAP_FILL:.0%} of the height.
Leave a little breathing room above the hair and below both soles, almost equal on both ends.
Level mid-torso camera, natural portrait-lens perspective. Keep natural head size, leg length and shoulder width."""

PROFILE_FACE = """Image 1 is facial-identity evidence only. Reproduce this specific adult's facial proportions,
eye shape, eyelids, brows, nose bridge, lip contour, jawline, hairline, part and individual fringe strands.
Keep eyes level and the gaze towards the lens. Replace all clothing in the portrait.
Images 2 onward are exclusively product references. Use the written pose direction for the body."""

PERSONAL_STUDIO = """Use a bright evenly lit near-white neutral grey photographic paper backdrop, pale grey floor,
smooth from edge to edge. No brown tint, plaster, mottling, corner vignette or spotlight. Keep foot contact shadows local."""

A_LINE_FIT = """The skirt must have the A-line silhouette in the skirt product photo. A fitted waistband releases into
a broad, gently flared trapezoid. Side seams slope steadily outward from high hip to hem. The hem is visibly wider
than the hips, with clear space around both knees. Keep the original length, seam lines and fabric stiffness.
Do not taper the skirt into a pencil cut or invent pleats. Keep the hands and bag clear of the side seams."""

_STUDIO_LIGHT = """Use a seamless, very light warm-neutral grey paper sweep merging into a matte floor. Broad diffused light
from the front with equal soft fill on both sides. Only a small contact shadow directly touching each outsole.
Clear evenly lit floor to the left and right of the shoes. No projected side shadow, floor stains or reflections.
Neutral white balance on fabrics. Accurate dark tones, fine knit, stitching and natural creases in sharp focus.
Fine photographic grain, quiet contrast. No haze, halo, backdrop seam or set props."""

SNAP_LIGHT = _STUDIO_LIGHT + " Clean unretouched skin."

PERSONAL_LIGHT = _STUDIO_LIGHT + " " + (
    "Flattering soft fill, gently even skin tone and soften under-eye shadows, retaining real pores, "
    "smile lines, age and facial structure. A fresh, rested expression. A relaxed upright posture with open shoulders, "
    "an easy neckline and well-fitted clothing following the real body contours. No beauty filter or reshaping."
)


SNAP_HANDS = """Keep hands apart on opposite sides of the body.
No clasped or overlapping hands, folded arms, cuff adjustments or reaching across the torso."""

SNAP_EXPRESSION = """Quiet, confident expression, a candid pause between movements. Keep the entire outfit readable."""

TROUSER_FIT = """Stand tall without stretching. Leave space between the shoes. Respect the product cut from waist to hem,
including its original leg opening. Fit the waistband at its natural rise. Let each leg hang in a clean
line from the hip, with a single soft break where the hem meets the shoe. Avoid extra volume around
the thighs, sagging at the seat, stacked creases or bunching over the shoes. Style the top neatly
at its original length, without hiding the trouser line in excess fabric."""

PRODUCT_DETAILS = """Match each product photograph exactly, including the collar,
placket, pocket shape, buttons, weave, color, garment length, trouser rise, leg width and hem.
Show both shoes clearly under natural hems. Copy the toe shape, upper construction, straps,
stitching, tread and sole thickness from the footwear photo. Keep the same heel height and
profile. No invented hardware, laces, platform soles or layers. Keep the studio totally blank,
without text, numbers, measurement marks, borders or graphics."""


def _description(item):
    meta = item.get("metadata")
    style = meta.get("style") if isinstance(meta, dict) else None
    if not isinstance(style, dict):
        style = {}
    return " ".join(str(part or "") for part in (
        item.get("name"), item.get("material"), item.get("subtype"), style.get("material"), style.get("subtype"),
    )).lower()


def is_a_line(item):
    return bool(re.search(r"(?<![a-z])a[ -]?(?:라인|line(?![a-z]))|에이\s*라인", _description(item)))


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
