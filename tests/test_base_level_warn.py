"""Base level warning (user list 2026-12-29 #5): every wanted mod checked against the item level before crafting."""
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'app'))

from poe2coach.craft import coach, moddb, recipes as R   # noqa: E402

BOW = 'Gemini Bow'
PHYS = ('LocalPhysicalDamagePercent', 'prefix')


def levels():
    return [m.level for m in moddb.tiers(BOW)[PHYS]]


class Limits(unittest.TestCase):
    def setUp(self):
        if not moddb.tiers(BOW).get(PHYS):
            self.skipTest('no bow mod data')

    def t(self, **kw):
        return coach.Target(*PHYS, label='물리%', **kw)

    def test_top_level_ok(self):
        r = coach.level_limits(BOW, levels()[0], [self.t()])[0]
        self.assertEqual(r['state'], 'ok')
        self.assertEqual(coach.level_cap_text(r, levels()[0]), '')

    def test_capped_says_best_and_needed_levels(self):
        lv = levels()
        r = coach.level_limits(BOW, lv[2], [self.t()])[0]
        self.assertEqual((r['state'], r['best']), ('capped', 3))
        text = coach.level_cap_text(r, lv[2])
        self.assertIn('최고 3등급까지', text)
        self.assertIn(f'1등급은 아이템 레벨 {lv[0]}', text)
        self.assertIn(f'2등급은 {lv[1]}', text)

    def test_wanted_tier_reached_is_not_warned(self):
        lv = levels()
        self.assertEqual(coach.level_limits(BOW, lv[1], [self.t(min_tier=2)])[0]['state'], 'ok')

    def test_too_low_and_absent(self):
        self.assertEqual(coach.level_limits(BOW, 0, [self.t()])[0]['state'], 'none')
        r = coach.level_limits(BOW, 80, [coach.Target('NoSuchGroup', 'prefix', label='없는 옵션')])[0]
        self.assertEqual(r['state'], 'absent')
        self.assertIn('안 붙어요', coach.level_cap_text(r, 80))

    def test_desecrated_targets_skipped(self):
        self.assertEqual(coach.level_limits(BOW, 50, [coach.Target('훼손:Kurgal:x', 'prefix')]), [])


class Plan(unittest.TestCase):
    def test_plan_and_game_card_carry_the_warning(self):
        import os, tempfile
        os.environ.setdefault('LOCALAPPDATA', tempfile.mkdtemp(prefix='poe2coach-test-'))
        from poe2coach.items import reader
        lv = levels()
        if len(lv) < 3:
            self.skipTest('no tiers')
        copy = (f"Item Class: Bows\nRarity: Normal\n{BOW}\n--------\nItem Level: {lv[2]}\n--------\n")
        st = coach.analyze(reader.read(copy), [coach.Target(*PHYS, label='물리%')])
        p = coach.plan(st)
        self.assertEqual([r['state'] for r in p.level_caps], ['capped'])
        from poe2coach.ui.app import craft_card_rows
        a = {'uses': [], 'now': 'x', 'odds': '', 'ok': '', 'fail': '', 'why': '', 'left': []}
        rows = craft_card_rows(p, a)
        self.assertTrue(any(r[0].startswith('▽ 물리%: 최고 3등급까지') for r in rows))


class Recipe(unittest.TestCase):
    def test_recorded_recipe_targets_checked(self):
        r = next((x for x in R.data()['recipes'] if (x.get('r101') or {}).get('targets')), None)
        if r is None:
            self.skipTest('no recorded recipes')
        top = max(int(t.get('min_mod_level') or 0) for t in r['r101']['targets'])
        low = R.target_levels(r, top - 1)
        self.assertTrue(any(not ok for _t, need, ok in low if need == top))
        self.assertTrue(all(ok for _t, _n, ok in R.target_levels(r, top)))


if __name__ == '__main__':
    unittest.main()
