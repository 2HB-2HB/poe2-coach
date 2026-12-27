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
        BuildPage.offer_level(page, 83)
        root.update()
        self.assertTrue(page.offer_btn.winfo_ismapped())
        self.assertEqual(page._offered, 83)


class GameDiff(unittest.TestCase):
    """PoB2 numbers vs the game's own character window (home 12-27: res 46/37/9 in the coach, 76/72/69 in game)."""

    def test_lists_only_real_differences(self):
        from unittest import mock
        from poe2coach.ui.page_build import BuildPage
        page = SimpleNamespace(_game_key=lambda: 'Monk/Acolyte of Chayula')
        game = {'life': 1187, 'es': 4798, 'fire': {'value': 76, 'max': 81}, 'cold': {'value': 72}, 'str': 49}
        calc = {'Life': 1397, 'EnergyShield': 4790, 'FireResist': 46, 'ColdResist': 72, 'Str': 49, 'Mana': 900}
        with mock.patch('poe2coach.chars.stats_of', return_value=game):
            out = BuildPage._game_diff(page, calc)
        self.assertEqual(out, ['생명력 1,397→1,187', '화염 46→76'])        # ES within 3 %, mana not read

    def test_nothing_without_a_game_read(self):
        from unittest import mock
        from poe2coach.ui.page_build import BuildPage
        page = SimpleNamespace(_game_key=lambda: 'Monk/Acolyte of Chayula')
        with mock.patch('poe2coach.chars.stats_of', return_value=None):
            self.assertEqual(BuildPage._game_diff(page, {'Life': 1}), [])


if __name__ == '__main__':
    unittest.main()
