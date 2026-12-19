"""Screen-reading survey fixes (2026-12-19): fuzzy Korean names, OCR size limit tiles, unrevealed desecrated lines."""
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'app'))


class Fuzzy(unittest.TestCase):
    def setUp(self):
        from poe2coach.market import reward_pick as R
        self.R = R
        self.forms = R.name_forms(['Chaos Orb', 'Divine Orb', 'Exalted Orb', 'Orb of Annulment'])

    def test_one_letter_misread_is_a_guess_and_never_starred(self):
        R = self.R
        found = R.find_choices('카오수 오브 x3', self.forms)
        self.assertEqual(found[0]['en'], 'Chaos Orb')
        self.assertTrue(found[0]['fuzzy'] < R.FUZZY_SURE)
        self.assertEqual(found[0]['count'], 3)
        rows = [(0, 0, 100, 20, '카오수 오브 x3'), (0, 30, 100, 50, '소멸의 오브 x1')]
        table = {'Chaos Orb': (10.0, 'c'), 'Orb of Annulment': (1.0, 'c')}
        tags = R.row_tags(rows, self.forms, table, {'unit': 'chaos'})
        self.assertTrue(tags[0]['guess'])
        self.assertTrue(tags[0]['label'].startswith('추정'))
        self.assertFalse(any(g.get('best') for g in tags))      # the guess is priced higher: no gold mark
        card = R.card_rows(R.rank(R.find_choices('카오수 오브 x3\n소멸의 오브 x1', self.forms), table),
                           {'unit': 'chaos'}, near={'Chaos Orb', 'Orb of Annulment'})
        self.assertFalse(any(t.startswith('★') for t, _s in card))
        self.assertTrue(any('추정' in t for t, _s in card))

    def test_unrelated_words_and_exact_names(self):
        R = self.R
        self.assertEqual(R.find_choices('화염 저항 +30%', self.forms), [])
        exact = R.find_choices('엑잘티드 오브 2개', self.forms)
        self.assertNotIn('fuzzy', exact[0])
        self.assertGreater(R.similarity('신성한오브', '신성환오브'), R.FUZZY_OK)


class Tiles(unittest.TestCase):
    def test_4k_split_under_limit(self):
        from poe2coach.win.winapi import ocr_tiles, OCR_MAX
        tiles = ocr_tiles((0, 0, 3840, 2160))
        self.assertTrue(all(r - l <= OCR_MAX and b - t <= OCR_MAX for l, t, r, b in tiles))
        self.assertEqual(min(t[0] for t in tiles), 0)
        self.assertEqual(max(t[2] for t in tiles), 3840)
        self.assertEqual(ocr_tiles((0, 0, 2560, 1440)), [(0, 0, 2560, 1440)])


class Unrevealed(unittest.TestCase):
    def test_korean_unrevealed_line_side(self):
        from poe2coach.craft import coach
        from poe2coach.items import reader
        it = reader.read('Item Class: Rings\nRarity: Rare\nX Y\nRuby Ring\n--------\nItem Level: 82\n--------\n'
                         '+12 to maximum Life\n훼손된 접두어\n')
        st = coach.analyze(it, [])
        hid = [s for s in st.slots if s.unrevealed]
        self.assertEqual(len(hid), 1)
        self.assertEqual(hid[0].side, 'prefix')
        self.assertFalse(any('번역하지 못한' in p for p in st.problems))


if __name__ == '__main__':
    unittest.main()
