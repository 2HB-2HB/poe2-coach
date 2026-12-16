"""My real tree kept across restarts (merged F6 reads), in-app planned tree, next-node ranking, tree window smoke."""
import os
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'app'))
sys.path.insert(0, str(ROOT / 'tests'))

from poe2coach import my_tree_store                     # noqa: E402
from poe2coach.passive import planner as P              # noqa: E402
from test_overlay_align import load_tree                # noqa: E402


class Store(unittest.TestCase):
    def test_merge_reads_and_survive_restart(self):
        with tempfile.TemporaryDirectory() as tmp, mock.patch.dict(os.environ, {'LOCALAPPDATA': tmp}):
            self.assertEqual(my_tree_store.load('Ranger'), set())
            got = my_tree_store.add_read('Ranger', {'1', '2', '3'}, visible={'1', '2', '3', '4'})
            self.assertEqual(got, {'1', '2', '3'})
            # second read sees another part of the tree: 3 is off screen (kept), 2 on screen and not lit (removed)
            got = my_tree_store.add_read('Ranger', {'1', '5'}, visible={'1', '2', '5', '6'})
            self.assertEqual(got, {'1', '3', '5'})
            # a failed read (nothing found) never wipes the saved tree
            self.assertEqual(my_tree_store.add_read('Ranger', set(), visible={'1', '3', '5'}), {'1', '3', '5'})
            self.assertEqual(my_tree_store.load('Ranger'), {'1', '3', '5'})       # read back from disk
            self.assertEqual(my_tree_store.info('Ranger')['reads'], 2)
            self.assertEqual(my_tree_store.load('Witch'), set())                  # per class
            my_tree_store.save_plan('Ranger', {'1', '3', '5', '9'})
            self.assertEqual(my_tree_store.load_plan('Ranger'), {'1', '3', '5', '9'})
            self.assertEqual(my_tree_store.load('Ranger'), {'1', '3', '5'})       # plan never touches the real tree
            my_tree_store.clear('Ranger')
            self.assertEqual(my_tree_store.load('Ranger'), set())


class Plan(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.t = load_tree()

    def setUp(self):
        if not self.t:
            self.skipTest('tree data missing')

    def test_click_adds_path_and_removes_branch(self):
        t = self.t
        goal = t.find('Heavy Buffer')[0].key
        plan = P.add_node(t, 'Ranger', set(), goal)
        self.assertIn(goal, plan)
        self.assertEqual(plan, set(t.path_to('Ranger', [], goal)))
        first = t.path_to('Ranger', [], goal)[0]
        self.assertEqual(P.remove_node(t, 'Ranger', plan, first), set())      # everything hung on it goes too
        self.assertEqual(P.toggle(t, 'Ranger', plan, goal), plan - {goal})

    def test_candidates_and_full_nodes(self):
        t = self.t
        cands = P.candidates(t, 'Ranger', set(), max_cost=6, limit=10)
        self.assertTrue(cands)
        for k, path in cands:
            self.assertEqual(path[-1], k)
            self.assertTrue(t.nodes[k].notable or t.nodes[k].keystone)
            self.assertLessEqual(len(path), 6)
        self.assertEqual([len(p) for _k, p in cands], sorted(len(p) for _k, p in cands))
        asc = next(k for k in t.raw if k not in t.normal)
        normal = sorted(t.normal)[:2]
        full = P.full_nodes(t, [asc, normal[0]], [normal[1]])
        self.assertIn(asc, full)                     # ascendancy kept (can't be read from the screen)
        self.assertNotIn(normal[0], full)            # tree nodes come from the real/planned set only
        self.assertIn(normal[1], full)

    def test_rank_and_deltas(self):
        res = [{'stats': {'CombinedDPS': 1000, 'TotalEHP': 5000, 'Life': 800}},
               {'stats': {'CombinedDPS': 1100, 'TotalEHP': 5000}},
               {'error': 'x'},
               {'stats': {'CombinedDPS': 1150, 'TotalEHP': 5500}}]
        rows = P.rank(res, [('a', 'A', 1), ('b', 'B', 2), ('c', 'C', 5)])
        self.assertEqual([r[0] for r in rows], ['A', 'C'])     # 10%/pt before 3%/pt, failed one left out
        d = dict((n, t) for n, t, _g in P.deltas(res[0]['stats'], {'CombinedDPS': 1100, 'TotalEHP': 4900,
                                                                     'Life': 850}))
        self.assertTrue(d['딜(DPS)'].startswith('+10.0%'))
        self.assertTrue(d['실질 생존력(EHP)'].startswith('-2.0%'))
        self.assertTrue(d['생명력'].startswith('+50'))


class Window(unittest.TestCase):
    def test_tree_window_plan_and_fix(self):
        t = load_tree()
        if not t:
            self.skipTest('tree data missing')
        try:
            import tkinter as tk
            root = tk.Tk()
        except Exception:
            self.skipTest('no display')
        from poe2coach.ui.tree_view import TreeWindow
        goal = t.find('Heavy Buffer')[0].key
        real = set(t.path_to('Ranger', [], goal)[:3])

        class B:
            class_name = 'Ranger'
            nodes = sorted(real)
            weapon_nodes = []

        class S:
            build = B()
            build_xml = b'<PathOfBuilding2/>'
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
            try:
                w = TreeWindow(Page(), S(), t)
                root.update()
                self.assertEqual(w.plan, real)
                w.click(goal)                                   # plan mode: path to the notable
                self.assertIn(goal, w.plan)
                self.assertTrue(real <= w.plan)
                self.assertEqual(my_tree_store.load_plan('Ranger'), w.plan)
                self.assertEqual(my_tree_store.load('Ranger'), set())   # real tree untouched by planning
                w.compare()                                     # engine missing -> says so, no crash
                self.assertIn('계산 엔진 미연결', w.out.text.get('1.0', 'end'))
                w.mode.set('fix')
                k = sorted(real, key=lambda x: len(t.path_to('Ranger', [], x)))[-1]
                w.click(k)                                      # correct a misread node
                self.assertNotIn(k, w.real)
                self.assertEqual(my_tree_store.load('Ranger'), w.real)
                self.assertTrue(my_tree_store.info('Ranger')['edited'])
                w.zoom(1.5, 100, 100)
                w.search()
                w.close()
            finally:
                root.destroy()


if __name__ == '__main__':
    unittest.main()
