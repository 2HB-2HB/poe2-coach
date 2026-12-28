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

        def at(free, n=None, fr=False, ok=True, br=False, full=False, met=1, wanted=4):
            m = {'fracturable': 6 - free if n is None else n, 'fractured': fr, 'fracture_ok': ok, 'breach': br,
                 'crafted_full': full}
            return R.route_now(s, 'Rare', 6 - free, free, met, wanted, m)
        self.assertEqual(at(3), (first_fill, None))                            # 3 lines: fill
        self.assertEqual(ops[at(2)[0]], 'divine')                               # 4 lines the orb can hit: stop
        self.assertEqual(ops[at(1)[0]], 'divine')                               # 5: no more exalts either
        self.assertEqual(at(2, n=3), (first_fill, None))                        # one is desecrated: 3 count
        self.assertEqual(ops[at(0, fr=True)[0]], 'breach')                      # fractured, slot unused: Breach
        self.assertEqual(at(0, fr=True, ok=False), (-1, 'fracture_miss'))       # orb locked an unwanted line
        self.assertEqual(at(0, fr=True, full=True), (-1, 'crafted_full'))       # another crafted line holds it
        m = {'fracturable': 4, 'core_fracturable': 0, 'fractured': False}
        self.assertEqual(R.route_now(s, 'Rare', 4, 2, 0, 4, m), (-1, 'no_core'))
        m['core_fracturable'] = 1
        self.assertEqual(ops[R.route_now(s, 'Rare', 4, 2, 1, 4, m)[0]], 'divine')
        base = {'fractured': True, 'fracture_ok': True, 'breach': False, 'crafted_full': False}
        for bp in ('need_prefix', 'stuck', 'protect', 'risk'):
            self.assertEqual(R.route_now(s, 'Rare', 4, 2, 1, 4, dict(base, breach_prefix=bp)), (-1, 'breach_' + bp))
        self.assertEqual(ops[R.route_now(s, 'Rare', 4, 2, 1, 4, dict(base, breach_prefix='safe'))[0]], 'breach')
        self.assertEqual(at(2, fr=True, br=True), (-1, 'unsure'))               # rolling or refilling: can't tell
        self.assertEqual(at(0, fr=True, br=True)[1], 'stop')
        self.assertGreater(at(0, fr=True, br=True)[0], ops.index('breach'))
        # no marks given (built-in recipes): old behaviour
        self.assertEqual(R.route_now(s, 'Rare', 4, 2, 1, 4)[0], first_fill)

    def test_staff_route_without_breach(self):
        s = steps('r101_quarterstaff_critical_attack_high')
        ops = [x['op'] for x in s]
        m = {'fracturable': 3, 'fractured': False}
        r = R.route_now(s, 'Rare', 3, 3, 1, 4, m)
        self.assertEqual(ops[r[0]], 'exalt_fill')
        self.assertLess(r[0], ops.index('fracture'))
        m = {'fracturable': 3, 'fractured': True, 'fracture_ok': True}
        self.assertEqual(R.route_now(s, 'Rare', 4, 2, 1, 4, m), (-1, 'unsure'))

    def test_marks_from_real_copies(self):
        from poe2coach.craft import coach
        from poe2coach.items import reader
        head = ('Item Class: Rings\nRarity: Rare\nTest Finger\nPearl Ring\n--------\nItem Level: 82\n--------\n'
                '10% increased Cast Speed (implicit)\n--------\n')
        chaos = '{ Prefix Modifier "Vile" (Tier: 1) }\n37(35-40)% increased Chaos Damage'
        cold = '{ Prefix Modifier "Crystalline" (Tier: 1) }\n39(35-40)% increased Cold Damage'
        cast = '{ Suffix Modifier "of Legerdemain" (Tier: 1) }\n20(19-20)% increased Cast Speed'
        fire = '{ Suffix Modifier "of Magma" (Tier: 2) }\n+40(36-40)% to Fire Resistance'
        spell = ('{ Desecrated Prefix Modifier "Kurgal" (Tier: 1) }\n'
                 '18(15-25)% increased Spell Damage while on Full Energy Shield')
        breach = '{ Fractured Crafted Prefix Modifier "Breachlord\'s" }\n+20% to Maximum Quality'
        tg = [coach.Target('IncreasedChaosDamage', 'prefix'), coach.Target('IncreasedCastSpeed', 'suffix'),
              coach.Target('FireResistance', 'suffix'),
              coach.Target('훼손:Kurgal:IncreasedSpellDamageOnFullEnergyShield', 'prefix')]

        def marks(*lines):
            return R.route_marks(coach.analyze(reader.read(head + '\n'.join(lines) + '\n'), tg))
        m = marks(chaos, cold, cast, fire)
        self.assertEqual((m['fracturable'], m['fractured']), (4, False))
        self.assertEqual(marks(chaos, spell, cast, fire)['fracturable'], 3)    # desecrated not counted
        m = marks(chaos.replace('{ Prefix', '{ Fractured Prefix'), cold, cast, fire)
        self.assertTrue(m['fractured'] and m['fracture_ok'])
        m = marks(chaos, cold.replace('{ Prefix', '{ Fractured Prefix'), cast, fire)
        self.assertTrue(m['fractured'])
        self.assertFalse(m['fracture_ok'])                                     # the unwanted line got locked
        m = marks(chaos.replace('{ Prefix', '{ Fractured Prefix'), breach, cast, fire)
        self.assertTrue(m['breach'] and m['fractured'] and m['fracture_ok'])   # Breach line is not the orb's
        self.assertEqual(marks(cold, cold.replace('Crystalline', 'Frosted'), cast.replace('Cast', 'Cast'),
                               fire)['core_fracturable'], 2)
        nothing = '{ Suffix Modifier "of the Polar Bear" (Tier: 3) }\n+31(31-35)% to Cold Resistance'
        m = marks(cold, nothing, nothing.replace('Polar Bear', 'Yeti'), nothing.replace('Polar Bear', 'Walrus'))
        self.assertEqual((m['fracturable'], m['core_fracturable']), (4, 0))    # 4 lines, nothing worth locking
        fchaos = chaos.replace('{ Prefix', '{ Fractured Prefix')
        m = marks(fchaos, cast, fire, nothing)                                 # 1P (fractured) 3S
        self.assertEqual(m['breach_prefix'], 'need_prefix')
        m = marks(fchaos, cold, cast, fire)                                    # 2P: only an unwanted prefix
        self.assertEqual(m['breach_prefix'], 'safe')
        rar = '{ Prefix Modifier "Hoarder\'s" (Tier: 1) }\n18(16-19)% increased Rarity of Items found'
        tg.append(coach.Target('ItemFoundRarityIncreasePrefix', 'prefix', optional=True))
        self.assertEqual(marks(fchaos, rar, cast, fire)['breach_prefix'], 'protect')
        self.assertEqual(marks(fchaos, rar, cold, cast, fire)['breach_prefix'], 'risk')    # mixed 3P (review)
        tg.pop()
        self.assertEqual(marks(fchaos, spell, cold, cast, fire)['breach_prefix'], 'risk')  # must-have Kurgal P
        odd = '{ Prefix Modifier "Strange" (Tier: 1) }\n+7 to Nonsense That Matches No Mod'
        st = coach.analyze(reader.read(head + '\n'.join([fchaos, odd, cast, fire]) + '\n'), tg)
        self.assertTrue(any(x.side == 'prefix' and x.mod is None for x in st.slots))   # side known, mod unknown
        self.assertEqual(R.route_marks(st)['breach_prefix'], 'protect')       # unknown line is never 'to lose'
        self.assertEqual(marks(fchaos, odd, cold, cast, fire)['breach_prefix'], 'risk')
        hidden = '{ Desecrated Prefix Modifier }\nUnrevealed Desecrated Prefix'
        self.assertEqual(marks(fchaos, hidden, cold, cast, fire)['breach_prefix'], 'risk')  # unknown = kept
        m = marks(chaos.replace('{ Prefix', '{ Fractured Prefix'), breach.replace('Fractured Crafted', 'Crafted'),
                  cast, fire)
        self.assertFalse(m['breach'])                                          # Breach line is fractured AND crafted
        m = marks(chaos.replace('{ Prefix', '{ Fractured Prefix'), cast.replace('{ Suffix', '{ Crafted Suffix'), fire)
        self.assertFalse(m['breach'])
        self.assertTrue(m['crafted_full'])                                     # another crafted line: no Breach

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


    def test_top_card_follows_the_recorded_step(self):
        from poe2coach.craft import coach
        from poe2coach.ui.page_craft import CraftPage
        p = self.p
        p.receive(RING)
        r = next(x for x in R.all_recipes() if x['id'] == 'r101_ring_chaos_spell_high')
        p.recipe_pick.current(p.recipe_list.index(r) + 1)
        p._recipe_changed(run=False)
        tg = [coach.Target('IncreasedChaosDamage', 'prefix'), coach.Target('IncreasedCastSpeed', 'suffix'),
              coach.Target('FireResistance', 'suffix'),
              coach.Target('훼손:Kurgal:IncreasedSpellDamageOnFullEnergyShield', 'prefix')]
        plan = coach.plan(coach.analyze(p.item, tg))
        coach.follow_recipe(plan, r, p._tier())
        self.assertEqual(plan.recipe_route['step']['op'], 'divine')        # 4 lines: stop filling
        a = coach.short(plan)
        CraftPage._route_card(plan, a, r)
        self.assertIn('제작법', a['now'])
        self.assertNotIn('훼손', a['now'])                                  # not the coach's loose bone pick
        plan.recipe_route = {'now': -1, 'check': 'fracture_miss'}
        a = coach.short(plan)
        CraftPage._route_card(plan, a, r)
        self.assertIn('끝', a['now'])

    def test_reveal_first_wins_over_the_recipe(self):
        from poe2coach.craft import coach
        from poe2coach.ui.page_craft import CraftPage
        r = next(x for x in R.all_recipes() if x['id'] == 'r101_ring_chaos_spell_high')
        tg = [coach.Target('IncreasedChaosDamage', 'prefix'), coach.Target('IncreasedCastSpeed', 'suffix'),
              coach.Target('훼손:Kurgal:IncreasedSpellDamageOnFullEnergyShield', 'prefix')]
        fr = RING.replace('{ Prefix Modifier "Vile"', '{ Fractured Prefix Modifier "Vile"')
        hidden = fr + '{ Desecrated Suffix Modifier }\nUnrevealed Desecrated Suffix\n'
        from poe2coach.items import reader
        for text, reveal in ((hidden, True), (fr, False)):
            plan = coach.plan(coach.analyze(reader.read(text), tg))
            now = coach.follow_recipe(plan, r, r['tiers'][0]['tier'])
            a = coach.short(plan)
            CraftPage._route_card(plan, a, r)
            if reveal:
                self.assertEqual(now, -1)
                self.assertEqual(plan.recipe_route['check'], 'reveal')
                self.assertIn('공개', a['now'])                                # the coach's reveal card, untouched
            else:
                self.assertNotEqual(plan.recipe_route.get('check'), 'reveal')   # control: route followed again
        # a line whose side the copy didn't give: no recipe step, ask for an advanced copy
        st = coach.analyze(reader.read(fr), tg)
        st.slots.append(coach.Slot(None, None, '+7 to something'))
        plan = coach.plan(st)
        self.assertEqual(coach.follow_recipe(plan, r, r['tiers'][0]['tier']), -1)
        self.assertEqual(plan.recipe_route['check'], 'unknown_side')
        a = coach.short(plan)
        CraftPage._route_card(plan, a, r)
        self.assertIn('고급 복사', a['now'])


RING = ('Item Class: Rings\nRarity: Rare\nTest Finger\nPearl Ring\n--------\nItem Level: 82\n--------\n'
        '10% increased Cast Speed (implicit)\n--------\n'
        '{ Prefix Modifier "Vile" (Tier: 1) }\n37(35-40)% increased Chaos Damage\n'
        '{ Prefix Modifier "Crystalline" (Tier: 1) }\n39(35-40)% increased Cold Damage\n'
        '{ Suffix Modifier "of Legerdemain" (Tier: 1) }\n20(19-20)% increased Cast Speed\n'
        '{ Suffix Modifier "of Magma" (Tier: 2) }\n+40(36-40)% to Fire Resistance\n')


if __name__ == '__main__':
    unittest.main()
