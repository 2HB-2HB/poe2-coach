import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'app'))

from poe2coach.passive import snap  # noqa: E402


def picture(w, h, paint):
    def pixel(x, y):
        return paint(x, y)
    return pixel


class GlowIsNotALine(unittest.TestCase):
    """Home screenshots 2026-12-21: a taken notable's glow and the orange 'can take' rings were read as taken."""

    def test_thin_line_stands_out(self):
        cream = (230, 205, 160)
        px = picture(100, 100, lambda x, y: cream if abs(y - 50) <= 1 else (20, 20, 25))
        pts = [(float(x), 50.0) for x in range(10, 90, 8)]
        self.assertTrue(snap._stands_out(px, 100, 100, pts, pts))

    def test_wide_glow_does_not(self):
        px = picture(100, 100, lambda x, y: (240, 215, 170))
        pts = [(float(x), 50.0) for x in range(10, 90, 8)]
        self.assertFalse(snap._stands_out(px, 100, 100, pts, pts))

    def test_orange_ring_means_can_take(self):
        scale = 0.14393

        def ring(colour):
            def paint(x, y):
                d = ((x - 50) ** 2 + (y - 50) ** 2) ** 0.5
                return colour if 4 <= d <= 10 else (15, 15, 20)
            return picture(100, 100, paint)
        self.assertTrue(snap._can_take_ring(ring((200, 100, 30)), 100, 100, (50, 50), scale))
        self.assertFalse(snap._can_take_ring(ring((230, 205, 160)), 100, 100, (50, 50), scale))

    def test_fixed_zoom_values(self):
        self.assertAlmostEqual(snap.FIXED_SCALE_1440, 0.14393, places=4)
        self.assertGreaterEqual(snap.FIXED_RADIUS_1440, 300)


class FixedReadReplaces(unittest.TestCase):
    def test_merge_with_whole_picture_drops_old_mistakes(self):
        from poe2coach import my_tree_store
        old = {'1', '2', '99'}                 # 99 = an old wrong read, on screen now and not taken
        self.assertEqual(my_tree_store.merge(old, {'1', '2', '3'}, {'1', '2', '3', '99'}), {'1', '2', '3'})


if __name__ == '__main__':
    unittest.main()
