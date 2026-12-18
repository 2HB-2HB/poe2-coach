"""Ritual omens without prices: the generic order from data/pick_tiers.json (no network, no screen read here)."""
import sys
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'app'))

TEXT = '의식 호의\n재기의 징조 520\n우측 소멸의 징조 15000\nOmen of Whittling 4800\n촉진하는 찬미의 징조 2500\n'


class PickGuide(unittest.TestCase):
    def test_order_best_first(self):
        from poe2coach.market import reward_pick as r
        c = r.tier_choices(TEXT)
        self.assertEqual([x['en'] for x in c][:2], ['Omen of Dextral Annulment', 'Omen of Whittling'])
        self.assertEqual(c[-1]['en'], 'Omen of Resurgence')

    def test_falls_back_when_no_prices(self):
        from poe2coach.market import reward_pick as r, prices
        with mock.patch.object(r, 'priced_names', side_effect=prices.MarketError('x')):
            rows, n = r.price_choices(TEXT, 'Conquerors of Wraeclast')
        self.assertEqual(n, 4)
        self.assertIn('범용', rows[0][0])

    def test_every_omen_has_a_korean_name(self):
        from poe2coach.market import reward_pick as r
        ko = set(r._ko_bases().values())
        self.assertEqual([o['en'] for o in r.pick_tiers()['omens'] if o['en'] not in ko], [])


if __name__ == '__main__':
    unittest.main()
