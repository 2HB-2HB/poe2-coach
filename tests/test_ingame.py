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


if __name__ == '__main__':
    unittest.main()
