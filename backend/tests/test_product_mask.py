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
              flux_looks=Mock(MODEL="flux"), openai_client=None, call_ai=Mock())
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
