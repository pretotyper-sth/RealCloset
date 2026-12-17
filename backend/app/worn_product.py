"""착장 의류는 정면으로 펼치고 착장 신발은 한 쌍으로 재구성한다."""
from .shoe_completion import catalog_prompt

_ACCESSORY_LAYOUTS = {
    "bag": "가방을 바로 세워 몸통과 손잡이, 어깨끈 전체가 보이게 한다. 끈의 연결점과 금속 장식, 잠금장치를 유지한다.",
    "hat": "모자의 크라운과 챙을 입체적으로 살려 살짝 위에서 비스듬히 본 상품 사진. 패널과 자수 위치를 유지한다.",
    "misc": "소품만 단독 상품 사진으로 만든다. 얇은 테와 고리, 여밈, 투명한 부분과 본래 뚫린 공간을 그대로 유지한다.",
}


def is_footwear(meta):
    return str(meta.get("category") or "").strip().lower() in {"shoes", "신발"}


def should_unfold(meta):
    return meta.get("shot") == "worn"


def is_eyewear(meta):
    name = str(meta.get("name") or "").lower()
    return meta.get("category") in ("misc", "소품") and any(
        token in name for token in ("안경", "선글라스", "glasses", "eyewear")
    )


def light_fabric(meta):
    color = str(meta.get("color") or "").strip().lower()
    if color in ("", "neutral", "뉴트럴"):
        color = str(meta.get("name") or "").lower()
    return any(word in color for word in ("화이트", "흰", "백색", "아이보리", "크림", "white", "ivory", "cream"))


def slit_dress(meta):
    desc = f"{meta.get('name') or ''} {meta.get('extract_hint') or ''}".lower()
    return meta.get("category") in ("dress", "원피스") and any(
        word in desc for word in ("슬릿", "트임", "slit")
    )


def solid_shirt(meta):
    return should_unfold(meta) and is_plain_shirt(meta)


def is_plain_shirt(meta):
    name = str(meta.get("name") or "").lower().replace(" ", "")
    style = meta.get("style")
    shirt = (meta.get("category") in ("top", "상의") and isinstance(style, dict)
             and style.get("pattern") == "solid" and ("셔츠" in name or "shirt" in name)
             and not any(x in name for x in ("티셔츠", "맨투맨", "스웨트", "폴로", "t-shirt", "tshirt", "sweatshirt", "polo")))
    return shirt


def prompt(meta, *, transparent=False):
    """기존 OpenAI 정면 상품컷 지시를 두 공급자에서 공통으로 사용한다."""
    name = str(meta.get("name") or "패션 아이템")
    category = meta.get("category")
    hint = str(meta.get("extract_hint") or "").strip()[:500]
    others = [str(o).strip() for o in (meta.get("other_items") or []) if str(o).strip()][:6]
    if not should_unfold(meta):
        raise ValueError("Product must be extracted from the source image")
    if is_footwear(meta):
        return catalog_prompt(meta, light=light_fabric(meta), transparent=transparent)
    layout = "사람이 입고 있거나 측면·사선이어도 옷을 정면에서 평평하게 펼쳐 놓은 상품컷. 몸을 따라 휘어진 주름만 펴고 옷 자체의 입체감은 살린다."
    if category == "bottom":
        layout += " 양쪽 바짓단을 같은 높이로 맞추고 두 다리를 좁은 간격으로 평행하게 편다. 통과 밑단 폭, 허벅지 워싱의 위치와 농도를 유지한다."
    elif category == "skirt":
        layout += " 허리선부터 밑단까지 원래 폭을 유지하고 손에 가린 옆선을 자연스럽게 잇는다."
    elif category == "dress":
        layout += " 어깨부터 밑단까지 한 벌로 연결한다. 허리 절개선, 트임의 방향과 길이, 주름의 시작점을 유지한다."
        if slit_dress(meta):
            layout += (
                " 특히 사진에 보이는 슬릿은 앞판 두 자락 사이의 열린 틈이다."
                " 원본과 같은 쪽, 같은 높이에서 시작하여 밑단까지 두 자락을 살짝 벌려 트임이 잘 보이게 한다."
                " 다리만 제거하고 틈을 봉제선이나 주름으로 대체하지 않는다."
            )
            if not transparent:
                layout += (
                    " Keep the high slit visibly OPEN. The same white studio background must show through"
                    " a narrow triangular gap between the two skirt panels from the hem up to the slit opening."
                    " Preserve the original side and the exact height of the slit. Keep any ruching intact."
                )
    elif category in ("top", "outer"):
        layout += " 양 소매를 몸판 옆에 펴고 목둘레와 소맷단이 끊기지 않게 한다. 무늬 간격과 방향, 여밈과 포켓을 유지한다."
        style = meta.get("style")
        if isinstance(style, dict) and style.get("pattern") == "solid":
            layout += (
                " 이 상품은 무지다. 밝기 차이와 접힌 자국을 원단 무늬로 옮기지 않는다."
                " 좌우 가슴과 소매는 같은 단색 원단으로 이어지며 가로줄, 체크, 색띠, 절개선을 추가하지 않는다."
                " 원단의 고운 조직과 실제 포켓·단추·봉제선은 살린다."
            )
    background = "완전히 투명한 배경 PNG" if transparent else (
        "uniform solid neutral gray #C8C8C8" if light_fabric(meta) else "uniform pure white #FFFFFF"
    )
    if category in _ACCESSORY_LAYOUTS:
        return (
            f"이 착장 사진에서 {name}만 분리해 쇼핑몰 상품컷으로 만든다. {_ACCESSORY_LAYOUTS[category]} "
            "색과 재질, 실루엣, 실제 보이는 로고와 글자는 유지하고 가린 부분만 자연스럽게 잇는다. "
            "인물, 신체, 의류나 다른 상품을 남기지 않는다. 새 글자나 장식을 만들지 않는다. "
            f"상품 전체를 중앙에 크게 배치하고 사방에 여백을 남긴다. 그림자 없는 {background} 배경."
            + (f" 대상 선택 지시: {hint}" if hint else "")
        )
    text = f"""이 사진에 있는 {name}만 정면에서 본 쇼핑몰 상품컷으로 만들어줘.
- {layout}
- 사람·마네킹·손·다리·함께 착용한 다른 아이템은 모두 제거한다.
- 원단 색상·워싱·패턴, 실루엣과 핏, 기장 비율은 사진과 같게 유지한다. 색을 보정하거나 새 디자인으로 바꾸지 않는다.
- 보이는 디테일은 그대로 옮긴다. 포켓 위치·개수, 단추·지퍼, 스티치 색, 밑단과 로고·글자를 바꾸지 않는다.
- 가려진 부분만 인접한 봉제선·원단 무늬와 반대편의 보이는 형태를 따라 자연스럽게 잇는다. 없는 디테일이나 라벨을 새로 만들지 않는다.
- 데님 워싱, 니트 조직, 코듀로이 골 등 실제 원단 질감을 매끈하게 뭉개지 않는다.
- 배경은 {background}. 그림자와 소품 없이 아이템 전체가 잘리지 않게 사방에 여백을 두고 중앙 배치한다."""
    if hint:
        text += f"\n- 추출할 아이템에 대한 사용자 지시를 우선한다. {hint}"
    if others:
        text += f"\n- 사진에 함께 보이는 {', '.join(others)}은 추출 대상에서 제외한다."
    if meta.get("has_text_logo") and meta.get("logo_text"):
        text += f"\n- 원본에 보이는 글자의 철자·위치·간격을 유지한다. {str(meta['logo_text'])[:80]}"
    return text
