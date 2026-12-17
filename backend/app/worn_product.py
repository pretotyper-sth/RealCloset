"""착장 의류는 정면으로 펼치고 착장 신발은 한 쌍으로 재구성한다."""
from .shoe_completion import catalog_prompt


def is_footwear(meta):
    return str(meta.get("category") or "").strip().lower() in {"shoes", "신발"}


def should_unfold(meta):
    return meta.get("shot") == "worn"


def light_fabric(meta):
    color = str(meta.get("color") or "").strip().lower()
    if color in ("", "neutral", "뉴트럴"):
        color = str(meta.get("name") or "").lower()
    return any(word in color for word in ("화이트", "흰", "백색", "아이보리", "크림", "white", "ivory", "cream"))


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
    elif category in ("top", "outer"):
        layout += " 양 소매를 몸판 옆에 펴고 목둘레와 소맷단이 끊기지 않게 한다. 무늬 간격과 방향, 여밈과 포켓을 유지한다."
    background = "완전히 투명한 배경 PNG" if transparent else (
        "uniform solid neutral gray #C8C8C8" if light_fabric(meta) else "uniform pure white #FFFFFF"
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
