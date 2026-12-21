"""시세표 model (user 2026-12-21: market tab like a category price table, refreshed hourly)."""
import json
import sys
import tempfile
import unittest
import urllib.parse
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'app'))

from poe2coach import paths                      # noqa: E402
from poe2coach.market import board, prices       # noqa: E402

EXCHANGE = {
    'core': {'primary': 'divine', 'rates': {'exalted': 300.0, 'chaos': 25.0},
             'items': [{'id': 'divine', 'name': 'Divine Orb'}]},
    'items': [{'id': 'divine', 'name': 'Divine Orb', 'image': 'https://x/d.webp', 'category': 'Currency'},
              {'id': 'exalted', 'name': 'Exalted Orb', 'image': '', 'category': 'Currency'},
              {'id': 'vaal-infuser', 'name': 'Ancient Infuser', 'image': '', 'category': 'Vaal'}],
    'lines': [{'id': 'divine', 'primaryValue': 1.0, 'volumePrimaryValue': 2000.0,
               'sparkline': {'totalChange': 10.0, 'data': [0, 2, 4, 5, 6, 8, 10]}},
              {'id': 'exalted', 'primaryValue': 1 / 300, 'volumePrimaryValue': 100.0,
               'sparkline': {'totalChange': -5.0, 'data': [0, -1, -2, -3, -4, -5, -5]}},
              {'id': 'vaal-infuser', 'primaryValue': 0.5, 'volumePrimaryValue': 5.0, 'sparkline': {}}],
}


class Model(unittest.TestCase):
    def test_rows_split_vaal_into_temple(self):
        cur = board.exchange_rows(EXCHANGE, 'currency', 'not-vaal')
        tem = board.exchange_rows(EXCHANGE, 'temple', 'vaal')
        self.assertEqual([r['en'] for r in cur], ['Divine Orb', 'Exalted Orb'])
        self.assertEqual([r['en'] for r in tem], ['Ancient Infuser'])
        self.assertEqual(cur[0]['stock'], 2000)                    # traded per day = value / unit price
        self.assertEqual(cur[1]['stock'], 30000)

    def test_prices_in_exalted_and_divine(self):
        rows = {r['en']: r for r in board.exchange_rows(EXCHANGE, 'currency', 'not-vaal')}
        self.assertEqual(board.price_texts(rows['Divine Orb']), ('300.0', '1.00'))
        self.assertEqual(board.price_texts(rows['Exalted Orb']), ('1', '0.003'))           # 0.xxx divine
        self.assertEqual(board.dv_text(0.2345), '0.234')
        self.assertEqual(board.dv_text(0.00004), '0.001 미만')
        self.assertEqual(board.dv_text(7.126), '7.13')

    def test_view_search_sort_favs_picked(self):
        rows = board.exchange_rows(EXCHANGE, 'currency', 'not-vaal') + board.exchange_rows(EXCHANGE, 'temple', 'vaal')
        self.assertEqual([r['id'] for r in board.view(rows, sort='price_hi')][0], 'divine')     # old setting
        self.assertEqual([r['id'] for r in board.view(rows, sort='price:asc')][0], 'exalted')
        self.assertEqual([r['id'] for r in board.view(rows, sort='stock:desc')][0], 'exalted')
        self.assertEqual([r['id'] for r in board.view(rows, sort='stock:asc')][0], 'vaal-infuser')
        self.assertEqual([r['id'] for r in board.view(rows, sort='week:desc')][:2], ['divine', 'exalted'])
        self.assertEqual([r['id'] for r in board.view(rows, sort='week:asc')][-1], 'vaal-infuser')  # no value: last
        ch = {'divine': 5.0, 'exalted': -2.0}
        self.assertEqual([r['id'] for r in board.view(rows, sort='day:asc', change=lambda r, k: ch.get(r['id']))],
                         ['exalted', 'divine', 'vaal-infuser'])
        self.assertEqual(len(board.view(rows, query='divine, infuser')), 2)          # several names at once
        self.assertEqual([r['id'] for r in board.view(rows, 'fav', favs=['exalted'])], ['exalted'])
        self.assertEqual(board.view(rows, sort='price_hi', picked=['exalted'])[0]['id'], 'exalted')  # picked on top
        self.assertEqual(len(board.view(rows, picked=['exalted'], only_picked=True)), 1)
        self.assertEqual(board.counts(rows, ['divine'])['temple'], 1)

    def test_day_change_from_history_or_daily_points(self):
        row = board.exchange_rows(EXCHANGE, 'currency', 'not-vaal')[0]
        pct, pts = board.day_change({}, 'L', row)
        self.assertAlmostEqual(pct, (1.10 / 1.08 - 1) * 100)      # poe.ninja's last two daily points
        hist = {}
        now = 1_800_000_000
        for h in range(25):
            r = dict(row, value=1.0 + h * 0.01)
            board.record(hist, 'L', [r], now - (24 - h) * 3600)
        pct, pts = board.day_change(hist, 'L', row, now=now)
        self.assertAlmostEqual(pct, (1.24 / 1.0 - 1) * 100, places=3)
        self.assertEqual(len(pts), 25)

    def test_month_needs_four_weeks_of_history(self):
        row = board.exchange_rows(EXCHANGE, 'currency', 'not-vaal')[0]
        hist = {}
        day0 = 1_800_000_000
        board.record(hist, 'L', [row], day0)
        board.record(hist, 'L', [dict(row, value=2.0)], day0 + 10 * 86400)
        import datetime
        self.assertIsNone(board.month_change(hist, 'L', row, today=datetime.date(2027, 1, 25))[0])
        self.assertAlmostEqual(board.month_change(hist, 'L', row, today=datetime.date(2027, 3, 1))[0], 100.0)

    def test_fetch_once_per_hour_kept_on_disk(self):
        d = Path(tempfile.mkdtemp())
        with mock.patch.object(paths, 'user_dir', return_value=d), \
                mock.patch.object(prices, '_get', return_value=EXCHANGE) as get:
            board.fetch('L', 'Currency', now=1000.0)
            board.fetch('L', 'Currency', now=1000.0 + 1800)        # half an hour later: disk copy
            self.assertEqual(get.call_count, 1)
            board.fetch('L', 'Currency', now=1000.0 + 1900, force=True)   # button, but >5 min: fetch
            self.assertEqual(get.call_count, 2)
            board.fetch('L', 'Currency', now=1000.0 + 2000, force=True)   # button again within 5 min: no
            self.assertEqual(get.call_count, 2)
            board.fetch('L', 'Currency', now=1000.0 + 1900 + 3601)
            self.assertEqual(get.call_count, 3)
        with mock.patch.object(paths, 'user_dir', return_value=d), \
                mock.patch.object(prices, '_get', side_effect=prices.MarketError('down')):
            info = {}
            data, at = board.fetch('L', 'Currency', now=99999.0, info=info)  # offline: last good copy, its time
            self.assertEqual(at, 1000.0 + 1900 + 3601)
            self.assertTrue(data['lines'])
            self.assertTrue(info['stale'])

    def test_stale_and_missing_categories(self):
        """Review 2026-12-21: 11:00 currency OK, 08:00 runes cache after a failed refresh, one category with
        nothing -> each shows its own time / '갱신 실패, 이전 값' / '시세 없음', and the stale one isn't recorded."""
        d = Path(tempfile.mkdtemp())
        t11, t08 = 1_800_000_000.0, 1_800_000_000.0 - 3 * 3600
        with mock.patch.object(paths, 'user_dir', return_value=d):
            board._cache_file('L', 'Runes').write_text(json.dumps({'at': t08, 'data': EXCHANGE}), encoding='utf-8')

            def get(url, timeout=15):
                if 'type=Currency' in url:
                    return EXCHANGE
                raise prices.MarketError('down')
            with mock.patch.object(prices, '_get', side_effect=get):
                got = board.load('L', now=t11)
        cats = got['cats']
        self.assertEqual((cats['currency']['at'], cats['currency']['stale']), (t11, False))
        self.assertEqual((cats['runes']['at'], cats['runes']['stale']), (t08, True))
        self.assertIn('갱신 실패, 이전 값', board.cat_status(cats, 'runes', now=t11))
        self.assertIn('시세 없음', board.cat_status(cats, 'essences', now=t11))
        hist = {}
        board.record(hist, 'L', got['rows'], t11)
        recorded = set(hist['L'])
        self.assertIn('divine', recorded)                          # from the fresh currency fetch
        self.assertEqual([r['id'] for r in got['rows'] if r['cat'] == 'runes'], ['vaal-infuser'])
        self.assertNotIn('vaal-infuser', recorded)                 # stale runes copy: not a new observation

    def test_trade_only_categories_build_a_search(self):
        url = board.base_search_url('Irradiated Tablet', 'L', korean=False, normal=False)
        self.assertIn('Irradiated%20Tablet', url)
        self.assertIsNone(board.base_search_url('없는 베이스 이름', 'L'))


class HoverCard(unittest.TestCase):
    def test_exchange_card_uses_korean_game_text(self):
        row = board.exchange_rows(EXCHANGE, 'currency', 'not-vaal')[1]
        with mock.patch.object(board, 'tip', return_value={'ko': '엑잘티드 오브', 'kind': '중첩 가능 화폐',
                                                          'effect': ['희귀 아이템에 새 속성'], 'use': '우클릭'}):
            c = board.card(row)
        self.assertEqual((c['kind'], c['effect'], c['use']), ('중첩 가능 화폐', ['희귀 아이템에 새 속성'], '우클릭'))
        self.assertEqual((c['ex'], c['dv']), ('1', '0.003'))
        self.assertIn('거래량', c['stock'])

    def test_unique_card_translates_mods(self):
        data = {'core': {'primary': 'divine', 'rates': {'exalted': 300.0}},
                'lines': [{'name': 'Test Unique', 'baseType': 'Dualstring Bow', 'primaryValue': 2.0, 'listingCount': 7,
                           'explicitModifiers': [{'text': '+(20-30) to maximum Life'}], 'detailsId': 't'}]}
        c = board.card(board.unique_rows(data)[0])
        self.assertEqual(c['effect'], ['생명력 최대치 +(20-30)'])
        self.assertIn('매물 수 7', c['stock'])

    def test_korean_names_cover_market_items(self):
        from poe2coach import datastore
        for en in ('Omen of Chance', "Uruk's Smelting", 'Bloodvial of Eldra', 'Horns of Brynden'):
            self.assertNotEqual(datastore.ko_name(en), en, en)


class Storage(unittest.TestCase):
    """User 2026-12-21 '용량이 너무 커지진않아?': bounded history + a clear button; GitHub feed merged in."""

    def test_history_stays_bounded(self):
        row = board.exchange_rows(EXCHANGE, 'currency', 'not-vaal')[0]
        hist = {}
        t0 = 1_800_000_000
        for h in range(0, 200 * 24, 1):                       # 200 days, every hour
            board.record(hist, 'L', [dict(row, value=1 + h / 7)], t0 + h * 3600)
        e = hist['L']['divine']
        self.assertEqual(len(e['h']), board.KEEP_HOURS)
        self.assertEqual(len(e['d']), board.KEEP_DAYS)
        self.assertLessEqual(len(str(e['h'][-1][1]).replace('.', '')), 5)   # 4 significant digits
        board.record(hist, 'L', [dict(row, id='other')], t0 + 400 * 86400)
        self.assertNotIn('divine', hist['L'])                 # not seen for 90+ days: dropped

    def test_merge_feed_keeps_mine(self):
        mine = {'L': {'a': {'h': [[7200, 2.0]], 'd': [['2027-01-02', 2.0]]}}}
        feed = {'L': {'a': {'h': [[3600, 1.0], [7200, 9.0]], 'd': [['2027-01-01', 1.0], ['2027-01-02', 9.0]]},
                      'b': {'h': [[3600, 5.0]], 'd': [['2027-01-01', 5.0]]}}}
        board.merge(mine, feed)
        self.assertEqual(mine['L']['a']['h'], [[3600, 1.0], [7200, 2.0]])
        self.assertEqual(mine['L']['a']['d'][0], ['2027-01-01', 1.0])
        self.assertIn('b', mine['L'])

    def test_clear(self):
        d = Path(tempfile.mkdtemp())
        with mock.patch.object(paths, 'user_dir', return_value=d):
            board.save_history({'L': {'a': {'h': [], 'd': [['2027-01-01', 1.0]]}}})
            (d / 'market_cache').mkdir()
            (d / 'market_cache' / 'x.json').write_text('{}')
            self.assertGreater(board.storage()['history'], 0)
            board.clear_storage()
            self.assertEqual(board.storage(), {'history': 0, 'cache': 0, 'icons': 0})


class NoScreenRead(unittest.TestCase):
    def test_board_never_reads_screen_or_clipboard(self):
        root = Path(__file__).resolve().parents[1] / 'app' / 'poe2coach'
        for f in (root / 'market' / 'board.py', root / 'ui' / 'market_board.py'):
            src = f.read_text(encoding='utf-8')
            for bad in ('grab(', 'ocr', 'clipboard', 'winapi'):
                self.assertNotIn(bad, src, f'{f.name}: {bad}')


if __name__ == '__main__':
    unittest.main()


class ReleaseKeepsWebp(unittest.TestCase):
    def test_pillow_webp_module_is_shipped(self):
        """poe.ninja icons and items_big are WebP: the release must keep Pillow's _webp (1.4.8 showed no icons)."""
        src = (Path(__file__).resolve().parents[1] / 'tools' / 'make_release.py').read_text(encoding='utf-8')
        line = next(l for l in src.splitlines() if l.startswith('PILLOW_SKIP'))
        self.assertNotIn('_webp', line.split('#')[0])


class WindowSize(unittest.TestCase):
    def test_saved_place_kept_inside_its_monitor(self):
        from poe2coach.win import winapi
        right = (1920, 0, 3840, 1040)                       # second monitor's work area
        self.assertEqual(winapi.fit_in(right, 3500, 900, 1280, 800), (2560, 240))
        self.assertEqual(winapi.fit_in(right, 2000, 100, 1280, 800), (2000, 100))
        self.assertEqual(winapi.fit_in(right, 2000, 100, 2560, 1440), (1920, 0))   # too big: top-left

    def test_size_list_like_monitor_resolutions(self):
        from poe2coach.ui import app as A
        root = mock.Mock(winfo_screenwidth=lambda: 1920, winfo_screenheight=lambda: 1080,
                         winfo_fpixels=lambda _i: 120.0)                     # 1080p at Windows 125 %
        self.assertEqual(A.sizes_for(root), [(1280, 800), (1440, 900), (1600, 1000)])
        self.assertEqual(A.auto_size(root), (1280, 800))                     # 1080p starts at the user's pick
        self.assertAlmostEqual(A.size_scale((1600, 1000)), 1.25)
        self.assertAlmostEqual(A.size_scale((1920, 1080)), 1.35)             # 16:9 goes by the smaller side
        big = mock.Mock(winfo_screenwidth=lambda: 3840, winfo_screenheight=lambda: 2160, winfo_fpixels=lambda _i: 144.0)
        self.assertEqual(A.auto_size(big), (1920, 1200))                      # 4K at 150 %
        st = mock.Mock(window_res='1440x900')
        self.assertEqual(A.size_of(root, st), (1440, 900))


class LeagueSwitch(unittest.TestCase):
    """Review 2026-12-21 P1: after a league change the old league's prices are hidden at once and a late answer
    for the old league never lands on the new league's table."""

    def setUp(self):
        import tkinter as tk
        try:
            self.root = tk.Tk()
        except tk.TclError:
            self.skipTest('no display')
        self.root.withdraw()

    def tearDown(self):
        self.root.destroy()

    def test_late_answer_of_old_league_is_dropped(self):
        from poe2coach.ui import market_board as mb
        st = mock.Mock()
        st.settings = mock.Mock(league='A', market_favs=[], market_sort='stock:desc', korean_trade=True)
        calls = []
        rows = {lg: [{'id': f'{lg}1', 'en': 'Divine Orb', 'ko': '신성한 오브', 'cat': 'currency', 'stock': 5,
                      'value': p, 'unit': 'divine', 'image': ''}] for lg, p in (('A', 1.0), ('B', 7.0))}
        with mock.patch.object(mb, 'run_bg', lambda w, work, done, fail=None: calls.append((work, done))), \
                mock.patch.object(mb.board, 'load', lambda lg, **k: {'rows': rows[lg], 'at': 1, 'failed': [],
                                                                     'cats': {}}), \
                mock.patch.object(mb.board, 'feed_history', lambda: {}), \
                mock.patch.object(mb.board, 'record'), mock.patch.object(mb.board, 'save_history'), \
                mock.patch.object(mb.prices, 'ninja_league', lambda lg: lg), \
                mock.patch.object(mb.board, 'load_history', lambda: {}, create=True):
            b = mb.MarketBoard(self.root, st)
            calls.clear()
            b.refresh()                                   # A asked
            a_work, a_done = calls[-1]
            a_res = a_work()
            st.settings.league = 'B'
            b.league_changed()                            # B asked while A is still out
            b_work, b_done = calls[-1]
            b_done(b_work())
            self.assertEqual(b.lg, 'B')
            a_done(a_res)                                 # A answers late
            self.assertEqual(b.lg, 'B')
            self.assertEqual([r['id'] for r in b.rows], ['B1'])
            st.settings.league = 'A'
            b.league_changed()
            self.assertEqual(b.rows, [])                  # B's numbers hidden at once while A loads


class Tablets(unittest.TestCase):
    def test_every_tablet_type_listed_with_icon_and_search(self):
        rows = board.tablet_bases()
        self.assertEqual(len(rows), 8)
        for r in rows:
            self.assertTrue(r['ko'].endswith('서판'), r)
            self.assertTrue(r['effect'].startswith('지도'), r)
            self.assertTrue(r['image'].startswith('file:'), r)          # bundled icon, no image host needed
            url = board.base_search_url(r['en'], 'Standard', korean=True, normal=False)
            self.assertIn(urllib.parse.quote(r['en']), url)
            self.assertNotIn('rarity', urllib.parse.unquote(url))       # type only: no rarity/mod filters

    def test_unique_search_by_name_and_base(self):
        q = urllib.parse.unquote(board.unique_search_url('Wraeclast Besieged', 'Breach Tablet', 'Standard'))
        self.assertIn('"name":"Wraeclast Besieged"', q)
        self.assertIn('"type":"Breach Tablet"', q)


class CachedOnly(unittest.TestCase):
    def test_start_up_reads_disk_only(self):
        """App start fills the table from the saved copy (any age) and never asks the site."""
        with tempfile.TemporaryDirectory() as d, mock.patch.object(paths, 'user_dir', lambda: Path(d)), \
                mock.patch.object(prices, '_get', side_effect=AssertionError('no request at start')):
            with self.assertRaises(prices.MarketError):
                board.fetch('L', 'Currency', cached_only=True)
            f = board._cache_file('L', 'Currency')
            f.parent.mkdir(parents=True, exist_ok=True)
            f.write_text(json.dumps({'at': 1, 'data': {'x': 1}}), encoding='utf-8')
            self.assertEqual(board.fetch('L', 'Currency', cached_only=True), ({'x': 1}, 1))
