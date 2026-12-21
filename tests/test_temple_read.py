"""Temple console read groundwork (temple_read): grid geometry, cell reading on a made-up console picture,
card names. Not switched on in the app until real 1.0 screenshots arrive (READY False)."""
import random
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'app'))

from poe2coach import temple, temple_read as R    # noqa: E402

try:
    from PIL import Image, ImageDraw, ImageFilter
except ImportError:          # pragma: no cover
    Image = None


def fake_console(seed, skew=False):
    """A dark picture with a 9x9 diamond grid: room icons (bundled art, random size), sandy corridors, empty
    cells, some cells tinted green like placeable ones. Returns (picture, diamond used to draw, truth)."""
    rnd = random.Random(seed)
    img = Image.new('RGB', (1920, 1080), (18, 16, 14))
    d = ImageDraw.Draw(img)
    dia = R.Diamond.from_two((1190, 110), (1190, 990), 1.0)
    kinds = [t for t in R.icon_files() if t != 'Sacrifice Room']     # its art is almost black: drawn invisibly
    truth = {}
    for r in range(9):
        for c in range(9):
            pts = [dia.point(c / 9, r / 9), dia.point((c + 1) / 9, r / 9), dia.point((c + 1) / 9, (r + 1) / 9),
                   dia.point(c / 9, (r + 1) / 9)]
            d.polygon(pts, fill=(28, 40, 22) if rnd.random() < 0.15 else (24, 24, 26), outline=(50, 46, 40))
            x, y = dia.centre(r, c)
            cs = dia.cell_size()
            k = rnd.random()
            if k < 0.35:
                t = rnd.choice(kinds)
                side = int(cs * rnd.uniform(0.3, 0.38))
                ic = R.icon_files()[t].resize((side, side))
                img.paste(ic, (int(x - side / 2), int(y - side / 2)), ic)
                truth[(r, c)] = t
            elif k < 0.55:
                q, w = cs * 0.3, cs * 0.1
                d.rectangle((x - q, y - w, x + q, y + w), fill=(120, 92, 60))
                d.rectangle((x - w, y - q, x + w, y + q), fill=(120, 92, 60))
                truth[(r, c)] = 'path'
            else:
                truth[(r, c)] = 'empty'
    img = img.filter(ImageFilter.GaussianBlur(0.6))
    marked = R.Diamond.from_two((1194, 106), (1187, 995), 1.0) if skew else dia
    return img, marked, truth


@unittest.skipIf(Image is None, 'Pillow missing')
class Geometry(unittest.TestCase):
    def test_corners_and_cells(self):
        d = R.Diamond.from_two((500, 100), (500, 900), 1.0)
        self.assertEqual(d.left, (100.0, 500.0))
        self.assertEqual(d.right, (900.0, 500.0))
        self.assertEqual(d.centre(4, 4), (500.0, 500.0))
        x0, y0 = d.centre(0, 0)
        self.assertAlmostEqual(x0, 500.0)
        self.assertLess(y0, d.centre(1, 1)[1])
        self.assertLess(d.centre(8, 0)[0], 500)              # (8, 0) = left corner, like the planner
        self.assertGreater(d.centre(0, 8)[0], 500)
        for cell in ((0, 0), (3, 5), (8, 4), (8, 8)):
            self.assertEqual(d.cell_at(*d.centre(*cell)), cell)
        self.assertIsNone(d.cell_at(5, 5))

    def test_tilted_corners_round_trip(self):
        d = R.Diamond((510, 90), (905, 520), (495, 910), (95, 480))
        for cell in ((0, 0), (2, 7), (6, 1), (8, 8)):
            self.assertEqual(d.cell_at(*d.centre(*cell)), cell)
        self.assertEqual(R.Diamond.from_dict(d.to_dict()).to_dict(), d.to_dict())
        self.assertIsNone(R.Diamond.from_dict({'top': [1, 2]}))

    def test_guess_inside_window(self):
        d = R.Diamond.guess((0, 0, 1920, 1080))
        self.assertTrue(0 < d.left[0] < d.right[0] < 1920)
        self.assertTrue(0 < d.top[1] < d.bottom[1] < 1080)


@unittest.skipIf(Image is None, 'Pillow missing')
class Cells(unittest.TestCase):
    def check(self, seed, skew):
        img, dia, truth = fake_console(seed, skew)
        got = R.read_grid(img, dia)
        right = sum(got[k][0] == v for k, v in truth.items())
        sure_wrong = [(k, v, got[k]) for k, v in truth.items() if got[k][0] not in (v, 'unknown')]
        self.assertGreaterEqual(right / len(truth), 0.85, (seed, skew))
        self.assertLessEqual(len(sure_wrong), 2, sure_wrong)  # unsure cells say 'unknown' rather than guess
        for k, v in truth.items():
            if v in ('empty', 'path'):
                self.assertEqual(got[k][0], v, (k, got[k]))

    def test_made_up_console(self):
        for seed in (1, 2, 3):
            self.check(seed, False)

    def test_grid_marked_a_few_pixels_off(self):
        self.check(2, True)

    def test_to_grid_keeps_planner_fixed_cells(self):
        base = temple.Grid()
        cells = {(0, 0): ('Garrison', 0.9), (1, 1): ('path', 0.8), (2, 2): ('unknown', 0.2), (3, 3): ('empty', 1.0),
                 base.entrance: ('Garrison', 0.9)}
        g = R.to_grid(cells, base)
        self.assertEqual(g.cells, {(0, 0): {'type': 'Garrison', 'tier': None}, (1, 1): {'type': 'Path', 'tier': None}})
        self.assertEqual(g.entrance, base.entrance)

    def test_shot_to_picture(self):
        w, h = 3, 2
        raw = bytes([10, 20, 30, 255] * (w * h))                 # BGRA
        self.assertEqual(R.shot_image((w, h, raw)).getpixel((1, 1)), (30, 20, 10))


class Cards(unittest.TestCase):
    def test_names(self):
        kr = temple.types()['Garrison']['kr']
        self.assertEqual(R.cards_from_lines(['길', kr, 'Garrison', '  ', 'zzzz']), ['Path', 'Garrison', 'Garrison'])

    def test_ocr_noise(self):
        kr = temple.types()['Spymaster']['kr']
        self.assertEqual(R.cards_from_lines([kr.replace(' ', '') + ' 1']), ['Spymaster'])

    def test_not_ready_and_no_capture(self):
        self.assertFalse(R.READY)
        src = (R.paths.PACKAGE / 'temple_read.py').read_text(encoding='utf-8')
        for bad in ('grab(', 'capture_screen', 'ImageGrab', 'after('):
            self.assertNotIn(bad, src)


if __name__ == '__main__':
    unittest.main()
