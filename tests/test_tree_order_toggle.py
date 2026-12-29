"""User 2026-12-29 "패시브트리 순서 안나오는 버전도 보였으면": the passive tree can hide the take order (number
badges, branch colours, circled branch numbers, the order list) and keeps the choice."""
import os
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'app'))
sys.path.insert(0, str(Path(__file__).resolve().parent))


class OrderToggle(unittest.TestCase):
    def test_off_hides_every_order_mark_and_is_saved(self):
        from test_overlay_align import load_tree
        t = load_tree()
        if not t:
            self.skipTest('tree data missing')
        try:
            import tkinter as tk
            root = tk.Tk()
        except Exception:
            self.skipTest('no display')
        from poe2coach.ui import tree_view as TV
        path = t.path_to('Ranger', [], t.find('Heavy Buffer')[0].key)

        class B:
            class_name = 'Ranger'
            nodes = sorted(path)
            weapon_nodes = []
            weapon_sets = {}

        class Settings:
            tree_order = True
            saved = 0

            def save(self):
                Settings.saved += 1

        class S:
            build = B()
            build_xml = None
            engine_ok = False
            gear_put = 0
            settings = Settings()

            def status(self, _t):
                pass

            def gear_is_mine(self):
                return True

        class Page:
            read_nodes = set()
            _saved_cls = None

            def winfo_toplevel(self):
                return root

            def _saved_label(self):
                pass
        try:
            with tempfile.TemporaryDirectory() as tmp, mock.patch.dict(os.environ, {'LOCALAPPDATA': tmp}):
                w = TV.TreeWindow(Page(), S(), t)
                root.update()
                self.assertTrue(w.order)                                 # the build has a take order
                self.assertTrue(w.order_box.winfo_ismapped())
                on_tip = w.branches and w._branch_colour(w._branch_tip(w.branches[0]))
                w.order_on.set(False)
                w._order_toggled()
                root.update()
                self.assertFalse(S.settings.tree_order)
                self.assertGreaterEqual(Settings.saved, 1)
                self.assertFalse(w.order_box.winfo_ismapped())
                self.assertEqual(w.c.find_withtag('branchnum'), ())
                self.assertEqual(w.c.find_withtag('ordernum'), ())
                self.assertFalse(w._numbers_on())
                if w.branches:
                    self.assertIsNotNone(on_tip)
                    self.assertIsNone(w._branch_colour(w._branch_tip(w.branches[0])))
                w.close()
                w2 = TV.TreeWindow(Page(), S(), t)                       # opened again: still off
                root.update()
                self.assertFalse(w2.order_on.get())
                self.assertFalse(w2.order_box.winfo_ismapped())
                w2.order_on.set(True)
                w2._order_toggled()
                root.update()
                self.assertTrue(S.settings.tree_order)
                self.assertTrue(w2.order_box.winfo_ismapped())
        finally:
            root.destroy()


if __name__ == '__main__':
    unittest.main()
