import hashlib
import io
from unittest.mock import Mock, patch
import pytest
from PIL import Image
from backend.app import flux_looks as flux


# Approved studio portraits. Review the images before changing these digests.
CAST_DIGESTS = {
    "f1": "5ca0ff5d91e22626360094d97bb3aaceda2bf8fdbf5beddba025df4c9a118a8f",
    "f2": "dd29268a5dd43b05d84e097c6cb9b45492634f3c1257ad82d5f3662cd438fc2f",
    "m1": "cd039093124ff30c1f6495411bfac3cdef63ec2f25c030c8dc02e0c628a7a144",
    "m2": "93d1559f4ff3c98f3eef8be50a237165b8ef6f63246a827bf4c1f34ce562df84"
}


@pytest.mark.parametrize("gender", ["m", "f"])
def test_cast(gender):
    for i in range(2):
        with patch.object(flux.random, "choice", side_effect=lambda seq: seq[i]):
            path = flux.choose_model(gender)
        assert path.stem == gender + str(i + 1)
        assert hashlib.sha256(path.read_bytes()).hexdigest() == CAST_DIGESTS[path.stem]
        with Image.open(path) as im:
            assert im.size == (928, 1152)
            im.verify()


def response(data):
    r = Mock(status_code=200)
    r.json.return_value = data
    return r


@pytest.fixture
def api(monkeypatch):
    monkeypatch.setenv("BFL_API_KEY", "test-key")
    monkeypatch.setattr(flux.time, "sleep", lambda _: None)
    post = Mock(return_value=response(dict(id="job", cost=1.1, polling_url="https://api.bfl.ai/test")))
    get = Mock()
    monkeypatch.setattr(flux.requests, "post", post)
    monkeypatch.setattr(flux.requests, "get", get)
    return post, get


def test_one_paid_post_and_no_secret_on_download(api):
    post, get = api
    raw = io.BytesIO()
    Image.new("RGB", (928, 1152)).save(raw, "JPEG")
    get.side_effect = [response(dict(status="Generating")),
                       response(dict(status="Ready", result=dict(sample="https://cdn.example.com/image"))),
                       Mock(content=raw.getvalue())]
    result = flux.generate([b'face', b'pose', b'clothing'], flux.prompt('f','items'))
    assert result.png.startswith(b'\x89PNG')
    post.assert_called_once()
    assert post.call_args.args[0].endswith('/flux-3-image-klein')
    assert 'headers' not in get.call_args.kwargs


def test_reject_untrusted_poll_location(api):
    post, get = api
    post.return_value = response(dict(polling_url="https://api.bfl.ai.example.org"))
    with pytest.raises(ValueError):
        flux.generate([b'a', b'b'], 'test')
    get.assert_not_called()


def test_moderation_no_retry(api):
    post, get = api
    get.return_value = response(dict(status='Request Moderated'))
    with pytest.raises(RuntimeError):
        flux.generate([b'a', b'b'], 'test')
    post.assert_called_once()
