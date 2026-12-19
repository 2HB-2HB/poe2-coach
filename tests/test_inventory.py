"""Item tab inventory grid (user ask 2026-12-19): read/pasted items fill a game-like grid and stay there."""
import os
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'app'))

from poe2coach.ui import inventory_grid as G   # noqa: E402

BOOTS = 'Item Class: Boots\nRarity: Rare\nDoom Stride\nStacked Sabatons\n--------\nItem Level: 82\n'


class Spots(unittest.TestCase):
    def test_column_first_and_full(self):
        items = []
        for _ in range(G.COLS * 2):
            spot = G.free_spot(items, 1, 5)
            if spot is None:
                break
            items.append({'x': spot[0], 'y': spot[1], 'w': 1, 'h': 5})
        self.assertEqual(len(items), G.COLS)
        self.assertIsNone(G.free_spot(items, 1, 1))
        self.assertEqual(G.free_spot([{'x': 0, 'y': 0, 'w': 2, 'h': 2}], 1, 1), (0, 2))


class Grid(unittest.TestCase):
    def test_add_once_remove_and_keep(self):
        import tkinter as tk
        os.environ['LOCALAPPDATA'] = tempfile.mkdtemp()
        try:
            root = tk.Tk()
        except tk.TclError:
            self.skipTest('no display')
        try:
            from poe2coach import evaluate
            from poe2coach.ui.game_icons import Icons
            picked = []
            g = G.InventoryGrid(root, Icons(root), picked.append)
            item = evaluate.read(BOOTS).item
            a = g.add(BOOTS, item)
            self.assertEqual((a['w'], a['h']), (2, 2))
            self.assertIs(g.add(BOOTS, item), a)                 # the same copy is not added twice
            self.assertEqual(len(G.load()), 1)                   # kept for the next start
            g._click(type('E', (), {'x': 10, 'y': 10})())
            self.assertEqual(picked, [a])
            g.remove(a)
            self.assertEqual(G.load(), [])
        finally:
            root.destroy()


if __name__ == '__main__':
    unittest.main()
