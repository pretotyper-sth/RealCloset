"""착장 속 신발의 특징을 살려 한 쌍의 쇼핑몰 상품 사진을 요청한다."""

import re

_SHOE_HINT = re.compile(
    r"신발|운동화|구두|로퍼|스니커|샌들|슬리퍼|쪼리|부츠|워커|슈즈|단화|플립플랍|"
    r"\b(?:shoes?|sneakers?|boots?|loafers?|sandals?|footwear)\b", re.I
)
DUAL_VIEW_INSTRUCTIONS = """
두 이미지는 같은 사진이다. 첫 장 전체에서 대상과 촬영 형태를 판단한다. 두 번째는 하단 확대다.
확대에 다른 물체만 있거나 잘렸다면 첫 장을 따른다. 두 장을 다른 상품으로 세지 않는다.
신발이 대상일 때 양발에서 각각 보이는 단서를 합친다. 바짓단과 신발 윗선을 구분한다.
착장 신발의 front_ok는 두 장에서 앞코·밑창·갑피의 형태와 주된 색상을 파악할 수 있으면 true다.
발목이나 일부가 바지에 가려진 것만으로 거절하지 않는다. 앞코 일부만 보여 종류와 형태를 판단하기 어렵다면 false다.
style.subtype에 가장 근거 있는 종류를 적는다. 끈이나 발등 띠는 실제로 보이는 형태로 구분한다.
style.details에는 착장 신발을 재현할 특징을 최대 3개로 압축한다. 옆면의 작은 배색·선의 색과 방향,
앞코와 발등 여밈, 소재와 밑창을 살핀다. 선은 구분할 수 있는 만큼 개수도 적는다.
가려진 목 높이는 가림으로 표시한다. 브랜드나 보이지 않는 무늬를 단정하지 않는다.
"""


def footwear_detail(image, hint):
    """신발을 요청한 세로 사진에서만 같은 요청에 보조 이미지를 보낸다."""
    w, h = image.size
    if not _SHOE_HINT.search(hint) or h <= w:
        return None
    return image.crop((w // 6, round(h * 0.72), w - w // 6, h))


def catalog_prompt(meta, *, light, transparent=False):
    name = str(meta.get("name") or "shoes")
    attrs = meta.get("style")
    attrs = attrs if isinstance(attrs, dict) else {}
    style = str(attrs.get("subtype") or "")[:60]
    details = attrs.get("details")
    features = ", ".join(str(x)[:24] for x in details[:3]) if isinstance(details, list) else ""
    kind = f"{name} {style}".lower()
    hidden_collar = re.search(r"(?:발목|목 높이|신발목|목 부분|입구)[^,]{0,10}가[려림리]", features)
    # 가려진 목 높이와 충돌할 수 있는 세부 분류보다 사진에서 확인한 여밈과 소재를 우선한다.
    uncertain_height = hidden_collar and any(k in kind for k in ("레이스업", "lace-up", "더비", "derby"))
    angle = "an elevated three-quarter view, both toes pointing diagonally toward the lower right"
    suede = "스웨이드" in kind or "suede" in kind
    if not suede and any(k in kind for k in ("페니", "penny")) and ("로퍼" in kind or "loafer" in kind):
        angle = "a high oblique view from above, looking down into both shoe openings, toes facing the lower right and heels at upper left"
        cues = ("Classic penny loafers. Keep the rounded toe box, moccasin apron seam, broad flat penny strap with a short slot, "
                "and low stacked heel. Retain the visible leather creases and subtle patina. "
                "Avoid elongated pointed toes, orange lining, decorative stitching, buckles or laces.")
        if "다크 브라운" in kind or "dark brown" in kind or "진브라운" in kind:
            cues += (" Very dark espresso leather, almost black in the shadows, with dark tonal lining. "
                     "Compact silhouette with a broad short rounded toe, black sole edge and a traditional notched penny keeper. "
                     "Very soft satin sheen, no bright reflections or warm tan leather.")
    elif suede and any(k in kind for k in ("처카", "데저트 부츠", "chukka", "desert boot")):
        angle = "a low three-quarter side view, with toes facing left and slightly toward the camera, heels at the right"
        cues = ("Minimal low-top desert chukkas, ending just under the ankle bone. Unstructured suede, plain rounded toes, "
                "short two-eyelet fastening with soft tied laces, clean unbroken side panels, thin flat natural crepe soles. "
                "No tall boot shafts, long lace rows or heavy heels.")
    else:
        cues = ("Follow the actual closure, lacing, eyelet count and shaft height visible in the input. "
                "Keep open areas on sandals. Do not add new details.")
    if features:
        cues += f" Observed footwear features: {features}. Retain these construction details on both shoes."
    stripes = re.search(r"(\d+)\s*(?:선|줄|개의?\s*스트라이프)", features)
    if stripes and any(k in features for k in ("측면", "사이드", "옆면")):
        angle = "a side-dominant three-quarter view showing the full outer side of the nearer shoe"
        cues += (f" Keep exactly {stripes.group(1)} parallel side stripes on each outer quarter panel. "
                 "Match the contrast on the side trim. Preserve the original stripe angle.")
    if uncertain_height:
        style = ""
        angle = "a low three-quarter side view showing the collar and profile of the sole"
        cues += (" The upper edge is hidden by trousers. Continue the visible lacing panels smoothly to a modest "
                 "ankle opening near the ankle bone. Keep the fastening compact. Avoid a deep cutout or a tall shaft.")
    bg = "transparent PNG" if transparent else ("solid neutral gray #C8C8C8" if light else "pure white #FFFFFF")
    logo = str(meta.get("logo_text") or "")[:80] if meta.get("has_text_logo") else ""
    lettering = "added lettering" if logo else "lettering"
    text = f"""Use the shoes in the outfit photograph as the design reference for a new, high resolution online store product photograph. Product: {name} {style}.
Show one complete left and right pair. Arrange both empty shoes neatly side by side, parallel and slightly staggered. Photograph from {angle}. Both heels and toes are fully in frame. Center the pair with clear margins on every side.
Match the original color under neutral lighting. Preserve toe width, seams, upper material, surface texture, thickness of the outsole and heel shape. {cues}
Use the same wrapped soft light across both shoes. Fine realistic material grain, natural folds and controlled highlights. No feet, socks, people, trousers, props, {lettering} or watermark. Isolated on seamless flat {bg} with no cast shadow."""
    if logo:
        text += f"\nKeep the existing logo in its original position: {logo}"
    if meta.get("extract_hint"):
        text += f"\nFootwear selection: {str(meta['extract_hint'])[:500]}"
    return text
