"""Gem names: one Korean name per gem everywhere (home 2026-12-25: the tooltip said "기습 공격", the list and the
status line "실명 I", the 0.x name before Blind I was renamed Surprise Attack)."""
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'app'))

from poe2coach import datastore  # noqa: E402


class GameNames(unittest.TestCase):
    def test_renamed_gems_use_the_game_name(self):
        self.assertEqual(datastore.ko_name('Surprise Attack'), '기습 공격')
        self.assertEqual(datastore.ko_name('Elemental Confluence'), '원소 합일')
        self.assertEqual(datastore.ko_name('Compound Fracture'), '복합 분열')

    def test_every_gem_list_name_is_the_live_name(self):
        live = {k: v for k, v in datastore.load('ko_gem_names_live.json').items() if not k.startswith('_')}
        self.assertGreater(len(live), 600)
        wrong = {en: (datastore.ko_name(en), ko) for en, ko in live.items() if datastore.ko_name(en) != ko}
        self.assertEqual(wrong, {})

    def test_old_names_still_read(self):
        al = datastore.gem_aliases()
        self.assertEqual(al['실명 I'], 'Surprise Attack')                # old copies / guides
        self.assertEqual(al['기습 공격'], 'Surprise Attack')
        from poe2coach.items import korean
        self.assertEqual(korean.tables()['gems']['기습 공격'], 'Surprise Attack')


class TipPlace(unittest.TestCase):
    def test_tip_stays_inside_the_coach_window(self):
        from poe2coach.ui.gem_tip import tip_spot
        win = (3440, 0, 4720, 800)                       # coach on the right monitor
        x, y = tip_spot(3800, 400, 400, 300, win)
        self.assertEqual((x, y), (3818, 390))            # right of the mouse
        x, _y = tip_spot(4600, 400, 400, 300, win)
        self.assertEqual(x, 4600 - 18 - 400)             # no room right: left of the mouse
        x, _y = tip_spot(3460, 400, 1250, 300, win)
        self.assertGreaterEqual(x, 3440)                 # never past the window's left edge (other monitor)
        _x, y = tip_spot(3800, 780, 400, 300, win)
        self.assertLessEqual(y + 300, 800)


if __name__ == '__main__':
    unittest.main()
