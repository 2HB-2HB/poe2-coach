"""Home 2026-12-23: one icon family. Every menu page has a line icon (normal + gold selected) in all sizes, and
every tier-gap stat has a vector glyph."""
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'app'))

from poe2coach import paths, tier_gap as G  # noqa: E402


class Icons(unittest.TestCase):
    def test_every_page_has_line_icons(self):
        from poe2coach.ui import app as A
        for _g, _i, classes in A.GROUPS:
            for cls in classes:
                for suf in ('', '-sel'):
                    for s in (18, 20, 24, 32):
                        self.assertTrue((paths.PACKAGE / 'assets' / f'line-{cls.icon}{suf}-{s}.png').is_file(),
                                        (cls.title, suf, s))

    def test_every_stat_has_a_glyph(self):
        from poe2coach.ui import stat_icons
        self.assertLessEqual(set(G.STATS), set(stat_icons.TINT))
        try:
            import tkinter as tk
            root = tk.Tk()
        except Exception:
            self.skipTest('no display')
        c = tk.Canvas(root)
        for k in G.STATS:
            stat_icons.draw(c, k, 0, 0, 20)
        self.assertGreater(len(c.find_all()), len(G.STATS) * 2)
        root.destroy()


class F7WeaponDps(unittest.TestCase):
    # home 1.9.5: the in-game F7 card had no DPS line for a weapon (the app tab had it)
    def test_bow_card_view_has_dps(self):
        from poe2coach import evaluate
        from poe2coach.market import price_view
        bow = ('Item Class: Bows\nRarity: Rare\nDoom Guide\nArtillery Bow\n--------\n'
               'Physical Damage: 122-222 (augmented)\nLightning Damage: 1-14 (augmented)\n'
               'Critical Hit Chance: 5.00%\nAttacks per Second: 1.15\n--------\nItem Level: 51\n--------\n'
               '101% increased Physical Damage\n')
        v = price_view.build(evaluate.read(bow), 'L', 'Doom Guide')
        self.assertAlmostEqual(v['dps']['phys'], 197.8, places=1)
        self.assertAlmostEqual(v['dps']['total'], 206.4, places=1)
        ring = 'Item Class: Rings\nRarity: Rare\nA\nSapphire Ring\n--------\nItem Level: 50\n--------\n+20 to maximum Life\n'
        self.assertIsNone(price_view.build(evaluate.read(ring), 'L', 'A')['dps'])

    def test_overlays_are_not_hidden_from_player_screenshots(self):
        # only our own F6 read leaves them out (hidden_from_capture around grab)
        from poe2coach.win import winapi
        src = Path(winapi.__file__).read_text(encoding='utf-8')
        body = src.split('def exclude_from_capture', 1)[1].split('class hidden_from_capture', 1)[0]
        self.assertNotIn('SetWindowDisplayAffinity', body)
        self.assertIn('with hidden_from_capture():', src.split('def grab(', 1)[1].split('def ocr_box', 1)[0])


if __name__ == '__main__':
    unittest.main()
