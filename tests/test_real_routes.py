"""Real crafting routes (research 2026-12-19): checks gate the route (continue or reset), real routes come first."""
import random
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'app'))


def _targets(*words):
    from poe2coach.craft import coach
    rows = coach.possible_targets('Warmonger Bow', 82)
    return [coach.Target(r['group'], r['side'], None, r['text']) for r in rows if any(w in r['text'] for w in words)]


class RealRoutes(unittest.TestCase):
    def test_every_real_recipe_has_routes_as_tiers(self):
        from poe2coach.craft import recipes as R
        real = [r for r in R.all_recipes() if R.is_real(r)]
        self.assertEqual(len([r for r in real if not R.recorded(r)]), 14)     # + recorded real crafts (2.6.4)
        for r in real:
            self.assertTrue(r['tiers'])
            for t in r['tiers']:
                self.assertTrue(R.tier_label(r, t['tier']))
                for s in t['steps']:
                    for u in s.get('use', []) + s.get('omen', []):
                        known = R.data()['essences'] if u.startswith('ess:') else R.data()['glossary']
                        self.assertIn(u[4:] if u.startswith('ess:') else u, known)

    def test_real_route_first_for_the_slot_and_picked_for_physical(self):
        from poe2coach.craft import recipes as R
        fit = R.for_base('Bow', None)
        self.assertEqual(fit[0]['id'], 'real_bow_phys')
        tg = _targets('물리 피해 (', '물리 피해 추가')
        self.assertTrue(tg)
        self.assertEqual(R.best_for_targets(fit, [t.label for t in tg])['id'], 'real_bow_phys')

    def test_route_now_gates(self):
        from poe2coach.craft import recipes as R
        steps = next(t for t in next(r for r in R.all_recipes() if r['id'] == 'real_bow_phys')['tiers']
                     if t['tier'] == 'budget')['steps']
        self.assertEqual(R.route_now(steps, 'Normal', 0, 6, 0, 2), (0, None))
        self.assertEqual(R.route_now(steps, 'Magic', 1, 1, 0, 2), (1, None))       # augment the 2nd mod
        self.assertEqual(R.route_now(steps, 'Magic', 2, 0, 0, 2), (2, False))      # check failed: reset
        self.assertEqual(R.route_now(steps, 'Magic', 2, 0, 1, 2), (3, True))       # check passed: essence
        self.assertEqual(R.route_now(steps, 'Rare', 3, 3, 1, 2)[0], 4)             # fill with exalts
        self.assertEqual(R.route_now(steps, 'Rare', 6, 0, 1, 2), (4, 'stop'))      # full, not done: stop point
        self.assertEqual(R.route_now(steps, 'Rare', 6, 0, 2, 2)[0], 5)             # done: finishing

    def test_warnings(self):
        from poe2coach.craft import recipes as R
        self.assertIn('thruds_might', R.roll_runes())
        self.assertNotIn('cadigans_epiphany', R.roll_runes())
        self.assertIn('되돌릴 수 없음', R.step_warn({'use': ['vaal']}))
        self.assertIn('박지 마세요', R.step_warn({'use': ['thruds_might']}, 0))
        self.assertIn('빈칸이 있을 때', R.step_warn({'use': ['thruds_might']}, 2))

    def test_failed_check_tells_reset_on_the_card(self):
        from poe2coach.craft import coach, recipes as R, sim
        from poe2coach.items import reader
        from poe2coach.ui.page_craft import CraftPage
        tg = _targets('물리 피해 (', '물리 피해 추가')
        r = next(x for x in R.all_recipes() if x['id'] == 'real_bow_phys')
        for seed in range(200):                      # a magic bow with 2 mods and none of them wanted
            it = sim.SimItem('Warmonger Bow', 82)
            rng = random.Random(seed)
            sim.use(it, 'transmute', rng)
            sim.use(it, 'augment', rng)
            plan = coach.plan(coach.analyze(reader.read(sim.to_text(it)), tg))
            if len(plan.state.slots) >= 2 and not plan.state.met():
                break
        self.assertEqual(coach.follow_recipe(plan, r, 'budget'), 2)
        a = coach.short(plan)
        CraftPage._route_card(plan, a, r)
        self.assertTrue(a.get('reset'))
        self.assertEqual(a['uses'], [])
        self.assertIn('베이스', a['fail'])


if __name__ == '__main__':
    unittest.main()
