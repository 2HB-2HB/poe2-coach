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
            my_tree_store.add_read('Witch', {'7'}, visible={'7'})
            my_tree_store.clear('Ranger')
            self.assertEqual(my_tree_store.load('Ranger'), set())
            self.assertEqual(my_tree_store.load_plan('Ranger'), {'1', '3', '5', '9'})   # plan kept
            self.assertEqual(my_tree_store.load('Witch'), {'7'})                        # other profile untouched
            my_tree_store.add_read('Ranger', {'1'}, visible={'1'})
            self.assertEqual(my_tree_store.load_plan('Ranger'), {'1', '3', '5', '9'})
            my_tree_store.save_plan('Druid', {'4'})                                     # plan only, no reads
            my_tree_store.clear('Druid')
            self.assertEqual(my_tree_store.load_plan('Druid'), {'4'})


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

    def test_tidy_only_suggests(self):
        t = self.t
        goal = t.find('Heavy Buffer')[0].key
        path = t.path_to('Ranger', [], goal)
        self.assertGreater(len(path), 6)
        real = set(path)
        # read missed two nodes in the middle -> one sure way back -> suggested
        holed = real - {path[3], path[4]}
        filled, added, loose = P.tidy(t, 'Ranger', holed)
        self.assertEqual(filled, real)
        self.assertEqual(added, {path[3], path[4]})
        self.assertEqual(loose, set())
        # a lone far node (could be a From Nothing jewel node) is only listed, never removed
        far = next(k for k in sorted(t.normal, key=int)
                   if k not in real and t.path_to('Ranger', real, k) and len(t.path_to('Ranger', real, k)) > 8)
        filled, added, loose = P.tidy(t, 'Ranger', real | {far})
        self.assertIn(far, filled)
        self.assertEqual(loose, {far})
        self.assertEqual(added, set())
        # a clean tree is left alone; with almost nothing read, nothing is listed
        self.assertEqual(P.tidy(t, 'Ranger', real), (real, set(), set()))
        self.assertEqual(P.tidy(t, 'Ranger', {far}), ({far}, set(), set()))

    def test_tidy_does_not_guess_between_two_ways(self):
        t = self.t
        start = t.start_of('Ranger')
        walls = set(t.starts.values()) - {start}
        # find a node X with two different 2-step ways from a main piece: main = path to A, X two steps from A
        for a in sorted(t.normal, key=int):
            pa = t.path_to('Ranger', [], a)
            if not pa or len(pa) < 5:
                continue
            main = set(pa)
            for x in sorted(t.normal, key=int):
                if x in main or x in walls:
                    continue
                mids = [m for m in t.adj.get(x, ()) if m not in main and m not in walls
                        and any(n in main for n in t.adj.get(m, ()))]
                near = any(n in main for n in t.adj.get(x, ()))
                if len(mids) >= 2 and not near:
                    _f, added, _l = P.tidy(t, 'Ranger', main | {x})
                    self.assertEqual(added, set())
                    return
        self.skipTest('no two-way spot found')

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
                self.assertEqual(w.mode.get(), 'plan')          # opens ready to click-click (user ask 1.0.47)
                w.mode.set('view')                              # info mode: a click only shows info
                w.click(goal)
                self.assertEqual(w.plan, real)
                self.assertIn(t.nodes[goal].label, w.out.text.get('1.0', 'end'))
                title, kind, stats = w.node_info(goal)
                self.assertIn('점 더 찍으면 도달', kind)
                self.assertTrue(stats)
                self.assertIn(t.nodes[goal].label.lstrip('◇◆ '), ' '.join(w.mine_lb.get(0, 'end')) + title)
                w.mode.set('plan')
                w.show.set('guide')
                w.click(goal)                                   # build-only view: info only, plan untouched
                self.assertEqual(w.plan, real)
                w.show.set('both')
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


class CopyOnce(unittest.TestCase):
    """F7 = one Ctrl+Alt+C + ONE clipboard content read (counted at the real clipboard_get)."""

    def run_press(self, seqs, restore=False, sent=True, text='Item Class: Quivers\nRarity: Rare', plain_only=False):
        from poe2coach.ui import app as A
        from poe2coach.win import winapi

        class Root:
            gets = 0
            clip = 'old text'
            sends = []

            def clipboard_get(self):
                Root.gets += 1
                return Root.clip

            def clipboard_clear(self):
                Root.clip = ''

            def clipboard_append(self, t):
                Root.clip = t

            def after(self, _ms, fn):
                fn()
        root = Root()
        seq = iter(seqs)

        def send(_ctx, advanced=True):
            Root.sends.append(advanced)
            if sent and (advanced or not plain_only):
                Root.clip = text
            return sent
        out = []
        with mock.patch.object(winapi, 'clipboard_seq', lambda: next(seq)), \
                mock.patch.object(winapi, 'send_copy', send), mock.patch.object(winapi, 'note_read', lambda k: None):
            A.copy_item_once(root, (1, 1, 0, 0, 10, 10, 5), restore, out.append, wait_ms=0)
        self.sends = Root.sends
        return out[0], Root.gets, Root.clip

    def test_no_second_send_when_nothing_moved(self):
        got, reads, _ = self.run_press([7] * 40, plain_only=True)
        self.assertEqual(self.sends, [True])              # one key combination per press, no retry
        self.assertEqual((got, reads), ('', 0))

    def test_one_read_even_for_the_same_text(self):
        got, reads, _ = self.run_press([7, 7, 7, 8], text='old text')     # same text as before still counts
        self.assertEqual(got, 'old text')
        self.assertEqual(reads, 1)

    def test_nothing_copied_no_read(self):
        got, reads, _ = self.run_press([7] * 40)
        self.assertEqual((got, reads), ('', 0))

    def test_game_not_in_front_no_read(self):
        got, reads, _ = self.run_press([7, 8], sent=False)
        self.assertEqual((got, reads), ('', 0))

    def test_restore_is_opt_in_second_read(self):
        got, reads, clip = self.run_press([7, 8], restore=True)
        self.assertTrue(got.startswith('Item Class'))
        self.assertEqual(reads, 2)
        self.assertEqual(clip, 'old text')

    def test_restore_off_by_default(self):
        from poe2coach.ui.common import Settings
        self.assertFalse(Settings().restore_clipboard)


class ProfileKey(unittest.TestCase):
    def test_two_profiles_same_class_do_not_mix(self):
        with tempfile.TemporaryDirectory() as tmp, mock.patch.dict(os.environ, {'LOCALAPPDATA': tmp}):
            my_tree_store.add_read('aaaaaaaaaaaa:Ranger', {'1', '2'}, {'1', '2'})
            my_tree_store.add_read('bbbbbbbbbbbb:Ranger', {'7'}, {'7'})
            self.assertEqual(my_tree_store.load('aaaaaaaaaaaa:Ranger'), {'1', '2'})
            self.assertEqual(my_tree_store.load('bbbbbbbbbbbb:Ranger'), {'7'})


class PinnedKey(unittest.TestCase):
    def test_read_not_saved_after_build_switch(self):
        from poe2coach.ui import page_passive as PP
        cls = next(v for v in vars(PP).values() if isinstance(v, type) and hasattr(v, 'pin_key'))
        msgs = []

        class Stub:
            key = 'aaaaaaaaaaaa:Ranger'
            state = type('S', (), {'status': staticmethod(msgs.append)})()

            def tree_key(self):
                return Stub.key
        s = Stub()
        cls.pin_key(s)
        self.assertTrue(cls._pinned_ok(s))
        Stub.key = 'bbbbbbbbbbbb:Ranger'                     # build switched while aligning
        self.assertFalse(cls._pinned_ok(s))
        self.assertTrue(msgs)


class SwitchMidRead(unittest.TestCase):
    def test_read_after_switch_changes_nothing(self):
        t = load_tree()
        if not t:
            self.skipTest('tree data missing')
        from poe2coach.ui.page_passive import PassivePage as PP
        msgs = []

        class B:
            class_name = 'Ranger'
            nodes = []
            weapon_nodes = []

        class Stub:
            key = 'aaaaaaaaaaaa:Ranger'
            state = type('S', (), {'status': staticmethod(msgs.append), 'build': B(), 'app': None})()
            read_nodes = {'1'}
            overlay = reader = tree_view = None
            plan_goal = None
            _saved_cls = 'aaaaaaaaaaaa:Ranger'

            def tree_key(self):
                return Stub.key

            def tree(self):
                return t
        s = Stub()
        s._pinned_ok = lambda: PP._pinned_ok(s)
        PP.pin_key(s)
        Stub.key = 'bbbbbbbbbbbb:Ranger'
        goal = t.find('Heavy Buffer')[0].key
        with tempfile.TemporaryDirectory() as tmp, mock.patch.dict(os.environ, {'LOCALAPPDATA': tmp}):
            self.assertIsNone(PP.scene_for_taken(s, set(t.path_to('Ranger', [], goal)), visible=set()))
            self.assertEqual(s.read_nodes, {'1'})                        # memory untouched
            self.assertEqual(my_tree_store.load('bbbbbbbbbbbb:Ranger'), set())   # disk untouched
            self.assertEqual(my_tree_store.load('aaaaaaaaaaaa:Ranger'), set())
        PP._end_read_session(s)
        self.assertIsNone(s._read_key)
