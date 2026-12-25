"""OCR misread simulation guard (2026-12-25): a damaged name must never come out as ANOTHER name shown as sure."""
import random
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'app'))
sys.path.insert(0, str(ROOT / 'tools'))

import ocr_sim  # noqa: E402
from poe2coach.market import reward_pick as R  # noqa: E402


class Sim(unittest.TestCase):
    def test_no_sure_wrong_names(self):
        rnd = random.Random(7)
        forms = R._offline_forms()
        names = {}
        for n, en, shown in forms:
            if R._HANGUL.search(shown) and len(shown.replace(' ', '')) >= 3:
                names.setdefault(en, shown)
        ocr_sim.shown_of.update(names)
        exact = {n: en for n, en, _s in forms}
        pick = rnd.sample(sorted(names.items()), 250)
        bad = []
        for en, shown in pick:
            for kind, dmg in ocr_sim.damages(shown, rnd).items():
                line = rnd.choice(ocr_sim.COUNTS) + dmg
                if ocr_sim.classify(R.find_choices(line, forms), en, dmg, exact) == 'wrong':
                    bad.append((kind, shown, dmg))
        self.assertEqual(bad, [])

    def test_unread_mark_one_fit(self):
        forms = R._offline_forms()
        got = R.find_choices('3x 신성? 오브', forms)
        self.assertEqual(got[0]['en'], 'Divine Orb')
        self.assertFalse(got[0].get('ambiguous'))
        self.assertEqual(got[0]['count'], 3)

    def test_short_name_inside_longer_is_not_sure(self):
        forms = R._offline_forms()
        got = R.find_choices('적응형 기폭', forms)
        self.assertTrue(not got or got[0]['shown'] != '기폭' or got[0].get('ambiguous'))


if __name__ == '__main__':
    unittest.main()
