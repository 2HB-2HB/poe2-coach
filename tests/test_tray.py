import os
import sys
import tkinter as tk
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'app'))
from poe2coach.win import tray                 # noqa: E402
from poe2coach.ui import tray_menu as TM       # noqa: E402


class Clicks(unittest.TestCase):
    def test_click_actions(self):
        self.assertEqual(tray.click_action(0x0202), 'open')
        self.assertEqual(tray.click_action(0x0203), 'open')
        self.assertEqual(tray.click_action(0x0205), 'menu')
        self.assertEqual(tray.click_action(0x0200), '')          # mouse move: nothing

    def test_no_tray_off_windows(self):
        if os.name != 'nt':
            self.assertFalse(tray.Tray('x.ico', 'tip').start())


@unittest.skipUnless(os.environ.get('DISPLAY'), 'needs a display')
class Menu(unittest.TestCase):
    def setUp(self):
        self.root = tk.Tk()

    def tearDown(self):
        self.root.destroy()

    def test_pick_closes_and_reports(self):
        got = []
        m = TM.TrayMenu(self.root, 500, 400, got.append, TM.default_items('F8'), 'POE2 Coach', 'F6')
        self.root.update()
        self.assertEqual([k for k, _r in m.rows], ['open', 'toggle', 'quit'])
        m.pick('quit')
        self.assertEqual(got, ['quit'])
        self.assertFalse(m.alive)

    def test_escape_closes(self):
        m = TM.TrayMenu(self.root, 10, 10, lambda k: None)
        self.root.update()
        m.close()
        self.assertFalse(m.alive)


class CloseButton(unittest.TestCase):
    """Window X hides to the tray only when a tray icon exists and the setting is on; the updater really quits."""

    def _app(self, tray_on, setting):
        from poe2coach.ui.app import App
        app = App.__new__(App)
        app.tray = mock.Mock() if tray_on else None
        app.state = mock.Mock()
        app.state.settings.close_to_tray = setting
        app.hide_to_tray = mock.Mock()
        app.quit = mock.Mock()
        return app

    def test_close(self):
        from poe2coach.ui.app import App
        for tray_on, setting, hidden in ((True, True, True), (True, False, False), (False, True, False)):
            app = self._app(tray_on, setting)
            App.close(app)
            self.assertEqual(app.hide_to_tray.called, hidden)
            self.assertEqual(app.quit.called, not hidden)

    def test_updater_quits(self):
        src = (Path(__file__).resolve().parents[1] / 'app' / 'poe2coach' / 'ui' / 'updater.py').read_text(encoding='utf-8')
        self.assertIn('app.quit', src)
        self.assertNotIn('app.close', src)


if __name__ == '__main__':
    unittest.main()


class SingleInstance(unittest.TestCase):
    def test_decisions(self):
        from poe2coach.win import single as S
        self.assertEqual(S.start_decision(False, True, False, False), 'run')
        self.assertEqual(S.start_decision(False, False, True, False), 'woke')    # shown the running coach
        self.assertEqual(S.start_decision(False, False, False, True), 'run')     # the other one was closing
        self.assertEqual(S.start_decision(False, False, False, False), 'busy')
        self.assertEqual(S.start_decision(True, False, False, True), 'run')      # update restart waited
        self.assertEqual(S.start_decision(True, False, True, False), 'busy')     # restart never just wakes

    def test_restart_flag(self):
        from poe2coach.win import single as S
        env = S.restart_env()
        self.assertEqual(env[S.RESTART_ENV], '1')
        with mock.patch.dict(os.environ, {S.RESTART_ENV: '1'}):
            self.assertTrue(S.is_restart())
            self.assertFalse(S.is_restart())          # read once

    def test_update_restart_passes_flag(self):
        from poe2coach import update
        from poe2coach.win import single as S
        with mock.patch('subprocess.Popen') as po:
            update.restart(Path('/tmp/x'))
            update.run_installer(Path('/tmp/x/setup.exe'), Path('/tmp/x'))
        for call in po.call_args_list:
            self.assertEqual(call.kwargs['env'][S.RESTART_ENV], '1')

    def test_tray_message_ids_match(self):
        from poe2coach.win import single as S
        self.assertEqual(S.WM_TRAY_SHOW, tray.WM_TRAY + 2)


class GameDetect(unittest.TestCase):
    def test_exe_names(self):
        from poe2coach.win import winapi
        for n in ('PathOfExile.exe', 'PathOfExile_x64_KG.exe', 'PathOfExile2_KG.exe', 'PATHOFEXILESTEAM.EXE'):
            self.assertTrue(winapi.is_game_exe(n), n)
        for n in ('chrome.exe', 'PathOfBuilding.exe', 'pathofexile.txt', ''):
            self.assertFalse(winapi.is_game_exe(n), n)


class F8Moved(unittest.TestCase):
    """F8 is POE2's screenshot key: an untouched F8 toggle from an old settings file moves to F9."""

    def _load(self, data):
        import json
        import tempfile
        from poe2coach.ui import common
        d = tempfile.mkdtemp()
        f = Path(d) / 'settings.json'
        f.write_text(json.dumps(data), encoding='utf-8')
        with mock.patch.object(common.paths, 'settings_file', return_value=f):
            return common.Settings.load()

    def test_old_file_moves_f8(self):
        s = self._load({'hotkeys': {'smart': 'F6', 'copied': 'F7', 'toggle': 'F8'}})
        self.assertEqual(s.hotkeys['toggle'], 'F9')
        self.assertEqual(s.hotkey_layout, 2)

    def test_new_file_keeps_choice(self):
        s = self._load({'hotkeys': {'smart': 'F6', 'copied': 'F7', 'toggle': 'F8'}, 'hotkey_layout': 2})
        self.assertEqual(s.hotkeys['toggle'], 'F8')        # chosen again after the move: the player's choice

    def test_default(self):
        from poe2coach.ui import common
        self.assertEqual(common.DEFAULT_HOTKEYS['toggle'], 'F9')
        self.assertFalse(common.Settings().fkeys_always)


class CopyLogHasNoClipboardText(unittest.TestCase):
    def test_no_text_in_log(self):
        import io
        from contextlib import redirect_stdout
        from poe2coach.ui.app import App
        app = App.__new__(App)
        app.state = mock.Mock()
        app.state.settings.advice_card = False
        app.card = mock.Mock()
        app.copied_item = mock.Mock()
        app.price_loot = mock.Mock()
        app._route_copied = mock.Mock(return_value='item')
        item = 'Item Class: Rings\nRarity: Rare\nSYNTHETIC_RING_NAME\nRuby Ring\n--------\nItem Level: 80\n'
        for text in ('SYNTHETIC_SECRET_NOT_ITEM', item):
            buf = io.StringIO()
            with redirect_stdout(buf):
                App._got_copy(app, 'copied', text, None)
            out = buf.getvalue()
            self.assertNotIn('SYNTHETIC', out)
            self.assertNotIn('Rings', out)
            self.assertIn('chars', out)
        app.copied_item.assert_called_once()              # the real item still goes on to the item page
