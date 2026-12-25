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


class PassiveMark(unittest.TestCase):
    def test_one_fit_node_name(self):
        import os
        tf = os.environ.get('POE2COACH_TREE')
        if not tf or not Path(tf).exists():
            self.skipTest('no tree file')
        from poe2coach.passive import tree as T, triangulate as G
        t = T.load(Path(tf))
        got = G.nodes_from_ocr(t, '토템 ?명력')
        self.assertTrue(got and all(n.ko == '토템 생명력' for n in got))


class ExactFirst(unittest.TestCase):
    def test_exact_line_beats_marked_line(self):
        """review 08cbb16: 생명력 (exact) + 토템 ?명력 (mark) -> the exact one, in either order."""
        from poe2coach.passive import triangulate as G
        idx = {'생명력': ['A'], '토템생명력': ['B']}
        self.assertEqual(G.nodes_from_ocr(None, '생명력\n토템 ?명력', idx), ['A'])
        self.assertEqual(G.nodes_from_ocr(None, '토템 ?명력\n생명력', idx), ['A'])
        self.assertEqual(G.nodes_from_ocr(None, '토템 ?명력', idx), ['B'])


if __name__ == '__main__':
    unittest.main()
