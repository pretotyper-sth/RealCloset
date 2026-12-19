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
    "m2": "71e870757b062864937c91839811d272ba7a8506a69df6d12d3489b5f6fe15f2"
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


@pytest.mark.parametrize("light,plate", [(True, "neutral gray"), (False, "pure white")])
def test_wish_product_is_square_text_only(api, light, plate):
    post, get = api
    raw = io.BytesIO()
    Image.new("RGB", (1024, 1024)).save(raw, "JPEG")
    get.side_effect = [response(dict(status="Ready", result=dict(sample="https://cdn.example.com/cut"))),
                       Mock(content=raw.getvalue())]
    result = flux.generate_wish("가디건", "아이보리" if light else "네이비", "상의", light)
    post.assert_called_once()
    payload = post.call_args.kwargs["json"]
    assert "images" not in payload
    assert plate in payload["prompt"] and "가디건" in payload["prompt"]
    assert payload["width"] == payload["height"] == 1024
    assert Image.open(io.BytesIO(result.png)).size == (1024, 1024)
    assert "headers" not in get.call_args.kwargs


def test_cast_still_requires_references(api):
    with pytest.raises(ValueError):
        flux.generate([], "outfit")
    api[0].assert_not_called()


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


def test_clothing_and_pose_are_separate_from_cast():
    prompt = flux.prompt('m', 'shirt, boots', 'm2', 'Look at the camera.')
    assert 'Look at the camera.' in prompt
    assert 'Do not repeat the pose of image 1' in prompt
    assert 'buttons, weave, color' in prompt
    assert 'contrast and extent of its wash' not in prompt
    assert 'No extra bleaching' not in prompt
    assert 'sole thickness from the footwear photo' in prompt
    assert 'no leg elongation' in prompt and 'full thighs' not in prompt
    assert 'hair at the nape' in prompt
    assert 'only clothing and footwear references' in prompt
    assert '11 percent' not in prompt
    assert 'full thighs' not in flux.prompt('m', 'items', 'm1')
    assert 'no leg elongation' not in flux.prompt('f', 'items', 'f1')


@pytest.mark.parametrize("category,expected", [
    ("상의", "sleeves"), ("아우터", "sleeves"), ("하의", "parallel legs"),
    ("스커트", "skirt"), ("원피스", "dress"), ("신발", "left and right pair"),
    ("가방", "bag"), ("모자", "hat"), ("소품", "accessory"),
])
def test_wish_layout_per_category(category, expected):
    with patch.object(flux, "_generate") as generate:
        flux.generate_wish("제품", "차콜", category, False)
    generate.assert_called_once()
    images, prompt, width, height = generate.call_args.args
    assert images == [] and expected in prompt and width == height == 1024
    if category not in ("상의", "아우터"):
        assert "sleeves" not in prompt

@pytest.mark.parametrize("cast", ["m1", "m2", "f1", "f2"])
def test_trousers_use_original_body_and_text_pose(cast):
    prompt = flux.prompt(cast[0], "jeans", cast, "Weight on right foot.", trouser_fit=True)
    assert "Images 2 onward" in prompt and "image 2 for posture" not in prompt
    assert "original head size" in prompt and "leg-to-torso ratio" in prompt
    assert "single soft break" in prompt and "Weight on right foot." in prompt
    assert "full thighs" not in prompt


def test_flux_logs_http_status_without_signed_url_or_duplicate_submission(api):
    post, get = api
    post.return_value.raise_for_status.side_effect = flux.requests.HTTPError(
        'private URL', response=Mock(status_code=503))
    with pytest.raises(RuntimeError) as err:
        flux.generate([b'model', b'product'], 'private prompt')
    assert err.value.status_code == 503
    assert 'private' not in str(err.value)
    post.assert_called_once()
    get.assert_not_called()
