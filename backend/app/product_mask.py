"""상품 추출용 위치 표시. AI 결과는 마스크로만 쓰고 RGB는 입력에서 가져온다."""
import io
from statistics import median

from PIL import Image, ImageChops, ImageDraw, ImageFilter, ImageOps


def match_shirt_color(cut, source):
    """무지 셔츠의 원단 중간색만 맞춘다. 조명색은 좌우 배경이 일치할 때만 추정한다."""
    with Image.open(io.BytesIO(cut)) as im:
        shirt = im.convert("RGBA")
    with Image.open(io.BytesIO(source)) as im:
        scene = im.convert("RGB").resize((120, 120), Image.Resampling.BOX)

    def center(colors):
        return tuple(round(median(c)) for c in zip(*colors))

    def pixels(img):
        return img.get_flattened_data() if hasattr(img, "get_flattened_data") else img.getdata()

    thumb = shirt.resize((120, 120), Image.Resampling.BOX)
    cloth = [p[:3] for p in pixels(thumb.crop((30, 25, 90, 93))) if p[3] > 240]
    if len(cloth) < 900:
        return cut
    anchor = center(cloth)
    # Neutral shirts, busy prints and strongly different source colors are ambiguous.
    if max(anchor) - min(anchor) < 14 or min(anchor) < 45:
        return cut
    def similar(p):
        d = [a - b for a, b in zip(p, anchor)]
        return max(d) - min(d) < 15 and max(map(abs, d)) < 52
    samples = [p for p in pixels(scene.crop((15, 14, 105, 77))) if similar(p)]
    if len(samples) < 160 or sum(map(similar, cloth)) < .75 * len(cloth):
        return cut
    target = center(samples)
    sides = [center(pixels(scene.crop((x, 25, x + 10, 60)))) for x in (3, 107)]
    tint = [tuple(c - s[1] for c in s) for s in sides]
    if (all(min(s) > 135 and max(s) - min(s) <= 28 for s in sides)
            and max(abs(a - b) for a, b in zip(*tint)) <= 6):
        target = tuple(t - round((a + b) / 2) for t, a, b in zip(target, *tint))
    # Studio lighting is usually brighter than a worn snapshot. Retain a
    # fraction of the generated exposure without pulling the hue back.
    light = round((sum(anchor) - sum(target)) / 9)
    shift = [max(-20, min(20, a - b + light)) for a, b in zip(target, anchor)]
    # Only translate nearby fabric colors. Keep white buttons and edge alpha intact.
    rgb = shirt.convert("RGB")
    diff = ImageChops.difference(rgb, Image.new("RGB", rgb.size, anchor))
    r, g, b = diff.split()
    mask = ImageChops.lighter(r, ImageChops.lighter(g, b)).point(lambda v: min(255, max(0, (56 - v) * 9)))
    shifted = Image.merge("RGB", [c.point(lambda v: v + delta) for c, delta in zip(rgb.split(), shift)])
    result = Image.composite(shifted, rgb, mask)
    result.putalpha(shirt.getchannel("A"))
    buf = io.BytesIO()
    result.save(buf, format="PNG")
    return buf.getvalue()


def dark_frames_on_white(image):
    """얇은 테·코받침의 농도를 알파로 옮긴다. 렌즈 안의 흰 배경은 투명하게 둔다."""
    img = image.convert("RGBA")
    # Preserve faint contact shadows near the rims without retaining JPEG noise
    # across the rest of the white plate. Use a continuous alpha ramp.
    density = ImageChops.invert(img.convert("L"))
    support = density.point(lambda v: 255 if v >= 45 else 0).filter(
        ImageFilter.GaussianBlur(max(2, img.width / 48))).load()
    pixels = img.load()
    for y in range(img.height):
        for x in range(img.width):
            r, g, b, _ = pixels[x, y]
            ink = 255 - min(r, g, b)
            if ink <= 4:
                pixels[x, y] = (0, 0, 0, 0)
            elif ink <= 30:
                soft = min(1, support[x, y] / 8 + max(0, ink - 20) / 10)
                pixels[x, y] = (0, 0, 0, round((ink - 4) * soft * 30 / 26))
            elif ink < 130:
                a = max(ink, round(255 * (ink - 20) / 110))
                # 흰 판에서 이미 섞인 경계색이 새 배경에서 흰 테가 되지 않도록 복원한다.
                pixels[x, y] = tuple(max(0, 255 - round((255 - v) * 255 / a)) for v in (r, g, b)) + (a,)
    if not 0.012 <= sum(img.getchannel("A").histogram()[128:]) / (img.width * img.height) <= 0.55:
        raise ValueError("Invalid eyewear silhouette")
    output = io.BytesIO()
    img.save(output, format="PNG")
    return output.getvalue()


def protect_light_sole(rgb, difference, tol):
    """회색 판과 명도가 비슷해진 흰 밑창을 국소 명암 경계 안쪽까지만 보존한다."""
    gray = rgb.convert("L").filter(ImageFilter.GaussianBlur(0.75))
    jump = ImageChops.subtract(gray.filter(ImageFilter.MaxFilter(5)), gray.filter(ImageFilter.MinFilter(5)))
    edge = jump.point(lambda v: 255 if v > 19 else 0)
    core = difference.point(lambda v: 255 if v > tol + 10 else 0)
    wall = ImageChops.lighter(edge, core).filter(ImageFilter.MaxFilter(5))
    exterior = ImageOps.expand(wall, 1)
    ImageDraw.floodfill(exterior, (0, 0), 128)
    area = exterior.crop((1, 1, rgb.width + 1, rgb.height + 1))
    area = area.point(lambda v: 0 if v == 128 else 255).filter(ImageFilter.MinFilter(9))
    # 접지 그림자의 바깥 경계도 급격히 변한다. 어두운 바닥을 밑창에 합치지 않는다.
    area = ImageChops.darker(area, gray.point(lambda v: 255 if v > 122 else 0))
    if not core.getbbox() or sum(area.histogram()[128:]) > 1.25 * sum(core.histogram()[128:]):
        return difference
    return ImageChops.lighter(difference, area)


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


def _restore_details(alpha, original, garment, single):
    """원본의 투명 경계와 일치하는 단독 상품, 옷 안쪽의 작은 미표시 영역을 보존한다."""
    if single and original.getextrema() == (0, 255):
        # 다른 상품까지 되살리지 않도록 원본 실루엣의 사방과 면적을 모두 대조한다.
        src = original.point(lambda v: 255 if v >= 128 else 0)
        match = ImageChops.darker(src, alpha).point(lambda v: 255 if v >= 128 else 0)
        box, hit = src.getbbox(), match.getbbox()
        if (box and hit and max(abs(a - b) for a, b in zip(box, hit)) <= 3
                and match.histogram()[255] >= 0.75 * src.histogram()[255]):
            return original
    if garment:
        # 바깥 배경과 연결되지 않은 라벨·단추만 복원한다. 소매 사이처럼 큰 빈칸은 유지한다.
        filled = ImageOps.expand(alpha.point(lambda v: 255 if v >= 128 else 0), 1)
        ImageDraw.floodfill(filled, (0, 0), 128)
        holes = filled.crop((1, 1, alpha.width + 1, alpha.height + 1)).point(lambda v: 255 if v == 0 else 0)
        if holes.histogram()[255] <= 0.015 * sum(alpha.histogram()[128:]):
            alpha = ImageChops.lighter(alpha, holes)
    return ImageChops.darker(alpha, original)


def extract(source, marked, magenta, *, footwear=False, garment=False, single=False):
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
    out.putalpha(_restore_details(alpha, out.getchannel("A"), garment, single))
    if sum(out.getchannel("A").histogram()[128:]) < area * 0.55:
        raise ValueError("Incomplete product mask")
    buf = io.BytesIO()
    out.save(buf, format="PNG")
    return buf.getvalue()


def refine_dark_edges(source, plate, cut):
    """흰 배경의 어두운 단독 상품에서 외곽 혼합 픽셀만 원본 밝기로 복원한다."""
    alpha = cut.getchannel("A")
    solid = alpha.point(lambda a: 255 if a >= 128 else 0)
    inner = solid.filter(ImageFilter.MinFilter(5))
    rim = ImageChops.subtract(solid.filter(ImageFilter.MaxFilter(5)), inner)
    # 흰 밑창, 밝은 갑피, 얇은 끈만 보이는 불확실한 윤곽은 기존 처리를 유지한다.
    sample = ImageChops.subtract(inner, inner.filter(ImageFilter.MinFilter(3)))
    hist = source.convert("L").histogram(sample)
    if not sum(hist) or sum(hist[120:]) > sum(hist) * .01:
        return
    # 확실한 안쪽 원단의 가중 평균으로 JPEG 잡음과 기존 흰 판의 색 번짐을 차단한다.
    blur = ImageFilter.GaussianBlur(2)
    weight = inner.filter(blur).load()
    colors = [ImageChops.multiply(channel, inner).filter(blur).load() for channel in source.split()]
    src, bg, out = source.load(), plate.load(), cut.load()
    matte = alpha.copy()
    coverage = matte.load()
    w = cut.width
    for i, value in enumerate(rim.tobytes()):
        if not value:
            continue
        x, y = i % w, i // w
        n = weight[x, y]
        if n < 6 or min(bg[x, y]) < 225:
            continue
        ink = tuple(min(255, round(channel[x, y] * 255 / n)) for channel in colors)
        if max(ink) > 140:
            continue
        # 흰 판과 원단 사이 혼합비를 구한다. 불투명한 내부 무늬는 원본 그대로 둔다.
        contrast = sum(bg[x, y]) - sum(ink)
        ratio = (sum(bg[x, y]) - sum(src[x, y])) / contrast
        coverage[x, y] = max(0, min(255, round((ratio - .045) * 255 / .91)))
        if ratio < .96:
            out[x, y] = (*ink, coverage[x, y])
    # 확대 시 바깥쪽에 과장되는 1픽셀 계단만 줄인다.
    cut.putalpha(Image.composite(matte.filter(ImageFilter.GaussianBlur(.52)), alpha, rim))
