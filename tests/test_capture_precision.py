"""Capture precision (2026-12-22): the game box is the client area, and the 'taken line' brightness follows the
line width. Synthetic screenshots: windowed 1920x1080 read 0 of 69 taken nodes (box with title bar), 1080p
borderless dropped 14-17 of 69 (thin smoothed lines under the fixed 180 floor)."""
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'app'))

from poe2coach.passive import snap  # noqa: E402
from poe2coach.win import winapi  # noqa: E402


class GameBoxIsTheClientArea(unittest.TestCase):
    def test_client_from_corner_and_size(self):
        # windowed 1920x1080 game whose window (with frame) starts at 100, 100: client starts below the title bar
        self.assertEqual(winapi.client_from(108, 131, 1920, 1080), (108, 131, 2028, 1211))

    def test_game_window_uses_client_box(self):
        src = Path(winapi.__file__).read_text(encoding='utf-8')
        body = src.split('def game_window():', 1)[1].split('\ndef ', 1)[0]
        self.assertIn('client_box(hwnd)', body)
        self.assertNotIn('GetWindowRect', body)
        anywhere = src.split('def game_window_anywhere():', 1)[1].split('\ndef ', 1)[0]
        self.assertIn('client_box(hwnd)', anywhere)


class TakenLineFloor(unittest.TestCase):
    def test_1440_keeps_the_old_floor(self):
        self.assertEqual(snap.taken_floor(snap.FIXED_SCALE_1440), 180)
        self.assertEqual(snap.taken_floor(snap.FIXED_SCALE_1440 * 1.2), 180)
        self.assertEqual(snap.taken_floor(None), 180)

    def test_smaller_tree_lower_floor_with_a_bottom(self):
        f1080 = snap.taken_floor(snap.FIXED_SCALE_1440 * 0.75)
        self.assertLess(f1080, 180)
        self.assertGreaterEqual(f1080, snap.TAKEN_BRIGHT_MIN)
        self.assertEqual(snap.taken_floor(snap.FIXED_SCALE_1440 * 0.3), snap.TAKEN_BRIGHT_MIN)

    def test_smoothed_thin_line_counts_only_when_small(self):
        thin = (171, 150, 113)           # a 2 px cream line at 1080p after smoothing (synthetic shot)
        self.assertFalse(snap.is_taken_colour(*thin, snap.taken_floor(snap.FIXED_SCALE_1440)))
        self.assertTrue(snap.is_taken_colour(*thin, snap.taken_floor(snap.FIXED_SCALE_1440 * 0.75)))

    def test_free_line_and_glow_never_count(self):
        low = snap.TAKEN_BRIGHT_MIN
        self.assertFalse(snap.is_taken_colour(105, 88, 62, low))       # dim brown free line
        self.assertFalse(snap.is_taken_colour(200, 100, 30, low))      # orange 'can take' ring
        self.assertFalse(snap.is_taken_colour(150, 120, 60, low))      # orange-brown glow (too little blue)


if __name__ == '__main__':
    unittest.main()
