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
