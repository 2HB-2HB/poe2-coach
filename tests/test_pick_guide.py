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

    def test_far_names_get_no_star_or_colour(self):
        from poe2coach.market import reward_pick as r
        # reward list near the mouse: one omen; inventory elsewhere on screen: a better one
        rows = r.tier_rows(r.tier_choices(TEXT), near={'Omen of the Blessed'})
        self.assertTrue(all(st == 'dim' for t, st in rows[1:5] if '근처 아님' in t))
        ranked = [{'en': 'Divine Orb', 'shown': '디바인', 'count': 20, 'count_read': True, 'each': 1.0, 'total': 20.0},
                  {'en': 'Exalted Orb', 'shown': '엑잘', 'count': 3, 'count_read': True, 'each': 0.01, 'total': 0.03}]
        meta = {'unit': 'divine', 'rates': {}, 'league': 'Conquerors of Wraeclast'}
        rows = r.card_rows(ranked, meta, settings_league='Conquerors of Wraeclast', near={'Exalted Orb'})
        self.assertFalse(any(t.startswith('★') for t, _s in rows))
        rows = r.card_rows(ranked, meta, settings_league='Conquerors of Wraeclast', near={'Divine Orb'})
        self.assertTrue(any(t.startswith('★') for t, _s in rows))

    def test_every_omen_has_a_korean_name(self):
        from poe2coach.market import reward_pick as r
        ko = set(r._ko_bases().values())
        self.assertEqual([o['en'] for o in r.pick_tiers()['omens'] if o['en'] not in ko], [])


if __name__ == '__main__':
    unittest.main()
