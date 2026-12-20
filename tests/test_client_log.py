"""Game log (Client.txt) reader: off by default, new lines only, chat never parsed, map start/end rules."""
import os
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'app'))

from poe2coach import client_log as C  # noqa: E402

T = '2026/12/19 12:00:00 123456 cff945b9 '


def area(aid, lvl, seed):
    return f'{T}[DEBUG Client 1234] Generating level {lvl} area "{aid}" with seed {seed}'


class Parse(unittest.TestCase):
    def test_area_level_death_and_chat_ignored(self):
        ev = C.parse(area('MapBluff', 75, 99))
        self.assertEqual((ev.kind, ev.area, ev.area_level, ev.seed), ('area', 'MapBluff', 75, '99'))
        ev = C.parse(f'{T}[INFO Client 1234] : Hero (Ranger) is now level 42')
        self.assertEqual((ev.kind, ev.level, ev.name), ('level', 42, 'Hero'))
        self.assertEqual(C.parse(f'{T}[INFO Client 1234] : Hero has been slain.').kind, 'death')
        self.assertIsNone(C.parse(f'{T}[INFO Client 1234] : Other has been slain.', 'Hero'))
        # chat lines (no ': ' right after the bracket) are never read, even when they look like events
        self.assertIsNone(C.parse(f'{T}[INFO Client 1234] #Joker: Hero (Ranger) is now level 99'))
        self.assertIsNone(C.parse(f'{T}[INFO Client 1234] @From Joker: Generating level 80 area "MapX" with seed 1'))
        self.assertIsNone(C.parse('random text'))

    def test_korean_level_guess(self):
        ev = C.parse(f'{T}[INFO Client 1234] : 영웅(레인저)이(가) 레벨 12이(가) 되었습니다.')
        self.assertEqual((ev.kind, ev.level), ('level', 12))
        self.assertEqual(C.parse(f'{T}[INFO Client 1234] : 영웅이(가) 사망했습니다.', '영웅').kind, 'death')
        self.assertIsNone(C.parse(f'{T}[INFO Client 1234] : 남이(가) 사망했습니다.', '영웅'))

    def test_map_rules(self):
        self.assertEqual(C.map_tier(79), 15)
        self.assertEqual(C.map_tier(40), 0)
        mt = C.MapTracker()
        on = lambda a, lvl, seed: mt.on_area(C.parse(area(a, lvl, seed)))  # noqa: E731
        self.assertEqual(on('MapBluff', 75, 1), ('start', 11))
        self.assertIsNone(on('HideoutFelled', 1, 2))                    # portal home
        self.assertEqual(on('MapBluff', 75, 1), ('resume',))             # back into the same map
        self.assertEqual(on('MapSwamp', 76, 3), ('start', 12))           # next map: start (caller closes old one)
        self.assertEqual(on('G1_2', 10, 4), ('end',))                    # left to a non-map area
        self.assertIsNone(on('G1_3', 11, 5))


class GameConfig(unittest.TestCase):
    def test_read(self):
        p = Path(tempfile.mkdtemp()) / 'poe2_production_Config.ini'
        p.write_text('[DISPLAY]\nresolution_width=2560\nresolution_height=1440\nfullscreen=false\n'
                     'borderless_windowed_fullscreen=true\n[LANGUAGE]\nlanguage=ko\n', encoding='utf-8')
        gc = C.read_game_config(p)
        self.assertEqual((gc['width'], gc['height'], gc['mode'], gc['language']), (2560, 1440, '테두리 없는 창', 'ko'))
        self.assertEqual(C.ocr_language_for('ko'), 'ko-KR')
        self.assertEqual(C.read_game_config(Path(tempfile.mkdtemp()) / 'none.ini'), {})


class Tail(unittest.TestCase):
    def setUp(self):
        self.p = Path(tempfile.mkdtemp()) / 'Client.txt'
        self.p.write_bytes(b'old line that must not be replayed\n')

    def test_new_lines_only_cut_utf8_and_truncation(self):
        t = C.LogTail(self.p)
        self.assertEqual(t.poll(), [])
        word = '영웅'.encode('utf-8')
        with open(self.p, 'ab') as f:
            f.write(b'one\r\ntwo ' + word[:2])                         # cut inside a Korean character
        self.assertEqual(t.poll(), ['one'])
        with open(self.p, 'ab') as f:
            f.write(word[2:] + b'\n')
        self.assertEqual(t.poll(), ['two 영웅'])
        self.p.write_bytes(b'new file\n')                              # replaced (shorter)
        self.assertEqual(t.poll(), ['new file'])

    def test_big_backlog_is_skipped(self):
        t = C.LogTail(self.p)
        with open(self.p, 'ab') as f:
            f.write(b'x' * (C.MAX_READ + 10) + b'\nlast\n')
        self.assertEqual(t.poll(), ['last'])


class AppOff(unittest.TestCase):
    def test_off_by_default_and_auto_map(self):
        import tkinter as tk
        os.environ['LOCALAPPDATA'] = tempfile.mkdtemp()
        try:
            root = tk.Tk()
        except tk.TclError:
            self.skipTest('no display')
        try:
            from poe2coach.ui.app import App
            from poe2coach import loot_store
            app = App(root)
            self.assertTrue(app.state.settings.client_log)    # on by default since 2026-12-20 (user)
            self.assertIsNone(app.clog)                        # no game log on this machine: nothing to read
            p = Path(tempfile.mkdtemp()) / 'Client.txt'
            p.write_text('', encoding='utf-8')
            app.state.settings.client_log = True
            app.state.settings.client_log_path = str(p)
            self.assertEqual(app.start_client_log(), str(p))
            with open(p, 'a', encoding='utf-8') as f:
                f.write(area('MapBluff', 77, 7) + '\n')
                f.write(f'{T}[INFO Client 1] : Hero (Ranger) is now level 80\n')
                f.write(f'{T}[INFO Client 1] : Hero has been slain.\n')
            app._client_log_tick()
            m = loot_store.current_map()
            self.assertEqual((m['tier'], m['deaths'], m['source']), (13, 1, 'log'))
            self.assertEqual(app.state.settings.char_level, 80)
            self.assertEqual(app.state.settings.client_log_name, 'Hero')
            with open(p, 'a', encoding='utf-8') as f:
                f.write(area('G3_1', 50, 8) + '\n')
            app._client_log_tick()
            self.assertIsNone(loot_store.current_map())
        finally:
            root.destroy()


if __name__ == '__main__':
    unittest.main()


class DefaultOnMigration(unittest.TestCase):
    def test_old_settings_file_turned_on_once(self):
        import json
        os.environ['LOCALAPPDATA'] = tempfile.mkdtemp()
        from poe2coach import paths
        from poe2coach.ui.common import Settings
        p = paths.settings_file()
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(json.dumps({'client_log': False}), encoding='utf-8')
        s = Settings.load()
        self.assertTrue(s.client_log)
        s.client_log = False                           # the user turns it off again: stays off
        s.save()
        self.assertFalse(Settings.load().client_log)
