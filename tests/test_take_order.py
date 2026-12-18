"""Build take order: stage by stage, each node touches what is already taken."""
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'app'))
sys.path.insert(0, str(Path(__file__).resolve().parent))


class TakeOrder(unittest.TestCase):
    def test_connected_and_by_stage(self):
        from test_overlay_align import load_tree
        from poe2coach.passive import order, planner
        t = load_tree()
        if t is None:
            raise unittest.SkipTest('no tree file')
        start = t.start_of('Ranger')
        # a real connected build: the 40 nodes nearest the Ranger start, split in two stages
        seen, q = [start], [start]
        while q and len(seen) < 41:
            n = q.pop(0)
            for m in sorted(t.adj.get(n, ())):
                if m not in seen and m not in t.starts.values():
                    seen.append(m)
                    q.append(m)
        nodes = seen[1:41]
        first = planner.connected(t, 'Ranger', set(nodes[:15]))
        seq = order.take_order(t, 'Ranger', [first, set(nodes)])
        have = {start}
        for k, st in seq:
            self.assertTrue(t.adj[k] & have, k)          # every node touches the tree taken so far
            have.add(k)
        self.assertEqual({k for k, st in seq if st == 1}, first)
        self.assertEqual(len(seq), len(set(k for k, _ in seq)))


if __name__ == '__main__':
    unittest.main()
