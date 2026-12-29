"""Forgemark on a fractured item + the four Bloodvials (user 2026-12-29 "코치에 경고랑 피 약병 넣어").
Facts from poe2db us/kr (Forgemarks, Bloodvial_of_*), checked 2026-12-29."""
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'app'))

from poe2coach import datastore                 # noqa: E402
from poe2coach.craft import coach, recipes as R  # noqa: E402
from poe2coach.items import reader              # noqa: E402

BOW = """Item Class: Bows
Rarity: Rare
Test Thing
Gemini Bow
--------
Item Level: 82
--------
{ Prefix Modifier "Tyrannical" (Tier: 1) }
170(155-169)% increased Physical Damage%s
{ Prefix Modifier "Glinting" (Tier: 8) }
Adds 1(1-2) to 4(3-5) Physical Damage
{ Suffix Modifier "of Skill" (Tier: 1) }
24(23-25)% increased Attack Speed
{ Suffix Modifier "of the Wind" }
+10 to Dexterity
"""
TARGETS = [coach.Target('LocalPhysicalDamagePercent', 'prefix'), coach.Target('LocalIncreasedAttackSpeed', 'suffix'),
           coach.Target('LocalPhysicalDamage', 'prefix', min_tier=1)]


def recipe(rid):
    return next(x for x in R.all_recipes() if x['id'] == rid)


def plan_for(fractured):
    return coach.plan(coach.analyze(reader.read(BOW.replace('%s', ' (fractured)' if fractured else '')), TARGETS))


class Data(unittest.TestCase):
    def test_four_vials_from_poe2db(self):
        bv = datastore.load('craft_rules.json')['bloodvial']
        self.assertEqual(bv['min_mod_level'], 65)
        self.assertEqual(bv['side'], 'suffix')
        self.assertEqual(bv['per_item'], 1)
        self.assertIsNone(bv['fractured_ok'])               # not stated on poe2db: stays unknown, no guess
        self.assertEqual(sorted(x['en'] for x in bv['items']),
                         ['Bloodvial of Eldra', 'Bloodvial of Komaki', 'Bloodvial of Rithva', 'Bloodvial of Sevira'])
        glossary = R.data()['glossary']
        for x in bv['items']:
            self.assertEqual(glossary[x['id']]['kr'], x['ko'])

    def test_slots(self):
        f = R.bloodvial_fit
        self.assertEqual(f('bloodvial_komaki', 'Bow'), 'yes')
        self.assertEqual(f('bloodvial_komaki', 'Quiver'), 'yes')
        self.assertEqual(f('bloodvial_komaki', 'Body Armour'), 'no')
        self.assertEqual(f('bloodvial_eldra', 'Body Armour'), 'yes')
        self.assertEqual(f('bloodvial_eldra', 'Belt'), 'yes')
        self.assertEqual(f('bloodvial_rithva', 'Ring'), 'yes')
        self.assertEqual(f('bloodvial_rithva', 'Amulet'), 'yes')
        self.assertEqual(f('bloodvial_sevira', 'Amulet'), 'yes')
        self.assertEqual(f('bloodvial_sevira', 'Belt'), 'unsure')     # poe2db's two lines disagree
        self.assertEqual(f('bloodvial_sevira', 'Ring'), 'unsure')
        self.assertEqual(f('bloodvial_komaki', 'Jewel'), 'no')

    def test_recipes_name_a_vial_that_fits(self):
        # real_body used Komaki (weapon / quiver only) on a body armour; now Eldra
        for rid in ('real_body', 'body_evasion_life', 'real_bow_phys', 'real_martial_weapon', 'ring_attack'):
            r = recipe(rid)
            base = {'real_body': 'Body Armour', 'body_evasion_life': 'Body Armour', 'real_bow_phys': 'Bow',
                    'real_martial_weapon': 'One Hand Sword', 'ring_attack': 'Ring'}[rid]
            for t in r['tiers']:
                for s in t['steps']:
                    for u in s.get('use', []):
                        if u.startswith('bloodvial_'):
                            self.assertEqual(R.bloodvial_fit(u, base), 'yes', (rid, u))


class StepWarnings(unittest.TestCase):
    ITEM = {'base_type': 'Bow', 'ilvl': 82, 'fractured': False}

    def test_forgemark_blocked_on_fractured(self):
        step = {'use': ['sanguine_iron'], 'do': 'x'}
        self.assertEqual(R.mark_warn(step, self.ITEM), [])
        w = R.mark_warn(step, dict(self.ITEM, fractured=True))
        self.assertEqual(w[0][0], 'block')
        self.assertIn('핏빛철', w[0][1])
        self.assertIn('분열', R.step_warn(step, None, dict(self.ITEM, fractured=True)))
        self.assertEqual(R.mark_warn(step, None), [])        # no item read: nothing said

    def test_vial_level_slot_fracture(self):
        step = {'use': ['bloodvial_komaki'], 'do': 'x'}
        self.assertEqual(R.mark_warn(step, self.ITEM), [])
        low = R.mark_warn(step, dict(self.ITEM, ilvl=60))
        self.assertTrue(any(k == 'block' and '65' in t for k, t in low))
        wrong = R.mark_warn(step, dict(self.ITEM, base_type='Body Armour'))
        self.assertTrue(any(k == 'block' and '엘드라' in t for k, t in wrong))
        frac = R.mark_warn(step, dict(self.ITEM, fractured=True))
        self.assertEqual([k for k, _ in frac], ['unsure'])  # unknown, never "can't" and never "can"
        self.assertIn('미확인', frac[0][1])

    def test_step_with_all_vials_shows_the_ones_that_fit(self):
        step = {'use': ['eternal_gold', 'bloodvial_komaki', 'bloodvial_eldra', 'bloodvial_rithva', 'bloodvial_sevira'],
                'do': 'x'}
        self.assertEqual(R.shown_vials(step['use'], 'Ring'), ['bloodvial_rithva', 'bloodvial_sevira'])
        w = R.mark_warn(step, {'base_type': 'Ring', 'ilvl': 82, 'fractured': False})
        self.assertEqual([k for k, _ in w], ['unsure'])     # Sevira on a ring: poe2db unclear
        sv = R.steps_view(recipe('eg_reforge_finish'), 'high', None, 'Ring')
        names = [u for v in sv for u in v.uses]
        self.assertIn('리트바의 피 약병', names)
        self.assertNotIn('코마키의 피 약병', names)


class Follow(unittest.TestCase):
    def test_builtin_recipe_says_the_mark_cant_be_used(self):
        from poe2coach.ui.page_craft import CraftPage
        r = recipe('bow_cold_noncrit')
        plan = plan_for(True)
        self.assertEqual(coach.follow_recipe(plan, r, 'high'), -1)
        rt = plan.recipe_route
        self.assertEqual(rt['check'], 'mark_fractured')
        self.assertIn('sanguine_iron', rt['step']['use'])
        a = coach.short(plan)
        CraftPage._route_card(plan, a, r)
        self.assertIn('제련의 징표 못 씀', a['now'])
        self.assertIn('분열', a['why'])
        plan = plan_for(False)                                # control: no fractured line, no warning
        coach.follow_recipe(plan, r, 'high')
        self.assertNotEqual((plan.recipe_route or {}).get('check'), 'mark_fractured')

    def test_recorded_route_keeps_its_step_and_warns_ahead(self):
        from poe2coach.ui.page_craft import CraftPage
        r = recipe('r101_bow_physical_attack_mid')
        plan = plan_for(True)
        now = coach.follow_recipe(plan, r, 'r101_mid')
        self.assertGreaterEqual(now, 0)
        ahead = plan.recipe_route['mark_ahead']
        self.assertGreater(ahead['step'], now)
        a = coach.short(plan)
        CraftPage._route_card(plan, a, r)
        self.assertIn('제련의 징표', a['fail'])
        plan = plan_for(False)
        coach.follow_recipe(plan, r, 'r101_mid')
        self.assertNotIn('mark_ahead', plan.recipe_route)


if __name__ == '__main__':
    unittest.main()
