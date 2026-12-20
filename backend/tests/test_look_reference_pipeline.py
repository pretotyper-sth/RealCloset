import ast
import base64
import contextlib
import hashlib
import io
import time
import unittest
from typing import Any, Callable
from unittest.mock import MagicMock

from backend.tests.test_model_look import MAIN_PATH, load, studio_look
from backend.app import flux_looks, look_fit
from backend.app.ai_usage import call_ai
from backend.app.look_branding import stamp_look
from backend.app.look_references import REFERENCE_REV


def pipeline_namespace(cached=None):
    ns = load()
    source = MAIN_PATH.read_text()
    tree = ast.parse(source)
    node = next(n for n in tree.body if isinstance(n, ast.FunctionDef) and n.name == 'generate_model_look_image')
    png = studio_look(160, 200, (48, 12, 112, 192))
    database = MagicMock()
    database.table.return_value.select.return_value.eq.return_value.eq.return_value.limit.return_value.execute.return_value.data = cached or []
    provider = MagicMock()
    provider.with_options.return_value.images.edit.return_value.usage = None
    provider.with_options.return_value.images.edit.return_value.data = [type('Output', (), {'b64_json': base64.b64encode(png).decode()})()]
    reference_path = MagicMock()
    reference_path.read_bytes.return_value = png
    ns.update({
        'flux_looks': MagicMock(), 'base64': base64, 'hashlib': hashlib, 'time': time, 'Any': Any, 'Callable': Callable,
        'look_fit': look_fit,
        'OPENAI_IMAGE_MODEL_LOOK': 'gpt-image-2.5-flare', 'OPENAI_IMAGE_QUALITY_LOOK': 'high',
        'OPENAI_IMAGE_TIMEOUT': 240, 'REFERENCE_REV': REFERENCE_REV, 'stamp_look': stamp_look, 'AI_TEST_MODE': False,
        'supabase_admin': database, 'openai_client': provider,
        'look_cache_key': lambda ids: '-'.join(ids),
        'charge_credit': MagicMock(return_value=True),
        'choose_studio_reference': MagicMock(return_value={'id': 'pose-a', 'path': reference_path, 'pose_note': 'Custom stance.'}),
        '_image_bytes_to_png': lambda raw: raw,
        '_personal_look_framing_reference': MagicMock(return_value=b'head-crop'),
        '_ensure_model_identity_png': MagicMock(side_effect=AssertionError('canonical fallback was used')),
        '_png_named': lambda raw, name: (name, raw),
        '_garment_edit_images': MagicMock(return_value=[('garment.png', png)]),
        'upload_bytes': MagicMock(return_value='https://example.test/look.png'),
        'log_ai_usage': MagicMock(),
    })
    ns['flux_looks'].configured.return_value = True
    ns['flux_looks'].prompt.side_effect = flux_looks.prompt
    ns['lite_images'] = MagicMock()
    ns['lite_images'].configured.return_value = False
    ledger = MagicMock()
    def save(row):
        if row['metadata']['status'] == 'success':
            ns['log_ai_usage'](row['user_id'], row['feature'], row['model'], row['metadata'])
    ledger.save.side_effect = save
    ns['call_ai'] = lambda *args, **kwargs: call_ai(*args, ledger=ledger, **kwargs)
    exec(compile(ast.Module(body=[node], type_ignores=[]), '<model-look-pipeline>', 'exec'), ns)
    return ns


class StudioLookPipelineTest(unittest.TestCase):
    def generate(self, ns, **kwargs):
        with contextlib.redirect_stdout(io.StringIO()):
            return ns['generate_model_look_image']('account-a', ['shirt-a'], [{'id': 'shirt-a', 'category': 'top', 'name': 'shirt'}], '남성', **kwargs)

    def test_cast_and_separate_pose_go_to_flux_only(self):
        ns = pipeline_namespace()
        flux = ns['flux_looks']
        flux.MODEL = 'flux-3-image-klein'
        flux.choose_model.return_value.read_bytes.return_value = b'identity'
        flux.generate.return_value.png = studio_look(160, 200, (50, 20, 110, 180))
        flux.generate.return_value.usage = {'credits': 1.1}
        ns['_garment_edit_images'].return_value = [io.BytesIO(b'product')]
        self.assertEqual(self.generate(ns, pose='한 걸음 걷기'), 'https://example.test/look.png')
        ns['choose_studio_reference'].assert_called_once_with('m', 'account-a', '한 걸음 걷기')
        self.assertEqual(flux.prompt.call_args.args[-1], 'Custom stance.')
        flux.choose_model.assert_called_once_with('m')
        pose = ns['choose_studio_reference'].return_value['path'].read_bytes.return_value
        self.assertEqual(flux.generate.call_args.args[0], [b'identity', pose, b'product'])
        ns['openai_client'].with_options.assert_not_called()
        meta = ns['log_ai_usage'].call_args.args[3]
        self.assertEqual(meta['provider'], 'bfl')
        self.assertEqual(meta['cost_usd'], 0.011)
        self.assertEqual(meta['reference_id'], 'pose-a')
        self.assertTrue(meta['cache_key'].startswith('cast-snap-v2-'))
        self.assertIn('89%', flux.generate.call_args.args[1])

    def test_missing_shoe_photo_does_not_generate_partial_outfit(self):
        for personal in (False, True):
            ns = pipeline_namespace()
            ns['_garment_edit_images'].return_value = [io.BytesIO(b'shirt')]
            items = [{'id': slot, 'category': slot, 'storage_path': slot} for slot in ('top', 'shoes')]
            url = ns['generate_model_look_image'](
                'account-a', ['top', 'shoes'], items, '남성', personal=personal,
                reference_png=b'face' if personal else None,
            )
            self.assertIsNone(url)
            ns['flux_looks'].generate.assert_not_called()
            ns['openai_client'].with_options.assert_not_called()
            ns['upload_bytes'].assert_not_called()

    def test_personal_flux_keeps_only_profile_before_garments_and_separate_cache(self):
        ns = pipeline_namespace()
        flux = ns['flux_looks']
        flux.MODEL = 'flux-3-image-klein'
        flux.generate.return_value.png = studio_look(160, 200, (50, 20, 110, 180))
        flux.generate.return_value.usage = {'credits': 1.1}
        ns['_garment_edit_images'].return_value = [io.BytesIO(b'item')]
        self.assertTrue(self.generate(ns, personal=True, reference_png=b'face', height='171', weight='79'))
        refs, prompt = flux.generate.call_args.args
        self.assertEqual(refs, [b'face', b'item'])
        ns['choose_studio_reference'].return_value['path'].read_bytes.assert_not_called()
        self.assertIn(look_fit.PROFILE_FACE, prompt)
        self.assertNotIn("Image 2", prompt)
        self.assertIn('Custom stance.', prompt)
        self.assertIn('-floor1-', ns['log_ai_usage'].call_args.args[3]['cache_key'])
        self.assertIn('171 cm', prompt)
        self.assertIn('79 kg', prompt)
        self.assertIn(look_fit.SNAP_FRAME, prompt)
        self.assertIn(look_fit.PERSONAL_LIGHT, prompt)
        self.assertIn(flux.MODEL, ns['log_ai_usage'].call_args.args[3]['cache_key'])
        ns['openai_client'].with_options.assert_not_called()

    def test_personal_studio_excludes_character_and_uses_selected_pose(self):
        ns = pipeline_namespace()
        flux = ns['flux_looks']
        flux.MODEL = 'flux-3-image-klein'
        flux.generate.return_value.png = studio_look(160, 200, (50, 20, 110, 180))
        flux.generate.return_value.usage = {}
        ns['_garment_edit_images'].return_value = [io.BytesIO(b'item')]
        self.assertTrue(self.generate(ns, personal=True, reference_png=b'face',
                                      composition_reference_png=b'character', pose='한 걸음 걷기'))
        ns['choose_studio_reference'].assert_called_once_with('m', 'account-a', '한 걸음 걷기')
        refs, prompt = flux.generate.call_args.args
        self.assertEqual(refs, [b'face', b'item'])
        self.assertIn('Pose direction: Custom stance.', prompt)
        self.assertIn(look_fit.SNAP_HANDS, prompt)
        self.assertIn(look_fit.SNAP_EXPRESSION, prompt)
        self.assertIn(look_fit.SNAP_FRAME, prompt)

    def test_layered_cast_uses_lite_once_with_all_five_items(self):
        ns = pipeline_namespace()
        lite = ns['lite_images']
        lite.MODEL = 'gemini-3.1-flash-lite-image'
        lite.configured.return_value = True
        lite.generate.return_value.png = studio_look(160, 200, (50, 20, 110, 180))
        lite.generate.return_value.usage = {}
        ns['flux_looks'].choose_model.return_value.stem = 'm2'
        ids = ['outer', 'top', 'bottom', 'hat', 'shoes']
        items = [dict(category=i, storage_path=i, name=i) for i in ids]
        items[2]['metadata'] = {'style': {'material': 'denim'}}
        ns['_garment_edit_images'].return_value = [io.BytesIO(lite.generate.return_value.png) for i in ids]
        self.assertTrue(ns['generate_model_look_image']('u', ids, items, '남성'))
        self.assertEqual(len(lite.generate.call_args.args[0]), 6)
        self.assertIn("denim in image 4", lite.generate.call_args.args[1])
        self.assertEqual(lite.generate.call_args.kwargs['ratio'], '4:5')
        self.assertEqual(ns['log_ai_usage'].call_args.args[3]['provider'], 'google')
        ns['flux_looks'].generate.assert_not_called()
        items[2].update(name='슬랙스', metadata={})
        flux = ns['flux_looks']
        flux.MODEL = 'flux-3-image-klein'
        flux.generate.return_value.png = lite.generate.return_value.png
        flux.generate.return_value.usage = {'credits': 1.1}
        self.assertTrue(ns['generate_model_look_image']('u', ids, items, '남성'))
        self.assertEqual(len(flux.generate.call_args.args[0]), 6)
        self.assertEqual(lite.generate.call_count, 1)

    def test_denim_lite_without_flux_keeps_personal_inputs_and_measurements(self):
        for personal in (False, True):
            ns = pipeline_namespace()
            ns['flux_looks'].configured.return_value = False
            ns['flux_looks'].choose_model.return_value.read_bytes.return_value = b'cast'
            ns['flux_looks'].choose_model.return_value.stem = 'f2'
            lite = ns['lite_images']
            lite.MODEL = 'gemini-3.1-flash-lite-image'
            lite.configured.return_value = True
            png = studio_look(160, 200, (50, 20, 110, 180))
            lite.generate.return_value.png = png
            lite.generate.return_value.usage = {}
            ns['_garment_edit_images'].return_value = [io.BytesIO(png)]
            row = dict(category="하의", name="워싱 청바지", storage_path="pants")
            opts = dict(reference_png=b'face', height='164', weight='59', personal=True) if personal else {}
            self.assertTrue(ns['generate_model_look_image']('u', ['p'], [row], '여성', **opts))
            refs, prompt = lite.generate.call_args.args
            self.assertEqual(refs[0], b'face' if personal else b'cast')
            self.assertEqual(len(refs), 2)
            self.assertIn(f'denim in image {len(refs)}', prompt)
            self.assertIn(look_fit.SNAP_FRAME, prompt)
            self.assertIn(look_fit.PERSONAL_LIGHT if personal else look_fit.SNAP_LIGHT, prompt)
            self.assertIn(look_fit.TROUSER_FIT, prompt)
            if personal:
                self.assertIn('164 cm', prompt)
                self.assertIn('59 kg', prompt)
            self.assertIn(lite.MODEL, ns['log_ai_usage'].call_args.args[3]['cache_key'])
            ns['flux_looks'].generate.assert_not_called()
            ns['openai_client'].with_options.assert_not_called()

    def test_denim_no_lite_key_or_missing_product_never_falls_back(self):
        for key in (False, True):
            ns = pipeline_namespace()
            ns['lite_images'].configured.return_value = key
            ns['_garment_edit_images'].return_value = []
            row = dict(category='outer', name='청재킷', storage_path='denim')
            self.assertIsNone(ns['generate_model_look_image']('u', ['j'], [row], 'm'))
            if not key:
                ns['charge_credit'].assert_not_called()
            ns['lite_images'].generate.assert_not_called()
            ns['flux_looks'].generate.assert_not_called()
            ns['openai_client'].with_options.assert_not_called()

    def test_denim_provider_unavailable_preserves_status_and_never_resubmits(self):
        from fastapi import HTTPException
        ns = pipeline_namespace()
        ns['HTTPException'] = HTTPException
        lite = ns['lite_images']
        lite.configured.return_value = True
        lite.MODEL = 'gemini-3.1-flash-lite-image'
        error = RuntimeError('private request')
        error.status_code = 429
        lite.generate.side_effect = error
        ns['_garment_edit_images'].return_value = [io.BytesIO(studio_look(160, 200, (48, 12, 112, 192)))]
        row = dict(category='bottom', name='데님', storage_path='pants')
        logs = io.StringIO()
        with contextlib.redirect_stdout(logs), self.assertRaises(HTTPException) as failure:
            ns['generate_model_look_image']('u', ['p'], [row], 'm', explicit=True)
        self.assertEqual(failure.exception.status_code, 503)
        self.assertIn('일시적으로 제한', failure.exception.detail)
        self.assertIn('http=429', logs.getvalue())
        self.assertNotIn('private request', logs.getvalue())
        lite.generate.assert_called_once()
        ns['flux_looks'].generate.assert_not_called()
        ns['upload_bytes'].assert_not_called()

        with self.assertRaises(HTTPException) as automatic:
            ns['generate_model_look_image']('u', ['p'], [row], 'm', explicit=False)
        self.assertEqual(automatic.exception.detail, failure.exception.detail)
        self.assertEqual(lite.generate.call_count, 2)
        ns['flux_looks'].generate.assert_not_called()

    def test_manual_look_distinguishes_missing_provider_from_credit_limit(self):
        from fastapi import HTTPException
        ns = pipeline_namespace()
        ns['HTTPException'] = HTTPException
        ns['flux_looks'].configured.return_value = False
        with self.assertRaises(HTTPException) as missing:
            self.generate(ns, explicit=True)
        self.assertEqual(missing.exception.status_code, 503)
        ns['charge_credit'].assert_not_called()
        ns['flux_looks'].configured.return_value = True
        ns['charge_credit'].return_value = False
        with self.assertRaises(HTTPException) as limited:
            self.generate(ns, explicit=True)
        self.assertEqual(limited.exception.status_code, 402)
        ns['flux_looks'].generate.assert_not_called()

    def test_no_key_never_charges_or_falls_back(self):
        ns = pipeline_namespace()
        ns['flux_looks'].configured.return_value = False
        self.assertIsNone(self.generate(ns))
        ns['openai_client'].with_options.assert_not_called()
        ns['charge_credit'].assert_not_called()

    def test_personal_face_precedes_pose_and_garments(self):
        ns = pipeline_namespace()
        ns['flux_looks'].configured.return_value = False
        self.generate(ns, personal=True, reference_png=b'profile-photo', height='175', weight='70')
        request = ns['openai_client'].with_options.return_value.images.edit.call_args.kwargs
        self.assertEqual(request['image'][0], ('01-profile.png', b'profile-photo'))
        self.assertEqual(request['image'][1][0], '02-default-look-reference.png')
        self.assertEqual(len(request['image']), 3)
        self.assertEqual(request['image'][1][1], ns['choose_studio_reference'].return_value['path'].read_bytes.return_value)
        ns['_personal_look_framing_reference'].assert_not_called()
        self.assertIn('Do not copy its head yaw, roll, pitch', request['prompt'])
        self.assertIn('same relaxed, varied fashion-snapshot quality', request['prompt'])
        self.assertIn('Image 1 is facial-identity evidence only. Image 2 is the pose and look framing.', request['prompt'])
        self.assertIn('Custom stance.', request['prompt'])
        self.assertIn('175 cm', request['prompt'])
        self.assertIn('70 kg', request['prompt'])
        self.assertIn('average build', request['prompt'])
        self.assertIn('not body shape', request['prompt'])
        self.assertEqual(ns['_garment_edit_images'].call_args.kwargs['start_at'], 3)
        cache_key = ns['supabase_admin'].table.return_value.select.return_value.eq.return_value.eq.call_args.args[1]
        self.assertIn('-personal-body2-facepose1-hair1-', cache_key)

    def test_body_only_personalization_uses_measurements_and_separate_cache(self):
        keys = []
        for weight in ['60', '86']:
            ns = pipeline_namespace()
            ns['flux_looks'].configured.return_value = False
            self.generate(ns, personal=True, reference_png=b'default-character',
                          composition_reference_png=b'default-character', height='174', weight=weight)
            request = ns['openai_client'].with_options.return_value.images.edit.call_args.kwargs
            self.assertEqual(request['image'][0][1], b'head-crop')
            self.assertEqual(request['image'][1][1], b'head-crop')
            self.assertIn(f'174 cm and weight is {weight} kg', request['prompt'])
            self.assertIn('takes priority over both reference images', request['prompt'])
            ns['_personal_look_framing_reference'].assert_called_once_with(b'default-character')
            keys.append(ns['supabase_admin'].table.return_value.select.return_value.eq.return_value.eq.call_args.args[1])
        self.assertNotEqual(*keys)

    def test_all_final_looks_are_branded_once_after_framing(self):
        for cast, kwargs in [
            ('m2', {}), ('f1', {}),
            (None, dict(personal=True, reference_png=b'face')),
            (None, dict(personal=True, height='164', weight='60')),
            (None, dict(reference_png=b'explicit')),
        ]:
            with self.subTest(cast=cast, options=kwargs):
                ns = pipeline_namespace()
                ns['flux_looks'].configured.return_value = bool(cast)
                if cast:
                    flux = ns['flux_looks']
                    flux.MODEL = 'flux-3-image-klein'
                    flux.choose_model.return_value.stem = cast
                    flux.generate.return_value.png = studio_look(160, 200, (48, 12, 112, 192))
                    flux.generate.return_value.usage = {'credits': 1.1}
                    ns['_garment_edit_images'].return_value = [io.BytesIO(b'product')]
                framed = studio_look(160, 200, (48, 22, 112, 182))
                ns['_frame_studio_look'] = MagicMock(return_value=framed)
                ns['stamp_look'] = MagicMock(wraps=stamp_look)
                self.assertEqual(self.generate(ns, **kwargs), 'https://example.test/look.png')
                self.assertEqual(ns['_frame_studio_look'].call_args.kwargs,
                                 dict(match_grey=True, warm_studio=False, snap=True, personal=kwargs.get('personal', False)))
                ns['stamp_look'].assert_called_once_with(framed)
                path, data, mime = ns['upload_bytes'].call_args.args
                self.assertIn('/cast-snap-v2-' if cast else '/model-snap-v2-', path)
                self.assertTrue(path.endswith('-wm1.png'))
                self.assertEqual(mime, 'image/png')
                self.assertEqual(data, stamp_look(framed))

    def test_cache_hit_does_not_rotate_reference_charge_or_generate(self):
        ns = pipeline_namespace([{'image_url': 'https://example.test/cached.png'}])
        self.assertEqual(self.generate(ns), 'https://example.test/cached.png')
        ns['flux_looks'].choose_model.assert_not_called()
        for key in ['choose_studio_reference', 'charge_credit', 'upload_bytes']:
            ns[key].assert_not_called()
        ns['openai_client'].with_options.assert_not_called()

    def test_explicit_reference_remains_the_input(self):
        ns = pipeline_namespace()
        ns['flux_looks'].configured.return_value = False
        self.generate(ns, reference_png=b'explicit-reference')
        ns['choose_studio_reference'].assert_not_called()
        request = ns['openai_client'].with_options.return_value.images.edit.call_args.kwargs
        self.assertEqual(request['image'][0][1], b'explicit-reference')


if __name__ == '__main__':
    unittest.main()
