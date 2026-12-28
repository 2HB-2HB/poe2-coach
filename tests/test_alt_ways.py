"""Other crafting ways on the practice bench (omens, whittling, fracture, lord omens, forgemark) and the
craft budget that follows the character level (levelling = cheap, endgame = full route)."""
import random
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'app'))

from poe2coach.craft import moddb, recipes as R, sim  # noqa: E402


def rare(seed=1, base='Warmonger Bow'):
    rng = random.Random(seed)
    it = sim.SimItem(base, 82, 'Normal', [], [], {})
    sim.use(it, 'alchemy', rng)
    return it, rng


class Budget(unittest.TestCase):
    def test_auto_follows_level(self):
        self.assertEqual(R.auto_budget(30), 'low')
        self.assertEqual(R.auto_budget(80), 'max')
        self.assertEqual(R.auto_budget(0), 'normal')
        self.assertEqual(R.budget_of('auto', 90), 'max')
        self.assertEqual(R.budget_of('low', 90), 'low')

    def test_pick_tier(self):
        r = next(x for x in R.data()['recipes'] if x['id'] == 'real_bow_phys')
        self.assertEqual(R.pick_tier(r, 'low'), 'budget')
        self.assertEqual(R.pick_tier(r, 'normal'), 'abyssal')
        self.assertEqual(R.pick_tier(r, 'max'), 'endgame_perfect')
        old = {'tiers': [{'tier': 'cheap'}, {'tier': 'mid'}, {'tier': 'high'}]}
        self.assertEqual(R.pick_tier(old, 'max'), 'high')
        self.assertEqual(R.pick_tier({'tiers': [{'tier': 'high'}]}, 'low'), 'high')   # only one there

    def test_setting_default_auto(self):
        from poe2coach.ui.common import Settings
        self.assertEqual(Settings().craft_budget, 'auto')


class Bench(unittest.TestCase):
    def test_lord_omen_offers_only_that_lord(self):
        for omen, lord in (('liege', 'Amanamu'), ('blackblooded', 'Kurgal'), ('sovereign', 'Ulaman')):
            it, rng = rare(3)
            sim.use(it, 'bone_preserved', rng, omens=[omen])
            d = [r for r in it.mods if r.desecrated]
            self.assertEqual(d[0].mod.affix, lord)
            self.assertEqual(it.used.get('omen:' + omen), 1)          # spent by the bone

    def test_necromancy_side_applies_to_bones(self):
        it, rng = rare(4)
        sim.use(it, 'bone_preserved', rng, omens=['dextral_necromancy'])
        self.assertEqual([r.side for r in it.mods if r.desecrated], ['suffix'])

    def test_fracture_then_chaos_keeps_it(self):
        it, rng = rare(5)
        while len(it.mods) < 4:
            sim.use(it, 'exalt', rng)
        before = list(it.mods)
        sim.use(it, 'fracture', rng)
        fr = [r for r in it.mods if r.fractured]
        self.assertEqual(len(fr), 1)
        self.assertFalse(any(r.fractured for r in before))             # undo copies stay unfractured
        for _ in range(20):
            sim.use(it, 'chaos', rng)
        self.assertIn(fr[0], it.mods)
        self.assertIn('Fractured', sim.to_text(it))
        with self.assertRaises(sim.SimError):
            sim.use(it, 'fracture', rng)

    def test_forgemark_replaces_unwanted_with_fractured(self):
        it, rng = rare(6)
        while len(it.mods) < 5:
            sim.use(it, 'exalt', rng)
        keep = {(r.mod.group, r.side) for r in it.mods[:3]}
        sim.use(it, 'forgemark_2:2', rng, want=tuple(keep))
        fr = [r for r in it.mods if r.fractured]
        self.assertEqual(len(fr), 2)
        self.assertTrue(all(r.mod.level >= 50 for r in fr))            # perfect = min level 50 (poe2db)
        self.assertTrue(keep <= {(r.mod.group, r.side) for r in it.mods})
        with self.assertRaises(sim.SimError):                          # no marks once a fractured mod exists
            sim.use(it, 'forgemark_0:1', rng, want=tuple(keep))
        self.assertIn('제련의 징표 × 2', sim.currency_ko('forgemark_2:2'))

    def test_basic_forgemark_level_capped(self):
        # poe2db Crimson Iron / Vermilion Gold 2026-12-28: "Maximum Item Level: 64" (review 7e68d2c)
        from poe2coach.craft import coach
        self.assertEqual(coach.rules()['forgemark']['grades'][0]['max_ilvl'], 64)

    def test_two_step_omen_way_is_one_alternative(self):
        from poe2coach.craft import coach

        class O:
            def __init__(self, key, uses, rare=''):
                self.key, self.uses, self.rare, self.title = key, uses, rare, key

        class P:
            options = [O('a', ['카오스 오브']), O('b', ['좌측 말소의 징조', '카오스 오브'], '약 70c'),
                       O('c', ['카오스 오브']), O('reveal', ['영혼의 우물']),
                       O('d', ['좌측 소멸의 징조', '소멸의 오브', '좌측 찬미의 징조', '엑잘티드 오브'], '비쌈')]
        alts = coach.alternatives(P())
        self.assertEqual(alts[0]['uses'], ['좌측 말소의 징조', '카오스 오브'])     # 💎 ones first
        self.assertEqual(len(alts), 3)                                          # dup + reveal dropped
        self.assertTrue(moddb)


if __name__ == '__main__':
    unittest.main()


class MapUses(unittest.TestCase):
    def test_names_to_bench_steps(self):
        from poe2coach.ui import craft_sim
        cls = next(c for c in vars(craft_sim).values() if isinstance(c, type) and hasattr(c, 'map_uses'))

        class W:
            essences = []
        m = lambda u: cls.map_uses(W(), u)                                     # noqa: E731
        self.assertEqual(m(['좌측 말소의 징조', '카오스 오브']), [(('chaos',), ['sinistral_erasure'])])
        self.assertEqual(m(['절사의 징조', '완벽한 카오스 오브']), [(('perfect_chaos',), ['whittling'])])
        self.assertEqual(m(['좌측 소멸의 징조', '소멸의 오브', '좌측 찬미의 징조', '엑잘티드 오브']),
                         [(('annul',), ['sinistral_annulment']), (('exalt',), ['sinistral_exaltation'])])
        self.assertEqual(m(['군왕의 징조', '보존된 빗장뼈', '영혼의 우물']), [(('bone_preserved',), ['liege'])])
        self.assertEqual(m(['분열의 오브']), [(('fracture',), [])])
        self.assertEqual(m(['완벽한 제련의 징표(영원의 골드) × 2', '바릭 재련']), [(('forgemark_2:2',), [])])
        self.assertIsNone(m(['모르는 것']))
        self.assertIsNone(m(['좌측 말소의 징조']))                              # an omen with no orb


class FractureCount(unittest.TestCase):
    def test_desecrated_mod_does_not_count(self):
        it, rng = rare(8)
        while len([r for r in it.mods if not r.desecrated]) > 3:
            sim.use(it, 'annul', rng)
        while len(it.mods) < 3:
            sim.use(it, 'exalt', rng)
        sim.use(it, 'bone_preserved', rng)                      # 3 normal + 1 desecrated
        self.assertEqual(len(it.mods), 4)
        with self.assertRaises(sim.SimError):
            sim.use(it, 'fracture', rng)


class BoneStepOmens(unittest.TestCase):
    def test_listed_omens_are_choices(self):
        from poe2coach.craft import coach

        class O:
            def __init__(self, key, keys):
                self.key, self.keys, self.uses = key, keys, []
        step = {'use': ['preserved_jawbone'], 'omen': ['omen_sinistral_necro', 'omen_dextral_necro', 'omen_liege']}
        m = coach._option_matches_step
        self.assertFalse(m(O('bone_preserved', ('bone_preserved',)), step))     # no side guarantee (review fe99953)
        self.assertTrue(m(O('bone_preserved', ('bone_preserved',)), dict(step, omen_optional=True)))
        self.assertTrue(m(O('bone_preserved', ('bone_preserved',)), {'use': ['preserved_jawbone']}))
        self.assertTrue(m(O('bone_preserved+sinistral_necromancy', ('bone_preserved', 'sinistral_necromancy')), step))
        self.assertFalse(m(O('bone_preserved+sovereign', ('bone_preserved', 'sovereign')), step))
        self.assertFalse(m(O('bone_ancient', ('bone_ancient',)), step))

    def test_weapon_and_armour_abyssal_start_with_essence(self):
        for rid, ess in (('real_bow_phys', 'ess:g_abrasion'), ('real_body', 'ess:g_enhancement')):
            r = next(x for x in R.data()['recipes'] if x['id'] == rid)
            t = next(t for t in r['tiers'] if t['tier'] == 'abyssal')
            self.assertIn(ess, t['steps'][0]['use'])
            self.assertNotIn('regal', t['steps'][0]['use'])
