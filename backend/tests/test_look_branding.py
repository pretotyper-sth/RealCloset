import io

import pytest
from PIL import Image, ImageChops

from backend.app.look_branding import stamp_look


@pytest.mark.parametrize('size, expected_box', [
    ((928, 1152), (771, 1100, 896, 1121)),
    ((1024, 1280), (851, 1223, 989, 1246)),
])
def test_approved_wordmark_bounds_and_opacity(size, expected_box):
    original = Image.new('RGB', size, (230, 230, 230))
    buf = io.BytesIO()
    original.save(buf, format='PNG')
    with Image.open(io.BytesIO(stamp_look(buf.getvalue()))) as result:
        assert result.format == 'PNG'
        assert result.size == size
        assert ImageChops.difference(original, result).getbbox() == expected_box
        if size[0] == 928:
            # 64% charcoal ink over a grey studio.
            assert 94 <= result.getextrema()[0][0] <= 98
