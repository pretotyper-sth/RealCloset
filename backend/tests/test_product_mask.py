"""단독 상품은 원본을 보존하고 착장은 상품컷으로 재구성한다."""
import ast
import base64
import io
import time
from pathlib import Path
from typing import Any
from unittest.mock import Mock

import pytest
from PIL import Image, ImageChops, ImageDraw

from backend.app import product_mask, worn_product


def source_pair():
    source = Image.new("RGBA", (240, 320), "white")
    draw = ImageDraw.Draw(source)
    draw.rectangle((50, 50, 190, 270), fill="#283053")
    draw.line((50, 150, 190, 150), fill="#d6c389", width=3)
    draw.text((70, 85), "ABC", fill="white")
    marked = source.copy()
    ImageDraw.Draw(marked).rectangle((50, 50, 190, 270), fill="lime")
    return source, marked


def test_only_alpha_changes_even_when_the_marker_covers_detail():
    source, marked = source_pair()
    out = Image.open(io.BytesIO(product_mask.extract(source, marked, False)))
    assert ImageChops.difference(source.convert("RGB"), out.convert("RGB")).getbbox() is None
    assert out.getpixel((120, 150)) == source.getpixel((120, 150))
    assert out.getpixel((40, 40))[3] == 0
    assert out.getchannel("A").crop((65, 75, 110, 118)).getextrema() == (255, 255)


def test_unmarked_neck_label_stays_opaque_but_background_is_removed():
    source, marked = source_pair()
    for item in [source, marked]:
        ImageDraw.Draw(item).rectangle((106, 76, 128, 87), fill="white")
    out = Image.open(io.BytesIO(product_mask.extract(source, marked, False, garment=True)))
    assert out.getpixel((115, 82)) == (255, 255, 255, 255)
    assert out.getpixel((5, 5))[3] == 0


def test_preserve_existing_single_product_alpha_only_if_selection_matches():
    source, marked = source_pair()
    source.putalpha(0)
    ImageDraw.Draw(source).rectangle((50, 50, 190, 270), fill="gray")
    ImageDraw.Draw(marked).rectangle((70, 100, 120, 145), fill="white")
    for single in (True, False):
        raw = product_mask.extract(source, marked, False, footwear=True, single=single)
        assert Image.open(io.BytesIO(raw)).getpixel((93, 120))[3] == (255 if single else 0)
    ImageDraw.Draw(marked).rectangle((50, 50, 190, 110), fill="gray")
    raw = product_mask.extract(source, marked, False, footwear=True, single=True)
    assert Image.open(io.BytesIO(raw)).getpixel((60, 60))[3] == 0


def test_green_garment_is_never_its_own_marker():
    _, green = source_pair()
    assert product_mask.marker(green)
    with pytest.raises(ValueError):
        product_mask.extract(green, green, True)


def test_reject_reframing_or_missing_mark():
    src, marked = source_pair()
    for image in (src, marked.resize((80, 80)), Image.new("RGB", src.size, "lime"),
                  ImageChops.offset(marked, 62, 0)):
        with pytest.raises(ValueError):
            product_mask.extract(src, image, False)


def load_extract():
    tree = ast.parse(Path(__file__).parents[1].joinpath("app/main.py").read_text())
    fn = next(n for n in tree.body if isinstance(n, ast.FunctionDef) and n.name == "generate_product_image")
    src, _ = source_pair()
    raw = io.BytesIO()
    src.save(raw, format="PNG")
    ns = dict(Any=Any, product_mask=product_mask, worn_product=worn_product, io=io, Image=Image, time=time, base64=base64,
              _finish_worn_product=Mock(return_value=b"unfolded"), _supports_transparent=Mock(return_value=True),
              AI_TEST_MODE=False, read_image_as_png_bytes=Mock(return_value=raw.getvalue()),
              _resolve_extract_policy=Mock(return_value={"tier":"standard"}), charge_credit=Mock(),
              flux_looks=Mock(MODEL="flux"), lite_images=Mock(MODEL="lite"), openai_client=None, call_ai=Mock())
    ns["lite_images"].configured.return_value = False
    exec(compile(ast.Module(body=[fn], type_ignores=[]), "<extract>", "exec"), ns)
    return ns


def test_transparent_product_and_studio_do_not_call_a_model():
    ns = load_extract()
    for source in ("transparent", "studio"):
        result = ns["generate_product_image"]("user", "test.png", {"shot":"product"}, {source:b"original"})
        assert result == b"original"
    ns["call_ai"].assert_not_called()
    ns["charge_credit"].assert_not_called()


def test_multi_item_product_photo_uses_original_pixels_and_never_redraws():
    ns = load_extract()
    src, _ = source_pair()
    raw, size, box = product_mask.prepare(src, True)
    image = Image.open(io.BytesIO(raw))
    x, y = box[:2]
    ImageDraw.Draw(image).rectangle((x+50, y+50, x+190, y+270), fill="lime")
    buf = io.BytesIO()
    image.save(buf, format="PNG")
    ns["call_ai"].return_value.png = buf.getvalue()
    meta = {"shot":"product", "name":"남방", "extract_hint":"체크 셔츠만", "other_items":["바지"]}
    result = ns["generate_product_image"]("user", "test.png", meta, {"studio":b"full person"})
    assert meta["_extract_mode"] == "source_mask"
    assert ns["call_ai"].call_args.kwargs["provider"] == "bfl"
    assert "체크 셔츠만" in ns["call_ai"].call_args.args[4]
    assert Image.open(io.BytesIO(result)).getpixel((120, 150)) == src.getpixel((120, 150))
    ns["call_ai"].reset_mock()
    ns["call_ai"].return_value.png = raw
    assert ns["generate_product_image"]("user", "test.png", meta, {}) is None
    assert meta["_extract_fail"] == "cutout_processing"
    ns["call_ai"].assert_called_once()


def test_openai_uses_the_same_mask_rule_without_a_flux_key():
    ns = load_extract()
    ns["flux_looks"].configured.return_value = False
    ns["openai_client"] = Mock()
    ns["_resolve_extract_policy"].return_value.update(model="gpt-image-2", quality="high", timeout_s=120)
    src, _ = source_pair()
    raw, _, box = product_mask.prepare(src, False)
    image = Image.open(io.BytesIO(raw))
    x, y = box[:2]
    ImageDraw.Draw(image).rectangle((x + 50, y + 50, x + 190, y + 270), fill="lime")
    buf = io.BytesIO()
    image.save(buf, format="PNG")
    ns["call_ai"].return_value.data = [Mock(b64_json=base64.b64encode(buf.getvalue()))]
    result = ns["generate_product_image"]("user", "test.png", {"shot": "detail"}, {})
    assert "원본 실루엣" in ns["call_ai"].call_args.kwargs["prompt"]
    assert Image.open(io.BytesIO(result)).getpixel((120, 150)) == src.getpixel((120, 150))


@pytest.mark.parametrize("use_flux", [True, False])
def test_worn_item_is_unfolded_even_with_a_hint_and_a_clean_background(use_flux):
    ns = load_extract()
    ns["flux_looks"].configured.return_value = use_flux
    ns["openai_client"] = Mock()
    ns["_resolve_extract_policy"].return_value.update(model="test", quality="high", timeout_s=120)
    buf = io.BytesIO()
    Image.new("RGB", (1024, 1024)).save(buf, format="PNG")
    ns["call_ai"].return_value.png = buf.getvalue()
    ns["call_ai"].return_value.data = [Mock(b64_json=base64.b64encode(buf.getvalue()))]
    meta = {"shot": "worn", "name": "셔츠", "category": "top", "other_items": ["청바지"],
            "extract_hint": "체크 셔츠만", "has_text_logo": True, "logo_text": "RC1"}
    result = ns["generate_product_image"]("user", "test.png", meta, {"studio": b"full person"})
    assert result == b"unfolded"
    assert meta["_extract_mode"] == "worn_front"
    ns["call_ai"].assert_called_once()
    args, kwargs = ns["call_ai"].call_args
    assert kwargs["metadata"]["mask_only"] is False
    if use_flux:
        assert args[2] == ns["flux_looks"].unfold_product
        prompt = args[4]
        assert "pure white" in prompt
    else:
        prompt = kwargs["prompt"]
        assert kwargs["background"] == "transparent"
    for token in ("체크 셔츠만", "청바지", "RC1", "평평하게 펼쳐", "가려진 부분만", "포켓", "워싱"):
        assert token in prompt
    assert "chroma key" not in prompt


@pytest.mark.parametrize("use_flux", [True, False])
@pytest.mark.parametrize("category", ["신발", "shoes"])
def test_worn_shoes_become_a_catalog_pair_in_one_call(category, use_flux):
    ns = load_extract()
    ns["flux_looks"].configured.return_value = use_flux
    ns["openai_client"] = Mock()
    ns["_resolve_extract_policy"].return_value.update(model="test", quality="high", timeout_s=120)
    raw = ns["read_image_as_png_bytes"].return_value
    response = io.BytesIO()
    Image.new("RGB", (1024, 1024)).save(response, format="PNG")
    ns["call_ai"].return_value.png = response.getvalue()
    ns["call_ai"].return_value.data = [Mock(b64_json=base64.b64encode(response.getvalue()))]
    meta = {"shot": "worn", "category": category, "name": "다크 브라운 가죽 페니 로퍼",
            "extract_hint": "왼쪽 모델 신발", "other_items": ["청바지"]}
    result = ns["generate_product_image"]("user", "test.png", meta, {"studio": b"full person"})
    assert result == b"unfolded" and meta["_extract_mode"] == "shoe_catalog"
    ns["call_ai"].assert_called_once()
    args, kwargs = ns["call_ai"].call_args
    assert not kwargs["metadata"]["mask_only"]
    if use_flux:
        assert args[2] is ns["flux_looks"].unfold_product and args[3] == raw
    prompt = args[4] if use_flux else kwargs["prompt"]
    for token in ("one complete left and right pair", "side by side", "penny strap", "왼쪽 모델 신발",
                  "transparent PNG" if not use_flux else "pure white"):
        assert token in prompt


def test_footwear_uses_actual_sole_boundary_without_filling_gap():
    source = Image.new("RGBA", (250, 240), "white")
    marked = source.copy()
    for x in (20, 131):
        draw = ImageDraw.Draw(source)
        draw.rectangle((x, 130, x + 99, 171), fill="#623B30")
        draw.rectangle((x, 172, x + 99, 175), fill="#251712")
        ImageDraw.Draw(marked).rectangle((x, 130, x + 99, 171), fill="lime")
    out = Image.open(io.BytesIO(product_mask.extract(source, marked, False, footwear=True)))
    for x in (60, 167):
        assert out.getpixel((x, 173)) == source.getpixel((x, 173))
        assert out.getpixel((x, 180))[3] == 0
    assert out.getpixel((125, 160))[3] == 0


@pytest.mark.parametrize("shot", ["product", "detail", "unknown", None])
def test_non_worn_shoes_keep_original_image(shot):
    meta = {"category": "shoes", "shot": shot}
    assert not worn_product.should_unfold(meta)
    with pytest.raises(ValueError):
        worn_product.prompt(meta)


def test_footwear_cues_follow_identified_subtype():
    meta = {"category": "shoes", "shot": "worn", "name": "앵클 부츠", "style": {"subtype": "스웨이드 처카 부츠"}}
    assert "desert chukkas" in worn_product.prompt(meta)
    meta.update(name="화이트 샌들", style=None, has_text_logo=True, logo_text="RC1")
    prompt = worn_product.prompt(meta)
    assert "sandals" in prompt and "RC1" in prompt and "#C8C8C8" in prompt
    assert "chukkas" not in prompt and "penny strap" not in prompt


@pytest.mark.parametrize("hint,size,dual", [
    ("신발", (928, 1152), True), ("운동화만", (928, 1152), True),
    ("신발", (768, 768), False), ("바지", (928, 1152), False), ("", (928, 1152), False),
])
def test_footwear_classification_views_share_one_request(tmp_path, hint, size, dual):
    from backend.app import shoe_completion

    tree = ast.parse(Path(__file__).parents[1].joinpath("app/main.py").read_text())
    functions = [n for n in tree.body if isinstance(n, ast.FunctionDef) and n.name in
                 {"_vision_jpeg", "_classification_content"}]
    ns = dict(Image=Image, io=io, base64=base64, shoe_completion=shoe_completion, _pick_hero_panel=lambda x: x)
    exec(compile(ast.Module(body=functions, type_ignores=[]), "<classification>", "exec"), ns)
    path = tmp_path / "full.jpg"
    picture = Image.new("RGB", size, "white")
    ImageDraw.Draw(picture).rectangle((0, int(size[1] * 0.72), *size), fill="navy")
    picture.save(path)
    content = ns["_classification_content"](str(path), "classify", hint)
    assert [item["type"] for item in content] == ["text"] + ["image_url"] * (2 if dual else 1)
    assert (shoe_completion.DUAL_VIEW_INSTRUCTIONS in content[0]["text"]) == dual
    images = [Image.open(io.BytesIO(base64.b64decode(item["image_url"]["url"].split(",")[1])))
              for item in content[1:]]
    assert max(images[0].size) == 768 and images[0].getpixel((10, 10))[0] > 240
    if dual:
        assert images[1].size == (620, 323)
        assert images[1].getpixel((10, 10))[0] < 10


def test_shoe_features_come_from_classifier_without_default_stripes():
    meta = dict(shot="worn", category="shoes", name="스니커즈", style={"details": ["사이드 2선 배색", "검솔"]})
    prompt = worn_product.prompt(meta)
    assert "exactly 2 parallel side stripes" in prompt and "검솔" in prompt
    meta["style"]["details"] = ["검솔"]
    assert "parallel side stripes" not in worn_product.prompt(meta)


def test_covered_collar_prioritizes_visible_construction():
    meta = dict(shot="worn", category="shoes", name="스웨이드 레이스업 슈즈",
                style={"subtype": "더비 슈즈", "details": ["목 높이 가림", "레이스업 여밈"]})
    prompt = worn_product.prompt(meta)
    assert "더비" not in prompt and "레이스업 여밈" in prompt and "ankle opening" in prompt
    meta["style"]["details"] = ["레이스업 여밈"]
    assert "더비" in worn_product.prompt(meta) and "ankle opening" not in worn_product.prompt(meta)


def test_eyewear_preserves_dark_rims_and_removes_white_lens():
    image = Image.new('RGB', (200, 90), 'white')
    draw = ImageDraw.Draw(image)
    for x in (10, 110):
        draw.ellipse((x, 10, x + 75, 80), outline='#202020', width=3)
    draw.line((85, 45, 110, 45), fill='#888888')
    img = Image.open(io.BytesIO(product_mask.dark_frames_on_white(image)))
    assert img.getpixel((10, 45))[3] == 255
    assert img.getpixel((40, 40))[3] == 0
    assert 120 < img.getpixel((98, 45))[3] < 255


def test_sole_rescues_gray_interior_and_leaves_floor_unchanged():
    image = Image.new('RGB', (170, 140), '#bcbcbc')
    draw = ImageDraw.Draw(image)
    draw.rectangle((25, 20, 145, 110), fill='white')
    draw.rectangle((40, 91, 130, 102), fill='#bcbcbc')
    diff = ImageChops.difference(image.convert('L'), Image.new('L', image.size, 188))
    out = product_mask.protect_light_sole(image, diff, 18)
    assert out.getpixel((72, 96)) == 255
    assert out.getpixel((72, 115)) == 0


@pytest.mark.parametrize("category,name", [("top", "라이트 블루 셔츠"), ("dress", "슬릿 롱 원피스")])
def test_special_worn_garments_use_flux_once_even_with_google_key(category, name):
    ns = load_extract()
    ns['lite_images'].configured.return_value = True
    meta = dict(category=category, name=name, shot='worn', style={'pattern': 'solid'})
    image = io.BytesIO()
    Image.new('RGB', (1024, 1024)).save(image, 'PNG')
    ns['call_ai'].return_value.png = image.getvalue()
    ns['_finish_worn_product'].return_value = image.getvalue()
    assert ns['generate_product_image']('u','product.png',meta) == image.getvalue()
    assert ns['call_ai'].call_count == 1
    assert ns['call_ai'].call_args.args[2] is ns['flux_looks'].unfold_product
    assert ns['call_ai'].call_args.kwargs['provider'] == 'bfl'
    assert ('Keep the high slit visibly OPEN' in ns['call_ai'].call_args.args[4]) == (category == 'dress')
    ns['lite_images'].generate.assert_not_called()


def test_unrelated_patterns_are_not_changed_to_solid():
    meta = dict(category='top', name='셔츠', style={'pattern':'stripe'}, shot='worn')
    assert not worn_product.solid_shirt(meta)
    assert "가로줄" not in worn_product.prompt(meta)
    meta['style']['pattern'] = 'solid'
    assert "가로줄" in worn_product.prompt(meta)
    assert not worn_product.solid_shirt(dict(meta, name='티셔츠'))


def test_frame_shadow_fades_but_opaque_rim_and_clear_space_remain():
    img = Image.new('RGB', (200, 100), 'white')
    draw = ImageDraw.Draw(img)
    draw.rectangle((30, 40, 165, 50), fill='#202020')
    for y, v in enumerate((236, 242, 248), 51):
        draw.line((35,y,160,y), fill=(v,v,v))
    out = Image.open(io.BytesIO(product_mask.dark_frames_on_white(img)))
    alpha = out.getchannel('A')
    assert alpha.getpixel((80,50)) == 255
    assert 25 > alpha.getpixel((80,51)) > alpha.getpixel((80,52)) > alpha.getpixel((80,53)) > 0
    assert alpha.getpixel((80,55)) == 0


def test_shirt_matches_visible_color_without_changing_texture_or_button_alpha():
    def png(img):
        b = io.BytesIO()
        img.save(b, 'PNG')
        return b.getvalue()
    cut = Image.new('RGBA',(120,120),(174,180,202,255))
    cut.putpixel((60,60),(178,184,206,255))
    cut.putpixel((60,35),(252,251,250,255))
    cut.putpixel((4,5),(0,0,0,0))
    source = Image.new('RGB',(120,120),(185,177,166))
    ImageDraw.Draw(source).rectangle((30,30,90,70),fill=(165,169,187))
    result = Image.open(io.BytesIO(product_mask.match_shirt_color(png(cut),png(source))))
    assert result.getpixel((45,45))[0] < 165
    assert result.getpixel((60,35)) == cut.getpixel((60,35))
    assert not ImageChops.difference(result.getchannel('A'),cut.getchannel('A')).getbbox()
    assert [a-b for a,b in zip(result.getpixel((60,60)),result.getpixel((59,60)))] == [4,4,4,0]
    assert product_mask.match_shirt_color(png(cut), png(Image.new('RGB', (120,120), 'red'))) == png(cut)


def test_dark_product_matte_recovers_mixed_pixels_without_lightening_the_mesh():
    plate = Image.new("RGB", (160, 100), "white")
    src = plate.copy()
    src.paste((33, 33, 33), (20, 20, 140, 80))
    src.paste((144, 144, 144), (19, 20, 20, 80))
    src.paste((203, 205, 207), (52, 42, 56, 57))
    cut = src.convert("RGBA")
    mask = Image.new("L", src.size)
    mask.paste(255, (20, 20, 140, 80))
    cut.putalpha(mask)
    product_mask.refine_dark_edges(src, plate, cut)
    r, g, b, a = cut.getpixel((19, 50))
    assert 110 < a < 150 and max(r, g, b) < 45
    assert cut.getpixel((17, 50))[3] == 0
    assert cut.getpixel((53, 54)) == (203, 205, 207, 255)


def test_dark_shoe_matte_skips_contrast_soles():
    plate = Image.new("RGB", (160, 100), "white")
    cut = Image.new("RGBA", plate.size)
    cut.paste((16, 21, 24, 255), (20, 20, 140, 69))
    cut.paste((239, 238, 236, 255), (20, 69, 140, 80))
    src = Image.composite(cut.convert("RGB"), plate, cut.getchannel("A"))
    original = cut.tobytes()
    product_mask.refine_dark_edges(src, plate, cut)
    assert cut.tobytes() == original


def test_studio_shoe_upscale_removes_faint_ringing_without_altering_opaque_detail():
    from collections import deque
    from PIL import ImageFilter
    source = Path(__file__).parents[1].joinpath("app/main.py").read_text()
    functions = {"normalize_product_canvas", "_bleed_edge_colors"}
    nodes = [n for n in ast.parse(source).body if isinstance(n, ast.FunctionDef) and n.name in functions]
    ns = dict(Image=Image, io=io, ImageChops=ImageChops, ImageFilter=ImageFilter, deque=deque,
              _BLEED_DEPTH=8, _CATEGORY_FILL={"shoes": .62}, _CANVAS_SIZE=512)
    exec(compile(ast.Module(body=nodes, type_ignores=[]), "<canvas>", "exec"), ns)
    im = Image.new("RGBA", (144, 100))
    ImageDraw.Draw(im).ellipse((20, 15, 124, 90), fill=(22, 25, 27, 255))
    buf = io.BytesIO()
    im.save(buf, "PNG")
    def upscale(studio):
        return Image.open(io.BytesIO(ns["normalize_product_canvas"](buf.getvalue(), "shoes", trim_ringing=studio)))
    old, new = upscale(False), upscale(True)
    assert new.size == (512, 512)
    assert sum(old.getchannel("A").histogram()[1:10]) > 0
    assert sum(new.getchannel("A").histogram()[1:10]) == 0
    assert old.getpixel((256, 256)) == new.getpixel((256, 256)) == (22, 25, 27, 255)


@pytest.fixture(scope="module")
def studio_edges():
    from collections import deque
    from PIL import ImageFilter

    source = Path(__file__).parents[1].joinpath("app/main.py").read_text()
    functions = {"_refresh_studio_edges", "_category_key", "studio_product_cutout", "_studio_cutout_from_image",
                 "_absorb_plate_fringe", "_border_bg_stats", "_estimate_plate", "_fill_enclosed_bg",
                 "_is_plate_fringe", "_repair_rim_colors"}
    constants = {"_ALPHA_SMOOTH_STRONG", "_STUDIO_EDGE_CATEGORIES", "_STUDIO_EDGE_REV",
                 "_FRINGE_MAX_STEPS", "_RIM_DEPTH", "CATEGORY_KO", "CATEGORY_EN", "_LEGACY_CATEGORY_KO"}
    nodes = [n for n in ast.parse(source).body if
             (isinstance(n, ast.FunctionDef) and n.name in functions) or
             (isinstance(n, ast.Assign) and getattr(n.targets[0], "id", "") in constants)]
    ns = dict(Image=Image, ImageChops=ImageChops, ImageFilter=ImageFilter, deque=deque,
              io=io, product_mask=product_mask, Any=Any)
    exec(compile(ast.Module(body=nodes, type_ignores=[]), "<studio-edges>", "exec"), ns)
    return ns


@pytest.mark.parametrize("category", ["top", "bottom", "outer", "skirt", "dress", "bag", "hat", "shoes", "신발"])
def test_dark_product_edges_use_source_coverage(studio_edges, category):
    im = Image.new("RGBA", (160, 160), "white")
    im.paste((25, 25, 25, 255), (25, 25, 135, 135))
    im.paste((140, 140, 140, 255), (24, 25, 25, 135))
    im.paste((204, 199, 195, 255), (66, 70, 76, 80))
    cut = studio_edges["studio_product_cutout"]("", image=im, category=category)
    out = Image.open(io.BytesIO(cut))
    alpha = out.getchannel("A")
    y = out.height // 2
    mixed = [x for x in range(out.width // 2) if 95 < alpha.getpixel((x, y)) < 165]
    assert len(mixed) == 1
    assert max(out.getpixel((mixed[0], y))[:3]) < 50
    assert out.getpixel((out.width // 2 - 9, y - 5)) == (204, 199, 195, 255)


def test_refresh_only_reuses_local_older_single_product_extraction(studio_edges, monkeypatch):
    triage = Mock(return_value={"studio": b"local"})
    resolve = Mock(return_value=b"clean")
    monkeypatch.setitem(studio_edges, "_fast_extract_triage", triage)
    monkeypatch.setitem(studio_edges, "resolve_product_image", resolve)
    refresh = studio_edges["_refresh_studio_edges"]
    previous = {"extract_mode": "studio_cutout"}
    product = {"category": "shoes", "shot": "product"}
    for updates in [{"category": "misc"}, {"shot": "worn"}, {"extract_hint": "detail"}, {"other_items": ["hat"]}]:
        assert refresh("u", "p", {**product, **updates}, previous) is None
    assert refresh("u", "p", product, {**previous, "studio_edge_rev": studio_edges["_STUDIO_EDGE_REV"]}) is None
    assert refresh("u", "p", product, {"extract_mode": "source_alpha"}) is None
    triage.assert_not_called()
    assert refresh("u", "p", product, previous) == b"clean"
    triage.return_value = {"studio": None}
    assert refresh("u", "p", product, previous) is None
    resolve.assert_called_once_with("u", "p", product, {"studio": b"local"})
