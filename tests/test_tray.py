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
        self.assertEqual(s.hotkey_layout, 4)

    def test_old_f7_splits_into_price_and_craft(self):
        s = self._load({'hotkeys': {'smart': 'F6', 'copied': 'F7', 'toggle': 'F9', 'item': '', 'craft': ''},
                        'hotkey_layout': 2})
        self.assertEqual((s.hotkeys['item'], s.hotkeys['craft'], s.hotkeys['copied']), ('F7', 'F10', ''))

    def test_my_own_keys_stay(self):
        s = self._load({'hotkeys': {'smart': 'F6', 'copied': 'F7', 'toggle': 'F9', 'item': '', 'craft': 'Ctrl+Q'},
                        'hotkey_layout': 2})
        self.assertEqual((s.hotkeys['copied'], s.hotkeys['craft']), ('F7', 'Ctrl+Q'))

    def test_f10_taken_stays(self):
        s = self._load({'hotkeys': {'smart': 'F6', 'copied': 'F7', 'toggle': 'F10', 'item': '', 'craft': ''},
                        'hotkey_layout': 2})
        self.assertEqual(s.hotkeys['copied'], 'F7')
        self.assertEqual(s.hotkeys['toggle'], 'F10')

    def test_new_file_keeps_choice(self):
        s = self._load({'hotkeys': {'smart': 'F6', 'copied': 'F7', 'toggle': 'F8'}, 'hotkey_layout': 2})
        self.assertEqual(s.hotkeys['toggle'], 'F8')        # chosen again after the move: the player's choice

    def test_layout4_gives_each_job_a_key(self):
        s = self._load({'hotkeys': {'smart': 'F6', 'item': 'F7', 'craft': 'F10', 'toggle': 'F9', 'tree_read': '',
                                    'realign': '', 'level': 'Ctrl+F6', 'ocr': ''}, 'hotkey_layout': 3})
        self.assertEqual(s.hotkeys['tree_read'], 'Shift+F6')
        self.assertEqual(s.hotkeys['level'], 'Ctrl+F6')            # my own key stays
        self.assertEqual(s.hotkeys['realign'], '')                 # its new default is already mine: left empty
        self.assertEqual(s.hotkeys['map_toggle'], 'Ctrl+F9')
        self.assertEqual(s.hotkey_layout, 4)
        again = self._load({'hotkeys': {'smart': 'F6', 'tree_read': ''}, 'hotkey_layout': 4})
        self.assertEqual(again.hotkeys['tree_read'], '')           # emptied by me after 1.4.5: stays empty

    def test_default(self):
        from poe2coach.ui import common
        self.assertEqual(common.DEFAULT_HOTKEYS['toggle'], 'F9')
        self.assertEqual((common.DEFAULT_HOTKEYS['item'], common.DEFAULT_HOTKEYS['craft']), ('F7', 'F10'))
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


class UpdateWhileRunning(unittest.TestCase):
    """A release found while the coach runs never pops up over the game: tray note + pending, asked on open."""

    def _app(self, shown, playing, silently=False):
        from poe2coach.ui import updater as U
        app = mock.Mock()
        app.pending_update = None
        app._update_told = None
        app._asking = False
        app.state.settings.update_silently = silently
        p1 = mock.patch.object(U, '_window_shown', return_value=shown)
        p2 = mock.patch.object(U, '_busy_playing', return_value=playing)
        p3 = mock.patch.object(U, 'ask')
        return app, U, [p1, p2, p3]

    def test_hidden_in_tray(self):
        app, U, ps = self._app(False, False)
        offer = mock.Mock(version='9.9.9')
        with ps[0], ps[1], ps[2] as ask:
            U.deliver(app, offer)
            U.deliver(app, offer)                          # 15 minutes later: same version, no second note
            ask.assert_not_called()
        self.assertIs(app.pending_update, offer)
        app.tray.notify.assert_called_once()

    def test_window_up_shows_button_not_popup(self):
        # user 2026-12-18: no separate update pop-up; a status-bar button instead
        app, U, ps = self._app(True, False)
        with ps[0], ps[1], ps[2] as ask:
            U.deliver(app, mock.Mock(version='9.9.9'))
            ask.assert_not_called()
        app.update_btn.configure.assert_called()
        app.tray.notify.assert_not_called()                # window is up: the button is enough

    def test_playing_never_asks(self):
        app, U, ps = self._app(True, True)
        with ps[0], ps[1], ps[2] as ask:
            U.deliver(app, mock.Mock(version='9.9.9'))
            ask.assert_not_called()

    def test_silent_waits_for_game(self):
        app, U, ps = self._app(False, True, silently=True)
        offer = mock.Mock(version='9.9.9')
        with ps[0], ps[1], ps[2] as ask:
            U.deliver(app, offer)
            ask.assert_not_called()
            app.root.after.assert_called()                  # tries again in a minute
        with mock.patch.object(U, '_busy_playing', return_value=False), mock.patch.object(U, 'ask') as ask2:
            U._install_when_free(app, offer)
            ask2.assert_called_once_with(app, offer, auto=True)


class PlannerAscendancyId(unittest.TestCase):
    """The game's Build Planner refused 'Deadeye' (Unrecognised ascendancy): it wants the internal id."""

    def test_name_to_id(self):
        import os
        from poe2coach.build import planner
        from poe2coach.passive import tree as T
        p = Path(os.environ.get('POE2COACH_TREE', '')) if os.environ.get('POE2COACH_TREE') else None
        if not p or not p.is_file():
            self.skipTest('tree data missing')
        t = T.load(p)
        self.assertEqual(planner.ascendancy_id(t, 'Deadeye'), 'Ranger1')
        self.assertEqual(planner.ascendancy_id(t, 'Ranger1'), 'Ranger1')
        self.assertIsNone(planner.ascendancy_id(t, 'Not a class'))
        goal = t.find('Heavy Buffer')[0]
        path = t.path_to('Ranger', [], goal.key)
        b = planner.make('테스트', t, [], path[:3], ascendancy='Deadeye')
        self.assertEqual(b['ascendancy'], 'Ranger1')
        self.assertNotIn('ascendancy', planner.make('테스트', t, [], path[:3], ascendancy='Nope'))


class PriceSources(unittest.TestCase):
    """poe.ninja 2025+ exchange format (ids in lines, names in items) and the trade-site summary."""

    def test_exchange_names(self):
        from poe2coach.market import prices
        payload = {'core': {'primary': 'divine', 'rates': {'exalted': 195.5, 'chaos': 31.35}, 'items': []},
                   'items': [{'id': 'regal', 'name': 'Regal Orb'}, {'id': 'aug', 'name': 'Orb of Augmentation'}],
                   'lines': [{'id': 'regal', 'primaryValue': 0.003322}, {'id': 'aug', 'primaryValue': 0.000721}]}
        with mock.patch.object(prices, '_get', return_value=payload):
            t = prices.exchange('X', 'Currency')
        self.assertAlmostEqual(t['Regal Orb'], 0.003322)
        self.assertEqual(t['_unit'], 'divine')
        self.assertIn('엑잘', prices.say_price(0.0399, 'divine', t['_rates']))

    def test_currency_card_from_korean_copy(self):
        from poe2coach.items import reader
        from poe2coach.market import prices
        text = ('아이템 종류: 중첩 가능 화폐\n아이템 희귀도: 화폐\n확장의 오브\n--------\n중첩 개수: 29/30\n--------\n'
                '마법 아이템에 무작위로 새로운 속성을 부여합니다.\n')
        it = reader.read(text)
        self.assertEqual(it.name, 'Orb of Augmentation')
        self.assertEqual(prices.stack_size(it), 29)
        hit = {'value': 0.001, 'unit': 'divine', 'rates': {'exalted': 200}, 'league': 'L', 'kind': 'Currency'}
        with mock.patch.object(prices, 'find_exchange_price', return_value=hit):
            r = prices.loot_price('Standard', it)
        self.assertAlmostEqual(r['value'], 0.029)
        self.assertIn('29개', r['note'])

    def test_trade_summary_and_limits(self):
        from poe2coach.market import trade_api
        rows = [{'listing': {'price': {'amount': a, 'currency': c}}} for a, c in
                ((2, 'exalted'), (1, 'exalted'), (5, 'exalted'), (1, 'divine'))]
        s = trade_api.summarise(rows)
        self.assertEqual((s['count'], s['same'], s['low'], s['median'], s['unit'], s['mixed']),
                         (4, 3, 1, 2, 'exalted', True))
        self.assertIn('같은 화폐 3개/가져온 4개', trade_api.card_line(dict(s, total=30, league='L')))
        few = trade_api.summarise(rows[:2] + rows[3:])
        self.assertFalse(few['enough'])
        self.assertIn('보류', trade_api.card_line(dict(few, total=3, league='L')))
        h = {'X-Rate-Limit-Rules': 'Ip', 'X-Rate-Limit-Ip': '5:10:60', 'X-Rate-Limit-Ip-State': '4:10:0'}
        self.assertEqual(trade_api._wait_state(h), 10.0)
        h['X-Rate-Limit-Ip-State'] = '6:10:60'
        self.assertEqual(trade_api._wait_state(h), 60.0)
        self.assertIn('최저 1', trade_api.card_line(dict(s, total=30)))


class PlannerAsciiName(unittest.TestCase):
    def test_name(self):
        from poe2coach.build import planner
        t = mock.Mock()
        t.nodes = {'1': mock.Mock(ident='projectiles15', label='x')}
        t.raw_classes = []
        b = planner.make('POE2 코치 - Deadeye 59', t, ['1'], [])
        self.assertEqual(b['name'], 'POE2 - Deadeye 59')
        self.assertEqual(b['passives'], [{'id': 'projectiles15'}])
        self.assertTrue(all(ord(ch) < 128 for ch in b['author']))


class PlannerOldExports(unittest.TestCase):
    """Home PC 2026-12-16: the BuildPlanner folder held only our 1.0.36 export (Korean name, 'Deadeye'),
    which the game shows as ???. A new export MOVES only those broken files to a backup folder, byte for byte;
    everything else stays untouched, and nothing moves if the new file could not be written."""

    def _folder(self, d):
        import json
        old = (Path(__file__).parent / 'fixtures' / 'old_coach_export.build').read_bytes()
        (d / 'POE2 코치 - Ranger 59.build').write_bytes(old)
        fixed = {'name': 'mine', 'author': 'POE2 코치', 'ascendancy': 'Ranger1', 'passives': [{'id': 'a'}]}
        (d / 'my edit.build').write_text(json.dumps(fixed), encoding='utf-8')
        (d / 'POE2 Coach - Deadeye 59.build').write_text(json.dumps({'name': 'other', 'author': 'Fubgun'}),
                                                         encoding='utf-8')
        return old

    def test_move_not_delete(self):
        import tempfile
        from poe2coach.build import planner
        with tempfile.TemporaryDirectory() as d:
            d = Path(d)
            old = self._folder(d)
            other = (d / 'POE2 Coach - Deadeye 59.build').read_bytes()
            mine = (d / 'my edit.build').read_bytes()
            p = planner.write({'name': 'POE2 Coach - Deadeye 59', 'author': 'POE2 Coach', 'ascendancy': 'Ranger1',
                               'passives': [{'id': 'projectiles15'}]}, d)
            self.assertEqual(p.name, 'POE2 Coach - Deadeye 59 (1).build')        # someone else's name: not overwritten
            self.assertEqual((d / 'POE2 Coach - Deadeye 59.build').read_bytes(), other)
            self.assertEqual((d / 'my edit.build').read_bytes(), mine)           # valid shape: kept
            self.assertFalse((d / 'POE2 코치 - Ranger 59.build').exists())
            self.assertEqual((d / planner.BACKUP / 'POE2 코치 - Ranger 59.build').read_bytes(), old)

    def test_same_name_own_file_backed_up(self):
        import json
        import tempfile
        from poe2coach.build import planner
        with tempfile.TemporaryDirectory() as d:
            d = Path(d)
            mine = json.dumps({'name': 'POE2 Coach - X', 'author': 'POE2 Coach', 'note': 'edited by hand'})
            (d / 'POE2 Coach - X.build').write_text(mine, encoding='utf-8')
            planner.write({'name': 'POE2 Coach - X', 'author': 'POE2 Coach', 'passives': [{'id': 'a'}]}, d)
            self.assertEqual((d / planner.BACKUP / 'POE2 Coach - X.build').read_text(encoding='utf-8'), mine)
            self.assertIn('passives', (d / 'POE2 Coach - X.build').read_text(encoding='utf-8'))

    def test_backup_failure_keeps_old_bytes(self):
        import json
        import tempfile
        from poe2coach.build import planner
        with tempfile.TemporaryDirectory() as d:
            d = Path(d)
            mine = json.dumps({'name': 'POE2 Coach - X', 'author': 'POE2 Coach', 'note': 'edited by hand'})
            (d / 'POE2 Coach - X.build').write_text(mine, encoding='utf-8')
            with mock.patch.object(planner, '_backup', return_value=None):
                p = planner.write({'name': 'POE2 Coach - X', 'author': 'POE2 Coach', 'passives': [{'id': 'a'}]}, d)
            self.assertEqual((d / 'POE2 Coach - X.build').read_text(encoding='utf-8'), mine)
            self.assertEqual(p.name, 'POE2 Coach - X (1).build')

    def test_final_replace_failure_restores_old(self):
        import json
        import tempfile
        from poe2coach.build import planner
        with tempfile.TemporaryDirectory() as d:
            d = Path(d)
            mine = json.dumps({'name': 'POE2 Coach - X', 'author': 'POE2 Coach', 'note': 'edited by hand'})
            (d / 'POE2 Coach - X.build').write_text(mine, encoding='utf-8')
            real = Path.replace

            def flaky(self, target):
                if str(self).endswith('.build.tmp'):
                    raise OSError('locked')
                return real(self, target)
            with mock.patch.object(Path, 'replace', flaky):
                with self.assertRaises(OSError):
                    planner.write({'name': 'POE2 Coach - X', 'author': 'POE2 Coach'}, d)
            self.assertEqual((d / 'POE2 Coach - X.build').read_text(encoding='utf-8'), mine)

    def test_failed_write_moves_nothing(self):
        import tempfile
        from poe2coach.build import planner
        with tempfile.TemporaryDirectory() as d:
            d = Path(d)
            old = self._folder(d)
            with mock.patch.object(Path, 'write_text', side_effect=OSError('disk full')):
                with self.assertRaises(OSError):
                    planner.write({'name': 'x', 'author': 'POE2 Coach'}, d)
            self.assertEqual((d / 'POE2 코치 - Ranger 59.build').read_bytes(), old)
