"""어두운 상품컷 누끼가 판색 JPEG 링잉을 흰 테두리로 남기지 않아야 한다."""

import ast
import io
import unittest
from collections import deque
from pathlib import Path

from PIL import Image, ImageChops, ImageDraw, ImageFilter


MAIN_PATH = Path(__file__).parents[1].joinpath("app/main.py")
FIXTURE = Path(__file__).parent.joinpath("fixtures/studio-dark-polo.png")
FNS = (
    "_border_bg_stats",
    "_estimate_plate",
    "_is_plate_fringe",
    "_fill_enclosed_bg",
    "_absorb_plate_fringe",
    "_repair_rim_colors",
    "_studio_cutout_from_image",
)
CONSTS = ("_RIM_DEPTH", "_FRINGE_MAX_STEPS")


def load():
    tree = ast.parse(MAIN_PATH.read_text())
    body = []
    for n in tree.body:
        if isinstance(n, ast.FunctionDef) and n.name in FNS:
            body.append(n)
        elif isinstance(n, ast.Assign) and getattr(n.targets[0], "id", "") in CONSTS:
            body.append(n)
        elif isinstance(n, ast.AnnAssign) and getattr(n.target, "id", "") in CONSTS:
            body.append(n)
    ns = {
        "Image": Image,
        "ImageChops": ImageChops,
        "ImageFilter": ImageFilter,
        "deque": deque,
        "io": io,
        "Any": object,
    }
    exec(compile(ast.Module(body=body, type_ignores=[]), "<studio>", "exec"), ns)
    return ns


def light_near_transparent(im: Image.Image, luma_cut: float = 140, reach: int = 4) -> int:
    """실루엣 근처(투명 픽셀 reach px 안)에 남은 밝은 불투명 픽셀 수."""
    im = im.convert("RGBA")
    w, h = im.size
    px = im.load()
    n = 0
    for y in range(h):
        for x in range(w):
            r, g, b, a = px[x, y]
            if a < 128 or (r + g + b) / 3 <= luma_cut:
                continue
            hit = False
            for dy in range(-reach, reach + 1):
                for dx in range(-reach, reach + 1):
                    xx, yy = x + dx, y + dy
                    if 0 <= xx < w and 0 <= yy < h and px[xx, yy][3] < 40:
                        hit = True
                        break
                if hit:
                    break
            if hit:
                n += 1
    return n


def dark_on_plate_with_ringing() -> Image.Image:
    """어두운 옷 + 밝은 판 + 블러 혼합대 + 소매 틈 + 흰 라벨."""
    plate = (229, 230, 225)
    fabric = (37, 38, 43)
    im = Image.new("RGB", (360, 440), plate)
    d = ImageDraw.Draw(im)
    d.rounded_rectangle([50, 36, 310, 404], 18, fill=fabric)
    d.ellipse([248, 130, 308, 210], fill=plate)  # 소매-몸판 사이 판
    mixed = Image.blend(im, im.filter(ImageFilter.GaussianBlur(1.8)), 0.9)
    d2 = ImageDraw.Draw(mixed)
    d2.rectangle([150, 52, 210, 76], fill=(252, 252, 250))
    return mixed.convert("RGBA")


class StudioFringeTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.ns = load()

    def cut(self, img: Image.Image) -> Image.Image:
        raw = self.ns["_studio_cutout_from_image"](img)
        self.assertIsNotNone(raw)
        return Image.open(io.BytesIO(raw)).convert("RGBA")

    def test_opaque_light_garment_can_use_neutral_gray_plate(self):
        img = Image.new("RGBA", (240, 260), (198, 197, 197))
        ImageDraw.Draw(img).polygon([(60, 26), (180, 26), (202, 228), (38, 228)], fill="ivory")
        cut = self.ns["_studio_cutout_from_image"]
        self.assertIsNone(cut(img.copy()))
        out = Image.open(io.BytesIO(cut(img, light_on_gray=True)))
        self.assertEqual(out.getpixel((120, 180)), (255, 255, 240, 255))
        self.assertEqual(out.getpixel((15, 120))[3], 0)

    def test_light_knit_on_gray_keeps_weave_and_discards_contact_shadow(self):
        img = Image.new("RGBA", (240, 260), (157, 154, 149))
        d = ImageDraw.Draw(img)
        d.rectangle((40, 36, 210, 242), fill=(100, 99, 97))
        d.rectangle((40, 30, 200, 230), fill=(241, 231, 218))
        d.line((120, 30, 120, 160), fill=(110, 98, 85))
        out = Image.open(io.BytesIO(self.ns["_studio_cutout_from_image"](img, light_on_gray=True)))
        self.assertEqual(out.getpixel((out.width // 2, 65)), (110, 98, 85, 255))
        self.assertLessEqual(out.getchannel("A").getbbox()[3] - out.getchannel("A").getbbox()[1], 206)

    def test_low_contrast_gray_is_not_a_safe_plate(self):
        img = Image.new("RGBA", (240, 260), (198, 197, 197))
        ImageDraw.Draw(img).rectangle((40, 30, 200, 230), fill=(210, 210, 210))
        self.assertIsNone(self.ns["_studio_cutout_from_image"](img, light_on_gray=True))

    def test_trousers_have_a_real_gap_between_the_legs(self):
        img = Image.new("RGBA", (260, 300), "white")
        d = ImageDraw.Draw(img)
        d.rectangle((50, 20, 210, 280), fill="navy")
        d.polygon([(130, 95), (95, 285), (165, 285)], fill="white")
        cut = self.ns["_studio_cutout_from_image"]
        self.assertIsNone(cut(img.copy()))
        out = Image.open(io.BytesIO(cut(img.copy(), trousers=True)))
        self.assertEqual(out.getpixel((out.width // 2, 195))[3], 0)
        for point in [(out.width // 2, 60), (45, 220), (out.width - 45, 220)]:
            self.assertEqual(out.getpixel(point)[3], 255)
        # 원단이 허리까지 크게 손상된 경우는 여전히 거부한다.
        d.rectangle((86, 20, 174, 282), fill="white")
        self.assertIsNone(cut(img, trousers=True))

    def test_eyeglass_lenses_do_not_trigger_garment_hole_rejection(self):
        img = Image.new("RGBA", (320, 320), "white")
        d = ImageDraw.Draw(img)
        for x in (24, 174):
            d.ellipse((x, 104, x + 122, 209), outline="black", width=9)
        d.rectangle((140, 131, 180, 139), fill="black")
        raw = self.ns["_studio_cutout_from_image"](img, open_frame=True)
        out = Image.open(io.BytesIO(raw))
        self.assertEqual(out.getpixel((out.width // 4, out.height // 2))[3], 0)
        self.assertGreater(sum(out.getchannel("A").histogram()[128:]), 3000)

    def test_generated_gray_plate_can_vary_between_top_and_bottom(self):
        img = Image.new("RGBA", (260, 260))
        d = ImageDraw.Draw(img)
        for y in range(260):
            d.line((0, y, 259, y), fill=(128 + y // 6,) * 3)
        d.rectangle((40, 70, 220, 210), fill="white")
        cut = self.ns["_studio_cutout_from_image"]
        self.assertIsNone(cut(img.copy(), light_on_gray=True))
        raw = cut(img, light_on_gray=True, generated=True, tol_boost=14)
        result = Image.open(io.BytesIO(raw))
        self.assertEqual(result.getpixel((10, 10))[3], 0)
        self.assertEqual(result.getpixel((90, 70))[3], 255)

    def test_unfolded_shirt_keeps_white_print_near_the_cuff(self):
        img = Image.new("RGBA", (300, 300), "white")
        d = ImageDraw.Draw(img)
        d.rectangle((40, 30, 260, 270), fill=(80, 65, 60))
        d.rectangle((44, 95, 59, 110), fill="white")
        raw = self.ns["_studio_cutout_from_image"](img, preserve_print=True)
        out = Image.open(io.BytesIO(raw))
        x, y, _, _ = out.getchannel("A").point(lambda a: 255 if a >= 128 else 0).getbbox()
        self.assertEqual(out.getpixel((x + 12, y + 72)), (255, 255, 255, 255))

    def test_synthetic_dark_garment_has_no_plate_halo(self):
        out = self.cut(dark_on_plate_with_ringing())
        self.assertEqual(light_near_transparent(out), 0)
        # 라벨은 남아야 한다
        w, h = out.size
        px = out.load()
        label = sum(
            1
            for y in range(h // 5)
            for x in range(w)
            if px[x, y][3] >= 200 and min(px[x, y][:3]) >= 230
        )
        self.assertGreater(label, 20)

    def test_light_garment_is_not_eaten(self):
        im = Image.new("RGB", (360, 440), (243, 243, 241))
        d = ImageDraw.Draw(im)
        d.rounded_rectangle([60, 40, 300, 400], 20, fill=(236, 235, 232))
        out = self.cut(im.convert("RGBA"))
        opaque = sum(1 for v in out.getchannel("A").tobytes() if v >= 128)
        self.assertGreater(opaque / (out.size[0] * out.size[1]), 0.45)

    def test_real_dark_polo_fixture_has_clean_silhouette(self):
        self.assertTrue(FIXTURE.exists(), "studio-dark-polo.png fixture missing")
        out = self.cut(Image.open(FIXTURE).convert("RGBA"))
        self.assertEqual(light_near_transparent(out), 0)
        # COS / SLIM 라벨
        px = out.load()
        w, h = out.size
        label = sum(
            1
            for y in range(h)
            for x in range(w)
            if px[x, y][3] >= 128 and (px[x, y][0] + px[x, y][1] + px[x, y][2]) / 3 > 200
        )
        self.assertGreater(label, 200)


if __name__ == "__main__":
    unittest.main()
