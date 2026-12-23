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


if __name__ == '__main__':
    unittest.main()
