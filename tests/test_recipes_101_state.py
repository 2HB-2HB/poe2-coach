"""2.6.6 (review 5695eaf): recorded recipes on the craft page - same-base copies with another item level redo the
stars, a recipe that can't work on the item never steers the advice, the repeated fill steps are told apart by the
item's marks (fractured line, used crafted slot), and a one-side must-have desecrated mod changes the reserve text."""
import os
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'app'))
os.environ.setdefault('LOCALAPPDATA', tempfile.mkdtemp(prefix='poe2coach-test-'))

from poe2coach.craft import recipes as R      # noqa: E402

STAFF = """Item Class: Quarterstaves
Rarity: Rare
Test Pole
Aegis Quarterstaff
--------
Item Level: {ilvl}
--------
{{ Prefix Modifier "Tyrannical" (Tier: 1) }}
170(155-179)% increased Physical Damage
"""


def rec(rid):
    return next(r for r in R.all_recipes() if r['id'] == rid)


def steps(rid):
    return rec(rid)['tiers'][0]['steps']


class Marks(unittest.TestCase):
    def test_ring_route_sides_of_the_fracture_and_breach(self):
        s = steps('r101_ring_chaos_spell_high')
        ops = [x['op'] for x in s]
        first_fill = ops.index('exalt_fill')
        second_fill = len(ops) - 1 - ops[::-1].index('exalt_fill')
        self.assertLess(first_fill, second_fill)

        def at(free, fr, cr, met=1, wanted=4):
            return R.route_now(s, 'Rare', 6 - free, free, met, wanted, {'fractured': fr, 'crafted': cr})
        self.assertEqual(at(2, False, False), (first_fill, None))             # before the fracture: first fill
        now, _ = at(0, False, False)
        self.assertEqual(ops[now], 'divine')                                    # full: the way to the fracture
        self.assertEqual(ops[at(0, True, False)[0]], 'breach')                  # fractured, slot unused: Breach
        self.assertEqual(at(2, True, True), (-1, 'unsure'))                     # rolling or refilling: can't tell
        self.assertEqual(at(0, True, True)[1], 'stop')
        self.assertGreater(at(0, True, True)[0], ops.index('breach'))
        # no marks given (built-in recipes): old behaviour
        self.assertEqual(R.route_now(s, 'Rare', 4, 2, 1, 4)[0], first_fill)

    def test_staff_route_without_breach(self):
        s = steps('r101_quarterstaff_critical_attack_high')
        ops = [x['op'] for x in s]
        r = R.route_now(s, 'Rare', 4, 2, 1, 4, {'fractured': False, 'crafted': False})
        self.assertEqual(ops[r[0]], 'exalt_fill')
        self.assertLess(r[0], ops.index('fracture'))
        self.assertEqual(R.route_now(s, 'Rare', 4, 2, 1, 4, {'fractured': True, 'crafted': False}), (-1, 'unsure'))

    def test_one_side_lord_reserve_text(self):
        for x in steps('r101_ring_chaos_spell_high'):
            if x['op'] == 'reserve':
                self.assertNotIn('반대쪽 1칸을 비워요', x['do'])
                self.assertIn('접두에만 붙어요', x['do'])
            if x['op'] == 'desecrate_side':
                self.assertIn('접두 쪽을 강령술 징조로', x['do'])
        # no one-side must-have desecrated mod: the generic text stays
        free = [r for r in R.all_recipes() if R.recorded(r) and not any(
            t.get('source') == 'desecrated' for t in r['r101']['targets'])]
        self.assertTrue(free)
        txt = ' '.join(x['do'] for x in free[0]['tiers'][0]['steps'] if x['op'] == 'reserve')
        self.assertNotIn('에만 붙어요', txt)


class Page(unittest.TestCase):
    def setUp(self):
        import tkinter as tk
        os.environ['LOCALAPPDATA'] = tempfile.mkdtemp()
        try:
            self.root = tk.Tk()
        except tk.TclError:
            self.skipTest('no display')
        from poe2coach.ui.app import App
        self.app = App(self.root)
        self.p = self.app.pages['제작 코치']

    def tearDown(self):
        root = getattr(self, 'root', None)
        if root is not None:
            root.destroy()

    def stars(self):
        return [v for v in self.p.recipe_pick['values'] if v.startswith('★')]

    def test_same_base_other_item_level_redoes_the_stars(self):
        p = self.p
        p.receive(STAFF.format(ilvl=82))
        hi = len(self.stars())
        crit = next(i for i, r in enumerate(p.recipe_list) if r['id'] == 'r101_quarterstaff_critical_attack_high')
        self.assertTrue(self.p.recipe_pick['values'][crit + 1].startswith('★'))
        p.recipe_pick.current(crit + 1)
        p._recipe_changed(run=False)
        p.receive(STAFF.format(ilvl=40))                    # same base, low item level
        self.assertLess(len(self.stars()), hi)
        self.assertEqual(p._recipe()['id'], 'r101_quarterstaff_critical_attack_high')   # the pick is kept
        self.assertFalse(p.recipe_pick.get().startswith('★'))
        self.assertTrue(p.recipe_blocked)
        self.assertEqual(p.recipe_now, -1)                  # browse only: no step, no reordering
        self.assertIn('blocked', p.last_plan.recipe_route)
        p.receive(STAFF.format(ilvl=82))
        self.assertEqual(len(self.stars()), hi)
        self.assertEqual(p._recipe()['id'], 'r101_quarterstaff_critical_attack_high')
        self.assertFalse(p.recipe_blocked)


if __name__ == '__main__':
    unittest.main()
