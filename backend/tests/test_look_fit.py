"""기본 모델의 바지 핏과 데님 원본색 검증."""
import io

import pytest
from PIL import Image

from backend.app import look_fit


@pytest.mark.parametrize("item", [
    {"metadata": {"style": {"material": "denim"}}},
    {"metadata": {"style": {"subtype": "청바지"}}},
    {"material": "Denim"}, {"name": "와이드 진"}, {"name": "Washed JEANS"},
    {"name": "청 재킷"}, {"name": "흑청 팬츠"}, {"name": "데님 스커트"},
])
def test_denim_clothing(item):
    assert look_fit.is_denim(item)


def test_non_denim_and_short_lengths():
    assert not look_fit.is_denim({"name": "진한 네이비 슬랙스", "metadata": None})
    for name in ("데님 쇼츠", "청반바지", "cropped jeans"):
        assert look_fit.is_denim({"name": name})
        assert not look_fit.long_pants({"name": name})
    assert look_fit.long_pants({"name": "스트레이트 진"})


def test_color_samples_skip_opaque_background():
    image = Image.new("RGBA", (128, 128), (255, 255, 255, 0))
    image.paste((23, 24, 22, 255), (20, 20, 88, 120))
    image.paste((51, 49, 48, 255), (88, 20, 108, 120))
    data = io.BytesIO()
    image.save(data, "PNG")
    prompt = look_fit.denim_color(data.getvalue(), 4)
    assert "image 4" in prompt
    assert "#171816" in prompt and "#333130" in prompt
    opaque = io.BytesIO()
    image.convert("RGB").save(opaque, "PNG")
    assert "#" not in look_fit.denim_color(opaque.getvalue(), 4)


def test_pose_rotation_retains_walk_and_relaxes_pockets():
    assert "one thumb" in look_fit.pose_direction({"pose": "hands in pockets"})
    assert "separate" in look_fit.pose_direction({"pose": "ankles crossed"})
    assert look_fit.pose_direction({"pose": "mid-step", "pose_note": "Step forward."}) == "Step forward."
