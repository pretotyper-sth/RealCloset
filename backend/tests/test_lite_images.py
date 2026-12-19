import base64
import io
from unittest.mock import Mock

import pytest
from PIL import Image

from backend.app import lite_images


def test_lite_uses_one_post_and_preserves_two_by_three(monkeypatch):
    raw = io.BytesIO()
    Image.new('RGB', (848, 1264)).save(raw, 'JPEG')
    response = Mock(status_code=200)
    response.json.return_value = {
        'candidates': [{'content': {'parts': [{'text': 'ok'}, {
            'inlineData': {'data': base64.b64encode(raw.getvalue()).decode()}}]}}],
        'usageMetadata': {'totalTokenCount': 3000},
    }
    post = Mock(return_value=response)
    monkeypatch.setenv('GEMINI_API_KEY', 'test-only')
    monkeypatch.setattr(lite_images.requests, 'post', post)
    result = lite_images.generate([b'face'], lite_images.TRYON_PROMPT, '2:3')
    assert post.call_count == 1
    assert 'test-only' not in post.call_args.args[0]
    assert not post.call_args.kwargs['allow_redirects']
    assert Image.open(io.BytesIO(result.png)).size == (842, 1263)
    assert result.usage['totalTokenCount'] == 3000
    with pytest.raises(ValueError):
        lite_images._png(raw.getvalue(), '1:1')


def test_lite_error_does_not_leak_payload_or_resend(monkeypatch):
    post = Mock(return_value=Mock(status_code=429))
    monkeypatch.setattr(lite_images.requests, 'post', post)
    monkeypatch.setenv('GEMINI_API_KEY', 'test-only')
    with pytest.raises(RuntimeError) as err:
        lite_images.generate([b'face'], 'personal input', '2:3')
    assert err.value.status_code == 429 and 'test-only' not in str(err.value)
    assert post.call_count == 1


def test_lite_preserves_avatar_bytes_with_matching_content_type(monkeypatch):
    images = []
    for fmt in ('WEBP', 'JPEG', 'PNG'):
        buf = io.BytesIO()
        Image.new('RGB', (16, 16)).save(buf, fmt)
        images.append(buf.getvalue())
    post = Mock(return_value=Mock(status_code=400))
    monkeypatch.setenv('GEMINI_API_KEY', 'test-only')
    monkeypatch.setattr(lite_images.requests, 'post', post)
    with pytest.raises(RuntimeError):
        lite_images.generate(images, 'outfit', '4:5')
    parts = post.call_args.kwargs['json']['contents'][0]['parts'][:-1]
    assert [p['inlineData']['mimeType'] for p in parts] == ['image/webp', 'image/jpeg', 'image/png']
    assert [base64.b64decode(p['inlineData']['data']) for p in parts] == images
    assert post.call_count == 1
