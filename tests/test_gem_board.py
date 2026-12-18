"""Game-like gem board: PoB2 support rules, socket edits, Korean names; craft card and recipe agree."""
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'app'))

from poe2coach import datastore  # noqa: E402
from poe2coach.build import gem_fit, pob_code  # noqa: E402

BUILD = Path('/mnt/project-files/builds/djzark-deadeye-98/build.xml')


class GemFit(unittest.TestCase):
    def test_support_rules(self):
        self.assertFalse(gem_fit.can_support('SupportAbidingHexPlayer', 'IceShotPlayer'))   # curse-only support
        fits = {g['name'] for g in gem_fit.supports_for('IceShotPlayer')}
        self.assertIn('Fork', fits)
        self.assertNotIn('Abiding Hex', fits)
        self.assertIsNone(gem_fit.can_support('NoSuchSupport', 'IceShotPlayer'))         # unknown: not hidden

    def test_postfix_expressions(self):
        self.assertTrue(gem_fit._match(['Attack', 'Bow', 'AND'], {'Attack', 'Bow'}))
        self.assertFalse(gem_fit._match(['Attack', 'Bow', 'AND'], {'Attack'}))
        self.assertTrue(gem_fit._match(['Spell', 'NOT'], {'Attack'}))

    def test_korean_names_for_new_gems(self):
        self.assertEqual(datastore.ko_name('Abundant Remnants I'), '풍부한 잔류물 I')

    @unittest.skipUnless(BUILD.is_file(), 'sample build not here')
    def test_remove_and_add_support(self):
        xml = BUILD.read_bytes()
        s = pob_code.summary(xml)
        g = next(g for g in s.groups if g.index == s.main_group)
        n = len(g.gems)
        sup = next(x for x in g.gems if x.support)
        less = pob_code.remove_gem(xml, g.index, sup.index)
        g2 = next(x for x in pob_code.summary(less).groups if x.index == g.index)
        self.assertEqual(len(g2.gems), n - 1)
        self.assertNotIn(sup.name, [x.name for x in g2.gems])
        gem = gem_fit.gem_data(sup.gem_id, sup.name)
        back = pob_code.with_gem(less, g.index, None, gem, 20)
        g3 = next(x for x in pob_code.summary(back).groups if x.index == g.index)
        self.assertIn(sup.name, [x.name for x in g3.gems])


class CraftOneAnswer(unittest.TestCase):
    def test_card_and_recipe_step_agree(self):
        from poe2coach.craft import coach, recipes as R
        from poe2coach.items import reader
        item = reader.read('Item Class: Bows\nRarity: Normal\nDualstring Bow\n--------\nItem Level: 85\n')
        targets = coach.preset_targets('Dualstring Bow', ('phys', 'aspd'))
        plan = coach.plan(coach.analyze(item, targets))
        recipe = R.for_base('Bow')[0]
        tier = recipe['tiers'][0]['tier']
        now = coach.follow_recipe(plan, recipe, tier)
        steps = next(t for t in recipe['tiers'] if t['tier'] == tier)['steps']
        if now >= 0:
            self.assertTrue(coach._option_matches_step(plan.best, steps[now]))


if __name__ == '__main__':
    unittest.main()
