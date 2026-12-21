"""Updater tests (no network: GitHub answers are faked)."""
import hashlib
import io
import json
import os
import sys
import tempfile
import unittest
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'app'))
os.environ.setdefault('LOCALAPPDATA', tempfile.mkdtemp(prefix='poe2coach-test-'))

from poe2coach import update, VERSION      # noqa: E402

GH = 'https://github.com/2HB-2HB/poe2-coach/releases/download/v9.9.9/'


def fake_release(version='9.9.9', base='b1', app_sha='a' * 64, inst_sha='b' * 64):
    rel = {'tag_name': 'v' + version, 'html_url': 'https://github.com/x', 'body': 'notes',
           'assets': [{'name': 'update.json', 'browser_download_url': GH + 'update.json'},
                      {'name': 'app.zip', 'browser_download_url': GH + 'app.zip'},
                      {'name': 'setup.exe', 'browser_download_url': GH + 'setup.exe'}]}
    man = {'version': version, 'base': base, 'notes': '바뀐 점',
           'app_zip': {'name': 'app.zip', 'size': 10, 'sha256': app_sha},
           'installer': {'name': 'setup.exe', 'size': 20, 'sha256': inst_sha}}

    def fetch(url, timeout=0):
        return json.dumps(rel if url == update.API_LATEST else man).encode()
    return fetch


class FakeResp(io.BytesIO):
    def __enter__(self):
        return self

    def __exit__(self, *a):
        self.close()


class Versions(unittest.TestCase):
    def test_compare(self):
        self.assertEqual(update.parse_version('v1.0.10'), (1, 0, 10))
        self.assertTrue(update.is_newer('1.0.10', '1.0.9'))
        self.assertFalse(update.is_newer('1.0.4', '1.0.4'))
        self.assertFalse(update.is_newer('garbage', '1.0.4'))
        self.assertFalse(update.is_newer('1.0.3', '1.0.4'))


class Check(unittest.TestCase):
    def test_newer_offer_and_method(self):
        o = update.check(fake_release())
        self.assertEqual(o.version, '9.9.9')
        self.assertEqual(o.method('b1'), 'app')          # same runtime/engine: small zip
        self.assertEqual(o.method('old'), 'installer')   # different base: full installer
        self.assertEqual(o.method(''), 'installer')
        self.assertEqual(o.download_size('b1'), 10)

    def test_notes_cover_every_skipped_version(self):
        o = update.check(fake_release())
        self.assertEqual(o.notes_since('1.0.70'), '바뀐 점')           # old manifest without history
        o.history = [{'version': '9.9.9', 'notes': 'c'}, {'version': '1.0.72', 'notes': 'b'},
                     {'version': '1.0.71', 'notes': 'a'}, {'version': '1.0.70', 'notes': 'old'}]
        text = o.notes_since('1.0.70')
        self.assertIn('[9.9.9]', text)
        self.assertIn('[1.0.71]', text)
        self.assertNotIn('old', text)                                 # the version already installed
        self.assertLess(text.index('[9.9.9]'), text.index('[1.0.71]'))  # newest first

    def test_same_version_no_offer(self):
        self.assertIsNone(update.check(fake_release(VERSION)))

    def test_bad_hash_entry_dropped(self):
        o = update.check(fake_release(app_sha='short'))
        self.assertIsNone(o.app_zip)
        self.assertEqual(o.method('b1'), 'installer')


class Download(unittest.TestCase):
    def test_hash_checked(self):
        data = b'0123456789'
        good = update.Asset('app.zip', GH + 'app.zip', len(data), hashlib.sha256(data).hexdigest())
        with tempfile.TemporaryDirectory() as tmp:
            dest = Path(tmp) / 'app.zip'
            update.download(good, dest, opener=lambda req, timeout=0: FakeResp(data))
            self.assertEqual(dest.read_bytes(), data)
            bad = update.Asset('app.zip', GH + 'app.zip', len(data), '0' * 64)
            dest.unlink()
            with self.assertRaises(ValueError):
                update.download(bad, dest, opener=lambda req, timeout=0: FakeResp(data))
            self.assertFalse(dest.exists())
            self.assertFalse(dest.with_name('app.zip.part').exists())

    def test_non_github_url_refused(self):
        a = update.Asset('x', 'https://evil.example/x', 1, '0' * 64)
        with self.assertRaises(ValueError):
            update.download(a, Path(tempfile.gettempdir()) / 'x')


class Stage(unittest.TestCase):
    def _zip(self, path, names):
        with zipfile.ZipFile(path, 'w') as z:
            for n in names:
                z.writestr(n, 'x')

    def test_stage_and_reject(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            good = root / 'good.zip'
            self._zip(good, ['app/run_coach.pyw', 'app/poe2coach/__init__.py', 'app/poe2coach/data/a.json'])
            new = update.stage_app_zip(good, root)
            self.assertTrue((new / '.ready').is_file())
            self.assertTrue((new / 'poe2coach' / 'data' / 'a.json').is_file())
            evil = root / 'evil.zip'
            self._zip(evil, ['app/run_coach.pyw', 'app/poe2coach/__init__.py', 'app/../../escape.txt'])
            with self.assertRaises(ValueError):
                update.stage_app_zip(evil, root)
            empty = root / 'empty.zip'
            self._zip(empty, ['app/readme.txt'])
            with self.assertRaises(ValueError):
                update.stage_app_zip(empty, root)
            self.assertFalse((root / 'app.new').exists())


if __name__ == '__main__':
    unittest.main()


class RestartHelper(unittest.TestCase):
    def test_helper_is_standalone_python(self):
        code = compile(update.RESTART_HELPER, '<helper>', 'exec')       # valid on its own (run with -I)
        names = set(code.co_names)
        self.assertNotIn('poe2coach', names)                          # never imports the app folder
        self.assertIn('WaitForSingleObject', update.RESTART_HELPER)   # waits for the old coach to exit first


class PanelNeverSwapsSilently(unittest.TestCase):
    """Review 2026-12-18: what gets downloaded is what the panel showed; a newer release found on click is shown
    first and needs another click."""

    def test_newer_on_click_is_shown_not_downloaded(self):
        import tkinter as tk
        from unittest import mock
        from poe2coach.ui import updater as U
        try:
            root = tk.Tk()
        except tk.TclError:
            self.skipTest('no display')
        try:
            class FakeApp:
                pass
            app = FakeApp()
            app.root, app.update_btn, app.content_body, app.pending_update = root, None, None, None
            app.state = mock.Mock()
            a = update.Offer('9.9.8', 'a', 'b1', None, None, 'p', None)
            b = update.Offer('9.9.9', 'b', 'b2', None, None, 'p', None)
            shown, started = [], []
            real_ask = U.ask
            with mock.patch.object(update, 'install_root', return_value=Path('/x')), \
                    mock.patch.object(update, 'installed_base', return_value='b1'), \
                    mock.patch.object(update.Offer, 'method', return_value='app'), \
                    mock.patch.object(update.Offer, 'download_size', return_value=0), \
                    mock.patch.object(update, 'check', return_value=b), \
                    mock.patch.object(U, 'start', lambda *x: started.append(x)), \
                    mock.patch.object(U, 'ask', lambda ap, o, auto=False: (shown.append(o.version), real_ask(ap, o, auto))):
                U.ask_pending(app) if app.pending_update else U.ask(app, a, auto=True)   # = the green button
                for _ in range(40):
                    root.update()
                    import time
                    time.sleep(0.02)
            self.assertEqual(started, [])                 # nothing downloaded for 9.9.8 or 9.9.9 yet
            self.assertIs(app.pending_update, b)          # the button now names the newer one; next press gets it
            self.assertIn('9.9.9', str(app.state.status.call_args))
        finally:
            root.destroy()


class OnePressUpdate(unittest.TestCase):
    """User 2026-12-20: the green button installs right away; no 나중에 / 이 버전 건너뛰기 anywhere."""

    def test_press_starts_download_without_buttons(self):
        import tkinter as tk
        from unittest import mock
        from poe2coach.ui import updater as U
        try:
            root = tk.Tk()
        except tk.TclError:
            self.skipTest('no display')
        try:
            class FakeApp:
                pass
            app = FakeApp()
            a = update.Offer('9.9.8', 'a', 'b1', None, None, 'p', None)
            app.root, app.update_btn, app.content_body, app.pending_update = root, None, None, a
            app.state = mock.Mock()
            started = []
            with mock.patch.object(update, 'install_root', return_value=Path('/x')), \
                    mock.patch.object(update, 'installed_base', return_value='b1'), \
                    mock.patch.object(update.Offer, 'method', return_value='app'), \
                    mock.patch.object(update.Offer, 'download_size', return_value=0), \
                    mock.patch.object(update, 'check', return_value=a), \
                    mock.patch.object(U, 'start', lambda *x: started.append(x[1].version)):
                U.ask_pending(app)
                for _ in range(40):
                    root.update()
                    import time
                    time.sleep(0.02)

                def walk(w):
                    yield w
                    for c in w.winfo_children():
                        yield from walk(c)
                texts = {str(w.cget('text')) for w in walk(root) if 'text' in w.keys()}
            self.assertEqual(started, ['9.9.8'])
            self.assertFalse(texts & {'나중에', '이 버전 건너뛰기', '지금 업데이트'})
        finally:
            root.destroy()


class NoUpdateLoop(unittest.TestCase):
    """2026-12-21: 1.5.6 kept installing and restarting when the app folder swap failed. A version that was
    tried once (or a stuck app.new) is never installed again by itself, and the next try uses the installer."""

    def test_failed_before(self):
        from unittest import mock
        from poe2coach.ui import updater
        offer = mock.Mock(version='9.9.9')
        app = mock.Mock(update_stuck=False)
        app.state.settings.update_tries = {}
        self.assertFalse(updater.failed_before(app, offer))
        app.state.settings.update_tries = {'9.9.9': 1}
        self.assertTrue(updater.failed_before(app, offer))
        app.state.settings.update_tries = {}
        app.update_stuck = True
        self.assertTrue(updater.failed_before(app, offer))

    def test_silent_install_skipped_after_a_failed_try(self):
        from unittest import mock
        from poe2coach.ui import updater
        offer = mock.Mock(version='9.9.9')
        app = mock.Mock(update_stuck=False)
        app.state.settings.update_silently = True
        app.state.settings.update_tries = {'9.9.9': 1}
        with mock.patch.object(updater, 'show_button'), mock.patch.object(updater, '_install_when_free') as inst:
            updater.deliver(app, offer)
        inst.assert_not_called()
