"""Caster staff guides (2026-12-28), synthetic copies: alloys, whittling with a perfect chaos, a safe pricey omen
beating a common way that throws away kept lines."""
import os
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'app'))
os.environ.setdefault('LOCALAPPDATA', tempfile.mkdtemp(prefix='poe2coach-test-'))

from poe2coach.craft import coach, moddb, sim     # noqa: E402
from poe2coach.items import reader                # noqa: E402

HEAD = 'Item Class: Staves\nRarity: Rare\nTest Branch\nGelid Staff\n--------\nItem Level: 82\n--------\n'
SDF = '{ Fractured Prefix Modifier "Runic" (Tier: 1) }\n99(88-99)% more Spell Damage'
P4 = '{ Prefix Modifier "Sorceror\'s" (Tier: 1) }\n+4 to Level of all Spell Skills'
COLD = '{ Prefix Modifier "Frostbound" (Tier: 1) }\nGain 58(55-60)% of Damage as Extra Cold Damage'
CRIT = '{ Suffix Modifier "of Unmaking" (Tier: 1) }\n100(90-109)% increased Critical Hit Chance for Spells'
FRZ = '{ Suffix Modifier "of the Arctic" (Tier: 1) }\n75(71-80)% increased Freeze Buildup'
MREG = '{ Suffix Modifier "of Nirvana" (Tier: 1) }\n95(90-104)% increased Mana Regeneration Rate'
INT = '{ Suffix Modifier "of the Virtuoso" (Tier: 1) }\n+32(31-33) to Intelligence'
TG = [coach.Target(g, s, 1) for g, s in (('StaffMoreSpellDamage', 'prefix'), ('GlobalIncreaseSpellSkillGemLevelWeapon',
      'prefix'), ('DamageGainedAsCold', 'prefix'), ('SpellCriticalStrikeChance', 'suffix'),
      ('FreezeDamageIncrease', 'suffix'))]
ALLOY = coach.Target('CastSpeedDamageAsExtraColdHybrid', 'suffix')


def plan(lines, targets=TG):
    st = coach.analyze(reader.read(HEAD + '\n'.join(lines) + '\n'), targets)
    return st, coach.plan(st)


class StaffGuides(unittest.TestCase):
    def test_alloys_known_for_staff(self):
        names = {a['name'] for a, _m in moddb.alloys_for(moddb.base('Gelid Staff'))}
        self.assertIn('Transcendent Alloy', names)
        self.assertIn('Celestial Alloy', names)
        rows = [r['text'] for r in coach.possible_targets('Gelid Staff', 82)]
        self.assertTrue(any(t.startswith('[합금 전용·초월의 합금]') for t in rows))

    def test_alloy_needs_crystallisation_for_one_in_three(self):
        _st, p = plan([SDF, P4, COLD, CRIT, FRZ, INT], TG + [ALLOY])
        plain = next(o for o in p.options if o.key == 'essence:alloy:Transcendent Alloy')
        cryst = next(o for o in p.options if o.key.startswith('perfect_essence+cryst:alloy:Transcendent Alloy'))
        self.assertIn('반대쪽 줄도 지워질 수', plain.note)
        self.assertAlmostEqual(cryst.p_progress, 1 / 3, delta=0.05)          # int goes: 1 of 3 suffixes
        self.assertAlmostEqual(cryst.p_loss, 2 / 3, delta=0.05)

    def test_whittle_beats_risky_bone(self):
        _st, p = plan([SDF, P4, COLD, CRIT, INT, MREG])     # +4 is level 78, mana regen 79, int 74 (lowest)
        self.assertTrue(p.best.key.endswith('+whittling'))
        self.assertIn('지킬 줄을 잃지 않는', p.headline)
        self.assertIn('perfect_chaos+whittling', [o.key for o in p.options])

    def test_whittle_unsafe_when_plus4_is_lowest(self):
        _st, p = plan([SDF, P4, COLD, CRIT, FRZ, MREG])    # lowest = freeze buildup (75), a kept line
        self.assertFalse(any(o.key.endswith('+whittling') for o in p.options))
        self.assertIn('안전하지 않아요. 가장 낮은 옵션 레벨 75', ' '.join(p.recovery))

    def test_sim_alloy_like_perfect_essence(self):
        import random
        it = sim.from_copy(HEAD + '\n'.join([SDF, P4, COLD, CRIT, FRZ, INT]) + '\n')
        e = next(em for em in moddb.essences_for(moddb.base('Gelid Staff')) if em[0].get('name') == 'Transcendent Alloy')
        line = sim.use(it, 'essence', random.Random(1), essence=e, omens=['dextral_crystallisation'])
        self.assertIn('초월의 합금', line)
        self.assertTrue(any(r.mod.group == 'CastSpeedDamageAsExtraColdHybrid' for r in it.mods))


if __name__ == '__main__':
    unittest.main()


class RemovalMap(unittest.TestCase):
    """F10 card picture "지우면 어디가?" (user 2026-12-28): which line each removal takes."""

    def cols(self, lines):
        st, p = plan(lines)
        m = coach.removal_map(st, p.best)
        return m, {c['key']: c for c in m['cols']}

    def test_whittle_takes_only_lowest_level_and_is_marked_now(self):
        m, c = self.cols([SDF, P4, COLD, CRIT, INT, MREG])
        texts = [ln['text'] for ln in m['lines']]
        w = c['whittle']['hits']
        self.assertEqual([i for i, h in enumerate(w) if h], [next(i for i, t in enumerate(texts) if '지능' in t)])
        self.assertTrue(c['whittle']['now'])
        self.assertEqual(c['whittle']['risk'], 0)
        self.assertGreater(c['annul']['risk'], 0.5)

    def test_fractured_never_hit_and_side_columns(self):
        m, c = self.cols([SDF, P4, COLD, CRIT, MREG])
        self.assertTrue(m['lines'][0]['fractured'])
        for col in m['cols']:
            self.assertEqual(col['hits'][0], 0.0)
        self.assertAlmostEqual(c['annul']['hits'][1], 1 / 4)
        self.assertAlmostEqual(c['annul_prefix']['hits'][1], 1 / 2)
        self.assertAlmostEqual(c['annul_suffix']['hits'][4], 1 / 2)
        self.assertEqual(c['whittle']['risk'], 1.0)        # spell crit (76) is lowest: a kept line

    def test_unknown_level_is_question_not_guess(self):
        st, p = plan([SDF, P4, COLD, CRIT, INT, MREG])
        st.slots[4].level_sure = False
        m = coach.removal_map(st, p.best)
        w = next(c for c in m['cols'] if c['key'] == 'whittle')
        self.assertFalse(m['levels_known'])
        self.assertFalse(w['known'])
        self.assertIsNone(w['hits'][4])

    def test_card_rows_carry_the_map(self):
        from poe2coach.ui import app as appmod
        st, p = plan([SDF, P4, COLD, CRIT, INT, MREG])
        rows = appmod.craft_card_rows(p, coach.short(p), 'F10')
        self.assertTrue(any(s == 'rmap' for _t, s in rows))


class JewelCap(unittest.TestCase):
    """Review crafting-1.0.1 D (2026-12-28): ordinary rare jewels are 2 prefixes + 2 suffixes, not 3 + 3."""

    def test_rare_jewel_full_at_two_two(self):
        text = ('Item Class: Jewels\nRarity: Rare\nTest Gem\nSapphire\n--------\nItem Level: 82\n--------\n'
                '{ Prefix Modifier "Annealed" (Tier: 1) }\n12% increased Spell Damage\n'
                '{ Prefix Modifier "Pernicious" (Tier: 1) }\n12% increased Chaos Damage\n'
                '{ Suffix Modifier "of Quickness" (Tier: 1) }\n4% increased Cast Speed\n')
        st = coach.analyze(reader.read(text), [])
        self.assertEqual(st.limits, [2, 2])
        self.assertEqual(st.free('prefix'), 0)
        self.assertEqual(st.free('suffix'), 1)


class FractureNeedsFourNormal(unittest.TestCase):
    """Review checkpoint-02 QF1/QF2: a desecrated line is not a fracture candidate and doesn't count."""

    def keys(self, st):
        return [o.key for o in coach.plan(st).options]

    def test_three_normal_plus_desecrated_blocks_fracture(self):
        st, _p = plan([SDF.replace('Fractured ', ''), P4, COLD, MREG])
        st.slots[3].desecrated = True
        self.assertNotIn('fracture', self.keys(st))

    def test_four_normal_allows_fracture(self):
        st, _p = plan([SDF.replace('Fractured ', ''), P4, COLD, MREG])
        self.assertIn('fracture', self.keys(st))


class JewelFull(unittest.TestCase):
    def test_two_two_jewel_has_no_free_slot(self):
        text = ('Item Class: Jewels\nRarity: Rare\nTest Gem\nSapphire\n--------\nItem Level: 82\n--------\n'
                '{ Prefix Modifier "Annealed" (Tier: 1) }\n12% increased Spell Damage\n'
                '{ Prefix Modifier "Pernicious" (Tier: 1) }\n12% increased Chaos Damage\n'
                '{ Suffix Modifier "of Quickness" (Tier: 1) }\n4% increased Cast Speed\n'
                '{ Suffix Modifier "of the Brute" (Tier: 1) }\n+6 to Strength\n')
        st = coach.analyze(reader.read(text), [])
        self.assertEqual((st.free('prefix'), st.free('suffix')), (0, 0))
