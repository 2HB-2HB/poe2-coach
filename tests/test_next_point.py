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
