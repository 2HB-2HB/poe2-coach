"""Four calculation fixes from the crafting comparison (research/crafting-1.0.1/COMPARE_CHATGPT.md section 5).

1. one crafted modifier per item (Astrid's Creativity: 2) - essences, alloys and Breach all add a crafted line
2. a perfect essence whose side is full removes a line from that side only
3. 22 mod value ranges brought to 1.0.1 (ring elemental/chaos damage tiers 1-4, amulet spell damage 1-6)
4. Orb of Alchemy works on magic items and drops the old mods
"""
import os
import random
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'app'))
os.environ.setdefault('LOCALAPPDATA', tempfile.mkdtemp(prefix='poe2coach-test-'))

from poe2coach.craft import coach, moddb, sim
from poe2coach.items.model import parse

RING = 'Gold Ring'


def _ess(name):
    return next((e, m) for e, m in moddb.essences_for(moddb.base(RING)) if e['name'] == name)


def _rare(prefixes, suffixes, seed=1):
    rng = random.Random(seed)
    it = sim.SimItem(RING, 82, 'Rare')
    for _ in range(prefixes):
        sim._add(it, rng, 'prefix')
    for _ in range(suffixes):
        sim._add(it, rng, 'suffix')
    return it


class CraftedCap(unittest.TestCase):
    def test_second_crafted_line_refused(self):
        it = sim.SimItem(RING, 82, 'Magic')
        sim._add(it, random.Random(3), 'suffix')
        sim.use(it, 'essence', random.Random(1), essence=_ess('Essence of the Body'))
        self.assertTrue(any(r.crafted for r in it.mods))
        before = list(it.mods)
        with self.assertRaises(sim.SimError) as cm:
            sim.use(it, 'essence', random.Random(1), essence=_ess('Perfect Essence of the Mind'))
        self.assertIn('제작 옵션', str(cm.exception))
        self.assertEqual(it.mods, before)                 # nothing changed
        with self.assertRaises(sim.SimError):
            sim.use(it, 'essence', random.Random(1), essence=_ess('Swift Alloy'))

    def test_astrid_allows_two(self):
        it = sim.SimItem(RING, 82, 'Magic', crafted_cap=2)
        sim._add(it, random.Random(3), 'suffix')
        sim.use(it, 'essence', random.Random(1), essence=_ess('Essence of the Body'))
        sim.use(it, 'essence', random.Random(2), essence=_ess('Perfect Essence of the Mind'))
        # Perfect Mind may have removed the first crafted line; at least the new one is crafted
        self.assertGreaterEqual(sum(r.crafted for r in it.mods), 1)

    def test_breach_is_crafted_and_fractured(self):
        it = _rare(2, 2)
        sim.use(it, 'essence', random.Random(1), essence=_ess('Essence of the Breach'))
        r = [r for r in it.mods if r.mod.group == 'LocalMaximumQuality'][0]
        self.assertTrue(r.crafted and r.fractured)
        st = coach.analyze(parse(sim.to_text(it)), [])
        s = [s for s in st.slots if s.mod and s.mod.group == 'LocalMaximumQuality'][0]
        self.assertTrue(s.crafted and s.fractured)        # survives the copy round trip

    def test_coach_offers_no_essence_when_crafted_full(self):
        it = _rare(2, 2)
        sim.use(it, 'essence', random.Random(1), essence=_ess('Swift Alloy'))
        text = sim.to_text(it)
        st = coach.analyze(parse(text), [])
        self.assertEqual(st.crafted_count(), 1)
        self.assertEqual(st.crafted_cap, 1)
        tgt = coach.Target('ManaRegeneration', 'suffix', None, '마나 재생')
        p = coach.plan(coach.analyze(parse(text), [tgt]))
        self.assertFalse([o for o in p.options if o.key.startswith(('essence', 'perfect_essence'))])
        self.assertTrue(any('제작 옵션' in t for t in p.tips))
        # an Astrid's Creativity rune line lifts the cap to 2
        astrid = text.replace('--------\nItem Level', '--------\nSockets: S \n--------\nItem Level', 1) \
            + '--------\nCan have 1 additional Crafted Modifiers (rune)\n'
        st2 = coach.analyze(parse(astrid), [tgt])
        self.assertEqual(st2.crafted_cap, 2)
        self.assertTrue([o for o in coach.plan(st2).options if o.key.startswith(('essence', 'perfect_essence'))])

    def test_header_forms(self):
        it = parse('Item Class: Rings\nRarity: Rare\nX\nGold Ring\n--------\nItem Level: 80\n--------\n'
                   '{ Crafted Prefix Modifier "Swift" }\n+20 to maximum Mana\n'
                   '{ Fractured Crafted Suffix Modifier "of X" }\n+10% to Fire Resistance\n')
        a, b = it.explicit
        self.assertEqual((a.kind, a.crafted, a.affix), ('crafted', True, 'prefix'))
        self.assertEqual((b.kind, b.crafted, b.affix), ('fractured', True, 'suffix'))


class PerfectEssenceFullSide(unittest.TestCase):
    def test_full_side_loses_a_line_from_that_side(self):
        e = _ess('Perfect Essence of the Mind')            # prefix
        fails = 0
        for seed in range(300):
            it = _rare(3, 1, seed)
            sufs = [r for r in it.mods if r.side == 'suffix']
            try:
                sim.use(it, 'essence', random.Random(seed), essence=e)
            except sim.SimError:
                fails += 1
                continue
            self.assertEqual([r for r in it.mods if r.side == 'suffix'], sufs)   # suffix untouched
            self.assertEqual(it.count('prefix'), 3)
        self.assertEqual(fails, 0)

    def test_coach_full_side_never_fails(self):
        tgt = coach.Target('ManaRegeneration', 'suffix', None, '마나 재생')
        seed = next(s for s in range(50) if not any(r.mod.group == 'ManaRegeneration' for r in _rare(1, 3, s).mods))
        p = coach.plan(coach.analyze(parse(sim.to_text(_rare(1, 3, seed))), [tgt]))
        o = [o for o in p.options if o.key.startswith('essence:') and o.uses[0] == sim.essence_ko(_ess('Essence of Hysteria')[0])]
        self.assertTrue(o)
        self.assertAlmostEqual(o[0].p_complete, 1.0, places=2)     # before: ~1/4 of tries refused "no room"


class ModValues101(unittest.TestCase):
    def test_new_ranges(self):
        mods = {k: moddb.mod_by_id(k) for k in ('FireDamagePercent1', 'ChaosDamagePercent4', 'SpellDamage6')}
        self.assertEqual(mods['FireDamagePercent1'].lines, ('(12-14)% increased Fire Damage',))
        self.assertEqual(mods['ChaosDamagePercent4'].lines, ('(24-28)% increased Chaos Damage',))
        self.assertEqual(mods['SpellDamage6'].lines, ('(42-48)% increased Spell Damage',))


class AlchemyOnMagic(unittest.TestCase):
    def test_magic_becomes_rare_with_four_new(self):
        it = sim.SimItem(RING, 82, 'Magic')
        rng = random.Random(5)
        sim._add(it, rng, 'prefix')
        sim._add(it, rng, 'suffix')
        old = list(it.mods)
        line = sim.use(it, 'alchemy', random.Random(9))
        self.assertEqual(it.rarity, 'Rare')
        self.assertEqual(len(it.mods), 4)
        self.assertFalse(any(any(r is o for o in old) for r in it.mods))
        self.assertIn('사라짐', line)

    def test_coach_offers_it_with_warning(self):
        it = sim.SimItem(RING, 82, 'Magic')
        sim._add(it, random.Random(5), 'prefix')
        tgt = coach.Target('ManaRegeneration', 'suffix', None, '마나 재생')
        p = coach.plan(coach.analyze(parse(sim.to_text(it)), [tgt]))
        o = [o for o in p.options if o.key == 'alchemy']
        self.assertTrue(o)
        self.assertIn('사라', o[0].title)


if __name__ == '__main__':
    unittest.main()
