"""개인화 스냅의 잔머리 경계에서 기존 스튜디오 색만 교체한다."""
from PIL import Image, ImageChops, ImageFilter


def refine_edges(source: Image.Image, result: Image.Image, background: Image.Image, mask: Image.Image) -> None:
    """저해상도 배경 마스크가 놓친 머리카락 사이를 원본 해상도에서 보정한다."""
    w, h = source.size
    # 89% 전신 구도에서 머리와 귀 옆 잔머리가 있는 범위. 옷과 하단은 제외한다.
    box = (0, 0, w, round(h * .185))
    src = source.crop(box)
    light = src.convert("L")
    # 배경으로 확실하게 분류한 주변 픽셀만으로 원래 조도를 추정한다.
    sure = mask.crop(box).point(lambda v: 255 if v >= 215 else 0)
    # 마스크에서 사라진 한두 픽셀 너비의 어두운 가닥도 조도 추정에서 뺀다.
    detail = ImageChops.subtract(light.filter(ImageFilter.GaussianBlur(1.2)), light)
    sure = ImageChops.darker(sure, detail.point(lambda v: 255 if v < 7 else 0))
    blur = ImageFilter.GaussianBlur(max(2, h * .017))
    coverage = sure.filter(blur)
    weighted = ImageChops.multiply(light, sure).filter(blur)
    r, g, b = src.split()
    chroma = ImageChops.subtract(ImageChops.lighter(r, ImageChops.lighter(g, b)),
                                 ImageChops.darker(r, ImageChops.darker(g, b)))
    # 피부·유색 머리와 불투명한 윤곽 안쪽에는 새 배경색이 스며들지 않게 한다.
    neutral = chroma.point(lambda v: max(0, min(255, (23 - v) * 32)))
    # 배경 한가운데와 전경 내부를 건너뛰고 양쪽이 섞인 좁은 띠만 처리한다.
    boundary = coverage.point(lambda v: max(0, min(255, (v - 10) * 8, (254 - v) * 6)))
    edge = ImageChops.multiply(neutral, boundary)
    edge = ImageChops.multiply(edge, light.point(lambda v: max(0, min(255, (v - 96) * 6))))
    region = edge.getbbox()
    if not region:
        return
    old, new = light.load(), background.load()
    near, illum, strand = coverage.load(), weighted.load(), detail.load()
    alpha, pixels = edge.load(), result.load()
    left, top, right, bottom = region
    for y in range(top, bottom):
        fade = min(1, (box[3] - y) / (.018 * h))
        for x in range(left, right):
            if not alpha[x, y]:
                continue
            paper = 255 * illum[x, y] / near[x, y]
            depth = max(0, paper - old[x, y])
            # 기존 배경의 명도차를 유지한다. 얇은 선은 살리고 완만한 회색 번짐은 줄인다.
            mix = fade * alpha[x, y] / 255 * min(1, max(0, (85 - depth) / 35))
            if mix <= 0:
                continue
            ink = max(0, depth - min(10, depth * .6, max(0, 40 - depth) * .5) + min(10, strand[x, y]))
            pixels[x, y] = tuple(round(a + mix * (b - ink - a))
                                 for a, b in zip(pixels[x, y], new[x, y]))
