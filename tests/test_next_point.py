"""다음 노드 추천 (user list 2026-12-29 #3): every node one point away, each calculated, best per damage / survival."""
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'app'))
sys.path.insert(0, str(Path(__file__).resolve().parent))

from poe2coach.passive import planner as P   # noqa: E402
from test_overlay_align import load_tree      # noqa: E402


class Frontier(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.t = load_tree()
        if cls.t is None:
            raise unittest.SkipTest('no tree data')

    def test_one_point_away_only(self):
        t = self.t
        first = P.frontier(t, 'Ranger', set())
        self.assertTrue(first)
        start = t.start_of('Ranger')
        for k in first:
            self.assertIn(start, t.adj[k])               # nothing taken yet: neighbours of the start only
            self.assertIn(k, t.normal)
        took = {first[0]}
        nxt = P.frontier(t, 'Ranger', took)
        self.assertNotIn(first[0], nxt)
        self.assertTrue(set(t.adj[first[0]]) & set(nxt) or set(first[1:]) & set(nxt))
        for k in nxt:
            self.assertTrue(any(m in t.reachable_allocated('Ranger', took) for m in t.adj[k]))


class Best(unittest.TestCase):
    def test_best_damage_and_survival_named_apart(self):
        res = [{'stats': {'CombinedDPS': 100, 'TotalEHP': 1000}},
               {'stats': {'CombinedDPS': 103, 'TotalEHP': 1000}},
               {'stats': {'CombinedDPS': 100, 'TotalEHP': 1050}},
               {'error': 'BUILD'}]
        b = P.best_single(res, ['a', 'b', 'c'])
        self.assertEqual((b['dps'], b['ehp']), ('a', 'b'))
        self.assertEqual([r[0] for r in b['rows']], ['a', 'b'])     # failed row left out

    def test_nothing_named_when_nothing_adds(self):
        res = [{'stats': {'CombinedDPS': 100, 'TotalEHP': 1000}}, {'stats': {'CombinedDPS': 100, 'TotalEHP': 1000}}]
        b = P.best_single(res, ['a'])
        self.assertIsNone(b['dps'])
        self.assertIsNone(b['ehp'])

    def test_base_failed(self):
        self.assertEqual(P.best_single([{'error': 'x'}, {'stats': {}}], ['a'])['rows'], [])


if __name__ == '__main__':
    unittest.main()


class SameEffect(unittest.TestCase):
    def test_grouped_by_stats(self):
        class N:
            def __init__(self, stats, socket=False):
                self.stats, self.socket = stats, socket

        class T:
            nodes = {'1': N(('+5 to Dexterity',)), '2': N(('+5 to Dexterity',)), '3': N(('10% Damage',)),
                     '4': N((), True), '5': N(())}
        g = P.same_effect(T, ['1', '2', '3', '4', '5'])
        self.assertEqual(g, {'1': ['1', '2'], '3': ['3'], '4': ['4'], '5': ['5']})


class EngineBatches(unittest.TestCase):
    def test_big_lists_go_in_pieces_in_order(self):
        from unittest import mock
        from poe2coach.engine.pob import Engine
        e = Engine.__new__(Engine)
        calls = []

        def run(payload):
            n = int(payload.split(b'\n')[1])
            calls.append(n)
            return {'results': [{'stats': {'i': len(calls) * 100 + j}} for j in range(n)]}
        with mock.patch.object(Engine, 'prepare', lambda self, x: x), mock.patch.object(Engine, '_run', side_effect=run):
            rows = e.evaluate([b'<x/>'] * 60)
        self.assertEqual(calls, [25, 25, 10])
        self.assertEqual(len(rows), 60)
        self.assertEqual(rows[25]['stats']['i'], 200)


class Window(unittest.TestCase):
    """Review eb79b97: unmeasured values stay '-', and a failed rerun leaves no old clickable advice."""

    def test_partial_results_and_failed_rerun(self):
        import os
        import tempfile
        from unittest import mock
        t = load_tree()
        if not t:
            self.skipTest('tree data missing')
        try:
            import tkinter as tk
            root = tk.Tk()
        except Exception:
            self.skipTest('no display')
        from poe2coach.ui import tree_view as TV
        real = set(t.path_to('Ranger', [], t.find('Heavy Buffer')[0].key)[:3])

        class B:
            class_name = 'Ranger'
            nodes = sorted(real)
            weapon_nodes = []

        class Eng:
            mode = 'partial'

            def evaluate(self, xmls):
                if self.mode == 'boom':
                    raise RuntimeError('PoB2 멈춤')
                if self.mode == 'none':                                       # review 9fc1ae9: neither axis measured
                    return [{'stats': {'CombinedDPS': 100, 'TotalEHP': 1000}}, {'stats': {'Life': 900}}] + \
                        [{'error': 'BUILD'}] * (len(xmls) - 2)
                rows = [{'stats': {'CombinedDPS': 100, 'TotalEHP': 1000}},
                        {'stats': {'TotalEHP': 1050}}]                       # DPS not measured
                return rows + [{'error': 'BUILD'}] * (len(xmls) - 2)

        eng = Eng()

        class S:
            build = B()
            build_xml = b'<PathOfBuilding2/>'
            engine_ok = True
            gear_put = 0

            def status(self, _t):
                pass

            def engine(self):
                return eng

        class Page:
            read_nodes = set(real)
            _saved_cls = None

            def winfo_toplevel(self):
                return root

            def _saved_label(self):
                pass

        def sync(_root, work, done, fail=None, **_k):
            try:
                res = work()
            except Exception as exc:          # noqa: BLE001
                return fail(str(exc))
            done(res)
        with tempfile.TemporaryDirectory() as tmp, mock.patch.dict(os.environ, {'LOCALAPPDATA': tmp}), \
                mock.patch.object(TV, 'run_bg', sync):
            try:
                w = TV.TreeWindow(Page(), S(), t)
                w._xml = lambda nodes: b'<x/>'
                root.update()
                w.next_point()
                rows = w.rank_lb.get(0, 'end')
                self.assertTrue(rows)
                self.assertIn('딜 - · EHP +5.00%', rows[0])            # unmeasured DPS is '-', never +0%
                text = w.out.text.get('1.0', 'end')
                self.assertIn('딜: 계산된 값이 없어요', text)
                self.assertIn('실패', text)
                self.assertIn('생존', w.next_var.get())
                self.assertIn('계산된 범위 안에서', w.next_var.get())   # partial run: the headline says so
                self.assertTrue(w.c.find_withtag('nextpt'))
                eng.mode = 'boom'
                w.next_point()
                self.assertEqual(w.rank_lb.size(), 0)
                self.assertEqual(w.ranked, [])
                self.assertFalse(w.c.find_withtag('nextpt'))
                self.assertIn('실패', w.next_var.get())
                before = set(w.plan)
                w.take_ranked()                                       # nothing old left to take
                self.assertEqual(w.plan, before)
                eng.mode = 'none'
                w.next_point()
                self.assertEqual(w.rank_lb.size(), 0)                 # an unmeasured row is never a pick
                self.assertFalse(w.c.find_withtag('nextpt'))
                self.assertIn('계산된 값 없음', w.next_var.get())
                self.assertNotIn('늘어나는 노드 없음', w.next_var.get())
            finally:
                root.destroy()


class Unmeasured(unittest.TestCase):
    def test_row_with_no_numbers_is_not_a_candidate(self):
        res = [{'stats': {'CombinedDPS': 100, 'TotalEHP': 1000}}, {'stats': {'Life': 900}}, {'error': 'BUILD'},
               {'stats': {'CombinedDPS': 100, 'TotalEHP': 1000}}]
        b = P.best_single(res, ['a', 'b', 'c'])
        self.assertEqual([r[0] for r in b['rows']], ['c'])
        self.assertEqual(b['unmeasured'], 1)
        self.assertEqual(b['valid'], {'dps': 1, 'ehp': 1})
        self.assertIsNone(b['dps'])                         # measured and equal: no gain, said only for 'c'


class Jewels(unittest.TestCase):
    def test_socketed_jewel_turns_grouping_off(self):
        self.assertTrue(P.has_socketed_jewels(b'<Sockets><Socket nodeId="1" itemId="3"/></Sockets>'))
        self.assertFalse(P.has_socketed_jewels(b'<Sockets><Socket nodeId="1" itemId="0"/></Sockets>'))
        self.assertFalse(P.has_socketed_jewels(None))
