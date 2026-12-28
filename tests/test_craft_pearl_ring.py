"""User's real crafting case (2026-12-28), synthetic copy: a rare Pearl Ring, keep 4 lines, add Kurgal spell
damage (must) and prefix rarity (optional). Both branches (rarity hit / cold damage landed instead) and the stop."""
import os
import random
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'app'))
os.environ.setdefault('LOCALAPPDATA', tempfile.mkdtemp(prefix='poe2coach-test-'))

from poe2coach.craft import coach, moddb, sim     # noqa: E402
from poe2coach.items import reader                # noqa: E402

HEAD = """Item Class: Rings
Rarity: Rare
Test Finger
Pearl Ring
--------
Requires: Level 60
--------
Item Level: {ilvl}
--------
10% increased Cast Speed (implicit)
--------
"""
CHAOS = '{ Prefix Modifier "Vile" (Tier: 1) }\n37(35-40)% increased Chaos Damage'
COLDD = '{ Prefix Modifier "Crystalline" (Tier: 1) }\n39(35-40)% increased Cold Damage'
RAR = '{ Prefix Modifier "Hoarder\'s" (Tier: 1) }\n18(16-19)% increased Rarity of Items found'
CAST = '{ Suffix Modifier "of Legerdemain" (Tier: 1) }\n20(19-20)% increased Cast Speed'
FIRE = '{ Suffix Modifier "of Magma" (Tier: 2) }\n+40(36-40)% to Fire Resistance'
COLDR = '{ Suffix Modifier "of the Polar Bear" (Tier: 3) }\n+31(31-35)% to Cold Resistance'
SPELL = ('{ Desecrated Prefix Modifier "Kurgal" (Tier: 1) }\n'
         '18(15-25)% increased Spell Damage while on Full Energy Shield')
KURGAL = '훼손:Kurgal:IncreasedSpellDamageOnFullEnergyShield'


def text(lines, ilvl=75):
    return HEAD.format(ilvl=ilvl) + '\n'.join(lines) + '\n'


def targets():
    keep = [coach.Target(g, s) for g, s in (('IncreasedChaosDamage', 'prefix'), ('IncreasedCastSpeed', 'suffix'),
                                           ('FireResistance', 'suffix'), ('ColdResistance', 'suffix'))]
    return keep + [coach.Target('ItemFoundRarityIncreasePrefix', 'prefix', 1, '희귀도', optional=True),
                   coach.Target(KURGAL, 'prefix', None, '쿠르갈 주문 피해')]


def plan(lines):
    st = coach.analyze(reader.read(text(lines)), targets())
    return st, coach.plan(st)


START = [CHAOS, CAST, FIRE, COLDR]


class PearlRing(unittest.TestCase):
    def test_start_counts_and_greater_exalt(self):
        st, p = plan(START)
        self.assertEqual((st.free('prefix'), st.free('suffix')), (2, 0))       # implicit not counted
        self.assertTrue(all(s.level_sure for s in st.slots))
        # rarity's best tier is level 47 < 50, but a whole type is never cut by the minimum level: it keeps its
        # best tier (poe2db Minimum_Modifier_Level, review 3110e9c). So the perfect exalt keeps the wanted rarity
        # tier and drops only weaker ones: it is the best grade (was greater in 2.5.3-2.5.6).
        self.assertEqual(p.best.key, 'perfect_exalt')
        keys = [o.key for o in p.options]
        self.assertNotIn('greater_exalt+sinistral_exaltation', keys)          # suffixes full: omen changes nothing
        self.assertNotIn('최소 옵션 레벨 50', p.best.note)
        self.assertIn('더 유리', next(o for o in p.options if o.key == 'greater_exalt').note)

    def test_success_branch_then_kurgal_bone(self):
        st, p = plan([CHAOS, RAR, CAST, FIRE, COLDR])
        self.assertEqual(st.free('prefix'), 1)
        self.assertEqual(p.best.key, 'bone_preserved+blackblooded')            # the last prefix is the bone's
        ex = next(o for o in p.options if o.key == 'greater_exalt') if any(
            o.key == 'greater_exalt' for o in p.options) else None
        if ex:
            self.assertIn('남겨요', ex.note)

    def test_fail_branch_keeps_lines_and_goes_for_kurgal(self):
        st, p = plan([COLDD] + START)
        self.assertEqual(p.best.key, 'bone_preserved+blackblooded')
        self.assertFalse(p.best.verified)                                       # lord candidate range unconfirmed
        self.assertIn('원하는 속성 보장', p.best.note)
        self.assertIn('심연의 메아리', p.best.on_fail)
        self.assertIn('빛의 징조', p.best.on_fail)
        # the last prefix is Kurgal's: any exalt would surely take it, so none is offered (review 0fe6db7)
        self.assertFalse([o for o in p.options if o.key.split('+')[0] in coach.EXALTS])
        rec = ' '.join(p.recovery)
        self.assertIn('1/5', rec)                                              # plain annul
        self.assertIn('1/2', rec)                                              # prefix-only annul
        self.assertIn('절사의 징조: 안전하지 않아요. 가장 낮은 옵션 레벨 60', rec)
        self.assertIn('지우지 말고 그대로', rec)

    def test_no_duplicate_groups_offered(self):
        st, _p = plan([COLDD] + START)
        pool = coach._pool(st, st.slots, 'prefix', 35)
        self.assertFalse({m.group for m, _w in pool} & {'IncreasedChaosDamage', 'ColdDamagePercentage'})

    def test_finished_ring_stops(self):
        _st, p = plan([COLDD] + START + [SPELL])
        self.assertEqual(p.verdict, '완성')
        self.assertIn('선택 목표', p.headline)
        self.assertIn('손해는 없어요', p.headline)
        self.assertFalse(p.options)
        self.assertTrue(p.finish)

    def test_rarity_optional_off_is_still_wanted(self):
        st = coach.analyze(reader.read(text([COLDD] + START + [SPELL])),
                           [coach.Target('ItemFoundRarityIncreasePrefix', 'prefix', 1)])
        self.assertNotEqual(coach.plan(st).verdict, '완성')


class SameInSimulator(unittest.TestCase):
    def test_copy_to_sim_and_back(self):
        it = sim.from_copy(text([COLDD] + START))
        self.assertEqual((it.base, it.ilvl, it.rarity, len(it.mods)), ('Pearl Ring', 75, 'Rare', 5))
        st_a = coach.analyze(reader.read(text([COLDD] + START)), targets())
        st_b = coach.analyze(reader.read(sim.to_text(it)), targets())
        self.assertEqual(sorted(s.mod.id for s in st_a.slots), sorted(s.mod.id for s in st_b.slots))
        self.assertEqual(coach.plan(st_a).best.key, coach.plan(st_b).best.key)

    def test_blackblooded_one_kurgal_candidate_no_removal(self):
        rng = random.Random(3)
        for _ in range(60):
            it = sim.from_copy(text([COLDD] + START))
            r, gone, picks = sim.desecrate(it, rng, 'preserved', None, {(KURGAL, 'prefix')}, lord='Kurgal')
            self.assertIsNone(gone)                     # the free prefix takes it, no kept line is lost
            self.assertEqual(r.side, 'prefix')
            self.assertGreaterEqual(sum(1 for m in picks if m.affix == 'Kurgal'), 1)
            self.assertEqual(len(picks), 3)

    def test_unknown_line_refused(self):
        with self.assertRaises(sim.SimError):
            sim.from_copy(text(START + ['{ Prefix Modifier "Nope" (Tier: 1) }\n5% more Nothing']))


if __name__ == '__main__':
    unittest.main()


class MinimumLevelException(unittest.TestCase):
    """Review 3110e9c (poe2db Minimum_Modifier_Level): added mods are at least the floor level, except when a whole
    modifier type would be cut - that type keeps its best tier the item can roll."""

    def ids(self, lines, key, ilvl=75, side=None):
        st = coach.analyze(reader.read(text(lines, ilvl)), targets())
        ml = coach.rules()['currencies'][key].get('min_mod_level', 0)
        return {m.id for m, _w in coach._pool(st, st.slots, side, ml)}, st

    def test_a_rarity_best_tier_kept_lower_dropped(self):
        got, _st = self.ids(START, 'perfect_exalt')
        rar = {m.id: m.level for m, _w in moddb.weighted_pool('Pearl Ring')
               if m.group == 'ItemFoundRarityIncreasePrefix' and m.level <= 75}
        best = max(rar.values())
        self.assertLess(best, 50)
        self.assertEqual({i for i in rar if i in got}, {i for i, lv in rar.items() if lv == best})

    def test_b_family_on_item_excluded(self):
        got, _st = self.ids([RAR, CAST, FIRE, COLDR], 'perfect_exalt')
        self.assertFalse(any(i.startswith('ItemFoundRarityIncreasePrefix') for i in got))

    def test_c_full_prefix_or_suffix_forced(self):
        got, _st = self.ids(START, 'perfect_exalt', side='suffix')
        self.assertFalse(got)                                  # suffixes full: nothing, rarity prefix not revived

    def test_d_type_with_tier_over_floor_keeps_only_those(self):
        got, _st = self.ids(START, 'perfect_exalt')
        lv = {m.id: m for m, _w in moddb.weighted_pool('Pearl Ring')}
        for i in got:
            m = lv[i]
            same = [x for x, _w in moddb.weighted_pool('Pearl Ring')
                    if x.group == m.group and x.side == m.side and x.level <= 75]
            if max(x.level for x in same) >= 50:
                self.assertGreaterEqual(m.level, 50)

    def test_e_orb_refused_below_its_level(self):
        got, st = self.ids(START, 'perfect_exalt', ilvl=49)
        self.assertEqual(got, set())
        p = coach.plan(st)
        self.assertNotIn('perfect_exalt', [o.key for o in p.options])
        item = sim.SimItem('Pearl Ring', 49, 'Rare')
        with self.assertRaises(sim.SimError):
            sim.use(item, 'perfect_exalt', random.Random(1))

    def test_sim_candidates_match_coach(self):
        item = sim.from_copy(text(START))
        sim_ids = {m.id for m, _w in sim.candidates(item, min_level=50)}
        got, _st = self.ids(START, 'perfect_exalt')
        self.assertEqual(sim_ids, got)


class CopyGuards(unittest.TestCase):
    """Review dafd27e: practice copies keep the game item's state or are refused."""

    def test_flags_refused(self):
        for flag in ('Corrupted', 'Mirrored', 'Unmodifiable', 'Sanctified', 'Unidentified'):
            with self.subTest(flag=flag):
                with self.assertRaises(sim.SimError):
                    sim.from_copy(text(START) + '--------\n' + flag + '\n')

    def test_jewel_refused(self):
        t = ('Item Class: Jewels\nRarity: Rare\nTest Gem\nSapphire\n--------\nItem Level: 82\n--------\n'
             '{ Prefix Modifier "Annealed" (Tier: 1) }\n12% increased Spell Damage\n')
        with self.assertRaises(sim.SimError):
            sim.from_copy(t)

    def test_plain_copy_kept(self):
        item = sim.from_copy(text(START))
        self.assertEqual(len(item.mods), 4)

    def test_unmodifiable_and_sanctified_stop_coach(self):
        for flag in ('Unmodifiable', 'Sanctified'):
            st = coach.analyze(reader.read(text(START) + '--------\n' + flag + '\n'), targets())
            self.assertEqual(coach.plan(st).verdict, '중단')


class GreaterExaltationKeepsLordSlot(unittest.TestCase):
    def test_two_mod_omen_dropped_when_it_must_fill_the_kurgal_slot(self):
        # 1P/3S, rarity (optional) + Kurgal (must) both prefix: two adds always take Kurgal's slot -> never offered,
        # a single exalt still is (review 0fe6db7 A2)
        st, p = plan(START)
        keys = [x.key for x in p.options]
        self.assertFalse([k for k in keys if 'greater_exaltation' in k])
        self.assertIn('perfect_exalt', keys)


class RouteTableMinLevel(unittest.TestCase):
    """Review dd4528a: the detail table uses the same min-level rule as the real add."""

    def row(self, lines, ilvl=75):
        st = coach.analyze(reader.read(text(lines, ilvl)), targets())
        return next(r for r in coach.route_table(st) if r['target'].group == 'ItemFoundRarityIncreasePrefix'), st

    def test_perfect_keeps_rarity_in_table(self):
        r, st = self.row(START)
        self.assertNotEqual(r['p']['perfect_exalt'], 0.0)       # a % or 'unverified' (None), never a flat 0
        self.assertFalse(r['unusable'])
        self.assertNotEqual(r['why'], 'level')
        ids = {m.id for m, _w in coach._pool(st, st.slots, 'prefix', 50)
               if r['target'].met_by(st.base.name, m)}
        self.assertTrue(ids)

    def test_ilvl49_perfect_unusable_not_zero(self):
        r, _st = self.row(START, ilvl=49)
        self.assertIn('perfect_exalt', r['unusable'])
        self.assertIsNone(r['p']['perfect_exalt'])


class Preflight(unittest.TestCase):
    """Review 7e68d2c (poe2db item texts): bone / forgemark item-level limits, lord omens only on weapons and
    jewellery, essences only on magic items."""

    def test_sim_bone_limits(self):
        hi = sim.from_copy(text(START))                                         # ilvl 75
        with self.assertRaises(sim.SimError):
            sim.desecrate(hi, random.Random(1), 'gnawed')
        lo = sim.from_copy(text(START, ilvl=38))
        with self.assertRaises(sim.SimError):
            sim.desecrate(lo, random.Random(1), 'ancient')

    def test_sim_lord_omen_not_on_armour(self):
        it = sim.SimItem('Vile Robe', 82, 'Rare')
        with self.assertRaises(sim.SimError):
            sim.desecrate(it, random.Random(1), 'preserved', lord='Kurgal')
        self.assertTrue(coach.lord_omen_fits('Ring'))
        self.assertTrue(coach.lord_omen_fits('Wand'))
        for t in ('Body Armour', 'Shield', 'Focus', 'Quiver', 'Jewel'):
            self.assertFalse(coach.lord_omen_fits(t))

    def test_sim_forgemark_levels(self):
        hi = sim.from_copy(text(START))
        with self.assertRaises(sim.SimError):
            sim.use(hi, 'forgemark_0:1', random.Random(1))
        lo = sim.from_copy(text(START, ilvl=40))
        with self.assertRaises(sim.SimError):
            sim.use(lo, 'forgemark_2:1', random.Random(1))

    def test_sim_essence_needs_magic(self):
        it = sim.SimItem('Pearl Ring', 75, 'Normal')
        es = [x for x in moddb.essences_for(moddb.base('Pearl Ring')) if not sim.is_perfect(x[0])]
        self.assertTrue(es)
        with self.assertRaises(sim.SimError):
            sim.use(it, 'essence', random.Random(1), essence=es[0])

    def test_coach_no_lord_omen_on_armour_and_no_ancient_low(self):
        st = coach.analyze(reader.read(text(START, ilvl=38)), targets())
        keys = [o.key for o in coach.plan(st).options]
        self.assertFalse(any(k.startswith('bone_ancient') for k in keys))


class SpecialEssences(unittest.TestCase):
    """Coordinator check 2026-12-28 (poe2db): Hysteria/Insanity/Delirium/Horror/Abyss/Breach replace a mod on a
    RARE item like perfect essences; normal/greater ones upgrade a magic item."""

    def test_special_on_rare_normal_on_magic(self):
        b = moddb.base('Pearl Ring')
        ess = moddb.essences_for(b)
        for e, _m in ess:
            if e['name'] in sim.RARE_REPLACE_ESSENCES:
                self.assertTrue(sim.is_perfect(e))
        normal = next(x for x in ess if x[0]['name'].startswith('Greater'))
        self.assertFalse(sim.is_perfect(normal[0]))
        item = sim.from_copy(text(START))
        with self.assertRaises(sim.SimError):
            sim.use(item, 'essence', random.Random(1), essence=normal)
        perf = next((x for x in ess if x[0]['name'].startswith('Perfect')
                     and not any(r.mod.group == x[1].group for r in item.mods)), None)
        if perf:
            sim.use(item, 'essence', random.Random(1), essence=perf)
            self.assertEqual(len(item.mods), 4)


class PoolContextAndBreach(unittest.TestCase):
    """Review 3686518 / algorithm-design-06: Genesis-context mods are not in an ordinary ring's roll pool (but a
    copied item that has one is still read); poe2db weight 1 = hidden; Breach essence adds a fractured line."""

    def test_genesis_mods_not_rolled_but_recognised(self):
        ids = {m.id for m, _w in moddb.weighted_pool('Pearl Ring')}
        self.assertFalse(any(i.startswith(('SpellDamageRing', 'MinionLifeRing', 'CurseEffectiveness')) for i in ids))
        m, _exact, _sure = moddb.match_detail('Pearl Ring', 'Spell Skills have 7% increased Area of Effect')
        self.assertIsNotNone(m)

    def test_weight_one_is_unknown(self):
        real = moddb._real_weights()['weights']
        self.assertFalse(any(v <= 1 for page in real.values() for v in page.values()))

    def test_breach_line_is_fractured(self):
        ess = [x for x in moddb.essences_for(moddb.base('Pearl Ring')) if x[0]['name'] == 'Essence of the Breach']
        if not ess:
            self.skipTest('no Breach essence for rings in data')
        item = sim.from_copy(text(START))
        sim.use(item, 'essence', random.Random(3), essence=ess[0])
        self.assertTrue(any(r.fractured and r.mod.id == ess[0][1].id for r in item.mods))
