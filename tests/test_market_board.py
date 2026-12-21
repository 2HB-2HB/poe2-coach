"""시세표 model (user 2026-12-21: market tab like a category price table, refreshed hourly)."""
import sys
import tempfile
import unittest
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
        self.assertEqual(board.price_texts(rows['Divine Orb']), ('300.0', '1'))
        self.assertEqual(board.price_texts(rows['Exalted Orb']), ('1', '300.0 : 1'))   # cheap: N per divine

    def test_view_search_sort_favs_picked(self):
        rows = board.exchange_rows(EXCHANGE, 'currency', 'not-vaal') + board.exchange_rows(EXCHANGE, 'temple', 'vaal')
        self.assertEqual([r['id'] for r in board.view(rows, sort='price_hi')][0], 'divine')
        self.assertEqual([r['id'] for r in board.view(rows, sort='stock')][0], 'exalted')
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
            data, at = board.fetch('L', 'Currency', now=99999.0)  # offline: last good copy with its time
            self.assertEqual(at, 1000.0 + 1900 + 3601)
            self.assertTrue(data['lines'])

    def test_trade_only_categories_build_a_search(self):
        url = board.base_search_url('Irradiated Tablet', 'L', korean=False, normal=False)
        self.assertIn('Irradiated%20Tablet', url)
        self.assertIsNone(board.base_search_url('없는 베이스 이름', 'L'))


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
