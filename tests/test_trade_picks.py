import json
import sys
import unittest
import urllib.parse
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'app'))

from poe2coach import evaluate  # noqa: E402
from poe2coach.market import prices  # noqa: E402

QUIVER = ("Item Class: Quivers\nRarity: Rare\nGale Thirst\nBroadhead Quiver\n--------\nItem Level: 82\n--------\n"
          "{ Prefix Modifier \"Gleaming\" (Tier: 5) }\n+2 to Level of all Projectile Skills\n"
          "{ Suffix Modifier \"of Grandmastery\" (Tier: 6) }\n18% increased Attack Speed\n")


class TradePicks(unittest.TestCase):
    """Price tab: tick mods in or out of the similar-listings search, and a loose / normal / strict profile."""

    def test_rows_match_default_filters(self):
        it = evaluate.read(QUIVER).item
        rows = prices.filter_rows(it, 0.9)
        self.assertTrue(rows)
        self.assertEqual([f for _t, f in rows][:6], prices.stat_filters(it, 0.9))

    def test_chosen_filters_and_profile_go_into_the_url(self):
        it = evaluate.read(QUIVER).item
        rows = prices.filter_rows(it, prices.PROFILES['loose'][0])
        one = [rows[-1][1]]
        url = prices.trade_url(it, 'Standard', keep=0.8, filters=one)
        q = json.loads(urllib.parse.unquote(url.split('?q=')[1]))
        self.assertEqual(q['query']['stats'][0]['filters'], one)

    def test_profiles_order(self):
        keeps = [prices.PROFILES[k][0] for k in ('loose', 'normal', 'strict')]
        self.assertEqual(keeps, sorted(keeps))


if __name__ == '__main__':
    unittest.main()
