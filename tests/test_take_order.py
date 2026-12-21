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


class Branches(unittest.TestCase):
    """갈래길 (user 2026-12-20): the take order cut into numbered branches, every node in exactly one."""

    def test_branches_cover_order_and_connect(self):
        import re
        from test_overlay_align import load_tree
        from poe2coach.build import pob_code
        from poe2coach.passive import order
        t = load_tree()
        if t is None:
            raise unittest.SkipTest('no tree file')
        fx = Path(__file__).resolve().parent / 'fixtures' / 'deadeye-10div-t15.code'
        xml = pob_code.decode(fx.read_text().strip())
        nodes = set(re.search(rb'<Spec[^>]*nodes="([0-9,]+)"', xml).group(1).decode().split(',')) & t.normal
        seq = order.take_order(t, 'Ranger', [nodes])
        br = order.branches(t, 'Ranger', seq)
        flat = [k for b in br for k in b['nodes']]
        self.assertEqual(sorted(flat), sorted(k for k, _ in seq))          # each node once
        self.assertTrue(4 <= len(br) <= 30, len(br))                      # a readable number of branches
        have = {t.start_of('Ranger')}
        for b in br:
            self.assertIn(b['tip'], b['nodes'])
            self.assertIn(b['parent'], have)                              # starts from what is already taken
            have.update(b['nodes'])
            n = t.nodes[b['tip']]
            self.assertTrue(n.notable or n.keystone or b['tip'] == b['nodes'][-1])


class GuideFileOrder(unittest.TestCase):
    """from_lists keeps the files' order and only defers a node until it touches the tree (user 2026-12-20)."""

    def test_keeps_order_and_connects(self):
        from test_overlay_align import load_tree
        from poe2coach.passive import order
        t = load_tree()
        if t is None:
            raise unittest.SkipTest('no tree file')
        start = t.start_of('Ranger')
        seen, q = [start], [start]
        while q and len(seen) < 31:
            n = q.pop(0)
            for m in sorted(t.adj.get(n, ())):
                if m not in seen and m not in t.starts.values():
                    seen.append(m)
                    q.append(m)
        path = seen[1:31]
        shuffled = path[:10] + list(reversed(path[10:]))          # far ones listed first: they must wait
        seq = order.from_lists(t, 'Ranger', [path[:10], shuffled])
        self.assertEqual([k for k, _ in seq][:10], path[:10])      # stage 1 exactly in file order
        have = {start}
        for k, _st in seq:
            self.assertTrue(t.adj[k] & have, k)
            have.add(k)
        self.assertEqual(set(k for k, _ in seq), set(path))


class FinalOrder(unittest.TestCase):
    """User 2026-12-21 ("여전히 빌드순서가 이상해"): numbers only on what's drawn; a node reached through a node a later
    stage refunds is renumbered along what stays, so every drawn parent link counts up."""

    def test_refunded_path_renumbered(self):
        from test_overlay_align import load_tree
        from poe2coach.passive import order
        t = load_tree()
        if t is None:
            raise unittest.SkipTest('no tree file')
        start = t.start_of('Ranger')
        seen, q = [start], [start]
        while q and len(seen) < 61:
            n = q.pop(0)
            for m in sorted(t.adj.get(n, ())):
                if m not in seen and m not in t.starts.values():
                    seen.append(m)
                    q.append(m)
        path = seen[1:61]
        keep = set(path[::3]) | set(path[:5]) | set(path[20:60])      # some nodes refunded later
        seq, par = order.final_order(t, 'Ranger', [(k, 1) for k in path], keep)
        num = {k: i for i, (k, _s) in enumerate(seq, 1)}
        self.assertTrue(set(num) <= keep)
        for k in num:
            p = par[k]
            self.assertIn(p, t.adj[k])
            self.assertTrue(p == start or num[p] < num[k], k)
        # already-taken nodes outside the build count as placed but get no number
        seq2, _par2 = order.final_order(t, 'Ranger', [(k, 1) for k in path[10:]], set(path[10:]), have=set(path[:10]))
        self.assertEqual({k for k, _s in seq2}, set(path[10:]))


class Outward(unittest.TestCase):
    """User 2026-12-20: a node's number is never below the node it hangs off (its path parent from the start)."""

    def test_parent_before_child(self):
        from test_overlay_align import load_tree
        from poe2coach.passive import order
        t = load_tree()
        if t is None:
            raise unittest.SkipTest('no tree file')
        start = t.start_of('Ranger')
        seen, q = [start], [start]
        while q and len(seen) < 41:
            n = q.pop(0)
            for m in sorted(t.adj.get(n, ())):
                if m not in seen and m not in t.starts.values():
                    seen.append(m)
                    q.append(m)
        path = seen[1:41]
        seq = order.outward(t, 'Ranger', [(k, 1) for k in reversed(path)])   # worst case: far ones first
        num = {k: i for i, (k, _s) in enumerate(seq)}
        par = order.parents(t, 'Ranger', path)
        self.assertEqual(set(num), set(path))
        for k in path:
            if par.get(k) in num:
                self.assertLess(num[par[k]], num[k], k)
