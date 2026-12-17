import os
import sys
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..', 'app'))

TREE = os.environ.get('POE2COACH_TREE')


@unittest.skipUnless(TREE and os.path.isfile(TREE), 'tree file not set')
class TreeArcs(unittest.TestCase):
    """Links on the same orbit are drawn as curves like the game and the website, others as straight lines."""

    def test_arcs(self):
        from poe2coach.passive import tree as T
        from poe2coach.ui.tree_view import arc_between
        t = T.load(TREE)
        arcs = lines = 0
        for a in t.adj:
            for b in t.adj[a]:
                if b <= a or a not in t.nodes or b not in t.nodes:
                    continue
                arc = arc_between(t, a, b)
                if arc:
                    arcs += 1
                    cx, cy, r, start, ext = arc
                    self.assertTrue(0.5 <= abs(ext) <= 180)
                    self.assertGreater(r, 1)
                else:
                    lines += 1
        self.assertGreater(arcs, 500)
        self.assertGreater(lines, 500)
