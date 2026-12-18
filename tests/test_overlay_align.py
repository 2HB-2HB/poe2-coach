"""Passive tree overlay lining-up: Korean reference points, fine-tune math, screenshot auto align, in-game card."""
import math
import os
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'app'))

from poe2coach import paths                                     # noqa: E402
from poe2coach.passive import overlay_math, snap, tree as T     # noqa: E402
from poe2coach.passive.overlay_math import Fit                  # noqa: E402


def hangul(s):
    return any('가' <= ch <= '힣' for ch in s)


def load_tree():
    for p in (os.environ.get('POE2COACH_TREE', ''), paths.PACKAGE / 'data' / 'tree-1.0.0.json',
              ROOT / 'basesrc' / 'POE2Coach-base' / 'tree-1.0.0.json'):
        if not p:
            continue
        if Path(p).is_file():
            return T.load(p)
    return None


class Align(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tree = load_tree()

    def sample_build(self):
        t = self.tree
        goal = t.find('Heavy Buffer')[0]
        return t.path_to('Ranger', [], goal.key)

    def test_refs_are_korean_and_start_at_portrait_centre(self):
        if not self.tree:
            self.skipTest('tree data missing')
        t = self.tree
        alloc = self.sample_build()
        refs = t.calibration_refs('Ranger', alloc, alloc[-3:])
        self.assertGreaterEqual(len(refs), 3)
        self.assertEqual(refs[0]['xy'], (0.0, 0.0))            # portrait centre = tree centre
        self.assertEqual(refs[1]['key'], t.start_of('Ranger'))  # cross on the portrait rim
        for r in refs:
            self.assertTrue(hangul(r['label']), r['label'])
            self.assertTrue(hangul(r['hint']))
        self.assertTrue(any(r['kind'] == 'taken' for r in refs))

    def test_old_anchor_helper_has_no_english_names(self):
        if not self.tree:
            self.skipTest('tree data missing')
        for n in self.tree.anchors_near(self.sample_build()):
            self.assertTrue(hangul(n.label), n.label)

    def test_scene_has_preview_data(self):
        if not self.tree:
            self.skipTest('tree data missing')
        from poe2coach.win import overlay as ov
        t = self.tree
        alloc = self.sample_build()
        sc = ov.passive_scene(t, 'Ranger', alloc[:-4], alloc[-4:])
        self.assertEqual(sc.anchors[0][1], (0.0, 0.0))
        self.assertTrue(sc.dots and sc.edges and sc.path_samples)
        self.assertEqual(sc.dots[0][1], 'portrait')
        box = overlay_math.view_box([p for p, k in sc.dots if k == 'taken'], sc.anchors[2][1])
        self.assertLess(box[0], sc.anchors[2][1][0])
        self.assertGreater(box[2], sc.anchors[2][1][0])

    def test_nudge_and_zoom(self):
        f = Fit(0.2, 100, 50, 0)
        g = overlay_math.nudge(f, 5, -3)
        self.assertEqual(g.to_screen((0, 0)), (105, 47))
        z = overlay_math.zoom(f, 2.0, 300, 300)
        self.assertAlmostEqual(z.scale, 0.4)
        p = f.to_world((300, 300))
        self.assertAlmostEqual(z.to_screen(p)[0], 300)
        self.assertAlmostEqual(z.to_screen(p)[1], 300)

    def test_snap_finds_the_drawn_path(self):
        """Draw the taken path in the game's line colour on a blank picture, start 4% / 20 px off, recover it."""
        if not self.tree:
            self.skipTest('tree data missing')
        t = self.tree
        taken = t.reachable_allocated('Ranger', self.sample_build())
        true = Fit(0.145, 600, 900, 0)
        W, H = 1600, 1100
        img = bytearray(b'\x0e\x10\x17' * (W * H))
        for a in taken:
            for b in t.adj.get(a, ()):
                if b in taken and a < b:
                    (ax, ay), (bx, by) = true.to_screen((t.nodes[a].x, t.nodes[a].y)), \
                        true.to_screen((t.nodes[b].x, t.nodes[b].y))
                    steps = int(max(abs(bx - ax), abs(by - ay))) + 1
                    for i in range(steps + 1):
                        x = int(ax + (bx - ax) * i / steps)
                        y = int(ay + (by - ay) * i / steps)
                        for dx in (0, 1):
                            if 0 <= x + dx < W and 0 <= y < H:
                                o = (y * W + x + dx) * 3
                                img[o:o + 3] = bytes((150, 124, 90))
        samples = snap.straight_edge_samples(t, taken)
        start = Fit(0.145 * 1.04, 620, 882, 0)
        pts = [start.to_screen(p) for p in samples]
        box = (min(p[0] for p in pts) - 140, min(p[1] for p in pts) - 140,
               max(p[0] for p in pts) + 140, max(p[1] for p in pts) + 140)
        mask = snap.PathMask(W, H, bytes(img), box, bgra=False)
        got = snap.snap(start, samples, mask)
        self.assertIsNotNone(got)
        for p in samples[::7]:
            a, b = got.to_screen(p), true.to_screen(p)
            self.assertLess(math.hypot(a[0] - b[0], a[1] - b[1]), 4.5)
        # nothing drawn -> no guess
        empty = snap.PathMask(W, H, bytes(b'\x0e\x10\x17' * (W * H)), box, bgra=False)
        self.assertIsNone(snap.snap(start, samples, empty))

    def _draw(self, taken, true, W=1600, H=1100, free=(), halo=()):
        """taken lines in the game's lit tan/cream, `free` lines in the dim brown of not-taken links,
        `halo` = notables with a wide cream glow round them (like a taken notable in the game)."""
        t = self.tree
        img = bytearray(b'\x0e\x10\x17' * (W * H))

        def put(x, y, col):
            if 0 <= x < W and 0 <= y < H:
                o = (y * W + x) * 3
                img[o:o + 3] = bytes(col)
        for a, b in free:
            pts = [(t.nodes[a].x, t.nodes[a].y)] + t.edge_points(a, b, 40) + [(t.nodes[b].x, t.nodes[b].y)]
            for p in pts:
                x, y = true.to_screen(p)
                for dx in (-1, 0, 1):
                    for dy in (-1, 0, 1):
                        put(int(x) + dx, int(y) + dy, (96, 84, 66))
        for k in halo:
            cx, cy = true.to_screen((t.nodes[k].x, t.nodes[k].y))
            r = int(true.scale * 170)
            for dx in range(-r, r + 1):
                for dy in range(-r, r + 1):
                    if dx * dx + dy * dy <= r * r:
                        put(int(cx) + dx, int(cy) + dy, (255, 238, 196))
        for a in taken:
            for b in t.adj.get(a, ()):
                if b in taken and a < b:
                    pts = [(t.nodes[a].x, t.nodes[a].y)] + t.edge_points(a, b, 40) + [(t.nodes[b].x, t.nodes[b].y)]
                    for p in pts:
                        x, y = true.to_screen(p)
                        for dx in (-1, 0, 1):
                            for dy in (-1, 0, 1):          # 3 px wide like the game's lines
                                if 0 <= int(x) + dx < W and 0 <= int(y) + dy < H:
                                    o = ((int(y) + dy) * W + int(x) + dx) * 3
                                    img[o:o + 3] = bytes((226, 196, 140))
        return (W, H, bytes(img))

    def test_read_tree_and_auto_fit_from_screen_only(self):
        if not self.tree:
            self.skipTest('tree data missing')
        t = self.tree
        taken = t.reachable_allocated('Ranger', self.sample_build())
        true = Fit(0.145, 600, 900, 0)
        shot = self._draw(taken, true)
        got, _f = snap.read_tree(t, 'Ranger', true, shot, bgra=False)
        want = {k for k in taken if k != t.start_of('Ranger')}
        visible = {k for k in want if 6 <= true.to_screen((t.nodes[k].x, t.nodes[k].y))[0] < 1594
                   and 6 <= true.to_screen((t.nodes[k].x, t.nodes[k].y))[1] < 1094}
        self.assertGreaterEqual(len(got & visible), len(visible) - 2)
        self.assertLessEqual(len(got - want), 2)
        # no build needed: start ~15 px / 3 % off (two rough clicks) and find it from the gold lines alone
        f = snap.auto_fit(t, Fit(0.145 * 1.03, 615, 888, 0), shot, bgra=False)
        self.assertIsNotNone(f)
        p = (t.nodes[next(iter(visible))].x, t.nodes[next(iter(visible))].y)
        a, b = f.to_screen(p), true.to_screen(p)
        self.assertLess(math.hypot(a[0] - b[0], a[1] - b[1]), 5)
        # following a pan of 300 px
        samples = snap.straight_edge_samples(t, taken)
        moved, share = snap.track(Fit(0.145, 300, 900, 0), samples, shot, bgra=False)
        self.assertIsNotNone(moved)
        self.assertLess(abs(moved.dx - 600), 4)

    def test_read_ignores_free_lines_and_notable_glow(self):
        """1.0.87: a taken notable's cream glow and the dim not-taken links next to the path are not 'taken'."""
        if not self.tree:
            self.skipTest('tree data missing')
        t = self.tree
        taken = t.reachable_allocated('Ranger', self.sample_build())
        true = Fit(0.145, 600, 900, 0)
        free = [(a, b) for a in taken for b in t.adj.get(a, ()) if b not in taken and b in t.nodes]
        glowing = [k for k in taken if t.nodes[k].notable]
        self.assertTrue(glowing)
        shot = self._draw(taken, true, free=free, halo=glowing)
        got, _f = snap.read_tree(t, 'Ranger', true, shot, bgra=False)
        want = {k for k in taken if k != t.start_of('Ranger')}
        self.assertLessEqual(len(got - want), 1, sorted(got - want))
        self.assertGreaterEqual(len(got & want), len(want) - 3)
        # two rough clicks ~5 % zoom and ~20 px off: the read lines itself up on the taken path first
        got2, f2 = snap.read_tree(t, 'Ranger', Fit(0.145 * 1.055, 620, 885, 0), shot, bgra=False)
        self.assertGreaterEqual(len(got2 & want), len(want) - 3)
        self.assertLessEqual(len(got2 - want), 1)
        self.assertLess(abs(f2.scale / 0.145 - 1), 0.01)

    def test_curved_links_follow_the_tree_data(self):
        """1.0 links carry their own curve centre (orbitX/orbitY); a link with orbit 0 is straight even on a ring."""
        if not self.tree:
            self.skipTest('tree data missing')
        t = self.tree
        cn = next((k, c) for k, r in t.raw.items() for c in (r.get('connections') or [])
                  if c.get('orbit') and 'orbitX' in c and k in t.nodes and c['to'] in t.nodes)
        k, c = cn
        for x, y in t.edge_points(k, c['to'], 6):
            self.assertAlmostEqual(math.hypot(x - c['orbitX'], y - c['orbitY']),
                                   math.hypot(t.nodes[k].x - c['orbitX'], t.nodes[k].y - c['orbitY']), delta=3)
        straight = next(((k, c['to']) for k, r in t.raw.items() for c in (r.get('connections') or [])
                         if not c.get('orbit') and c['to'] in t.raw and k in t.nodes and c['to'] in t.nodes
                         and r.get('group') == t.raw[c['to']].get('group') and r.get('orbit')
                         and r.get('orbit') == t.raw[c['to']].get('orbit')), None)
        if straight:
            self.assertIsNone(T.arc_between(t, *straight))

    def test_one_press_realign_after_pan_and_zoom(self):
        """1.0.13: no following on a timer. The player moves/zooms the tree and presses the key once; that one
        screenshot is enough to find the tree again (or to say 'not sure' when it is not there)."""
        if not self.tree:
            self.skipTest('tree data missing')
        t = self.tree
        taken = t.reachable_allocated('Ranger', self.sample_build())
        samples = snap.straight_edge_samples(t, taken)
        last = Fit(0.145, 600, 900, 0)
        for true in (Fit(0.145, 850, 760, 0), Fit(0.145 * 1.2, 560, 950, 0), Fit(0.145 * 0.8, 700, 800, 0)):
            shot = self._draw(taken, true)
            f = snap.relocate(t, last, samples, shot, bgra=False)
            self.assertIsNotNone(f)
            p = samples[len(samples) // 2]
            a, b = f.to_screen(p), true.to_screen(p)
            self.assertLess(math.hypot(a[0] - b[0], a[1] - b[1]), 5)
        blank = (1600, 1100, bytes(b'\x0e\x10\x17' * (1600 * 1100)))
        self.assertIsNone(snap.relocate(t, last, samples, blank, bgra=False))

    def test_three_hovered_nodes_with_ocr_names(self):
        """Hover 3 nodes near the start, OCR gives their (often repeated) names: geometry picks the right ones."""
        if not self.tree:
            self.skipTest('tree data missing')
        from poe2coach.passive import triangulate as tri
        t = self.tree
        true = Fit(0.1437, 415.8, 327.9, 0)
        start = t.nodes[t.start_of('Ranger')]
        near = sorted((n for n in t.nodes.values() if n.key in t.normal and n.ko
                       and not t.raw[n.key].get('ascendancyId')),
                      key=lambda n: (n.x - start.x) ** 2 + (n.y - start.y) ** 2)
        pick = [near[2], near[6], near[11]]
        idx = tri.name_index(t)
        marks = []
        for i, n in enumerate(pick):
            x, y = true.to_screen((n.x, n.y))
            marks.append(((x + (2, -3, 1)[i], y + (-2, 2, 3)[i]),
                          tri.nodes_from_ocr(t, f'패시브 스킬\n{n.ko}\n+8 민첩', idx)))
        f, res, chosen = tri.solve_marks(t, marks)
        self.assertEqual([c.key for c in chosen], [n.key for n in pick])
        self.assertLess(res, 6)
        far = (near[40].x, near[40].y)
        self.assertLess(math.hypot(f.to_screen(far)[0] - true.to_screen(far)[0],
                                   f.to_screen(far)[1] - true.to_screen(far)[1]), 25)
        with self.assertRaises(ValueError):                    # three of the same tiny spot
            tri.solve_marks(t, [((100, 100), []), ((105, 100), []), ((100, 104), [])])

    def test_path_colour(self):
        self.assertTrue(snap.is_path_colour(105, 88, 62))
        self.assertTrue(snap.is_path_colour(190, 160, 113))
        self.assertFalse(snap.is_path_colour(14, 16, 23))
        self.assertFalse(snap.is_path_colour(200, 60, 50))


class CardHide(unittest.TestCase):
    def test_card_hides_on_time_mouse_and_same_hotkey(self):
        import tkinter as tk
        try:
            root = tk.Tk()
        except tk.TclError:
            self.skipTest('no display')
        root.withdraw()
        from poe2coach.win.card import Card
        c = Card(root)
        ctx = (1800, 700, 0, 0, 2560, 1440, 0)
        try:
            self.assertTrue(c.show(ctx, [('제목', 'title'), ('내용', 'body')], 10))
            self.assertTrue(c.visible)
            self.assertTrue(c.same_spot(ctx))                      # same hotkey again here -> close
            self.assertFalse(c.same_spot((1300, 700) + ctx[2:]))
            c.shown_at -= 5
            c.tick(mouse=(1810, 705))                              # still near the item
            self.assertTrue(c.visible)
            c.tick(mouse=(600, 300))                               # moved far away
            self.assertFalse(c.visible)
            c.show(ctx, [('제목', 'title')], 10)
            c.until -= 20
            c.tick(mouse=(1800, 700))                              # time is up
            self.assertFalse(c.visible)
        finally:
            c.close()
            root.destroy()


if __name__ == '__main__':
    unittest.main()
