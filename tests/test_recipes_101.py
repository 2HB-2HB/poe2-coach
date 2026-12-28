"""Recipes with a recorded real craft (research crafting-1.0.1, data/recipes_101.json): every one is checked
against the coach's own rules, the built-in recipes stay, and the screen says what "real craft" means."""
import copy
import json
import os
import re
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'app'))
os.environ.setdefault('LOCALAPPDATA', tempfile.mkdtemp(prefix='poe2coach-test-'))

from poe2coach import datastore                              # noqa: E402
from poe2coach.craft import moddb, recipe_check, recipes     # noqa: E402

DOC = datastore.load('recipes_101.json')
NEW = [r for r in recipes.data()['recipes'] if recipes.recorded(r)]
UNCONFIRMED = ('V01', 'V04', 'V06', 'V08', 'V12', 'T36', 'T35', 'T38')


class Recipes101(unittest.TestCase):
    def test_counts(self):
        self.assertEqual(len(NEW), DOC['count'])
        self.assertEqual(len(NEW) + len(DOC['excluded']), 65)
        old = [r['id'] for r in datastore.load('recipes.json')['recipes']]
        ids = [r['id'] for r in recipes.data()['recipes']]
        self.assertEqual(ids[:len(old)], old)                    # built-in recipes kept, in order

    def test_each_recipe_passes_the_coach_rules(self):
        for r in NEW:
            fixes, problems = recipe_check.check_and_fix(copy.deepcopy(r))
            self.assertEqual(problems, [], r['id'])
            self.assertEqual(fixes, [], r['id'])                 # already fixed when imported

    def test_every_step(self):
        for r in NEW:
            for t in r['tiers']:
                for s in t['steps']:
                    tid = s['template'].split('_')[0]
                    self.assertNotIn(tid, UNCONFIRMED, r['id'])
                    for i in s['use'] + s['omen']:
                        self.assertNotEqual(recipes.name_of(i), i, (r['id'], i))   # every item has a Korean name
                    self.assertFalse(re.search(r'(?<![A-Za-z0-9_])T\d\d', s['do'] + s.get('on_fail', '')), s['do'])
                views = recipes.steps_view(r, t['tier'], None, r['slot'])
                self.assertEqual(len(views), len(t['steps']))

    def test_steps_follow_the_original_route(self):
        # every template of the research route shows up, in order, as often as the route has it (2.6.5: a
        # template met twice lost its second steps: T04 in 19 recipes, T14 in 9)
        for r in NEW:
            got = []
            for s in r['tiers'][0]['steps']:
                if not got or got[-1] != s['template']:
                    got.append(s['template'])
            self.assertEqual(got, r['r101']['route'], r['id'])

    def test_breach_once_then_catalyst_after_the_chaos_loop(self):
        r = next(x for x in NEW if x['r101']['route'].count('T14_breach_quality') == 2)
        ops = [(s['template'][:3], s['op']) for s in r['tiers'][0]['steps']]
        self.assertEqual([o for o in ops if o[1] == 'breach'], [('T14', 'breach')])     # crafted slot used once
        i_breach, i_chaos = ops.index(('T14', 'breach')), ops.index(('T07', 'chaos_one'))
        i_cat = ops.index(('T14', 'catalyst_exalt'))
        self.assertLess(i_breach, i_chaos)
        self.assertLess(i_chaos, i_cat)
        self.assertEqual(sum(1 for o in ops if o == ('T04', 'exalt_fill')), 2)        # filled again at the end

    def test_blocked_bases_get_no_star(self):
        crit = [r['id'] for r in recipes.for_base('Staff', 'Warstaff', 'Dreaming Quarterstaff')]
        self.assertNotIn('r101_quarterstaff_critical_attack_high', crit)
        self.assertNotIn('r101_quarterstaff_lightning_attack_high', crit)
        self.assertIn('r101_quarterstaff_physical_attack_mid', crit)              # crit optional: still fits
        fire = [r['id'] for r in recipes.for_base('Staff', None, 'Paralysing Staff')]
        self.assertNotIn('r101_staff_fire_spell_low', fire)
        self.assertIn('r101_staff_all_spell_low', fire)                           # all spells roll on it
        pyro = [r['id'] for r in recipes.for_base('Staff', None, 'Pyrophyte Staff')]
        self.assertIn('r101_staff_fire_spell_low', pyro)       # not on the suggested list is not a reason
        self.assertNotIn('r101_staff_cold_spell_mirror', pyro)
        low = [r['id'] for r in recipes.for_base('Staff', 'Warstaff', 'Aegis Quarterstaff', 40)]
        self.assertFalse([i for i in low if i.startswith('r101_quarterstaff')])    # item level below the minimum
        self.assertIn('real_martial_weapon', [r['id'] for r in recipes.for_base('Staff', 'Warstaff', 'Aegis Quarterstaff', 40)])
        self.assertTrue(recipes.blocked_why(next(r for r in NEW if r['id'] == 'r101_staff_fire_spell_low'),
                                            'Paralysing Staff'))

    def test_slot_matches_a_base(self):
        for r in NEW:
            b = moddb.base(r['r101']['bases'][0])
            self.assertIn(r, recipes.for_base(b.type, b.sub_type), r['id'])

    def test_crit_quarterstaff_without_dreaming(self):
        crit = next(r for r in NEW if r['r101']['research_id'] == 'quarterstaff.critical_attack.high')
        self.assertNotIn('Dreaming Quarterstaff', crit['r101']['bases'])
        phys = next(r for r in NEW if r['r101']['research_id'] == 'quarterstaff.physical_attack.mid')
        self.assertTrue(any('Dreaming' in w for w in phys['warnings']))
        st = next(r for r in NEW if r['r101']['research_id'] == 'staff.cold_spell.mirror')
        self.assertTrue(any('Pyrophyte' in w for w in st['warnings']))

    def test_screen_says_what_it_is(self):
        for r in NEW:
            text = ' '.join(r['warnings'])
            self.assertIn('게임에서 해 본 건 아니에요', text)
            self.assertIn('시도 1번 기준', text)
            self.assertEqual(r['odds'], '미확인')
            self.assertTrue(r['evidence'], r['id'])
            self.assertTrue(recipes.price_date(r, r['tiers'][0]['tier']), r['id'])

    def test_left_out_and_dropped_have_reasons(self):
        for e in DOC['excluded'] + DOC['dropped_alternatives'] + DOC['corrections']:
            self.assertTrue(e.get('why'))
        for c in DOC['corrections']:
            self.assertTrue(c.get('source'))


if __name__ == '__main__':
    unittest.main()
