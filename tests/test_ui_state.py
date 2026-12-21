import sys
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'app'))
from poe2coach.ui import ui_state  # noqa: E402


class TreeView(unittest.TestCase):
    def test_kept_per_build(self):
        s = mock.Mock(ui_state={'page': '시세'})
        ui_state.set_tree_view(s, 'b1:Ranger', (0.123456789, 10.0, -20.5))
        self.assertEqual(ui_state.tree_view(s, 'b1:Ranger'), [0.12346, 10.0, -20.5])
        self.assertIsNone(ui_state.tree_view(s, 'b2:Witch'))
        self.assertEqual(s.ui_state['page'], '시세')            # other state untouched


class Notebooks(unittest.TestCase):
    def test_tab_choice_comes_back(self):
        import tkinter as tk
        from tkinter import ttk
        try:
            root = tk.Tk()
        except tk.TclError:
            self.skipTest('no display')
        root.withdraw()
        try:
            content = tk.Frame(root)
            nb = ttk.Notebook(content)
            for t in ('a', 'b', 'c'):
                nb.add(ttk.Frame(nb), text=t)
            nb.select(2)
            app = mock.Mock(content=content, root=root, pages={}, current_page=None)
            app.state.settings.ui_state = {}
            st = ui_state.capture(app)
            self.assertEqual(st['tabs'][str(nb)], 2)
            nb.select(0)
            app.state.settings.ui_state = st
            ui_state.restore(app)
            self.assertEqual(nb.index(nb.select()), 2)
        finally:
            root.destroy()


if __name__ == '__main__':
    unittest.main()
