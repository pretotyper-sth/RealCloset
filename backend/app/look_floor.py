"""전신 스냅의 밝은 스튜디오 바닥에서만 긴 그림자를 줄인다."""
from PIL import Image, ImageChops, ImageDraw, ImageFilter


def soften(source, result, background):
    w, h = source.size
    box = (0, round(h * .72), w, h)
    floor = source.crop(box)
    # 기존 중앙 보호 영역과 별개로 양쪽에서 이어지는 저대비 바닥만 찾는다.
    # 흰 신발과 밑창은 명도가 비슷해도 외곽의 국소 대비에서 진행을 막는다.
    gray = floor.convert("L").filter(ImageFilter.GaussianBlur(max(.6, w / 680)))
    radius = 2 * max(1, round(w / 480)) + 1
    low = gray.filter(ImageFilter.MinFilter(radius))
    contrast = ImageChops.subtract(gray.filter(ImageFilter.MaxFilter(radius)), low)
    r, g, b = floor.split()
    chroma = ImageChops.subtract(ImageChops.lighter(r, ImageChops.lighter(g, b)),
                                 ImageChops.darker(r, ImageChops.darker(g, b)))
    mask = ImageChops.darker(low.point(lambda x: 255 if x >= 145 else 0),
                             chroma.point(lambda x: 255 if x <= 24 else 0))
    # 어두운 음영에서는 큰 밝기 변화도 허용하되 흰 밑창 같은 급격한 경계는 남긴다.
    tolerance = low.point(lambda x: max(6, min(32, 216 - x)))
    smooth = ImageChops.subtract(contrast, tolerance).point(lambda x: 0 if x else 255)
    mask = ImageChops.darker(mask, smooth)
    for x in (0, w - 1):
        for y in (0, floor.height // 2, floor.height - 1):
            if mask.getpixel((x, y)) == 255:
                ImageDraw.floodfill(mask, (x, y), 128)
    connected = mask.point(lambda x: 255 if x == 128 else 0)
    connected = connected.filter(ImageFilter.MaxFilter(radius)).filter(ImageFilter.MinFilter(radius))
    # 밑창에 붙은 그림자를 유지하고 멀어질수록 스튜디오 색을 복원한다.
    def falloff(scale):
        return connected.filter(ImageFilter.GaussianBlur(w * scale)).point(
            lambda x: max(0, 2 * x - 255))
    amount = Image.blend(falloff(.007), falloff(.033), .34).filter(ImageFilter.GaussianBlur(w * .005))
    amount = ImageChops.darker(amount, low.point(lambda x: max(0, min(255, (x - 145) * 16))))
    amount = ImageChops.multiply(amount, contrast.point(lambda x: max(0, min(255, (35 - x) * 18))))
    amount = amount.point(lambda x: max(0, round((x - 32) * 255 / 223)))
    ramp = Image.new("L", (1, floor.height))
    ramp.putdata([round(248 * min(1, y / (.1 * h))) for y in range(floor.height)])
    amount = ImageChops.multiply(amount, ramp.resize(amount.size))
    plate = background.crop(box)
    darker = ImageChops.subtract(plate.convert("L"), result.crop(box).convert("L"))
    amount = ImageChops.multiply(amount, darker.point(lambda x: min(255, x * 48)))
    result.paste(plate, box, amount)
