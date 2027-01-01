"""User 2026-12-27 "저항력이며 정신력 다 읽어와줘": F6 on the game's character window reads its numbers from the
same picture. Boxes below follow the home 2560x1440 screenshot (positions measured on it, text as shown)."""
import sys
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'app'))

from poe2coach import char_panel as P   # noqa: E402

K=1.28
def box(x0,y0,x1,y1,t): return (round(x0*K),round(y0*K),round(x1*K),round(y1*K),t)
SPLIT=[box(316,66,376,84,'캐릭터'),box(326,109,366,123,'캐릭터이름'),
 box(80,138,270,154,'레벨 82 애컬라이트 오브 차율라'),box(80,163,148,178,'미궁 은신처'),box(80,188,268,204,'Conquerors of Wraeclast 리그'),
 box(430,138,446,153,'힘'),box(560,138,578,153,'49'),box(430,163,456,178,'민첩'),box(560,163,578,178,'90'),
 box(430,188,458,204,'지능'),box(560,188,586,204,'360'),
 box(91,282,134,297,'생명력'),box(96,307,130,321,'1174'),box(224,282,312,297,'에너지 보호막'),box(250,307,286,321,'4798'),
 box(412,282,438,297,'마나'),box(408,307,442,321,'1209'),box(558,282,602,297,'정신력'),box(568,307,594,321,'150'),
 box(162,394,204,409,'방어도'),box(171,418,195,432,'0%'),box(332,394,360,409,'회피'),box(333,418,361,432,'27%'),
 box(496,394,524,409,'막기'),box(497,418,525,432,'20%'),box(332,455,362,469,'저항'),
 box(118,503,148,518,'화염'),box(245,502,322,518,'76% (81%)'),box(412,503,440,518,'냉기'),box(540,502,614,518,'72% (72%)'),
 box(118,563,148,578,'번개'),box(245,562,322,578,'69% (69%)'),box(412,563,452,578,'카오스'),box(540,562,614,578,'85% (92%)'),
 box(46,627,102,646,'생명력'),box(46,660,116,675,'최대 생명력'),box(598,660,636,675,'1174'),
 box(46,697,164,716,'에너지 보호막'),box(46,730,158,745,'최대 에너지 보호막'),box(598,730,636,745,'4798'),
 box(46,753,200,768,'초당 에너지 보호막 재충전'),box(596,753,636,768,'599.8'),
 box(1790,850,1818,866,'마나'),box(1855,850,1955,866,'1,209/1,209'),box(1785,875,1832,891,'정신력'),box(1897,875,1955,891,'4/150')]
MERGED = list(SPLIT)
def merge(a,b):
    ra=[r for r in MERGED if r[4]==a][0]; rb=[r for r in MERGED if r[4]==b and r[1]==ra[1] or (r[4]==b and abs(r[1]-ra[1])<4)][0]
    MERGED.remove(ra); MERGED.remove(rb); MERGED.append((ra[0],ra[1],rb[2],rb[3],a+' '+b))


WANT = {'str': 49, 'dex': 90, 'int': 360, 'life': 1174, 'es': 4798, 'mana': 1209, 'spirit': 150, 'armour': 0,
        'evasion': 27, 'block': 20, 'fire': {'value': 76, 'max': 81}, 'cold': {'value': 72, 'max': 72},
        'lightning': {'value': 69, 'max': 69}, 'chaos': {'value': 85, 'max': 92}}


class Read(unittest.TestCase):
    def test_split_and_merged_lines(self):
        self.assertEqual(P.read(SPLIT), WANT)
        self.assertEqual(P.read(MERGED), WANT)

    def test_lower_lines_cross_check(self):
        rows = [r if r[4] != '4798' or r[1] > 600 else r[:4] + ('4796',) for r in SPLIT]   # top value misread
        out = P.read(rows)
        self.assertNotIn('es', out)                      # two readings disagree: left out, never guessed
        self.assertEqual(out['life'], 1174)

    def test_not_the_window(self):
        self.assertEqual(P.read([r for r in SPLIT if not r[4].startswith('레벨')]), {})
        self.assertEqual(P.read([box(80, 138, 270, 154, '레벨 82 애컬라이트 오브 차율라'), box(91, 282, 134, 297, '생명력'),
                                 box(96, 307, 130, 321, '1174')]), {})
        self.assertEqual(P.read([]), {})

    def test_hud_numbers_outside_the_window_ignored(self):
        out = P.read([r for r in SPLIT if r[4] not in ('1209', '150')])
        self.assertNotIn('mana', out)                    # the bottom-right HUD "1,209/1,209" is not taken
        self.assertNotIn('spirit', out)

    def test_summary(self):
        self.assertEqual(P.summary(WANT), '생명력 1,174 · 보호막 4,798 · 마나 1,209 · 정신력 150 · 저항 76/72/69/85')


class RealOcr(unittest.TestCase):
    """What Windows OCR really returned on the home PC: labels lost ("힘", "번개"), icon specks ("2시 화염"),
    "76%" as "760/0", "360=", and "0%" (armour) not read at all."""

    def test_home_capture(self):
        import json
        rows = [tuple(r) for r in json.loads((Path(__file__).parent / 'fixtures' / 'char_window_ocr_1440.json')
                                             .read_text(encoding='utf-8'))['lines']]
        out = P.read(rows)
        self.assertEqual({k: out.get(k) for k in ('str', 'dex', 'int', 'life', 'es', 'mana', 'spirit', 'evasion',
                                                   'block')},
                         {'str': 49, 'dex': 90, 'int': 360, 'life': 1187, 'es': 4798, 'mana': 1213, 'spirit': 150,
                          'evasion': 27, 'block': 20})
        self.assertEqual(out['fire'], {'value': 76, 'max': None})
        self.assertEqual(out['lightning'], {'value': 69, 'max': 69})
        self.assertEqual(out['cold'], {'value': 72, 'max': 72})
        self.assertEqual(out['chaos'], {'value': 85, 'max': 92})
        self.assertNotIn('armour', out)                   # not on the OCR at all: left out
        from poe2coach import builds_store
        lv_line = next(r[4] for r in rows if r[4].startswith('레벨'))
        self.assertEqual(builds_store.who_from_text(lv_line), {'class': 'Monk', 'asc': 'Acolyte of Chayula'})
        self.assertEqual(builds_store.level_from_text(lv_line), 83)


class Saved(unittest.TestCase):
    def test_f6_saves_on_the_seen_character(self):
        from poe2coach import chars, paths
        from poe2coach.ui import app as appmod
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        old_dir = paths.user_dir
        paths.user_dir = lambda: Path(tmp.name)
        self.addCleanup(setattr, paths, 'user_dir', old_dir)
        found = []
        app = SimpleNamespace(_f6_seq=1, root=None, pages={},
                              state=SimpleNamespace(settings=SimpleNamespace(ocr_language='ko')),
                              _whole_text=lambda shot, ctx, lang: '\n'.join(r[4] for r in SPLIT),
                              _whole_rows=lambda shot: SPLIT,
                              _level_found=lambda ctx, lv: found.append((lv, app._lv_text, app._lv_stats)))
        app._press_stale = lambda seq, what: False
        old = appmod.run_bg
        appmod.run_bg = lambda root, work, done, fail=None, **k: done(work())
        try:
            appmod.App._level_whole_check(app, (0, 0, 0, 0, 2560, 1440, 1), ('shot',), '레벨 82', 82, 1, lambda: True)
        finally:
            appmod.run_bg = old
        lv, text, stats = found[0]
        self.assertEqual((lv, stats), (82, WANT))
        self.assertIn('애컬라이트', text)
        appmod.App._save_panel_stats(app, {'class': 'Monk', 'asc': 'Acolyte of Chayula'}, 82, stats)
        rec = chars.load()['Monk/Acolyte of Chayula']
        self.assertEqual(rec['level'], 82)
        self.assertEqual(rec['stats']['chaos'], {'value': 85, 'max': 92})
        self.assertNotIn('build', rec)                   # a new character never takes the loaded build by itself


class OfferButton(unittest.TestCase):
    """Home log 2026-12-27: pack(before=...) inside the build tab's FlowFrame raised "isn't packed" and the level
    read by F6 was lost."""

    def test_offer_in_a_flow_row(self):
        import tkinter as tk
        from tkinter import ttk
        from poe2coach.ui.common import FlowFrame
        from poe2coach.ui.page_build import BuildPage
        try:
            root = tk.Tk()
        except tk.TclError:
            self.skipTest('no display')
        self.addCleanup(root.destroy)
        root.geometry('600x80')
        row = FlowFrame(root)
        row.pack(fill='x')
        page = SimpleNamespace(_offered=0)
        page.offer_btn = ttk.Button(row, text='')
        page.level_note = ttk.Label(row, text='note')
        page.level_note.pack(side='left')
        root.update()                                     # the row switches its children to place()
        self.assertEqual(page.level_note.winfo_manager(), 'place')
        page._reflow_row = BuildPage._reflow_row.__get__(page)
        page._offer_owner = lambda: ('me', 1, 0)
        BuildPage.offer_level(page, 83)
        root.update()
        self.assertTrue(page.offer_btn.winfo_ismapped())
        self.assertEqual(page._offered, 83)


class GameDiff(unittest.TestCase):
    """PoB2 numbers vs the game's own character window (home 12-27: res 46/37/9 in the coach, 76/72/69 in game)."""

    def test_lists_only_real_differences(self):
        from unittest import mock
        from poe2coach.ui.page_build import BuildPage
        page = SimpleNamespace(_game_key=lambda: 'Monk/Acolyte of Chayula', state=SimpleNamespace(build=None))
        game = {'life': 1187, 'es': 4798, 'fire': {'value': 76, 'max': 81}, 'cold': {'value': 72}, 'str': 49}
        calc = {'Life': 1397, 'EnergyShield': 4790, 'FireResist': 46, 'ColdResist': 72, 'Str': 49, 'Mana': 900}
        with mock.patch('poe2coach.chars.stats_of', return_value=game):
            out = BuildPage._game_diff(page, calc)
        self.assertEqual(out, ['생명력 1,397→1,187', '화염 46→76'])        # ES within 3 %, mana not read

    def test_nothing_without_a_game_read(self):
        from unittest import mock
        from poe2coach.ui.page_build import BuildPage
        page = SimpleNamespace(_game_key=lambda: 'Monk/Acolyte of Chayula', state=SimpleNamespace(build=None))
        with mock.patch('poe2coach.chars.stats_of', return_value=None):
            self.assertEqual(BuildPage._game_diff(page, {'Life': 1}), [])


class Review1de58fd(unittest.TestCase):
    """ChatGPT review 2026-12-27 23:36: whose window it is must be sure before its numbers are kept."""

    def setUp(self):
        import tempfile
        from poe2coach import paths
        self.tmp = Path(tempfile.mkdtemp())
        self._ud = paths.user_dir
        paths.user_dir = lambda: self.tmp

    def tearDown(self):
        from poe2coach import paths
        paths.user_dir = self._ud

    def found(self, text, stats, build=None):
        from poe2coach.ui import app as A
        calls, cards = [], []
        fake = SimpleNamespace()
        fake.state = SimpleNamespace(build=build, settings=SimpleNamespace(advice_card=True, build_is_mine=True),
                                     status=lambda m: calls.append(m))
        fake.pages = {'빌드': SimpleNamespace(set_char_level=lambda lv, source='': 't', offer_level=lambda lv: None)}
        fake.card = SimpleNamespace(show=lambda ctx, rows, t: cards.append(rows))
        fake._other_character = lambda ctx, lv, who: cards.append([('다른 캐릭터예요', 'title')])
        fake._panel_rows = A.App._panel_rows.__get__(fake)
        fake._save_panel_stats = A.App._save_panel_stats.__get__(fake)
        fake._lv_text, fake._lv_stats = text, dict(stats)
        A.App._level_found(fake, None, 40)
        return cards

    def test_no_ascendancy_read_saves_nothing_and_claims_nothing(self):
        from poe2coach import chars
        chars.set_level('Monk/Acolyte of Chayula', 83)              # the only Monk record is someone else's
        cards = self.found('레벨 40 몽크', {'life': 900})
        self.assertIsNone(chars.stats_of('Monk/Acolyte of Chayula'))
        self.assertFalse(any('저장 ✔' in r[0] for c in cards for r in c))

    def test_sure_new_character_is_saved_and_said(self):
        from poe2coach import chars
        cards = self.found('레벨 40 애컬라이트 오브 차율라', {'life': 900})
        self.assertEqual(chars.stats_of('Monk/Acolyte of Chayula')['life'], 900)
        self.assertTrue(any('저장 ✔' in r[0] for c in cards for r in c))

    def run_whole(self, near, whole):
        from poe2coach.ui import app as appmod
        seen = []
        app = SimpleNamespace(_f6_seq=3, root=None, state=SimpleNamespace(settings=SimpleNamespace(ocr_language='ko')),
                              _whole_text=lambda shot, ctx, lang: whole, _whole_rows=lambda shot: ['rows'],
                              _level_found=lambda ctx, lv: seen.append((app._lv_text, app._lv_stats, app._lv_unsure)))
        app._press_stale = lambda seq, what: appmod.App._press_stale(app, seq, what)
        old_bg, old_ps = appmod.run_bg, appmod._panel_stats
        appmod.run_bg = lambda root, work, done, fail=None, **k: done(work())
        appmod._panel_stats = lambda rows, ctx: {'life': 900}
        try:
            appmod.App._level_whole_check(app, None, ('shot',), near, 82, 3, lambda: True)
        finally:
            appmod.run_bg, appmod._panel_stats = old_bg, old_ps
        return seen[0]

    def test_crop_and_whole_name_different_characters(self):
        text, stats, unsure = self.run_whole('레벨 82 데드아이', '레벨 82 애컬라이트 오브 차율라\n힘 49')
        self.assertEqual(stats, {})                                  # whose numbers they are isn't sure
        self.assertTrue(unsure)                                      # ...nor whose level (review ccfeb19)

    def test_crop_and_whole_agree(self):
        text, stats, unsure = self.run_whole('레벨 82 애컬라이트 오브 차율라', '레벨 82 애컬라이트 오브 차율라\n힘 49')
        self.assertEqual(stats, {'life': 900})
        self.assertFalse(unsure)

    def test_whole_names_nobody(self):
        self.assertEqual(self.run_whole('레벨 82 데드아이', '레벨 82\n힘 49')[1], {})

    def test_one_value_box_never_feeds_two_labels(self):
        # "힘" and "민첩" side by side, the 힘 value lost: the one box 90 is near both labels
        rows = [[10, 100, 200, 130, '레벨 83 애컬라이트 오브 차율라'],
                [10, 200, 40, 230, '힘'], [60, 200, 100, 230, '민첩'], [110, 200, 150, 230, '90'],
                [10, 300, 80, 330, '생명력 1187'], [10, 340, 80, 370, '마나 1213'], [10, 380, 90, 410, '정신력 150'],
                [10, 420, 120, 450, '에너지 보호막 4798'], [10, 460, 80, 490, '회피 27%'], [10, 500, 80, 530, '막기 20%'],
                [10, 540, 80, 570, '화염 76%'], [10, 580, 80, 610, '냉기 72%']]
        out = P.read(rows)
        self.assertNotIn('str', out)
        self.assertNotIn('dex', out)
        self.assertEqual(out.get('life'), 1187)


class Review170ce89(unittest.TestCase):
    """ChatGPT review 2026-12-28 00:31: an old level offer and a level-mismatched comparison."""

    def page(self):
        from poe2coach.ui.page_build import BuildPage
        calls = []
        page = SimpleNamespace(_offered=0, _offer_for=None, _lv_gen=0, state=SimpleNamespace(
            build=SimpleNamespace(level=90), status=lambda m: calls.append(m)))
        page.offer_btn = SimpleNamespace(configure=lambda **k: None, winfo_ismapped=lambda: True,
                                         winfo_manager=lambda: 'place', pack_forget=lambda: None,
                                         place_forget=lambda: None, master=None)
        for name in ('_offer_owner', 'offer_level', '_drop_offer', '_take_offer', '_reflow_row'):
            setattr(page, name, getattr(BuildPage, name).__get__(page))
        page.set_char_level = lambda lv, source='': calls.append(('set', lv))
        return page, calls

    def test_offer_taken_for_the_same_character(self):
        from unittest import mock
        page, calls = self.page()
        with mock.patch('poe2coach.gear_store.owner', return_value='Monk/Acolyte of Chayula'):
            page.offer_level(83)
            page._take_offer()
        self.assertIn(('set', 83), calls)

    def test_offer_dropped_after_switching_character(self):
        from unittest import mock
        page, calls = self.page()
        with mock.patch('poe2coach.gear_store.owner', return_value='Monk/Acolyte of Chayula'):
            page.offer_level(83)
        page.state.build = SimpleNamespace(level=70)                  # B's build opened
        with mock.patch('poe2coach.gear_store.owner', return_value='Ranger/Deadeye'):
            page._take_offer()
        self.assertNotIn(('set', 83), calls)
        self.assertEqual(page._offered, 0)

    def test_offer_dropped_after_a_newer_level(self):
        from unittest import mock
        page, calls = self.page()
        with mock.patch('poe2coach.gear_store.owner', return_value='Monk/Acolyte of Chayula'):
            page.offer_level(83)
            page._lv_gen += 1                                         # a sure F6 / typed level came in since
            page._take_offer()
        self.assertNotIn(('set', 83), calls)

    def test_other_level_is_not_compared(self):
        from unittest import mock
        from poe2coach.ui.page_build import BuildPage
        page = SimpleNamespace(_game_key=lambda: 'k', state=SimpleNamespace(build=SimpleNamespace(level=90)))
        game = {'level': 68, 'life': 1630}
        with mock.patch('poe2coach.chars.stats_of', return_value=game):
            self.assertIsNone(BuildPage._game_diff(page, {'Life': 1932}))
            page.state.build.level = 68
            self.assertEqual(BuildPage._game_diff(page, {'Life': 1932}), ['생명력 1,932→1,630'])

    def test_resists_use_points(self):
        from unittest import mock
        from poe2coach.ui.page_build import BuildPage
        page = SimpleNamespace(_game_key=lambda: 'k', state=SimpleNamespace(build=None))
        with mock.patch('poe2coach.chars.stats_of', return_value={'fire': {'value': 76}, 'cold': {'value': 72}}):
            self.assertEqual(BuildPage._game_diff(page, {'FireResist': 73, 'ColdResist': 70}), ['화염 73→76'])


class ReviewCcfeb19(unittest.TestCase):
    """ChatGPT review 2026-12-28 01:30: an unsure identity must not write the LEVEL either (stage, guide)."""

    def setUp(self):
        import tempfile
        from poe2coach import paths
        self.tmp = Path(tempfile.mkdtemp())
        self._ud = paths.user_dir
        paths.user_dir = lambda: self.tmp

    def tearDown(self):
        from poe2coach import paths
        paths.user_dir = self._ud

    def found(self, text, unsure=False):
        from poe2coach.ui import app as A
        calls = []
        fake = SimpleNamespace()
        fake.state = SimpleNamespace(build=SimpleNamespace(class_name='Monk', ascendancy='Acolyte of Chayula'),
                                     settings=SimpleNamespace(advice_card=False, build_is_mine=True),
                                     status=lambda m: None)
        fake.pages = {'빌드': SimpleNamespace(set_char_level=lambda lv, source='': calls.append(('set', lv)) or '',
                                             offer_level=lambda lv: calls.append(('offer', lv)))}
        fake.card = SimpleNamespace(show=lambda *a: None)
        fake._other_character = lambda ctx, lv, who: calls.append(('other', lv))
        fake._panel_rows = A.App._panel_rows.__get__(fake)
        fake._save_panel_stats = A.App._save_panel_stats.__get__(fake)
        fake._lv_text, fake._lv_stats, fake._lv_unsure = text, {'life': 900}, unsure
        A.App._level_found(fake, None, 40)
        return calls

    def test_class_only_on_an_ascended_character_is_offered(self):
        self.assertEqual(self.found('레벨 40 몽크'), [('offer', 40)])

    def test_two_names_for_one_window_is_offered(self):
        self.assertEqual(self.found('레벨 40 데드아이', unsure=True), [('offer', 40)])

    def test_sure_same_character_is_written(self):
        self.assertEqual(self.found('레벨 40 애컬라이트 오브 차율라'), [('set', 40)])

    def test_crop_lost_the_ascendancy_whole_has_it(self):
        text, stats, unsure = Review1de58fd.run_whole(self, '레벨 82 몽크', '레벨 82 애컬라이트 오브 차율라\n힘 49')
        self.assertIn('차율라', text)
        self.assertFalse(unsure)


class Review0cb107d(unittest.TestCase):
    """ChatGPT review 2026-12-28 02:31: a gear-off preview is never compared with the game window."""

    def label(self, preview, stats):
        from unittest import mock
        from poe2coach.ui.page_build import BuildPage
        seen = {}
        page = SimpleNamespace(_reference=lambda: '', _game_key=lambda: 'k', tiles={},
                               state=SimpleNamespace(build=SimpleNamespace(level=68)),
                               kind_lab=SimpleNamespace(configure=lambda **k: seen.update(k)))
        page._game_diff = BuildPage._game_diff.__get__(page)
        game = {'level': 68, 'life': 1630, 'at': 0}
        with mock.patch('poe2coach.chars.stats_of', return_value=game):
            BuildPage._fill_tiles(page, stats, preview=preview)
        return seen['text']

    def test_preview_says_not_comparable(self):
        self.assertIn('장비 뺀 미리보기', self.label(True, {'Life': 900}))

    def test_back_to_real_gear_compares_again(self):
        text = self.label(False, {'Life': 900})
        self.assertIn('계산값 ≠ 게임 창(F6 ', text)                  # says which F6 it compares with
        self.assertIn('생명력 900→1,630', text)


class ReviewE8bbcff(unittest.TestCase):
    """ChatGPT review 2026-12-28 03:31: clashes outside the same-level case; nothing written while unsure."""

    def setUp(self):
        import tempfile
        from poe2coach import paths
        self.tmp = Path(tempfile.mkdtemp())
        self._ud = paths.user_dir
        paths.user_dir = lambda: self.tmp

    def tearDown(self):
        from poe2coach import paths
        paths.user_dir = self._ud

    def test_crop_level_differs_from_named_window(self):
        text, stats, unsure = Review1de58fd.run_whole(self, '레벨 40 데드아이', '레벨 83 애컬라이트 오브 차율라\n힘 49')
        self.assertTrue(unsure)

    def test_two_characters_in_the_whole_picture(self):
        text, stats, unsure = Review1de58fd.run_whole(self, '레벨 82 데드아이',
                                                      '레벨 82 데드아이\n레벨 82 애컬라이트 오브 차율라')
        self.assertTrue(unsure)

    def test_crop_naming_nobody_is_not_a_clash(self):
        text, stats, unsure = Review1de58fd.run_whole(self, '레벨 82', '레벨 82 애컬라이트 오브 차율라\n힘 49')
        self.assertFalse(unsure)
        self.assertIn('차율라', text)

    def run_found(self, build, text, unsure):
        import json
        from poe2coach import chars
        from poe2coach.ui import app as A
        chars.set_stats('Monk/Acolyte of Chayula', 83, {'life': 1187})
        before = json.dumps(chars.load(), sort_keys=True)
        calls = []
        fake = SimpleNamespace()
        fake.state = SimpleNamespace(build=build, settings=SimpleNamespace(advice_card=False, build_is_mine=True),
                                     status=lambda m: None)
        fake.pages = {'빌드': SimpleNamespace(set_char_level=lambda lv, source='': calls.append(('set', lv)) or '',
                                             offer_level=lambda lv: calls.append(('offer', lv)))}
        fake.card = SimpleNamespace(show=lambda *a: None)
        fake._other_character = lambda ctx, lv, who: calls.append(('other', lv))
        fake._panel_rows = A.App._panel_rows.__get__(fake)
        fake._save_panel_stats = A.App._save_panel_stats.__get__(fake)
        fake._lv_text, fake._lv_stats, fake._lv_unsure = text, {'life': 900}, unsure
        A.App._level_found(fake, None, 40)
        return calls, before == json.dumps(chars.load(), sort_keys=True)

    def test_unsure_writes_no_record_level_or_stage(self):
        calls, same = self.run_found(SimpleNamespace(class_name='Monk', ascendancy='Acolyte of Chayula'),
                                     '레벨 40 애컬라이트 오브 차율라', True)
        self.assertEqual(calls, [('offer', 40)])       # no set_char_level = no level, stage or guide change
        self.assertTrue(same)                          # characters.json untouched

    def test_unsure_on_first_run_without_a_character(self):
        calls, same = self.run_found(None, '레벨 40 데드아이', True)
        self.assertEqual(calls, [('offer', 40)])
        self.assertTrue(same)

    def test_sure_read_still_saves(self):
        calls, same = self.run_found(SimpleNamespace(class_name='Monk', ascendancy='Acolyte of Chayula'),
                                     '레벨 40 애컬라이트 오브 차율라', False)
        self.assertEqual(calls, [('set', 40)])
        self.assertFalse(same)


class Review8994562(unittest.TestCase):
    """ChatGPT review 2026-12-28 05:30: level and name read as one candidate; the whole-picture-only path too."""

    def test_unnamed_levels_outvoting_the_named_line(self):
        from poe2coach import builds_store as B
        self.assertTrue(B.who_clash('레벨 40\n레벨 40\n레벨 83 애컬라이트 오브 차율라'))

    def test_same_character_two_levels(self):
        from poe2coach import builds_store as B
        self.assertTrue(B.who_clash('레벨 40 데드아이\n레벨 83 데드아이'))

    def test_one_clean_window(self):
        from poe2coach import builds_store as B
        self.assertFalse(B.who_clash('캐릭터\n레벨 83 애컬라이트 오브 차율라\n요구 레벨 40\n힘 49'))
        self.assertFalse(B.who_clash('레벨 40'))                     # names nobody: not a clash

    def test_whole_only_path_marks_unsure(self):
        """_smart_rest: no level near the mouse, the whole picture has two characters -> offer, nothing written."""
        import json
        from poe2coach import builds_store as B
        text = '레벨 40 데드아이\n레벨 83 애컬라이트 오브 차율라'
        self.assertTrue(B.who_clash(text))
        self.assertIsNone(B.who_from_text(text))
        src = (Path(__file__).resolve().parents[1] / 'app' / 'poe2coach' / 'ui' / 'app.py').read_text(encoding='utf-8')
        self.assertIn("held['lv_unsure'] = builds_store.who_clash(whole)", src)
        self.assertIn("self._lv_unsure = bool(held.get('lv_unsure'))", src)
        # with that flag _level_found offers only, also on a first run (ReviewE8bbcff covers the writes)
        tc = ReviewE8bbcff('test_unsure_on_first_run_without_a_character')
        tc.setUp()
        try:
            calls, same = tc.run_found(None, text, True)
        finally:
            tc.tearDown()
        self.assertEqual(calls, [('offer', 40)])
        self.assertTrue(same)

    def test_crop_path_uses_the_same_rule(self):
        text, stats, unsure = Review1de58fd.run_whole(self, '레벨 40', '레벨 40\n레벨 40\n레벨 83 애컬라이트 오브 차율라')
        self.assertTrue(unsure)
        self.assertEqual(stats, {})


class ReviewEa42512(unittest.TestCase):
    """ChatGPT review 2026-12-28 07:19: the level written must be the one next to the name, on every F6 path."""

    def setUp(self):
        self.t = ReviewE8bbcff('test_sure_read_still_saves')
        self.t.setUp()

    def tearDown(self):
        self.t.tearDown()

    def run_lv(self, build, text, lv):
        from poe2coach.ui import app as A
        import json
        from poe2coach import chars
        chars.set_stats('Ranger/Deadeye', 83, {'life': 1630})
        before = json.dumps(chars.load(), sort_keys=True)
        calls = []
        fake = SimpleNamespace()
        fake.state = SimpleNamespace(build=build, settings=SimpleNamespace(advice_card=False, build_is_mine=True),
                                     status=lambda m: None)
        fake.pages = {'빌드': SimpleNamespace(set_char_level=lambda lv, source='': calls.append(('set', lv)) or '',
                                             offer_level=lambda lv: calls.append(('offer', lv)))}
        fake.card = SimpleNamespace(show=lambda *a: None)
        fake._other_character = lambda ctx, lv, who: calls.append(('other', lv))
        fake._panel_rows = A.App._panel_rows.__get__(fake)
        fake._save_panel_stats = A.App._save_panel_stats.__get__(fake)
        fake._lv_text, fake._lv_stats = text, {'life': 900}       # what any path hands over (no unsure flag)
        A.App._level_found(fake, None, lv)
        return calls, before == json.dumps(chars.load(), sort_keys=True)

    def test_weighted_level_not_next_to_the_name(self):
        from poe2coach import builds_store as B
        text = '레벨 40 12345678레인저\n레벨 83 데드아이\n레벨 83 데드아이'
        lv = B.level_from_text(text, ('레인저',))                 # what the whole-only path picks
        self.assertEqual(lv, 40)
        ranger = SimpleNamespace(class_name='Ranger', ascendancy='Deadeye')
        for build in (ranger, None):                              # existing character and first run
            calls, same = self.run_lv(build, text, lv)
            self.assertEqual(calls, [('offer', 40)])
            self.assertTrue(same)

    def test_level_key_same_name_two_levels(self):
        calls, same = self.run_lv(SimpleNamespace(class_name='Ranger', ascendancy='Deadeye'),
                                  '레벨 40 데드아이\n레벨 83 데드아이', 40)
        self.assertEqual(calls, [('offer', 40)])
        self.assertTrue(same)

    def test_required_level_lines_are_ignored(self):
        from poe2coach import builds_store as B
        self.assertFalse(B.who_clash('레벨 83 데드아이\n요구 레벨 40 데드아이'))
        calls, same = self.run_lv(SimpleNamespace(class_name='Ranger', ascendancy='Deadeye'),
                                  '레벨 83 데드아이\n요구 레벨 40 데드아이', 83)
        self.assertEqual(calls, [('set', 83)])

    def test_one_clean_line_is_written(self):
        calls, same = self.run_lv(SimpleNamespace(class_name='Ranger', ascendancy='Deadeye'), '레벨 84 데드아이', 84)
        self.assertEqual(calls, [('set', 84)])
        self.assertFalse(same)                                    # stats saved on the Deadeye record


if __name__ == '__main__':
    unittest.main()


class SpiritReserveReviewDdffe7e(unittest.TestCase):
    """Review ddffe7e: 350 in game vs 360 calculated with 355 reserved is 5 short, not 5 left."""

    def page(self, game, level=None):
        from unittest import mock
        from poe2coach.ui.page_build import BuildPage
        page = SimpleNamespace(_game_key=lambda: 'k', _reference=lambda: '',
                               state=SimpleNamespace(build=SimpleNamespace(level=level) if level else None))
        page._game_spirit = BuildPage._game_spirit.__get__(page)
        return page, mock.patch('poe2coach.chars.stats_of', return_value=game)

    def test_spirit_difference_is_never_tolerated(self):
        from poe2coach.ui.page_build import BuildPage
        page, p = self.page({'spirit': 350})
        with p:
            self.assertEqual(BuildPage._game_diff(page, {'Spirit': 360}), ['정신력 360→350'])
            self.assertEqual(BuildPage._game_diff(page, {'Spirit': 350}), [])

    def test_sheet_uses_the_game_total(self):
        from poe2coach.ui.page_build import BuildPage
        from poe2coach.ui.common import COLORS

        class Lab:
            def configure(self, **kw):
                self.kw = kw
        page, p = self.page({'spirit': 350})
        lab = Lab()
        page.sheet = {'Spirit': lab}
        with p:
            BuildPage._fill_sheet(page, {'Spirit': 360, 'SpiritUnreserved': 5})
        self.assertEqual(lab.kw['text'], '확인 필요 · 게임 350 / 예약 355')
        self.assertEqual(lab.kw['fg'], COLORS['bad'])
        with p:
            BuildPage._fill_sheet(page, {'Spirit': 360, 'SpiritUnreserved': 5}, preview=True)
        self.assertEqual(lab.kw['text'], '5 / 360')                  # gear taken off: not the game's character

    def test_other_level_or_reference_keeps_the_plan(self):
        from poe2coach.ui.page_build import BuildPage
        page, p = self.page({'spirit': 350, 'level': 80}, level=90)
        with p:
            self.assertIsNone(BuildPage._game_spirit(page, {'Spirit': 360}))
        page, p = self.page({'spirit': 350})
        page._reference = lambda: '참고 빌드'
        with p:
            self.assertIsNone(BuildPage._game_spirit(page, {'Spirit': 360}))
