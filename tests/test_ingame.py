"""Regression tests for the rewritten in-game layer (1.0.52): route badges, OCR picture zoom, diagnostics,
tree-screen detection. Everything here runs without Windows and without reading any screen."""
import os
import sys
import tempfile
import unittest
from unittest import mock

sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..', 'app'))

from poe2coach.win import markers, winapi  # noqa: E402


class BadgePlan(unittest.TestCase):
    def test_steps_numbered_and_off_screen_counted(self):
        to_screen = (lambda p: p)
        steps = [('a', (100, 100)), ('b', (5000, 100)), ('c', (300, 300)), ('d', (400, 400))]
        items, off = markers.plan(steps, [('goal', (500, 500))], to_screen, (0, 0, 2560, 1440), size=40)
        self.assertEqual(off, 1)
        self.assertEqual([(k, t) for k, t, _b in items], [('step', '1'), ('step', '3'), ('goal', 'goal')])
        self.assertEqual(items[0][2], (80, 80))          # centred on the node

    def test_badge_kept_on_screen(self):
        self.assertEqual(markers.badge_box(2559, 1439, 40, (0, 0, 2560, 1440)), (2520, 1400))
        self.assertIsNone(markers.badge_box(-5, 10, 40, (0, 0, 2560, 1440)))


class BadgeWindows(unittest.TestCase):
    def test_show_hide_with_route_overlay(self):
        import tkinter as tk
        try:
            root = tk.Tk()
        except tk.TclError:
            self.skipTest('no display')
        try:
            from poe2coach.win import overlay
            from poe2coach.passive.overlay_math import Fit
            overlay.BADGES = markers.Badges(root)
            overlay.BADGES.ensure()
            scene = overlay.Scene('t', [], [('Node A', None, (0.0, 0.0)), ('Node B', (0.0, 0.0), (100.0, 0.0))])
            ov = overlay.RouteOverlay(root, scene, seconds=5)
            ov.fit = Fit(1.0, 500.0, 500.0, 0.0)
            with mock.patch.object(winapi, 'game_window', return_value=None):
                self.assertTrue(ov.show())
            root.update()
            self.assertTrue(overlay.BADGES.shown)
            self.assertTrue(ov.is_up())
            ov.hide()
            self.assertFalse(overlay.BADGES.shown)
        finally:
            root.destroy()


class OcrZoom(unittest.TestCase):
    def test_zoom_doubles_pixels(self):
        shot = (2, 1, bytes([1, 2, 3, 0, 4, 5, 6, 0]))
        one = winapi.bmp_bytes(shot, (0, 0, 2, 1))
        two = winapi.bmp_bytes(shot, (0, 0, 2, 1), zoom=2)
        self.assertEqual(int.from_bytes(two[18:22], 'little'), 4)       # width doubled
        self.assertEqual(int.from_bytes(two[22:26], 'little'), 2)       # height doubled
        self.assertEqual(two[54:66], bytes([1, 2, 3, 1, 2, 3, 4, 5, 6, 4, 5, 6]))
        self.assertEqual(int.from_bytes(one[18:22], 'little'), 2)


class Diag(unittest.TestCase):
    def test_report_lists_display_answers_and_only_game_log_lines(self):
        from poe2coach import diag
        from poe2coach.ui.common import Settings
        with tempfile.TemporaryDirectory() as tmp:
            log = os.path.join(tmp, 'log.txt')
            with open(log, 'w', encoding='utf-8') as f:
                f.write('[hotkey] pressed smart\nsomething private\n[read] F6: ocr 0 chars\n')
            text = diag.report(Settings(), None, winapi, {'게임 위 카드': True, '동그라미': False}, log_path=log)
        self.assertIn('✔ 게임 위 카드: 보임', text)
        self.assertIn('✖ 동그라미: 안 보임', text)
        self.assertIn('[read] F6: ocr 0 chars', text)
        self.assertNotIn('something private', text)


class RouteTrail(unittest.TestCase):
    def test_dots_follow_the_route_and_skip_badges(self):
        from poe2coach.passive.overlay_math import Fit
        fit = Fit(1.0, 0.0, 0.0, 0.0)
        trail = [[(0.0, 0.0), (50.0, 0.0), (100.0, 0.0)], [(100.0, 0.0), (100.0, 100.0), (100.0, 200.0)]]
        dots = markers.plan_trail(trail, fit.to_screen, (-10, -10, 400, 400), 1.0, skip=[(100.0, 0.0)])
        kinds = [d[0] for d in dots]
        self.assertIn('node', kinds)
        self.assertIn('line', kinds)
        centres = [(bx + s / 2, by + s / 2) for _k, (bx, by), s in dots]
        self.assertFalse(any(abs(x) < 1 and abs(y) < 1 for x, y in centres))         # taken start: no dot
        self.assertFalse(any(abs(x - 100) < 5 and abs(y) < 5 for x, y in centres))   # under badge 1: no dot
        self.assertTrue(any(abs(x - 100) < 2 and abs(y - 200) < 2 for x, y in centres))
        off = markers.plan_trail(trail, fit.to_screen, (500, 500, 900, 900), 1.0)
        self.assertEqual(off, [])
        many = markers.plan_trail([[(0.0, float(i)) for i in range(0, 5000, 5)]], fit.to_screen,
                                  (-10, -10, 9000, 9000), 1.0)
        self.assertLessEqual(len(many), markers.DOTS)

    def test_curved_links_follow_the_orbit(self):
        import math
        from test_overlay_align import load_tree
        from poe2coach.passive.tree import arc_between, edge_points
        t = load_tree()
        if t is None:
            self.skipTest('no tree file')
        for a in t.normal:
            for b in t.adj.get(a, ()):
                arc = arc_between(t, a, b)
                if arc:
                    cx, cy, r, _s, _e = arc
                    pts = edge_points(t, a, b, step=20)
                    self.assertGreater(len(pts), 2)
                    for x, y in pts:
                        self.assertLess(abs(math.hypot(x - cx, y - cy) - r), 2.5)
                    self.assertLess(math.hypot(pts[-1][0] - t.nodes[b].x, pts[-1][1] - t.nodes[b].y), 3)
                    return
        self.fail('no curved link found')


if __name__ == '__main__':
    unittest.main()
