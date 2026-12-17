"""상품 추출용 위치 표시. AI 결과는 마스크로만 쓰고 RGB는 입력에서 가져온다."""
import io

from PIL import Image, ImageChops, ImageFilter


def _signal(image, magenta):
    r, g, b = image.convert("RGB").split()
    if magenta:
        return ImageChops.subtract(ImageChops.darker(r, b), g)
    return ImageChops.subtract(g, ImageChops.lighter(r, b))


def marker(image):
    """원래 옷이 초록색이면 반대색으로 표시한다."""
    sample = image.resize((128, 128))
    return sum(_signal(sample, False).histogram()[40:]) > sum(_signal(sample, True).histogram()[40:]) + 8


def prompt(name, hint, others, magenta, *, footwear=False):
    key = "magenta" if magenta else "green"
    color = "magenta (#FF00FF)" if magenta else "green (#00FF00)"
    target = f"{name} (selection: {hint})" if hint else name
    if footwear:
        return (
            f"Mark only the visible footwear ({target}) in solid chroma key {color}. "
            "Trace each visible shoe in its exact original position, including toe, upper, "
            "straps, laces, heel and sole where visible. Leave all other pixels unchanged. "
            "Exclude trouser hems, socks, skin, shadows, floor and gaps between shoes. "
            "Keep the same crop, angle and number of shoes. Never redraw, move, complete "
            "occluded areas or add a matching shoe."
            + (f" Exclude {', '.join(others)}." if others else "")
        )
    return (
        f"Recolor ONLY the {target} solid chroma key {color}. "
        "Cover every visible part of this item including buttons, seams and pockets "
        f"in bright fluorescent pure {key} paint. "
        "Keep the original photograph exactly as it is everywhere else. "
        "Keep the original crop, position, silhouette, wrinkles and outline. "
        f"No {key} on skin, other clothing, shadows or background. "
        "Do not reposition, restyle, straighten or reconstruct the garment."
        + (f" Exclude {', '.join(others)}." if others else "")
    )


def prepare(source, use_flux):
    """원본 비율을 보존한 채 제공자별 캔버스에 놓고, 원본 영역도 함께 반환한다."""
    w, h = source.size
    if use_flux:
        width, height = (max(512, (d + 31) // 32 * 32) for d in (w, h))
    elif w > 1.2 * h:
        width, height = 1536, 1024
    elif h > 1.2 * w:
        width, height = 1024, 1536
    else:
        width = height = 1024
    work = source.copy()
    work.thumbnail((width, height), Image.Resampling.LANCZOS)
    x, y = (width - work.width) // 2, (height - work.height) // 2
    canvas = Image.new("RGB", (width, height), "white")
    canvas.paste(work, (x, y), work.getchannel("A"))
    buf = io.BytesIO()
    canvas.save(buf, format="PNG")
    return buf.getvalue(), canvas.size, (x, y, x + work.width, y + work.height)


def _trim_spill(source, mask):
    """표식이 손·바닥으로 번졌을 때, 단색 원단의 가장자리만 원본에 맞춘다."""
    bounds = mask.getbbox()
    if not bounds or min(bounds[2] - bounds[0], bounds[3] - bounds[1]) < 40:
        return mask
    inner = mask.filter(ImageFilter.MinFilter(15))
    rgb = source.convert("RGB")
    # 안쪽 원단이 균일하지 않으면 체크·스티치일 수 있으므로 그대로 둔다.
    low = rgb.filter(ImageFilter.MinFilter(3))
    high = rgb.filter(ImageFilter.MaxFilter(3))
    near = mask.filter(ImageFilter.MinFilter(3))
    px, core, out = rgb.load(), inner.load(), near.load()
    band = ImageChops.subtract(near, inner).tobytes()
    w, h = mask.size
    samples = ((9, 0), (-9, 0), (0, 9), (0, -9), (7, 7), (-7, 7), (7, -7), (-7, -7))
    for i, edge in enumerate(band):
        if not edge:
            continue
        x, y = i % w, i // w
        points = [
            (x + dx, y + dy) for dx, dy in samples
            if 0 <= x + dx < w and 0 <= y + dy < h and core[x + dx, y + dy]
        ]
        if len(points) < 2:
            continue
        low_rgb = [low.getpixel(p) for p in points]
        high_rgb = [high.getpixel(p) for p in points]
        for channel, value in enumerate(px[x, y]):
            lo = min(c[channel] for c in low_rgb)
            hi = max(c[channel] for c in high_rgb)
            if hi - lo < 24 and (value < lo - 44 or value > hi + 44):
                out[x, y] = 0
                break
    # 원단과 분리된 손끝과 옅은 그림자 조각을 걷는다.
    clean = near.filter(ImageFilter.MinFilter(7)).filter(ImageFilter.MaxFilter(7))
    return clean.filter(ImageFilter.MedianFilter(5))


def _shoe_edges(source, mask):
    """가느다란 밑창은 침식하지 않고, 원본에서 확인되는 바닥 경계까지만 남긴다."""
    clean = mask.filter(ImageFilter.MedianFilter(3))
    bounds = clean.getbbox()
    if not bounds:
        return clean
    left, top, right, bottom = bounds
    alpha = clean.load()
    gray = source.convert("L").load()
    for x in range(left, right):
        y = next((j for j in range(bottom - 1, top - 1, -1) if alpha[x, j]), None)
        if y is None or y + 9 >= source.height:
            continue
        # 마스크 바로 밑에 같은 방향의 명도 차가 이어질 때만 5px 이내에서 보정한다.
        floor = gray[x, y + 9]
        contrast = gray[x, y + 1] - floor
        if abs(contrast) < 65 or abs(gray[x, y + 8] - floor) > 15:
            continue
        for j in range(y + 1, y + 6):
            fraction = (gray[x, j] - floor) / contrast
            if fraction < 0.45:
                break
            alpha[x, j] = min(255, round(255 * fraction))
    return clean.filter(ImageFilter.MedianFilter(3))


def extract(source, marked, magenta, *, footwear=False):
    """좌표가 일치한 표식만 원본의 투명도로 옮긴다."""
    if source.size != marked.size:
        raise ValueError("Unexpected mask dimensions")
    out = source.convert("RGBA")
    reference = Image.new("RGB", source.size, "white")
    reference.paste(out, mask=out.getchannel("A"))
    signal = _signal(marked, magenta)
    change = ImageChops.subtract(signal, _signal(reference, magenta))
    mask = change.point(lambda v: 255 if v >= 36 else 0)
    mask = mask.filter(ImageFilter.MedianFilter(3))
    if not footwear:
        mask = mask.filter(ImageFilter.MaxFilter(7)).filter(ImageFilter.MinFilter(7))
    area = mask.histogram()[255]
    if not 0.002 <= area / (source.width * source.height) <= 0.94:
        raise ValueError("Missing or oversized product marker")
    outside = ImageChops.invert(mask.filter(ImageFilter.MaxFilter(9)))
    diff = ImageChops.difference(reference, marked.convert("RGB")).convert("L")
    changed = sum(diff.histogram(mask=outside)[48:])
    if changed > 0.08 * outside.histogram()[255]:
        raise ValueError("Source framing changed")
    edges = _shoe_edges(reference, mask) if footwear else _trim_spill(reference, mask)
    alpha = edges.filter(ImageFilter.GaussianBlur(0.7))
    out.putalpha(ImageChops.darker(alpha, out.getchannel("A")))
    if sum(out.getchannel("A").histogram()[128:]) < area * 0.55:
        raise ValueError("Incomplete product mask")
    buf = io.BytesIO()
    out.save(buf, format="PNG")
    return buf.getvalue()
