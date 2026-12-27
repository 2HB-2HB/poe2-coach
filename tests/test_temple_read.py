"""Temple console read (temple_read): grid geometry measured on a real 1.0 console picture, cell and card reading on
made-up console pictures drawn the same way, card names. The real picture itself is private (it came with other
windows on screen): set POE2COACH_TEMPLE_SHOT to its path to run that check too."""
import os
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


def fake_console(seed, size=(2560, 1440), off=(0, 0)):
    """A made-up console drawn like the real 1.0 one at the measured place: dark cells with faint teal outlines,
    wooden path cells, room icons (bundled art) about 53 px, Atziri's chamber above the grid, cards on the left.
    Returns (picture, game box, truth cells, truth cards)."""
    rnd = random.Random(seed)
    W, H = size
    img = Image.new('RGB', (W + 40, H + 40), (18, 18, 17))
    box = (20 + off[0], 20 + off[1], 20 + off[0] + W, 20 + off[1] + H)
    d = ImageDraw.Draw(img)
    dia = R.Diamond.measured(box)
    s = H / R.BASE_H
    hw, hh = R.STEP_X * s, R.STEP_Y * s
    kinds = [t for t in R.grid_kinds() if t != 'Sacrifice Room']       # its art is almost black
    truth = {}

    def icon(t, x, y, side):
        ic = R.icon_files()[t].resize((side, side))
        img.paste(ic, (int(x - side / 2), int(y - side / 2)), ic)

    for r in range(-1, 10):
        for c in range(9):
            x, y = dia.centre(r, c)
            inside = 0 <= r < 9
            outer = [(x, y - hh), (x + hw, y), (x, y + hh), (x - hw, y)]
            inner = [(x, y - hh * 0.9), (x + hw * 0.9, y), (x, y + hh * 0.9), (x - hw * 0.9, y)]
            if not inside:
                if (r, c) == R.ATZIRI:
                    d.polygon(outer, fill=(40, 38, 34))
                    icon("Atziri's Chamber", x, y, int(R.ICON * s))
                continue
            d.polygon(outer, fill=(6, 6, 6))
            k = rnd.random()
            if k < 0.25:
                d.polygon(inner, fill=(34, 29, 20), outline=(110, 94, 52))
                t = rnd.choice(kinds)
                icon(t, x, y, int(R.ICON * s))
                truth[(r, c)] = t
            elif k < 0.45:
                d.polygon(inner, fill=(34, 29, 20))
                d.line([inner[0], inner[2]], fill=(105, 90, 50), width=3)
                truth[(r, c)] = 'path'
            else:
                d.polygon(inner, fill=(13, 13, 12), outline=(22, 32, 31))
                truth[(r, c)] = 'empty'
    cards = []
    for i in range(rnd.randint(2, 6)):
        x, y = box[0] + R.CARD_X * s, box[1] + (R.CARD_Y0 + R.CARD_DY * i) * s
        d.polygon([(x, y - 60 * s), (x + 70 * s, y), (x, y + 60 * s), (x - 70 * s, y)], fill=(30, 26, 18),
                  outline=(150, 120, 60))
        if rnd.random() < 0.3:
            cards.append('path')
            d.line([(x - 30 * s, y), (x + 30 * s, y)], fill=(105, 90, 50), width=3)
        else:
            t = rnd.choice(kinds)
            icon(t, x, y, int(R.CARD_ICON * s))
            cards.append(t)
    img = img.filter(ImageFilter.GaussianBlur(0.5))
    return img, box, truth, cards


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

    def test_measured_place(self):
        d = R.Diamond.measured((0, 0, 2560, 1440))          # measured on a real 1.0 console picture
        self.assertEqual(d.top, (1280.0, 158.6))
        x, y = d.centre(0, 0)
        self.assertAlmostEqual(x, 1280.0)
        self.assertAlmostEqual(y, 218.0, places=1)
        self.assertAlmostEqual(d.centre(8, 0)[0], 1280 - 8 * 69.4, places=1)
        small = R.Diamond.measured((100, 50, 2020, 1130))    # 1920x1080 window placed at (100, 50)
        self.assertAlmostEqual(small.centre(4, 4)[0], 1060.0)
        self.assertAlmostEqual(small.cell_size(), d.cell_size() * 0.75)
        self.assertEqual(R.Diamond.guess((0, 0, 2560, 1440)).to_dict(), d.to_dict())


@unittest.skipIf(Image is None, 'Pillow missing')
class Cells(unittest.TestCase):
    def check(self, seed, size=(2560, 1440), off=(0, 0)):
        img, box, truth, cards = fake_console(seed, size, off)
        res = R.read_console(img, box)
        self.assertTrue(res['found'], (seed, res['fit'], res['atziri']))
        got = res['cells']
        wrong = [(k, v, got[k]) for k, v in truth.items() if got[k][0] not in (v, 'unknown')]
        self.assertEqual(wrong, [])                         # never a sure wrong cell
        right = sum(got[k][0] == v for k, v in truth.items())
        self.assertGreaterEqual(right / len(truth), 0.95, seed)
        read = [k for k, _s in res['cards']]
        self.assertEqual(len(read), len(cards))
        self.assertEqual([k for k, want in zip(read, cards) if k not in (want, 'unknown')], [])
        return res

    def test_made_up_console(self):
        for seed in (1, 2, 3):
            self.check(seed)

    def test_other_size_and_a_few_pixels_off(self):
        self.check(4, (1920, 1080))
        self.check(5, off=(3, -2))

    def test_not_the_console(self):
        rnd = random.Random(9)
        img = Image.new('RGB', (1280, 720), (30, 40, 50))
        d = ImageDraw.Draw(img)
        for _ in range(300):
            x, y = rnd.randrange(1280), rnd.randrange(720)
            d.line([(x, y), (x + rnd.randint(-80, 80), y + rnd.randint(-80, 80))],
                   fill=tuple(rnd.randrange(256) for _ in range(3)), width=2)
        self.assertFalse(R.read_console(img, (0, 0, 1280, 720))['found'])
        # the grid drawn but no Atziri chamber above it: not taken for the console either
        img2, box, _t, _c = fake_console(6)
        x, y = R.Diamond.measured(box).centre(*R.ATZIRI)
        ImageDraw.Draw(img2).rectangle((x - 50, y - 50, x + 50, y + 50), fill=(18, 18, 17))
        self.assertFalse(R.read_console(img2, box)['found'])

    def test_to_grid_keeps_planner_fixed_cells(self):
        base = temple.Grid(max_tier=4)
        cells = {(0, 0): ('Garrison', 0.9), (1, 1): ('path', 0.8), (2, 2): ('unknown', 0.2), (3, 3): ('empty', 1.0)}
        g = R.to_grid(cells, base)
        self.assertEqual(g.cells, {(0, 0): {'type': 'Garrison', 'tier': None}, (1, 1): {'type': 'Path', 'tier': None}})
        self.assertEqual((g.entrance, g.atziri, g.max_tier), ((9, 4), (-1, 4), 4))
        self.assertEqual((R.ENTRANCE, R.ATZIRI), (temple.DEFAULT_ENTRANCE, temple.DEFAULT_ATZIRI))
        self.assertEqual(R.card_types([('path', 0.6), ('unknown', 0.3), ('Alchemy Lab', 0.7)]), ['Path', 'Alchemy Lab'])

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

    def test_ready_and_no_capture(self):
        self.assertTrue(R.READY)
        src = (R.paths.PACKAGE / 'temple_read.py').read_text(encoding='utf-8')
        for bad in ('grab(', 'capture_screen', 'ImageGrab', 'after('):
            self.assertNotIn(bad, src)


@unittest.skipIf(Image is None, 'Pillow missing')
class F6Answer(unittest.TestCase):
    """What one F6 on the console does in the app: board + cards onto the temple tab, the top suggestions as gold
    numbered tags on the game cells, unsure cells never suggested."""

    def test_found_fills_tab_and_tags(self):
        import types
        from poe2coach.ui.app import App
        img, box, truth, cards = fake_console(7)
        res = R.read_console(img, box)
        free = next(k for k, v in truth.items() if v == 'empty' and k != (8, 4))
        res['cells'][free] = ('unknown', 0.35)
        got, shown, tags = {}, [], []

        def apply_read(grid, hand, unsure):
            got.update(grid=grid, hand=hand, unsure=set(unsure))
            page.recs = [{'card': hand[0] if hand else 'Path', 'cell': (8, 4)}]

        page = types.SimpleNamespace(grid_=temple.Grid(), recs=[], apply_read=apply_read,
                                     goal_key=lambda: 'atziri')
        pt = types.SimpleNamespace(still_wanted=lambda t: True, done=lambda t: None,
                                   show=lambda tg, scr, secs: tags.extend(tg))
        app = types.SimpleNamespace(
            pages={'바알 사원': page}, price_tags=pt, _f6_token=1, _note_capture=lambda **k: None,
            card=types.SimpleNamespace(show=lambda ctx, rows, secs: shown.extend(rows)),
            state=types.SimpleNamespace(status=lambda m: None,
                                        settings=types.SimpleNamespace(reward_tags=True, advice_card=True)))
        app._f6_seq = 2
        App._temple_found(app, (0, 0) + box + (1,), res, R.summary(res), seq=1, token=1)
        self.assertEqual(got, {})                                  # an older press's answer changes nothing
        pt.still_wanted = lambda t: False
        App._temple_found(app, (0, 0) + box + (1,), res, R.summary(res), seq=2, token=1)
        self.assertEqual(got, {})                                  # closed by click/Esc while reading
        pt.still_wanted = lambda t: True
        App._temple_found(app, (0, 0) + box + (1,), res, R.summary(res), seq=2, token=1)
        want = {k: ('Path' if v == 'path' else v) for k, v in truth.items() if v != 'empty'}
        self.assertEqual({k: v['type'] for k, v in got['grid'].cells.items()}, want)
        self.assertEqual(got['unsure'], {free})
        self.assertEqual(len(got['hand']), len(cards))
        self.assertEqual(shown[0][0], '바알 사원 읽었어요 ✔')
        self.assertTrue(any('확인 필요' in r[0] for r in shown))
        x, y = R.Diamond.measured(box).centre(8, 4)
        self.assertEqual(len(tags), 1)
        self.assertLess(abs(tags[0]['at'][0] - x) + abs(tags[0]['at'][1] - y), 6)


@unittest.skipIf(Image is None, 'Pillow missing')
class OlderPress(unittest.TestCase):
    """Press A's temple check finishing after press B started: A goes no further (not found, failed or found)."""

    def run_check(self, outcome, newer):
        import types
        from poe2coach.ui import app as appmod
        calls = []
        app = types.SimpleNamespace(_f6_seq=1, _f6_token=None, root=None, price_tags=None,
                                    _reward_check=lambda *a: calls.append('rewards'),
                                    _temple_found=lambda *a: calls.append('found'),
                                    _note_capture=lambda **k: calls.append('note'))
        app._press_stale = lambda seq, what: appmod.App._press_stale(app, seq, what)
        shot = appmod.winapi.Shot((10, 10, bytes(400)))
        shot.game = (0, 0, 10, 10)

        def fake_run_bg(root, work, done, fail=None, **k):
            if newer:
                app._f6_seq = 2                       # press B came while A was being read
            if outcome == 'error':
                fail(RuntimeError('x'))
            else:
                done({'found': outcome == 'found', 'fit': 1.0, 'atziri': 0.9, 'cells': {}, 'cards': [], 'ms': 1,
                      'diamond': None})
        old = appmod.run_bg
        appmod.run_bg = fake_run_bg
        try:
            appmod.App._temple_check(app, (0, 0, 0, 0, 10, 10, 1), None, shot, '')
        finally:
            appmod.run_bg = old
        return calls

    def test_older_press_stops(self):
        for outcome in ('missing', 'error', 'found'):
            self.assertEqual(self.run_check(outcome, newer=True), [], outcome)
        self.assertEqual(self.run_check('missing', newer=False), ['rewards'])
        self.assertEqual(self.run_check('error', newer=False), ['rewards'])
        self.assertEqual(self.run_check('found', newer=False), ['found'])


class LevelTextPerPress(unittest.TestCase):
    """Review 71518b9: the character text read by press A's worker never meets press B's level."""

    def test_level_text_set_with_its_own_answer(self):
        import types
        from poe2coach.ui import app as appmod
        seen = []
        pp = types.SimpleNamespace(overlay=None, tree=lambda: None)
        app = types.SimpleNamespace(
            _f6_seq=1, _f6_token=None, root=None, pages={'패시브 길': pp}, active_overlay=None, card=None,
            state=types.SimpleNamespace(build=None, status=lambda m: None,
                                        settings=types.SimpleNamespace(advice_card=False, passive_read=False,
                                                                       ocr_language='ko', league='L',
                                                                       send_copy=True, hotkeys={})),
            _whole_text=lambda shot, ctx, lang: '레벨 70 레인저 디드아이',
            _whole_rows=lambda shot: [],
            _level_found=lambda ctx, lv: seen.append((lv, app._lv_text)))
        app._press_stale = lambda seq, what: appmod.App._press_stale(app, seq, what)

        def fake_run_bg(root, work, done, fail=None, **k):
            res = work()
            app._lv_text = '레벨 12 위치 다른 캐릭터'          # another press wrote meanwhile
            done(res)
        old = appmod.run_bg
        appmod.run_bg = fake_run_bg
        try:
            appmod.App._smart_rest(app, (0, 0, 0, 0, 10, 10, 1), None, ('shot',), '')
        finally:
            appmod.run_bg = old
        self.assertEqual(seen, [(70, '레벨 70 레인저 디드아이')])


class LevelKeyPress(unittest.TestCase):
    """Review 88829b0: the separate level key shares F6's press counter, an older answer changes nothing."""

    def make(self):
        import types
        from poe2coach.ui import app as appmod
        seen = []
        app = types.SimpleNamespace(
            _f6_seq=5, root=None, card=None,
            state=types.SimpleNamespace(status=lambda m: None,
                                        settings=types.SimpleNamespace(advice_card=False, ocr_language='ko')),
            _level_found=lambda ctx, lv: seen.append(lv))
        app._press_stale = lambda seq, what: appmod.App._press_stale(app, seq, what)
        return appmod, app, seen

    def run_key(self, newer_between):
        appmod, app, seen = self.make()
        jobs = []

        def fake_run_bg(root, work, done, fail=None, alive=None, **k):
            jobs.append((done, alive))
        olds = appmod.run_bg, appmod.winapi.game_window, appmod.winapi.grab, appmod.winapi.ocr_shot
        appmod.run_bg = fake_run_bg
        appmod.winapi.game_window = lambda: (0, 0, 0, 0, 10, 10, 1)
        try:
            appmod.App.read_level(app)                     # press A
            if newer_between:
                appmod.App.read_level(app)                 # press B (or an F6) before A's answer
            done_a, alive_a = jobs[0]
            if newer_between:
                jobs[1][0]((64, '레벨 64'))                # B answers first
            done_a((70, '레벨 70'))                        # then A's late answer
        finally:
            appmod.run_bg, appmod.winapi.game_window, appmod.winapi.grab, appmod.winapi.ocr_shot = olds
        return seen, alive_a()

    def test_newest_press_wins(self):
        self.assertEqual(self.run_key(False), ([70], True))
        self.assertEqual(self.run_key(True), ([64], False))


class WholeMemoPerPicture(unittest.TestCase):
    """Review 88829b0: a late whole-window OCR of picture A never takes picture B's line positions."""

    def test_two_pictures_keep_their_rows(self):
        import types
        from poe2coach.ui import app as appmod
        app = types.SimpleNamespace(_note_capture=lambda **k: None)
        for name in ('_whole_memo_of', '_whole_rows', '_mark_rewards_done', '_rewards_done_for',
                     '_shot_from_press', '_press_of', '_keep_newest'):
            setattr(app, name, getattr(appmod.App, name).__get__(app))
        shot_a, shot_b = ('A',), ('B',)
        old = appmod.winapi.ocr_shot
        appmod.winapi.ocr_shot = lambda shot, *a, **k: (shot[0] + ' text', [(shot[0], 1, 2, 3, 4)])
        try:
            appmod.App._whole_text(app, shot_b, None, 'ko')
            appmod.App._whole_text(app, shot_a, None, 'ko')        # older press finishes later
        finally:
            appmod.winapi.ocr_shot = old
        self.assertEqual(app._whole_rows(shot_b), [('B', 1, 2, 3, 4)])
        self.assertEqual(app._whole_rows(shot_a), [('A', 1, 2, 3, 4)])
        app._mark_rewards_done(shot_b)
        app._mark_rewards_done(shot_a)
        self.assertTrue(app._rewards_done_for(shot_b) and app._rewards_done_for(shot_a))
        self.assertFalse(app._rewards_done_for(('C',)))

    def test_newest_press_kept_when_older_ones_finish_later(self):
        import types
        from poe2coach.ui import app as appmod
        app = types.SimpleNamespace(_note_capture=lambda **k: None)
        for name in ('_whole_memo_of', '_whole_rows', '_mark_rewards_done', '_rewards_done_for',
                     '_shot_from_press', '_press_of', '_keep_newest'):
            setattr(app, name, getattr(appmod.App, name).__get__(app))
        shots = {n: (n,) for n in 'ABCD'}
        for i, n in enumerate('ABCD'):
            app._shot_from_press(shots[n], i + 1)              # presses A=1 .. D=4
        old = appmod.winapi.ocr_shot
        appmod.winapi.ocr_shot = lambda shot, *a, **k: (shot[0], [(shot[0], 0, 0, 1, 1)])
        try:
            for n in 'DABC':                                   # newest D first, then the older workers
                appmod.App._whole_text(app, shots[n], None, 'ko')
                app._mark_rewards_done(shots[n])
        finally:
            appmod.winapi.ocr_shot = old
        self.assertEqual(app._whole_rows(shots['D']), [('D', 0, 0, 1, 1)])
        self.assertTrue(app._rewards_done_for(shots['D']))
        self.assertEqual(app._whole_rows(shots['A']), [])        # the oldest press went first
        self.assertFalse(app._rewards_done_for(shots['A']))


class PinnedTags(unittest.TestCase):
    def test_one_tag_per_cell(self):
        from poe2coach.ui.app import temple_tags
        dia = R.Diamond.measured((0, 0, 2560, 1440))
        tags = temple_tags([{'card': 'Path', 'cell': (8, 4)}, {'card': 'Garrison', 'cell': (7, 3)},
                            {'card': 'Treasure Vault', 'cell': (8, 4)}], dia, temple.kr)
        self.assertEqual(len(tags), 2)
        self.assertTrue(tags[0]['best'])
        self.assertTrue(tags[0]['label'].startswith('1 ') and ' · 3 ' in tags[0]['label'])
        self.assertFalse(tags[1]['best'])

    def test_tags_sit_on_their_points(self):
        from poe2coach.win import price_tags
        placed = price_tags.layout([{'label': '1 길', 'price': '', 'at': (500, 400)},
                                    {'label': '2 희생의 방', 'price': '', 'at': (5, 5)}], (0, 0, 1920, 1080))
        (g1, x1, y1, w1, h1), (_g2, x2, y2, _w2, _h2) = placed
        self.assertEqual((x1 + w1 // 2, y1 + h1 // 2), (500, 400))
        self.assertEqual((x2, y2), (0, 0))                      # kept on the screen


@unittest.skipUnless(Image is not None and os.environ.get('POE2COACH_TEMPLE_SHOT'), 'private console picture')
class RealConsole(unittest.TestCase):
    """The home picture of 2026-12-25 (2560x1440 game part): 3 garrisons, 6 paths, the architect; 6 cards."""
    WANT = {(5, 3): 'Garrison', (5, 5): 'Garrison', (6, 2): 'Garrison', (1, 7): "Architect's Chamber",
            (5, 4): 'path', (6, 3): 'path', (6, 4): 'path', (7, 4): 'path', (7, 5): 'path', (8, 4): 'path'}
    CARDS = ['Treasure Vault', 'path', 'Alchemy Lab', 'Sacrificial Chamber', 'path', 'path']

    def test_read(self):
        img = Image.open(os.environ['POE2COACH_TEMPLE_SHOT']).convert('RGB').crop((0, 0, 2560, 1440))
        for pic, box in ((img, (0, 0, 2560, 1440)), (img.resize((1920, 1080), Image.LANCZOS), (0, 0, 1920, 1080))):
            res = R.read_console(pic, box)
            self.assertTrue(res['found'])
            got = {k: v[0] for k, v in res['cells'].items() if v[0] != 'empty'}
            self.assertEqual(got, self.WANT)
            self.assertEqual([k for k, _s in res['cards']], self.CARDS)


if __name__ == '__main__':
    unittest.main()
