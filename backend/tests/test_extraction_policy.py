import ast
import unittest
from pathlib import Path

from backend.app import worn_product


MAIN_PATH = Path(__file__).parents[1].joinpath("app/main.py")


def load_policy():
    source = MAIN_PATH.read_text()
    tree = ast.parse(source)
    policy = next(
        node for node in tree.body if isinstance(node, ast.FunctionDef) and node.name == "_resolve_extract_policy"
    )
    module = ast.Module(body=[policy], type_ignores=[])
    namespace = {
        "Any": object,
        "worn_product": worn_product,
        "OPENAI_IMAGE_TIMEOUT": 120,
        "OPENAI_IMAGE_TIMEOUT_FAST": 60,
        "OPENAI_IMAGE_QUALITY": "medium",
        "OPENAI_IMAGE_QUALITY_TEXT": "high",
        "OPENAI_IMAGE_QUALITY_HARD": "high",
        "OPENAI_IMAGE_MODEL": "gpt-image-1",
        "OPENAI_IMAGE_MODEL_TEXT": "gpt-image-2",
    }
    exec(compile(module, "<extraction_policy>", "exec"), namespace)
    return namespace["_resolve_extract_policy"]


class ExtractionPolicyTest(unittest.TestCase):
    def setUp(self):
        self.resolve = load_policy()

    def test_standard_and_light_garments_use_medium(self):
        policy = self.resolve(
            {"has_text_logo": False},
            {"messy_background": False, "whiteish": True},
            "",
        )
        self.assertEqual(policy["tier"], "standard")
        self.assertEqual(policy["model"], "gpt-image-1")
        self.assertEqual(policy["quality"], "medium")
        self.assertEqual(policy["timeout_s"], 60)

    def test_logo_and_complex_background_use_high(self):
        logo = self.resolve({"has_text_logo": True}, {"messy_background": False}, "")
        background = self.resolve({"has_text_logo": False}, {"messy_background": True}, "")
        self.assertEqual((logo["model"], logo["quality"]), ("gpt-image-2", "high"))
        self.assertEqual((background["model"], background["quality"]), ("gpt-image-1", "high"))
        self.assertEqual(background["timeout_s"], 120)

    def test_product_shot_is_not_reframe_even_if_angle_side(self):
        policy = self.resolve(
            {"has_text_logo": False, "shot": "product", "angle": "side"},
            {"messy_background": False, "whiteish": False},
            "",
        )
        self.assertEqual(policy["tier"], "standard")
        self.assertNotIn("reframe_front", policy["difficulty"])

    def test_only_worn_shots_are_unfolded(self):
        policy = self.resolve(
            {"has_text_logo": False, "shot": "worn", "angle": "front"},
            {"messy_background": False, "whiteish": False},
            "",
        )
        self.assertEqual(policy["tier"], "reframe_front")
        self.assertEqual(policy["quality"], "high")
        self.assertIn("reframe_front", policy["difficulty"])
        detail = self.resolve({"shot": "detail"}, {}, "")
        self.assertEqual(detail["tier"], "source_mask")
        self.assertNotIn("reframe_front", detail["difficulty"])

    def test_studio_cutout_does_not_blur_light_garment_alpha(self):
        source = MAIN_PATH.read_text()
        studio = source[source.index("def studio_product_cutout"):source.index("def _source_is_whiteish")]
        self.assertNotIn("alpha.filter(ImageFilter.GaussianBlur(1))", studio)

    def test_worn_shoes_use_catalog_even_with_retry_or_logo(self):
        for category in ("shoes", "신발"):
            for extra in ({}, {"_quality_override": "high"}, {"has_text_logo": True}):
                meta = {"shot": "worn", "category": category, **extra}
                policy = self.resolve(meta, {}, "로퍼")
                self.assertIn("shoe_catalog", policy["difficulty"])
                self.assertNotIn("source_mask", policy["difficulty"])
                meta["shot"] = "detail"
                self.assertIn("source_mask", self.resolve(meta, {}, "로퍼")["difficulty"])


if __name__ == "__main__":
    unittest.main()
