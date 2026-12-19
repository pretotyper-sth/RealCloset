"""프로필 사진은 스토리지 URL로 계정에 붙인다. data URL은 metadata에 넣지 않는다."""

import ast
import base64
import io
import hashlib
from types import SimpleNamespace
from unittest.mock import Mock
import unittest
from pathlib import Path

from PIL import Image


MAIN_PATH = Path(__file__).parents[1].joinpath("app/main.py")
FNS = ("_decode_data_url", "_face_image_bytes")


def load():
    tree = ast.parse(MAIN_PATH.read_text())
    body = [
        n for n in tree.body
        if isinstance(n, ast.FunctionDef) and n.name in FNS
    ]
    ns = {
        "base64": base64,
        "_fetch_bytes": lambda src, limit=3_000_000: b"from-url" if src.startswith("http") else None,
    }
    exec(compile(ast.Module(body=body, type_ignores=[]), "<profile-avatar>", "exec"), ns)
    return ns


def tiny_jpeg_data_url() -> str:
    im = Image.new("RGB", (4, 4), (200, 180, 160))
    buf = io.BytesIO()
    im.save(buf, format="JPEG", quality=80)
    return "data:image/jpeg;base64," + base64.b64encode(buf.getvalue()).decode("ascii")


class ProfileAvatarTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.ns = load()
        cls.src = MAIN_PATH.read_text()

    def test_data_url_still_decodes(self):
        url = tiny_jpeg_data_url()
        raw = self.ns["_face_image_bytes"](url)
        self.assertTrue(raw)
        self.assertGreater(len(raw), 20)

    def test_http_url_uses_fetch(self):
        self.assertEqual(self.ns["_face_image_bytes"]("https://example.com/a.webp"), b"from-url")

    def test_empty_is_none(self):
        self.assertIsNone(self.ns["_face_image_bytes"](""))
        self.assertIsNone(self.ns["_face_image_bytes"](None))

    def test_endpoint_stores_url_on_account(self):
        self.assertIn("@app.post(\"/api/live/profile/avatar\")", self.src)
        functions = {n.name: n for n in ast.parse(self.src).body if isinstance(n, ast.FunctionDef)}
        endpoint = functions["live_profile_avatar"]
        endpoint.decorator_list = []
        ns = dict(self.ns, hashlib=hashlib, require_supabase=Mock(), to_webp=Mock(return_value=b"webp"),
                  upload_bytes=Mock(return_value="https://example.org/photo.webp"), _patch_user_prefs=Mock(),
                  Depends=lambda f: None, current_user=None, ProfileAvatarIn=object, UserContext=object, Any=object)
        exec(compile(ast.Module(body=[endpoint], type_ignores=[]), "<avatar>", "exec"), ns)
        for slot, stem in [("self", "avatar"), ("tryon_other", "tryon-other-avatar")]:
            body = SimpleNamespace(image_data_url=tiny_jpeg_data_url(), slot=slot)
            result = ns["live_profile_avatar"](body, SimpleNamespace(id="owner"))
            self.assertRegex(ns["upload_bytes"].call_args.args[0], rf"^owner/profile/{stem}-[a-f0-9]{{12}}\.webp$")
            prefs = {"avatar": "https://example.org/photo.webp"}
            self.assertEqual(result["avatarUrl"], prefs["avatar"])
            ns["_patch_user_prefs"].assert_called_with("owner", {"tryOnOther": prefs} if slot == "tryon_other" else prefs)
        chunk = ast.get_source_segment(self.src, functions["live_tryon_body"])
        self.assertIn("_face_image_bytes", chunk)
        self.assertNotIn("_decode_data_url(body.face_data_url)", chunk)


if __name__ == "__main__":
    unittest.main()
