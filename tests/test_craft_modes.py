"""Craft coach: the real item and the practice (sim) item keep their own targets and advice (review 59c0ac0)."""
import json
import os
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'app'))
sys.path.insert(0, str(Path(__file__).resolve().parent))

from test_value_mods import BOOTS  # noqa: E402

ODD = ('Item Class: Boots\nRarity: Rare\nOdd Thing\nNo Such Sabatons\n--------\nItem Level: 82\n--------\n'
       '+10 to maximum Life\n')


class CraftModes(unittest.TestCase):
    def setUp(self):
        import tkinter as tk
        os.environ['LOCALAPPDATA'] = tempfile.mkdtemp()
        try:
            self.root = tk.Tk()
        except tk.TclError:
            self.skipTest('no display')
        from poe2coach.ui.app import App
        self.app = App(self.root)
        self.p = self.app.pages['제작 코치']

    def tearDown(self):
        root = getattr(self, 'root', None)
        if root is not None:
            root.destroy()

    def test_practice_targets_never_change_the_real_ones(self):
        from poe2coach.ui import page_craft
        p = self.p
        p.receive(BOOTS)
        base = p.item.base
        keys = [(r['group'], r['side']) for r in p.rows]
        a, b = keys[0], keys[1]
        p.chosen = {a: None}
        p.save_targets()
        p.advise()
        self.assertEqual(p.last_kind, 'real')

        p.set_mode('sim')
        w = p._sim
        w.new_item(base)
        self.assertEqual(p.item_kind, 'sim')
        self.assertEqual(set(p.chosen), {a})               # starts from a copy of the real targets
        p.clear_targets()
        p.chosen = {b: None}
        p.save_targets()
        self.assertEqual(p.last_kind, 'sim')
        w.act('transmute')
        undo = len(w.undo)

        real = json.loads(page_craft._targets_file('real').read_text(encoding='utf-8'))
        self.assertEqual([tuple(t[:2]) for t in real[base]['targets']], [a])

        # a real copy (F10 path) while practising goes back to the real item and its own targets
        p.receive(BOOTS)
        self.assertEqual(p.mode, 'real')
        self.assertEqual(p.item_kind, 'real')
        self.assertEqual(set(p.chosen), {a})
        self.assertEqual(p.last_kind, 'real')
        self.assertIsNotNone(w.item)                        # practice item and undo kept
        self.assertEqual(len(w.undo), undo)

        p.set_mode('sim')
        self.assertEqual(set(p.chosen), {b})
        self.assertEqual(p.last_kind, 'sim')

    def test_unsupported_base_gives_no_new_advice(self):
        p = self.p
        p.receive(BOOTS)
        p.chosen = {(p.rows[0]['group'], p.rows[0]['side']): None}
        p.advise()
        before, chosen = p.item, dict(p.chosen)
        p.receive(ODD)
        self.assertIs(p.item, before)                      # last good item and its targets stay
        self.assertEqual(p.chosen, chosen)
        self.assertTrue(p.last_error)
        self.assertIn('Stacked Sabatons', p.real_text)
        p.receive(BOOTS)
        self.assertIsNone(p.last_error)


if __name__ == '__main__':
    unittest.main()
