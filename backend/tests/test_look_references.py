from collections import Counter
import unittest

from PIL import Image

from backend.app import look_fit
from backend.app import look_references as references


class StudioReferenceTest(unittest.TestCase):
    def setUp(self):
        references._DECKS.clear()

    def test_catalog_has_decodable_male_and_female_images_and_sources(self):
        catalog = references.reference_catalog()
        self.assertEqual(len(catalog), 35)
        self.assertEqual(sum(row['gender'] == 'm' for row in catalog), 14)
        self.assertEqual(sum(row['gender'] == 'f' for row in catalog), 21)
        self.assertNotIn('be57aa6882dd4337ac5bb696e15b6d74', {row['id'] for row in catalog})
        for row in catalog:
            with self.subTest(reference=row['id']):
                with Image.open(references.REFERENCE_DIR / row['file']) as image:
                    image.verify()
                self.assertTrue(row['ai_label_verified'])
                self.assertTrue(row['source_page'].startswith('https://www.musinsa.com/snap/'))

    def test_gender_deck_exhausts_before_repeating_and_does_not_repeat_at_boundary(self):
        excluded = {
            '3d24c3cb280a4b26948dc804e7470418', '3e378c65500646858285b425c99e2397',
            'a166772285ac4d5a83ade8df37fc094d', '0ca460e517024b50b6032545a534377a',
        }
        for gender in ('m', 'f'):
            eligible = {row['id'] for row in references.reference_catalog() if row['gender'] == gender} - excluded
            draws = [references.choose_studio_reference(gender, 'person-a') for _ in range(80)]
            for i in range(0, len(draws), 20):
                self.assertEqual(Counter(r['group'] for r in draws[i:i+20]), dict(front=16, angle=3, walk=1))
            self.assertFalse(any(a['group'] == b['group'] == 'walk' for a, b in zip(draws, draws[1:])))
            self.assertEqual({row['id'] for row in draws}, eligible)
            self.assertEqual(len({r['pose_note'] for r in draws}), len({(r['pose'], r['alternate']) for r in draws}))
            for group in ('front', 'angle', 'walk'):
                ids = [r['id'] for r in draws if r['group'] == group]
                count = len(set(ids))
                self.assertEqual(len(set(ids[:count])), count)
                if count > 1:
                    self.assertNotEqual(ids[count-1], ids[count])

    def test_front_poses_have_distinct_directions_for_each_stance(self):
        for gender, expected in [('m', 16), ('f', 26)]:
            draws = [references.choose_studio_reference(gender, 'a', '자연스럽게 서 있기') for _ in range(60)]
            self.assertEqual(len({r['pose_note'] for r in draws}), expected)
            self.assertEqual(len({look_fit.pose_direction(r) for r in draws}), expected)
            previous = None
            variants = {}
            for row in draws:
                label = row['pose']
                family, alternate = references._FRONT_VARIANTS[label]
                self.assertNotEqual(family, previous)
                previous = family
                self.assertIn('camera', row['pose_note'])
                self.assertIn(alternate if row['alternate'] else references._STANCE[label], row['pose_note'])
                if label in variants:
                    self.assertNotEqual(variants[label], row['alternate'])
                variants[label] = row['alternate']
                self.assertNotIn('Cross the ankles', look_fit.pose_direction(row))

    def test_manual_choices_do_not_consume_automatic_slots(self):
        for pose, group in [('자연스럽게 서 있기', 'front'), ('한 걸음 걷기', 'walk'), ('편안하게 기대기', 'angle')]:
            row = references.choose_studio_reference('m', 'person-a', pose)
            self.assertEqual(row['group'], group)
            self.assertTrue(row['pose_note'])
        self.assertEqual(references._DECKS[('person-a', 'm')][0], [])

    def test_unknown_gender_keeps_existing_fallback(self):
        self.assertIsNone(references.choose_studio_reference('u', 'person-a'))

    def test_accounts_have_independent_bounded_decks(self):
        first = references.choose_studio_reference('m', 'person-a')
        references.choose_studio_reference('m', 'person-b')
        self.assertEqual(len(references._DECKS[('person-a', 'm')][0]), 19)
        self.assertEqual(references._DECKS[('person-a', 'm')][1][first['group']][1], first['pose'])
        for index in range(260):
            references.choose_studio_reference('m', str(index))
        self.assertEqual(len(references._DECKS), 256)
