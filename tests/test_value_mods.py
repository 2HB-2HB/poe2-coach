"""F7 gear card: the slot's money mods (not a price), ranked from our mod data, not the game's tier number."""
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'app'))

BOOTS = '''Item Class: Boots
Rarity: Rare
Doom Stride
Stacked Sabatons
--------
Item Level: 82
--------
{ Prefix Modifier "Hellion's" (Tier: 6) }
35% increased Movement Speed
{ Prefix Modifier "Vigorous" (Tier: 8) }
+129 to maximum Life
{ Suffix Modifier "of the Kraken" (Tier: 7) }
+38% to Cold Resistance
'''


class ValueMods(unittest.TestCase):
    def test_boots_with_speed_life_res(self):
        from poe2coach import evaluate
        ev = evaluate.read(BOOTS)
        self.assertIsNotNone(ev.value)
        have = {r['key']: r for r in ev.value['rows'] if r['have']}
        self.assertEqual(set(have), {'move', 'life', 'res'})
        self.assertEqual(have['move']['tier'], 1)           # best roll, whatever the game's tier number says
        self.assertEqual(ev.value['style'], 'good')

    def test_boots_without_speed(self):
        from poe2coach import evaluate
        ev = evaluate.read(BOOTS.replace('35% increased Movement Speed', '+20 to Strength'))
        self.assertFalse(ev.value['must_ok'])
        self.assertEqual(ev.value['style'], 'bad')

    def test_every_listed_family_exists_somewhere(self):
        from poe2coach.craft import moddb
        from poe2coach.market import value_mods as v
        bases = {}
        for b in moddb._data()['bases'].values():
            bases.setdefault(b.type, []).append(b)
        for typ in v.BY_TYPE:
            found = {v.family_of(m.group) for b in bases.get(typ, []) for m in moddb.pool(b)}
            missing = [f for f in v.families_for(typ) if f not in found]
            self.assertEqual(missing, [], typ)

    def test_impossible_roll_is_unconfirmed(self):
        from poe2coach import evaluate
        from poe2coach.market import value_mods
        ev = evaluate.read(BOOTS.replace('35% increased Movement Speed', '350% increased Movement Speed'))
        move = next(r for r in ev.value['rows'] if r['key'] == 'move')
        self.assertTrue(move['have'])
        self.assertFalse(move['sure'])
        self.assertIsNone(move['tier'])
        self.assertTrue(any(t.startswith('? ') for t, _s in value_mods.short_rows(ev.value)))

    def test_unique_has_no_checklist(self):
        from poe2coach import evaluate
        ev = evaluate.read(BOOTS.replace('Rarity: Rare', 'Rarity: Unique'))
        self.assertIsNone(ev.value)


if __name__ == '__main__':
    unittest.main()


class HybridLine(unittest.TestCase):
    def test_accuracy_line_is_not_physical_percent(self):
        """A plain accuracy line matched the phys %+accuracy hybrid and showed as '물리 피해 %: 정확도 +120'."""
        from poe2coach import evaluate
        bow = ('Item Class: Bows\nRarity: Rare\nDoom Song\nDualstring Bow\n--------\nItem Level: 80\n--------\n'
               '+120 to Accuracy Rating\n')
        row = next(r for r in evaluate.read(bow).value['rows'] if r['key'] == 'phys_pct')
        self.assertFalse(row['have'])
        row = next(r for r in evaluate.read(bow + '85% increased Physical Damage\n').value['rows']
                   if r['key'] == 'phys_pct')
        self.assertTrue(row['have'])
        self.assertIn('물리', row['text'])
