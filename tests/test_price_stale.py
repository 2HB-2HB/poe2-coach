"""F6 after the 10-minute price cache: answer from the old list at once, refresh in the background (2026-12-25)."""
import sys
import time
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'app'))

from poe2coach.market import prices  # noqa: E402


class Stale(unittest.TestCase):
    def setUp(self):
        prices._cache.clear()

    def test_stale_answered_now_and_refreshed(self):
        url = 'https://poe.ninja/x'
        prices._cache[url] = (time.time() - 1200, {'old': 1})
        calls = []
        with mock.patch.object(prices, '_fetch', side_effect=lambda u, t=12: calls.append(u) or {'new': 1}):
            self.assertEqual(prices._get(url, stale_ok=True), {'old': 1})
            for _ in range(50):
                if calls:
                    break
                time.sleep(0.02)
        self.assertEqual(calls, [url])

    def test_without_stale_ok_waits_for_fresh(self):
        url = 'https://poe.ninja/y'
        prices._cache[url] = (time.time() - 1200, {'old': 1})
        with mock.patch.object(prices, '_fetch', return_value={'new': 1}):
            self.assertEqual(prices._get(url), {'new': 1})

    def test_too_old_is_not_used(self):
        url = 'https://poe.ninja/z'
        prices._cache[url] = (time.time() - 8000, {'old': 1})
        with mock.patch.object(prices, '_fetch', return_value={'new': 1}):
            self.assertEqual(prices._get(url, stale_ok=True), {'new': 1})

    def test_time_belongs_to_the_numbers(self):
        """review ffe1d51: a refresh finishing meanwhile must not put the new time on the old list."""
        q = 'league=L&type=Currency'
        url = f'{prices.NINJA}/poe2/api/economy/exchange/current/overview?{q}'
        old_t = time.time() - 1800
        old = {'items': [{'id': 'd', 'name': 'Divine Orb'}], 'lines': [{'id': 'd', 'primaryValue': 100}],
               'core': {'primary': 'exalted', 'rates': {}}}
        new = {'items': [{'id': 'd', 'name': 'Divine Orb'}], 'lines': [{'id': 'd', 'primaryValue': 200}],
               'core': {'primary': 'exalted', 'rates': {}}}
        prices._cache[url] = (old_t, old)

        def refresh_now(u, t):
            prices._cache[u] = (time.time(), new)          # the background refresh lands at once
        with mock.patch.object(prices, '_refresh_later', side_effect=refresh_now):
            a = prices.exchange('L', 'Currency', stale_ok=True)
        self.assertEqual(a['Divine Orb'], 100)
        self.assertAlmostEqual(a['_at'], old_t, delta=1)
        b = prices.exchange('L', 'Currency', stale_ok=True)
        self.assertEqual(b['Divine Orb'], 200)
        self.assertGreater(b['_at'], old_t + 1000)


if __name__ == '__main__':
    unittest.main()
