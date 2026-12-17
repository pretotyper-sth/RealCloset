"""AI 착장은 스냅 구도 + 옷장 실물이며 전신 여백을 확보한다."""

import ast
import io
import unittest
from collections import deque
from pathlib import Path

from PIL import Image, ImageChops, ImageDraw, ImageFilter
from backend.app import look_fit, look_floor, look_hair, worn_product


MAIN_PATH = Path(__file__).parents[1].joinpath("app/main.py")
FNS = (
    '_look_gender_key',
    '_category_display',
    '_category_key',
    '_model_look_subject',
    '_model_identity_prompt',
    '_model_look_prompt',
    '_garment_desc',
    '_model_look_garment_lines',
    '_model_look_outfit_block',
    '_model_look_outfit_rules',
    '_ranked_garments',
    '_look_styling_block',
    '_personal_look_body_note',
    '_personal_look_framing_reference',
    '_model_look_prompt_with_reference',
    '_look_row_backdrop',
    '_look_content_box',
    '_remove_look_background_seams',
    '_look_needs_reshoot',
    '_fit_look_to_card',
    '_pad_look_edges',
    '_crop_look_to_card',
    '_balance_studio_grey',
    '_frame_studio_look',
    '_bottom_hem_note',
)
CONSTS = (
    '_LOOK_PLATE_RGB', 'CATEGORY_KO', 'CATEGORY_EN',
    '_LEGACY_CATEGORY_KO', '_LOOK_SLOT_LABEL', '_LOOK_SLOT_ORDER', '_LOOK_CARD_RATIO',
    '_LOOK_CROP_PAD', '_LOOK_BACKDROP_TOL', '_LOOK_FRAME_EDGE_MARGIN',
    '_LOOK_SEAM_MIN_DARKEN', '_LOOK_SEAM_MIN_COVERAGE', '_LOOK_SEAM_REPAIR_DARKEN',
)


def load():
    tree = ast.parse(MAIN_PATH.read_text())
    body = [
        n for n in tree.body
        if (isinstance(n, ast.FunctionDef) and n.name in FNS)
        or (isinstance(n, ast.Assign) and getattr(n.targets[0], "id", "") in CONSTS)
        or (isinstance(n, ast.AnnAssign) and getattr(n.target, "id", "") in CONSTS)
    ]
    ns = {"Image": Image, "ImageChops": ImageChops, "ImageDraw": ImageDraw, "ImageFilter": ImageFilter, "io": io, "deque": deque, "Any": object, "worn_product": worn_product, "look_fit": look_fit, "look_floor": look_floor, "look_hair": look_hair}
    exec(compile(ast.Module(body=body, type_ignores=[]), "<model-look>", "exec"), ns)
    return ns


def studio_look(w: int, h: int, person: tuple[int, int, int, int] | None) -> bytes:
    """레퍼런스 스튜디오처럼 위에서 아래로 어두워지는 배경 + 인물."""
    im = Image.new("RGB", (w, h))
    px = im.load()
    for y in range(h):
        base = 236 - int(34 * (y / h) ** 1.4)
        for x in range(w):
            px[x, y] = (base, base - 1, base - 5)
    if person:
        x0, y0, x1, y1 = person
        for y in range(y0, y1):
            for x in range(x0, x1):
                px[x, y] = (28, 42, 72)
    buf = io.BytesIO()
    im.save(buf, format="PNG")
    return buf.getvalue()


class ModelLookPromptTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.ns = load()

    def test_fallback_prompt_is_minimal(self):
        prompt = self.ns['_model_look_prompt']("남성")
        self.assertTrue(prompt.startswith("Return one photorealistic full-body lookbook image."))
        self.assertIn(look_fit.SNAP_FRAME, prompt)
        self.assertIn(look_fit.SNAP_LIGHT, prompt)

    def test_look_prompt_single_image_swap(self):
        src = MAIN_PATH.read_text()
        tree = ast.parse(src)
        prompt_fn = next(n for n in tree.body if isinstance(n, ast.FunctionDef) and n.name == '_model_look_prompt_with_reference')
        prompt_src = ast.get_source_segment(src, prompt_fn) or ""
        self.assertIn("남자 코디 레퍼런스.png", src)
        self.assertIn("여자 코디 레퍼런스.png", src)
        self.assertIn("model-id-v11-", src)
        self.assertIn("model-snap-v2-gender2-", src)
        self.assertIn("look-identity", src)
        self.assertIn("01-default-reference.png", src)
        self.assertIn("02-default-look-reference.png", src)
        self.assertIn("Image 1 is the person and look framing", prompt_src)
        self.assertIn("Images after that are the outfit pieces", prompt_src)
        self.assertNotIn("Requested mood", prompt_src)
        self.assertNotIn("COMPOSITION", prompt_src)
        self.assertNotIn("FIT:", prompt_src)
        self.assertNotIn("GARMENTS:", prompt_src)

    def test_bottom_hem_prefers_long_inseam(self):
        note = self.ns['_bottom_hem_note']([
            {"category": "bottom", "name": "슬랙스"},
            {"category": "shoes", "name": "로퍼"},
        ], "abc")
        self.assertIn("긴 기장", note)
        self.assertNotIn("다리가 길어", note)
        short = self.ns['_bottom_hem_note']([{"category": "bottom", "name": "데님 반바지"}], "x")
        self.assertIn("반바지", short)

    def test_reference_prompt_preserves_realistic_body_proportions(self):
        prompt_fn = self.ns['_model_look_prompt_with_reference']
        prompt = prompt_fn("남성", [{"category": "top", "name": "셔츠"}])
        self.assertIn("Image 1 is the person and look framing", prompt)
        self.assertIn("Images after that are the outfit pieces", prompt)
        self.assertIn("셔츠", prompt)
        self.assertIn("same person", prompt)
        self.assertIn("do not lengthen the legs", prompt)
        self.assertIn("7 to 7.5 head-height", prompt)
        self.assertNotIn("shorten the anatomical", prompt)
        self.assertIn("leg-to-torso ratio of Image 1", prompt)
        self.assertNotIn("Requested mood", prompt)
        self.assertNotIn("COMPOSITION", prompt)

    def test_personal_prompt_uses_profile_measurements_and_default_composition(self):
        prompt = self.ns['_model_look_prompt_with_reference'](
            "여성", [{"category": "top", "name": "니트"}], personal=True, height="165", weight="52",
        )
        self.assertIn("Image 1 is facial-identity evidence only. Image 2 is the pose and look framing", prompt)
        self.assertIn("165 cm", prompt)
        self.assertIn("52 kg", prompt)
        self.assertIn("Images after that are the outfit pieces", prompt)
        self.assertIn("slim build", prompt)
        self.assertIn("not body shape", prompt)
        self.assertNotIn("Use Image 2 as the body-proportion baseline", prompt)

    def test_profile_pose_is_not_inherited_even_without_measurements(self):
        for measurements in ({}, {'height':'174','weight':'70'}):
            prompt = self.ns['_model_look_prompt_with_reference']('남성', [], personal=True, **measurements)
            self.assertIn('facial-identity evidence only', prompt)
            self.assertIn('level, near-frontal view', prompt)
            self.assertIn('Do not copy its head yaw, roll, pitch', prompt)
            self.assertIn('not the source photograph', prompt)
            self.assertIn('same relaxed, varied fashion-snapshot quality', prompt)
            self.assertIn('Follow Image 2', prompt)
            self.assertNotIn("Keep the person's identity and full body", prompt)
            self.assertNotIn('The references are cropped to head and shoulders', prompt)

    def test_personal_body_has_four_restrained_visual_presets(self):
        note = self.ns['_personal_look_body_note']
        for weight, expected in [('70', 'slim build'), ('88', 'average build'),
                                 ('104', 'slightly fuller build'), ('120', 'fuller build with a moderately')]:
            with self.subTest(weight=weight):
                result = note('200', weight)
                self.assertIn(expected, result)
                self.assertIn('200 cm', result)
                self.assertIn('restrained, believable', result)
                self.assertIn('not an exact body scan', result)

    def test_personal_body_thresholds_use_height_relative_to_weight(self):
        note = self.ns['_personal_look_body_note']
        self.assertIn('slim build', note('200', '70'))
        self.assertIn('slightly fuller build', note('170', '70'))
        self.assertIn('average build', note('200', '80'))
        self.assertIn('slightly fuller build', note('200', '96'))
        self.assertIn('fuller build with a moderately', note('200', '112'))

    def test_measured_body_reference_removes_torso_and_legs(self):
        full = studio_look(160, 200, (48, 12, 112, 192))
        cropped = self.ns['_personal_look_framing_reference'](full)
        with Image.open(io.BytesIO(cropped)) as image:
            self.assertLess(image.height, 60)
            self.assertLess(image.width, 80)

    def test_174cm_86kg_overrides_slim_reference_body(self):
        prompt = self.ns['_model_look_prompt_with_reference'](
            '남성', [], personal=True, height='174', weight='86',
        )
        self.assertIn('174 cm and weight is 86 kg', prompt)
        self.assertIn('fuller build', prompt)
        self.assertIn('visibly thicker waist, soft abdomen', prompt)
        self.assertIn('takes priority over both reference images', prompt)
        self.assertIn('Rebuild the body below the neck', prompt)
        self.assertIn('not zoom or crop', prompt)
        self.assertNotIn('body-proportion baseline', prompt)

    def test_invalid_measurements_do_not_invent_a_body_preset(self):
        note = self.ns['_personal_look_body_note']
        for height, weight in [(None, None), ('175', ''), ('invalid', '70'),
                               ('nan', '70'), ('175', 'inf'), ('0', '70'), ('175', '999')]:
            with self.subTest(height=height, weight=weight):
                result = note(height, weight)
                self.assertIn('Measurements are unavailable', result)
                self.assertNotIn('body-build preset', result)

    def test_personal_off_keeps_reference_proportions_and_ignores_measurements(self):
        prompt = self.ns['_model_look_prompt_with_reference'](
            '남성', [], personal=False, height='175', weight='70',
        )
        self.assertIn('Use Image 1 as the body-proportion baseline', prompt)
        self.assertNotIn('175 cm', prompt)
        self.assertNotIn('body-build preset', prompt)

    def test_plain_shirt_photo_overrides_inferred_horizontal_seam(self):
        style = {"pattern": "solid", "details": ["체스트 포켓", "가로 절개 디테일"]}
        item = {"name": "라이트 블루 긴팔 셔츠", "category": "top",
                "metadata": {"style": style}, "storage_path": "shirt.png"}
        rules = self.ns["_model_look_outfit_rules"]
        prompt = rules([item])
        self.assertNotIn("가로 절개", prompt)
        self.assertIn("체스트 포켓", prompt)
        self.assertIn("Only reproduce seams visible in the product photo", prompt)
        self.assertIn("가로 절개", rules([{**item, "storage_path": ""}]))
        self.assertIn("가로 절개", rules([{**item, "name": "블루 티셔츠"}]))
        self.assertIn("가로 절개", rules([{**item, "metadata": {"style": {**style, "pattern": "stripe"}}}]))

    def test_outfit_inventory_excludes_reference_accessories(self):
        prompt = self.ns['_model_look_prompt_with_reference']("남성", [
            {"category": "top", "name": "블랙 티셔츠"},
            {"category": "bottom", "name": "데님"},
            {"category": "shoes", "name": "스니커즈"},
        ])
        self.assertIn("ACCESSORIES:\n- none", prompt)
        self.assertIn("remove them unless listed", prompt)
        self.assertIn("Do not invent a belt, watch", prompt)
        self.assertIn("Belt loops on trousers do not authorize a belt", prompt)

    def test_listed_accessories_remain_allowed(self):
        prompt = self.ns['_model_look_prompt_with_reference']("남성", [
            {"category": "accessory", "name": "블랙 벨트"},
        ])
        self.assertIn("블랙 벨트", prompt)
        self.assertIn("Wear only these listed items", prompt)

    def test_profile_and_explicit_references_share_snap_framing_and_material_detail(self):
        for personal in (False, True):
            prompt = self.ns['_model_look_prompt_with_reference']("남성", [], personal=personal)
            self.assertIn("89%", prompt)
            self.assertNotIn("78 to 80%", prompt)
            self.assertIn("warm-neutral grey paper", prompt)
            self.assertIn("Broad diffused light", prompt)
            self.assertIn("No directional sunlight", prompt)
            self.assertIn("hard shadows on the wall or clothes", prompt)
            self.assertIn("true garment colors", prompt)
            self.assertIn("Do not copy the reference studio background", prompt)
            self.assertIn("sole thickness", prompt)
            self.assertNotIn(look_fit.TROUSER_FIT, prompt)

    def test_personal_styling_keeps_age_and_build(self):
        prompt = self.ns['_model_look_prompt_with_reference']
        male = prompt('남성', [], personal=True, height='171', weight='79')
        self.assertIn('moderately stocky', male)
        self.assertIn('waist, slightly narrower than his chest', male)
        self.assertIn('soften under-eye shadows', male)
        self.assertIn('age and facial structure', male)
        self.assertNotIn('Clean unretouched skin', male)
        for h, w in [('171', '62'), ('171', ''), ('', '79')]:
            self.assertNotIn('moderately stocky', prompt('남성', [], personal=True, height=h, weight=w))
        self.assertNotIn('moderately stocky', prompt('여성', [], personal=True, height='171', weight='79'))
        self.assertNotIn('soften under-eye shadows', prompt('남성', [], height='171', weight='79'))

    def test_a_line_matches_the_product_only_for_a_line_skirts(self):
        prompt = self.ns['_model_look_prompt_with_reference']
        for item in [{'name':'A라인 미디 스커트'}, {'subtype':'A-line midi'},
                     {'metadata':{'style':{'subtype':'에이 라인 스커트'}}}]:
            self.assertIn(look_fit.A_LINE_FIT, prompt('여성', [dict(item, category='skirt')], personal=True))
        for item in [dict(name='펜슬 스커트', category='skirt'), dict(name='A라인 원피스', category='dress')]:
            self.assertNotIn(look_fit.A_LINE_FIT, prompt('여성', [item], personal=True))

    def test_snap_frames_the_whole_person_without_lengthening_legs(self):
        for top, bottom in [(20, 179), (7, 193)]:
            source = studio_look(160, 200, (58, top, 101, bottom))
            result = self.ns['_frame_studio_look'](source, match_grey=True, snap=True)
            img = Image.open(io.BytesIO(result)).convert('RGB')
            x0, y0, x1, y1 = img.convert('L').point(lambda v: 255 if v < 135 else 0).getbbox()
            self.assertAlmostEqual(y0, 11, delta=1)
            self.assertAlmostEqual(y1, 189, delta=1)
            self.assertAlmostEqual((x1-x0)/(y1-y0), 44/(bottom-top+1), delta=.012)
            self.assertEqual(img.getpixel((80, 100)), (28, 42, 72))

    def test_snap_keeps_pale_fabrics_and_shoe_contact(self):
        img = Image.new("RGB", (400, 500), (225, 221, 218))
        img.paste((190, 195, 210), (130, 70, 270, 205))
        img.paste((241, 234, 235), (140, 205, 260, 360))
        img.paste((220, 215, 217), (155, 248, 231, 268))
        img.paste((120, 120, 120), (170, 470, 245, 482))
        for warm in (True, False):
            out = self.ns['_balance_studio_grey'](img, snap=True, warm_studio=warm)
            for point in [(180, 110), (190, 219), (200, 260), (198, 478)]:
                self.assertEqual(out.getpixel(point), img.getpixel(point))
            self.assertGreater(out.getpixel((15, 20))[0], 240)

    def test_snap_normalizes_a_dim_corner_and_lateral_light_without_erasing_white_shoes(self):
        img = Image.new('RGB', (400, 500))
        for x in range(img.width):
            v = 206 + min(29, x // 4)
            img.paste((v, v - 3, v - 6), (x, 0, x + 1, img.height))
        img.paste((157, 146, 137), (0, 0, 25, 16))
        img.paste((31, 35, 40), (142, 40, 258, 440))
        img.paste((243, 239, 236), (163, 440, 237, 463))
        img.paste((212, 209, 206), (156, 457, 244, 463))
        out = self.ns['_balance_studio_grey'](img, snap=True)
        row = [out.getpixel((x, 245))[0] for x in range(5, 130)]
        self.assertLessEqual(max(row) - min(row), 3)
        self.assertGreater(min(row), 230)
        for point in [(180, 180), (177, 453), (167, 461)]:
            self.assertEqual(out.getpixel(point), img.getpixel(point))

    def test_snap_reduces_long_shadow_without_touching_the_sole_or_contact(self):
        img = Image.new("RGB", (400, 500), (235, 234, 232))
        for x in range(65, 180):
            v = 235 - min(52, x - 65)
            img.paste((v, v-1, v-3), (x, 435, x+1, 470))
        img.paste((48, 36, 22), (180, 440, 230, 470))
        for personal in [True, False]:
            out = self.ns['_balance_studio_grey'](img, snap=True, personal=personal)
            self.assertGreater(out.getpixel((125, 450))[0], 220)
            self.assertEqual(out.getpixel((190, 460)), img.getpixel((190, 460)))
            self.assertEqual(out.getpixel((179, 460)), img.getpixel((179, 460)))

    def test_personal_snap_keeps_thin_flyaways_and_clears_old_paper_between_them(self):
        fn = self.ns['_balance_studio_grey']
        img = Image.new("RGB", (400, 500), (218, 215, 212))
        draw = ImageDraw.Draw(img)
        draw.ellipse((166, 30, 235, 86), fill=(24, 20, 17))
        draw.ellipse((175, 47, 226, 89), fill=(225, 186, 155))
        # 배경 마스크가 섬세한 가닥을 뭉뚱그리는 상황을 재현한다.
        for x in (156, 161, 166):
            draw.line((x, 42, x, 73), fill=(183, 180, 177), width=1)
        draw.rectangle((150, 94, 255, 170), fill=(220, 219, 220))
        original = fn(img, snap=True)
        out = fn(img, snap=True, personal=True)
        # 머리 바로 옆 배경이 바깥쪽의 회색과 이어지고, 가닥은 양쪽 배경에서 구분된다.
        self.assertLessEqual(abs(out.getpixel((236, 55))[1] - out.getpixel((255, 55))[1]), 2)
        for x in (156, 161, 166):
            self.assertGreater(out.getpixel((x - 1, 55))[1] - out.getpixel((x, 55))[1], 25)
        for point in [(200, 39), (196, 57), (40, 44)]:
            self.assertEqual(out.getpixel(point), original.getpixel(point))
        self.assertIsNone(ImageChops.difference(original, out).crop((0, 93, 400, 500)).getbbox())

    def test_personal_snap_leaves_plain_studio_and_non_snap_unchanged(self):
        fn = self.ns['_balance_studio_grey']
        for snap in (False, True):
            img = Image.new("RGB", (320, 400), (222, 220, 219))
            self.assertIsNone(ImageChops.difference(fn(img, snap=snap), fn(img, snap=snap, personal=True)).getbbox())

    def test_personal_framing_and_backdrop(self):
        for top, bottom in [(4, 194), (24, 176)]:
            source = studio_look(160, 200, (54, top, 106, bottom))
            result = self.ns['_frame_studio_look'](source, match_grey=True)
            img = Image.open(io.BytesIO(result)).convert('RGB')
            box = img.convert('L').point(lambda v: 255 if v < 135 else 0).getbbox()
            self.assertAlmostEqual(box[1], 22, delta=1)
            self.assertAlmostEqual(box[3], 182, delta=1)
            self.assertEqual(img.getpixel((80, 100)), (28, 42, 72))
        empty = studio_look(160, 200, None)
        self.assertEqual(self.ns['_frame_studio_look'](empty, match_grey=True), empty)

    def test_grey_balance_preserves_enclosed_light_fabric_and_shadow(self):
        img = Image.new('RGB', (160, 200), (210, 210, 208))
        img.paste((25, 25, 25), (50, 20, 110, 180))
        img.paste((211, 211, 210), (60, 30, 100, 120))
        img.paste((160, 160, 160), (48, 180, 120, 184))
        out = self.ns['_balance_studio_grey'](img)
        for point in [(80, 100), (55, 80), (92, 182)]:
            self.assertEqual(out.getpixel(point), img.getpixel(point))
        self.assertGreater(out.getpixel((8, 30))[0], 225)

    def test_background_seam_is_removed_without_touching_person(self):
        image = Image.open(io.BytesIO(studio_look(80, 120, (32, 30, 48, 106)))).convert("RGB")
        px = image.load()
        for x in range(80):
            if not 32 <= x < 48:
                px[x, 66] = (160, 158, 153)
                px[x, 67] = (165, 163, 158)
        buf = io.BytesIO()
        image.save(buf, format="PNG")
        result = Image.open(io.BytesIO(self.ns['_remove_look_background_seams'](buf.getvalue()))).convert("RGB")
        self.assertLessEqual(
            sum(result.getpixel((8, 64))) - sum(result.getpixel((8, 66))),
            8,
        )
        self.assertLessEqual(
            sum(result.getpixel((8, 65))) - sum(result.getpixel((8, 67))),
            8,
        )
        self.assertEqual(result.getpixel((40, 66)), (28, 42, 72))

    def test_subtle_floor_line_is_removed_without_touching_person(self):
        image = Image.open(io.BytesIO(studio_look(80, 120, (32, 30, 48, 106)))).convert("RGB")
        px = image.load()
        for x in range(80):
            if not 32 <= x < 48:
                r, g, b = px[x, 82]
                px[x, 82] = (r - 3, g - 3, b - 3)
        buf = io.BytesIO()
        image.save(buf, format="PNG")
        result = Image.open(io.BytesIO(self.ns['_remove_look_background_seams'](buf.getvalue()))).convert("RGB")
        expected = (sum(result.getpixel((8, 80))) + sum(result.getpixel((8, 84)))) // 2
        self.assertLessEqual(abs(sum(result.getpixel((8, 82))) - expected), 3)
        self.assertEqual(result.getpixel((40, 82)), (28, 42, 72))

    def test_garment_lines_from_items(self):
        lines = self.ns['_model_look_garment_lines']([
            {"category": "top", "name": "그레이 티", "color": "그레이"},
            {"category": "bottom", "name": "데님", "color": "블루"},
        ])
        self.assertIn("그레이", lines)
        self.assertIn("데님", lines)

    def test_garment_lines_include_style(self):
        lines = self.ns['_model_look_garment_lines']([
            {
                "category": "top", "name": "옥스퍼드", "color": "화이트",
                "metadata": {"style": {"subtype": "셔츠", "material": "cotton", "fit": "regular"}},
            },
        ])
        self.assertIn("셔츠", lines)
        self.assertIn("cotton", lines)

    def test_outfit_block_groups_slots(self):
        block = self.ns['_model_look_outfit_block']([
            {"category": "top", "name": "그레이 티", "color": "그레이"},
            {"category": "bottom", "name": "데님", "color": "블루"},
            {"category": "shoes", "name": "로퍼", "color": "블랙"},
        ])
        self.assertIn("TOP:", block)
        self.assertIn("BOTTOM:", block)
        self.assertIn("SHOES:", block)
        self.assertIn("그레이 티", block)
        self.assertIn("로퍼", block)

    def test_mood_identity_files_exist(self):
        root = Path(__file__).parents[1] / "assets" / "look-identity"
        self.assertTrue((root / "m.jpg").is_file(), "male mood identity")
        self.assertTrue((root / "f.jpg").is_file(), "female mood identity")

    def test_gender_only_changes_the_model(self):
        man = self.ns['_model_look_subject']("남성")
        woman = self.ns['_model_look_subject']("여성")
        self.assertIn("남성", man)
        self.assertIn("여성", woman)
        self.assertNotEqual(man, woman)
        self.assertEqual(self.ns['_look_gender_key']("남성"), "m")
        self.assertEqual(self.ns['_look_gender_key']("여성"), "f")

    def test_gender_aliases_and_explicit_reference_prompt(self):
        for value in ('남성', '남자', 'male', 'M'):
            self.assertEqual(self.ns['_look_gender_key'](value), 'm')
            prompt = self.ns['_model_look_prompt_with_reference'](value, [])
            self.assertIn('must be an adult man', prompt)
            self.assertIn('Never change the wearer to a woman', prompt)
        for value in ('여성', '여자', 'female', 'F'):
            self.assertEqual(self.ns['_look_gender_key'](value), 'f')
            self.assertIn('must be an adult woman', self.ns['_model_look_prompt_with_reference'](value, []))

    def test_crop_look_keeps_person_inside_card(self):
        navy = (28, 42, 72)
        out = self.ns['_crop_look_to_card'](studio_look(40, 60, (12, 16, 28, 44)))
        cropped = Image.open(io.BytesIO(out)).convert("RGB")
        w, h = cropped.size
        self.assertEqual(w, 40)
        self.assertLess(h, 60)
        self.assertAlmostEqual(w / h, self.ns['_LOOK_CARD_RATIO'], places=2)
        navy_rows = [
            y for y in range(h)
            if any(cropped.getpixel((x, y))[:3] == navy for x in range(w))
        ]
        self.assertTrue(navy_rows)
        self.assertGreater(navy_rows[0], 2)
        self.assertLess(navy_rows[-1], h - 3)

    def test_crop_look_fits_instead_of_cutting_tall_person(self):
        navy = (28, 42, 72)
        out = self.ns['_crop_look_to_card'](studio_look(40, 60, (14, 1, 26, 59)))
        fitted = Image.open(io.BytesIO(out)).convert("RGB")
        w, h = fitted.size
        self.assertAlmostEqual(w / h, self.ns['_LOOK_CARD_RATIO'], places=2)
        navy_rows = [
            y for y in range(h)
            if any(fitted.getpixel((x, y))[:3] == navy for x in range(w))
        ]
        self.assertTrue(navy_rows)
        self.assertGreaterEqual(navy_rows[0], 0)
        self.assertLessEqual(navy_rows[-1], h - 1)

    def test_fit_keeps_head_when_person_taller_than_card(self):
        """인물이 4:5 창보다 크면 발을 맞추지 않고 머리를 남긴다."""
        w, h = 40, 60
        im = Image.new("RGB", (w, h))
        px = im.load()
        for y in range(h):
            base = 236 - int(34 * (y / h) ** 1.4)
            for x in range(w):
                px[x, y] = (base, base - 1, base - 5)
        skin = (200, 160, 130)
        navy = (28, 42, 72)
        for y in range(1, 10):
            for x in range(14, 26):
                px[x, y] = skin
        for y in range(10, 59):
            for x in range(14, 26):
                px[x, y] = navy
        buf = io.BytesIO()
        im.save(buf, format="PNG")
        fitted = Image.open(io.BytesIO(self.ns["_crop_look_to_card"](buf.getvalue()))).convert("RGB")
        skin_rows = [
            y for y in range(fitted.height)
            if any(fitted.getpixel((x, y))[:3] == skin for x in range(fitted.width))
        ]
        self.assertTrue(skin_rows)
        self.assertLessEqual(skin_rows[0], 4)

    def test_crop_keeps_backdrop_gradient_smooth(self):
        src = studio_look(80, 120, (30, 20, 50, 100))
        out = self.ns['_crop_look_to_card'](src)
        img = Image.open(io.BytesIO(out)).convert("RGB")
        col = [img.getpixel((2, y))[0] for y in range(img.height)]
        self.assertGreater(col[0] - col[-1], 4)
        self.assertLessEqual(max(abs(a - b) for a, b in zip(col, col[1:])), 2)

    def test_fit_pads_with_backdrop_not_flat_plate(self):
        out = self.ns['_crop_look_to_card'](studio_look(40, 60, (14, 1, 26, 59)))
        img = Image.open(io.BytesIO(out)).convert("RGB")
        self.assertNotEqual(img.getpixel((1, 1)), self.ns['_LOOK_PLATE_RGB'])
        col = [img.getpixel((1, y))[0] for y in range(img.height)]
        self.assertLessEqual(max(abs(a - b) for a, b in zip(col, col[1:])), 2)

    def test_generate_signature_has_gender_not_face(self):
        tree = ast.parse(MAIN_PATH.read_text())
        fn = next(
            n for n in tree.body
            if isinstance(n, ast.FunctionDef) and n.name == "generate_model_look_image"
        )
        args = [a.arg for a in fn.args.args]
        self.assertIn("gender", args)
        self.assertNotIn("face_bytes", args)
        apply = next(
            n for n in tree.body
            if isinstance(n, ast.FunctionDef) and n.name == "_apply_model_looks"
        )
        self.assertNotIn("face_bytes", [a.arg for a in apply.args.args])
        self.assertIn("report", [a.arg for a in apply.args.args])
        src = ast.get_source_segment(MAIN_PATH.read_text(), fn) or ""
        self.assertNotIn("face_bytes", src)
        self.assertIn('_look_gender_key', src)
        self.assertIn("OPENAI_IMAGE_QUALITY_LOOK", src)
        self.assertIn("model-snap-v2-gender2-", src)
        self.assertNotIn("_smooth_look_backdrop", src)
        self.assertIn("OPENAI_IMAGE_MODEL_LOOK", src)
        self.assertNotIn("_flatten_look_plate", src)
        self.assertNotIn("_normalize_look_background", src)
        self.assertIn("_remove_look_background_seams(out)", src)
        self.assertIn("_crop_look_to_card(out)", src)
        self.assertIn("_frame_studio_look(out, match_grey=True, warm_studio=use_lite, snap=True, personal=personal)", src)
        looks_src = MAIN_PATH.read_text()
        start = looks_src.index("def live_coordinate_looks")
        end = looks_src.index("\ndef ", start + 1)
        self.assertIn("stream_with_keepalive", looks_src[start:end])
        self.assertIn("live_reset_daily", looks_src)
        self.assertIn("/api/live/outfits/daily/reset", looks_src)
        self.assertIn("body.ids", looks_src)
        apply_node = next(n for n in ast.parse(looks_src).body if isinstance(n, ast.FunctionDef) and n.name == "_apply_model_looks")
        apply_src = ast.get_source_segment(looks_src, apply_node)
        self.assertIn('"_look"', apply_src)
        self.assertIn("LOOK_TEST_LIMIT", apply_src)
        self.assertIn("sequential skip", apply_src)
        self.assertNotIn("ThreadPoolExecutor", apply_src)


class StudioLookFramingTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.ns = load()

    def test_large_person_gets_head_and_foot_room_without_stretching(self):
        image = Image.open(io.BytesIO(studio_look(160, 200, (52, 4, 108, 196)))).convert("RGB")
        before = self.ns['_look_content_box'](image)
        output = self.ns['_frame_studio_look'](studio_look(160, 200, (52, 4, 108, 196)))
        framed = Image.open(io.BytesIO(output)).convert("RGB")
        after = self.ns['_look_content_box'](framed)
        self.assertEqual(framed.size, image.size)
        self.assertGreaterEqual(after[1], 20)
        self.assertLessEqual(after[3], 184)
        self.assertAlmostEqual(
            (before[2] - before[0]) / (before[3] - before[1]),
            (after[2] - after[0]) / (after[3] - after[1]), delta=0.025,
        )

    def test_side_lit_ivory_wall_is_not_mistaken_for_person(self):
        image = Image.new("RGB", (160, 200))
        pixels = image.load()
        for y in range(200):
            for x in range(160):
                shade = round(242 - x * 18 / 159 - y * 10 / 199)
                pixels[x, y] = (shade, shade - 5, shade - 14)
        for y in range(30, 174):
            for x in range(56, 106):
                pixels[x, y] = (28, 27, 26)
        self.assertEqual(self.ns['_look_content_box'](image), (56, 30, 106, 174))
        buffer = io.BytesIO()
        image.save(buffer, format="PNG")
        self.assertEqual(self.ns['_frame_studio_look'](buffer.getvalue()), buffer.getvalue())

    def test_background_padding_feather_does_not_change_person_pixels(self):
        canvas = Image.new("RGB", (160, 200), (225, 220, 211))
        for y in range(20, 180):
            for x in range(20, 140):
                canvas.putpixel((x, y), (236, 231, 220))
        for y in range(45, 160):
            for x in range(60, 100):
                canvas.putpixel((x, y), (25, 26, 27))
        self.ns['_pad_look_edges'](canvas, 20, 20, 140, 180, feather=12)
        for y in range(45, 160):
            for x in range(60, 100):
                self.assertEqual(canvas.getpixel((x, y)), (25, 26, 27))

    def test_small_person_is_not_enlarged(self):
        image = studio_look(160, 200, (56, 36, 104, 164))
        before = self.ns['_look_content_box'](Image.open(io.BytesIO(image)).convert("RGB"))
        output = self.ns['_frame_studio_look'](image)
        after = self.ns['_look_content_box'](Image.open(io.BytesIO(output)).convert("RGB"))
        self.assertEqual(after[3] - after[1], before[3] - before[1])


if __name__ == "__main__":
    unittest.main()
