"""A late price answer belongs to the press that asked for it (review 2026-12-19 on 1.2.6)."""
import os
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'app'))
os.environ.setdefault('LOCALAPPDATA', tempfile.mkdtemp())

ITEM = """Item Class: Rings
Rarity: Rare
Doom Loop
Gold Ring
--------
Item Level: 80
--------
+30 to maximum Life
"""


class Rec:
    def __init__(self):
        self.facts = {}

    def add(self, **kw):
        self.facts.update(kw)


class Card:
    visible = True

    def __init__(self):
        self.rows = []

    def update(self, rows, drop=()):
        self.rows.append(rows[0][0])


class PriceOwner(unittest.TestCase):
    def test_reverse_answers_stay_with_their_press(self):
        from poe2coach.ui import app as A
        from poe2coach.ui.common import Settings
        calls = []

        class Page:
            def refresh_runs(self):
                pass

        class St:
            settings = Settings()

        fake = mock.MagicMock()
        fake.state = St()
        fake.state.settings.trade_lookup = False
        fake.card = Card()
        fake.pages = {'시세': Page()}
        del fake._price_gen
        with mock.patch.object(A, 'run_bg', lambda root, work, done, fail=None, **k: calls.append((done, fail))), \
                mock.patch('poe2coach.loot_store.add_loot'), mock.patch('poe2coach.loot_store.map_at_press'):
            ra, rb = Rec(), Rec()
            A.App.price_loot(fake, ITEM, None, log=False, rec=ra)
            A.App.price_loot(fake, ITEM, None, log=False, rec=rb)
            calls[1][0]({'value': 2, 'unit': 'div', 'source': 'B'})          # B answers first
            calls[0][0]({'value': 1, 'unit': 'div', 'source': 'A'})          # then the late A
        self.assertEqual(ra.facts['price']['source'], 'A')
        self.assertEqual(rb.facts['price']['source'], 'B')
        self.assertEqual(len(fake.card.rows), 1)                           # A's late price not on B's card
        self.assertIn('B', fake.card.rows[0])


if __name__ == '__main__':
    unittest.main()


class RewardRows(unittest.TestCase):
    def test_card_uses_the_tagged_rows_only(self):
        from poe2coach.market import reward_pick as rp
        table = {'Divine Orb': (1.0, 'x'), 'Exalted Orb': (0.2, 'x')}
        tags = [{'en': 'Divine Orb', 'shown': '디바인 오브', 'count': 1, 'count_read': True, 'total': 1.0},
                {'en': 'Exalted Orb', 'shown': '엑잘티드 오브', 'count': 10, 'count_read': True, 'total': 2.0}]
        ranked = rp.rank(rp.choices_of_tags(tags), table)
        self.assertEqual([(r['en'], r['count']) for r in ranked], [('Exalted Orb', 10), ('Divine Orb', 1)])
        rows = rp.card_rows(ranked, {'unit': 'divine'}, near={'Divine Orb', 'Exalted Orb'})
        star = [t for t, _k in rows if t.startswith('★')]
        self.assertEqual(len(star), 1)
        self.assertIn('엑잘티드', star[0])
        self.assertFalse(any('×20' in t or '20 ' in t for t, k in rows if k != 'dim'))   # no inventory stack of 20 (dim line has the clock)
