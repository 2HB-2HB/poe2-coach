"""Exalt table: why a mod can't be added (group / level / full side) and no % for grades with weak weights
(review e30e63a)."""
import sys
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'app'))

RING = """Item Class: Rings
Rarity: Rare
X Y
Ruby Ring
--------
Item Level: 82
--------
+12 to maximum Life
+30% to Fire Resistance
+25 to Strength
"""


def state(text, group='IncreasedLife'):
    from poe2coach.craft import coach
    from poe2coach.items import reader
    it = reader.read(text)
    rows = coach.possible_targets(it.base, 82)
    r = [x for x in rows if x['group'] == group][0]
    tg = coach.Target(r['group'], r['side'], r['best_tier'], r['text'])   # best tier this level allows
    return coach.analyze(it, [tg])


class Why(unittest.TestCase):
    def test_same_group_lower_tier_is_group_not_level(self):
        from poe2coach.craft import coach
        st = state(RING)
        self.assertTrue(st.missing())
        rows = coach.route_table(st)
        self.assertEqual(rows[0]['why'], 'group')

    def test_without_the_low_line_it_is_possible(self):
        from poe2coach.craft import coach
        st = state(RING.replace('+12 to maximum Life\n', ''))
        rows = coach.route_table(st)
        self.assertEqual(rows[0]['why'], '')
        # possible; a % only where that grade's weights are covered well enough
        self.assertTrue(any(v is None or v > 0 for v in rows[0]['p'].values()))

    def test_full_prefix_flagged(self):
        from poe2coach.craft import coach
        text = RING.replace('+12 to maximum Life\n', '+10% increased Rarity of Items found\n'
                            'Adds 1 to 4 Physical Damage to Attacks\nAdds 1 to 20 Lightning damage to Attacks\n')
        st = state(text)
        self.assertEqual(st.free('prefix'), 0)
        rows = coach.route_table(st)
        self.assertTrue(rows[0]['full'])

    def test_weak_cover_hides_that_grade(self):
        from poe2coach.craft import coach, moddb
        st = state(RING.replace('+12 to maximum Life\n', ''))
        with mock.patch.object(moddb, 'weights_cover', lambda base, mods: 0.5):
            rows = coach.route_table(st)
        self.assertTrue(all(v is None or v == 0 for v in rows[0]['p'].values()))
        self.assertIsNone(rows[0]['best'])


if __name__ == '__main__':
    unittest.main()


class DesecratedOnly(unittest.TestCase):
    """Lord-only desecrated target: no exalt %, average or level verdict; normal target unchanged (review 65d73d4)."""

    def test_lord_target_not_level_and_normal_kept(self):
        from poe2coach.craft import coach
        from poe2coach.items import reader
        it = reader.read(RING.replace('+12 to maximum Life\n', ''))
        rows = coach.possible_targets(it.base, 82)
        lord = [x for x in rows if x['group'].startswith('훼손:')][0]
        life = [x for x in rows if x['group'] == 'IncreasedLife'][0]
        tg = [coach.Target(r['group'], r['side'], r['best_tier'], r['text']) for r in (lord, life)]
        table = {r['target'].group: r for r in coach.route_table(coach.analyze(it, tg))}
        d = table[lord['group']]
        self.assertEqual(d['why'], 'desecrated')
        self.assertIsNone(d['best'])
        self.assertTrue(all(v is None for v in d['p'].values()))
        n = table['IncreasedLife']
        self.assertEqual(n['why'], '')
        self.assertTrue(any(v is None or v > 0 for v in n['p'].values()))
