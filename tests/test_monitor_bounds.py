"""F6 on a second monitor and 'visible' = inside the game window (review 2026-12-19 f1f5b46)."""
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'app'))


class Area(unittest.TestCase):
    def test_game_right_or_below_is_inside(self):
        from poe2coach.win import winapi
        self.assertEqual(winapi.grab_area((0, 0, 2560, 0, 4480, 1080), 2560, 1440), (0, 0, 4480, 1440))
        self.assertEqual(winapi.grab_area((0, 0, 0, 0, 2560, 1440), 2560, 1440), (0, 0, 2560, 1440))
        self.assertEqual(winapi.grab_area((0, 0, 100, 1300, 1700, 2500), 2560, 1440), (0, 0, 2560, 2500))
        self.assertIsNone(winapi.grab_area((0, 0, -1920, 0, 0, 1080), 2560, 1440))   # left: said, not guessed

    def test_ocr_box_on_second_monitor_not_empty(self):
        from poe2coach.win import winapi
        ctx = (3000, 500, 2560, 0, 4480, 1080, 1)
        shot = (4480, 1440, b'')
        box = winapi.ocr_box(ctx, True, shot)
        self.assertGreater(box[2] - box[0], 0)


class Visible(unittest.TestCase):
    def test_nodes_outside_the_game_window_are_not_seen(self):
        from poe2coach.passive import snap
        from poe2coach import my_tree_store as mts

        class N:
            def __init__(self, x, y):
                self.x, self.y = x, y

        class T:
            nodes = {'101': N(300, 400), '102': N(800, 600), '201': N(1850, 450)}
            normal = list(nodes)

        class F:
            def to_screen(self, p):
                return p
        seen = snap.visible_nodes(T(), F(), 2560, 1440, box=(100, 100, 1600, 1100))
        self.assertEqual(seen, {'101', '102'})
        self.assertEqual(snap.visible_nodes(T(), F(), 2560, 1440), {'101', '102', '201'})
        self.assertEqual(mts.merge({'101', '201'}, {'101', '102'}, seen), {'101', '102', '201'})   # 201 kept


if __name__ == '__main__':
    unittest.main()


class Bands(unittest.TestCase):
    def test_gold_search_band_follows_the_game_window(self):
        from poe2coach.passive import snap
        W, H = 2560, 2520
        data = bytearray(W * H * 4)

        def put(x, y):                          # BGRA gold-ish pixel
            o = (y * W + x) * 4
            data[o:o + 3] = bytes((90, 160, 200))
        put(500, 604)                           # outside the game (main screen above)
        put(500, 2305)                          # inside the game (y 865 in the window)
        box = (0, 1440, 1920, 2520)
        pts = snap._gold_points(W, H, bytes(data), step=1, box=box)
        self.assertIn((500, 2305), pts)
        self.assertNotIn((500, 604), pts)
        whole = snap._gold_points(W, H, bytes(data), step=1)
        self.assertIn((500, 604), whole)        # old behaviour without a box

    def test_cover_window_spans_the_game(self):
        from poe2coach.win import winapi
        self.assertEqual(winapi.desk_span(2560, 1440, (0, 0, 2560, 0, 4480, 1080, 1)), (4480, 1440))
        self.assertEqual(winapi.desk_span(2560, 1440, (0, 0, -1920, 0, 0, 1080, 1)), (2560, 1440))
        self.assertEqual(winapi.game_rect(2560, 1440, (0, 0, 2560, 0, 4480, 1080, 1)), (2560, 0, 4480, 1080))


class FinalMaskBand(unittest.TestCase):
    def test_band_is_inside_the_game(self):
        from poe2coach.passive import snap
        xs, (y0, y1) = snap._band(2560, 2520, (0, 1440, 1920, 2520), 0.04, 0.88)
        self.assertEqual((xs.start, xs.stop), (0, 1920))
        self.assertTrue(y0 <= 2305 < y1)                 # the in-game line the old whole-frame band cut off
        self.assertGreater(y0, 1440)
