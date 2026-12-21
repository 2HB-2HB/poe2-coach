"""Trees drawn as pictures inside the app (user ask 2026-12-18): passive tree in the 패시브 길 tab, atlas tree in
the 아틀라스 tab, with game icons once zoomed in."""
import os
import sys
import tempfile
import unittest
from unittest import mock

sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..', 'app'))
sys.path.insert(0, os.path.dirname(__file__))


class AtlasModel(unittest.TestCase):
    def test_trees_points_and_planning(self):
        from poe2coach.passive import atlas_tree as A
        t = A.load()
        self.assertEqual(len(t.starts), 7)
        self.assertEqual(t.points['core'], 75)
        k = next(k for k, n in t.nodes.items() if n.kind == 'keystone' and n.tree == 'core')
        plan = t.toggle(set(), k)
        self.assertIn(k, plan)
        self.assertEqual(t.connected(plan), plan)            # the path to it came along
        self.assertNotIn(k, t.toggle(plan, k))
        um = next(k for k, n in t.nodes.items() if n.tree == 'unique_maps')
        self.assertEqual(t.toggle(set(), um), set())          # free map nodes: nothing to plan
        with tempfile.TemporaryDirectory() as tmp, mock.patch.dict(os.environ, {'LOCALAPPDATA': tmp}):
            A.save_plan(plan, 'L')
            self.assertEqual(A.load_plan('L'), plan)
            self.assertEqual(A.load_plan('other'), set())


class Pictures(unittest.TestCase):
    def setUp(self):
        import tkinter as tk
        try:
            self.root = tk.Tk()
        except tk.TclError:
            self.skipTest('no display')

    def tearDown(self):
        self.root.destroy()

    def test_art_sizes(self):
        from poe2coach.ui import tree_art as tart
        from poe2coach import paths
        for folder in (tart.ART, paths.DATA / 'atlas_art'):
            art = tart.Art(self.root, folder)
            self.assertTrue(art.ok, folder)
            name = next(iter(art.icons))
            img = art.icon(name, 24)
            self.assertLessEqual(abs(int(img.width()) - 24), 3)
            self.assertIsNotNone(art.frame('notable', 'on', 56))
        self.assertEqual(tart.nearest(48, 100)[0], 96)
        # passive tree: icon and frame always keep the game's proportion (home test 1.0.61: icons spilled over)
        art = tart.Art(self.root)
        name = next(iter(art.icons))
        for px in range(16, 400, 7):
            fimg, iimg = art.node('notable', 'on', name, px)
            ratio = iimg.width() / fimg.width()
            self.assertTrue(0.6 <= ratio <= 0.75, (px, ratio))

    def test_atlas_view_click_and_card(self):
        import tkinter as tk
        from poe2coach.ui.atlas_view import AtlasTreeView
        from poe2coach.ui.common import Settings

        class S:
            settings = Settings()
        with tempfile.TemporaryDirectory() as tmp, mock.patch.dict(os.environ, {'LOCALAPPDATA': tmp}):
            f = tk.Frame(self.root)
            f.pack(fill='both', expand=True)
            v = AtlasTreeView(f, S())
            self.root.update()
            k = next(k for k, n in v.t.nodes.items() if n.kind == 'notable' and n.tree == 'abyss')
            v.click(k)
            self.assertIn(k, v.plan)
            title, kind, body = v.node_card(k)
            self.assertIn('심연', kind)
            v.zoom(4.0, 10, 10)
            v.zoom(4.0, 10, 10)
            self.assertIsNotNone(v._art_key)                 # zoomed in: pictures
            self.assertNotIn('휠', v.hover_var.get())       # no standing how-to hint
            # search box sits on the tree (top-right), Enter again = next hit (user 2026-12-20)
            v.q.set('성소')
            v.search()
            first = v.hover_var.get()
            self.assertIn('1/', first)
            v.search()
            self.assertIn('2/', v.hover_var.get())
            self.assertNotEqual(first, v.hover_var.get())
            self.assertTrue([w for w in v.c.place_slaves() if isinstance(w, tk.Frame)])   # on the tree canvas
            v.close()

    def test_passive_tree_in_a_frame_with_pictures(self):
        import tkinter as tk
        from test_overlay_align import load_tree
        t = load_tree()
        if t is None:
            self.skipTest('no tree file')
        from poe2coach.ui.tree_view import TreeWindow
        root = self.root
        goal = t.find('Heavy Buffer')[0].key
        real = set(t.path_to('Ranger', [], goal)[:5])

        asc = [k for k, raw in t.raw.items() if raw.get('ascendancyId') == 'Ranger1' and k in t.nodes]

        class B:
            class_name = 'Ranger'
            ascendancy = 'Deadeye'
            nodes = sorted(real) + asc[:3]
            weapon_nodes = []

        class S:
            build = B()
            build_xml = b''
            engine_ok = False
            gear_put = 0

            def status(self, _t):
                pass

        class Page:
            read_nodes = set(real)
            _saved_cls = None

            def winfo_toplevel(self):
                return root

            def _saved_label(self):
                pass
        with tempfile.TemporaryDirectory() as tmp, mock.patch.dict(os.environ, {'LOCALAPPDATA': tmp}):
            f = tk.Frame(root)
            f.pack(fill='both', expand=True)
            w = TreeWindow(Page(), S(), t, parent=f)
            root.update()
            self.assertTrue(w.embedded)
            self.assertEqual(w.asc, set(asc))                     # ascendancy drawn in the centre circle
            self.assertTrue(w.asc_taken)
            title, kind, _stats = w.node_info(asc[0])
            self.assertIn('전직 노드', kind)
            before = set(w.plan)
            w.click(asc[0])
            self.assertEqual(w.plan, before)                      # shown, not planned
            w.zoom(0.3 / w.scale, 0, 0)
            k = next(iter(real))
            w.center_on(k)
            w._apply_art()
            self.assertIsNotNone(w._art_key)
            ic, fr, _rg, _look = w.shown[k]                        # pictures only for nodes in view
            self.assertEqual(w.c.itemcget(fr, 'state'), 'normal')
            self.assertLess(len(w.shown), len(w.pics) // 3)
            w.zoom(0.05 / w.scale, 0, 0)                      # zoomed out: plain circles again
            self.assertIsNone(w._art_key)
            self.assertNotIn(k, w.shown)
            if w.raster:                                       # one picture holds every link and circle
                self.assertLess(len(w.c.find_all()), 200)
                self.assertTrue(w.raster.covers())
                x0, y0, x1, y1 = w._box(k)
                self.assertEqual(w._node_at((x0 + x1) / 2, (y0 + y1) / 2), k)
            else:
                self.assertEqual(w.c.itemcget(w.items[k], 'state'), 'normal')
            w.close()
            # my tree not read yet (the build's tree stands in): 갈래길 still show, numbered (user 2026-12-20)
            Page.read_nodes = set()
            w = TreeWindow(Page(), S(), t, parent=f)
            root.update()
            self.assertTrue(w.from_build)
            w.show.set('guide')
            w.recolor()
            self.assertIn('내 트리 미등록', w.count_var.get())          # no overlap / left counts (review 99b58f5)
            self.assertNotIn('겹침', w.count_var.get())
            w.show.set('both')
            w.recolor()
            self.assertTrue(w.branches)
            self.assertTrue(w._branches_todo())
            w._branch_marks()
            self.assertTrue(w.c.find_withtag('branchnum'))
            # every drawn node: its parent is drawn (or the start), touches it and has a lower number (2026-12-21)
            for k in w.guide:
                if k not in w.order:
                    continue
                p = w.parent[k]
                self.assertIn(p, t.adj[k])
                self.assertTrue(p == w.start or w.order[p][0] < w.order[k][0], k)
                if k in w.step_of and w.branch_of.get(p) == w.branch_of[k]:
                    self.assertLess(w.step_of[p], w.step_of[k])
            # one number series: zoomed in the badges read "갈래-순서" and the circles go away
            k = next(k for k in w.guide if k in w.step_of)
            self.assertEqual(w._badge_text(k), f'{w.branch_of[k] + 1}-{w.step_of[k]}')
            w.zoom(0.3 / w.scale, 0, 0)
            w.center_on(k)
            w._apply_art()
            if w.order_items:
                self.assertFalse(w.c.find_withtag('branchnum'))
            w.close()

    def test_tk_arc_angles_to_pillow(self):
        from poe2coach.ui.tree_raster import tk_arc_to_pil
        self.assertEqual(tk_arc_to_pil(0, 90), (-90, 0))        # Tk: 3 o'clock up to 12 = Pillow -90..0
        self.assertEqual(tk_arc_to_pil(30, -60), (-30, 30))   # -30..30 either way


if __name__ == '__main__':
    unittest.main()
