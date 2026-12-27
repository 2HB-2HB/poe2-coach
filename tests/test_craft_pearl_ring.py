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
        self.assertEqual(p.best.key, 'greater_exalt')
        keys = [o.key for o in p.options]
        self.assertNotIn('greater_exalt+sinistral_exaltation', keys)          # suffixes full: omen changes nothing
        self.assertNotIn('perfect_exalt', keys)
        self.assertIn('완벽한 엑잘티드 오브(최소 옵션 레벨 50)', p.best.note)   # rarity's best tier is level 47
        self.assertIn('더 유리', next(o for o in p.options if o.key == 'exalt').note)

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
        ex = next(o for o in p.options if o.key == 'greater_exalt')
        self.assertIn('훼손 목표', ex.note)                                     # exalt would eat the Kurgal slot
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
