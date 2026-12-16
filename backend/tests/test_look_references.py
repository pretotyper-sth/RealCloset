import unittest

from PIL import Image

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
        for gender, count in (('m', 12), ('f', 19)):
            eligible = {row['id'] for row in references.reference_catalog() if row['gender'] == gender} - excluded
            first = [references.choose_studio_reference(gender, 'person-a') for _ in range(count)]
            second = references.choose_studio_reference(gender, 'person-a')
            self.assertEqual({row['id'] for row in first}, eligible)
            self.assertIn(second['id'], eligible)
            self.assertTrue(all(row['gender'] == gender for row in first))
            self.assertNotEqual(first[-1]['id'], second['id'])

    def test_unknown_gender_keeps_existing_fallback(self):
        self.assertIsNone(references.choose_studio_reference('u', 'person-a'))

    def test_accounts_have_independent_bounded_decks(self):
        first = references.choose_studio_reference('m', 'person-a')
        references.choose_studio_reference('m', 'person-b')
        self.assertEqual(len(references._DECKS[('person-a', 'm')][0]), 11)
        self.assertEqual(references._DECKS[('person-a', 'm')][1], first['id'])
        for index in range(260):
            references.choose_studio_reference('m', str(index))
        self.assertEqual(len(references._DECKS), 256)
