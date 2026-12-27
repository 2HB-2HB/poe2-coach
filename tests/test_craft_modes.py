"""Craft coach: the real item and the practice (sim) item keep their own targets and advice (review 59c0ac0)."""
import json
import os
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'app'))
sys.path.insert(0, str(Path(__file__).resolve().parent))

from test_value_mods import BOOTS  # noqa: E402

ODD = ('Item Class: Boots\nRarity: Rare\nOdd Thing\nNo Such Sabatons\n--------\nItem Level: 82\n--------\n'
       '+10 to maximum Life\n')


class CraftModes(unittest.TestCase):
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

    def test_practice_targets_never_change_the_real_ones(self):
        from poe2coach.ui import page_craft
        p = self.p
        p.receive(BOOTS)
        base = p.item.base
        keys = [(r['group'], r['side']) for r in p.rows]
        a, b = keys[0], keys[1]
        p.chosen = {a: None}
        p.save_targets()
        p.advise()
        self.assertEqual(p.last_kind, 'real')

        p.set_mode('sim')
        w = p._sim
        w.new_item(base)
        self.assertEqual(p.item_kind, 'sim')
        self.assertEqual(set(p.chosen), {a})               # starts from a copy of the real targets
        p.clear_targets()
        p.chosen = {b: None}
        p.save_targets()
        self.assertEqual(p.last_kind, 'sim')
        w.act('transmute')
        undo = len(w.undo)

        real = json.loads(page_craft._targets_file('real').read_text(encoding='utf-8'))
        self.assertEqual([tuple(t[:2]) for t in real[base]['targets']], [a])

        # a real copy (F10 path) while practising goes back to the real item and its own targets
        p.receive(BOOTS)
        self.assertEqual(p.mode, 'real')
        self.assertEqual(p.item_kind, 'real')
        self.assertEqual(set(p.chosen), {a})
        self.assertEqual(p.last_kind, 'real')
        self.assertIsNotNone(w.item)                        # practice item and undo kept
        self.assertEqual(len(w.undo), undo)

        p.set_mode('sim')
        self.assertEqual(set(p.chosen), {b})
        self.assertEqual(p.last_kind, 'sim')

    def test_unsupported_base_gives_no_new_advice(self):
        p = self.p
        p.receive(BOOTS)
        p.chosen = {(p.rows[0]['group'], p.rows[0]['side']): None}
        p.advise()
        before, chosen = p.item, dict(p.chosen)
        p.receive(ODD)
        self.assertIs(p.item, before)                      # last good item and its targets stay
        self.assertEqual(p.chosen, chosen)
        self.assertTrue(p.last_error)
        self.assertIn('Stacked Sabatons', p.real_text)
        p.receive(BOOTS)
        self.assertIsNone(p.last_error)

    def test_one_click_checks_and_second_click_unchecks_same_row(self):
        p = self.p
        self.app.show('제작 코치')
        self.root.geometry('1300x900+0+0')
        p.receive(BOOTS)
        p.chosen = {}
        p.fill_targets()
        p.tabs.select(0)
        self.root.update()
        row = p.tv.get_children()[2]
        x, y, _w, h = p.tv.bbox(row)

        class E:
            pass
        e = E()
        e.x, e.y = x + 5, y + h // 2
        p._click_target(e)
        self.assertEqual(len(p.chosen), 1)
        self.assertEqual(p.tv.get_children()[2], row)       # rows do not move on a click
        p._click_target(e)
        self.assertEqual(p.chosen, {})

    def test_sim_card_button_uses_the_coach_step(self):
        p = self.p
        p.set_mode('sim')
        w = p._sim
        w.new_item('Recurve Bow')
        p.chosen = {(r['group'], r['side']): None for r in p.rows[:3]}
        p.save_targets()
        p.advise()
        self.assertTrue(p.c_sim_btn.winfo_manager())
        self.assertFalse(p.c_real_btn.winfo_manager())
        before = w.item.rarity
        p._sim_use_now()
        self.assertNotEqual(w.item.rarity, before)

    def test_three_row_base_picker(self):
        p = self.p
        p.set_mode('sim')
        w = p._sim
        w.picker.pick_group('양손 무기')
        w.picker.pick_kind('Bow')
        name = w.picker.tree['양손 무기']['Bow'][0]
        w.picker.pick_base(name)
        self.assertEqual(w.picked_base(), name)
        w.new_item()
        self.assertEqual(w.item.base, name)
        self.assertFalse(w.pick_box.winfo_manager())          # folds so the orbs are in view
        w.picker.search('활')
        self.assertTrue(w.picker._search('활'))

    def test_jewellery_has_own_buttons_and_preview_follows(self):
        """User 2026-12-28: no amulet/ring in the group row; 장갑 lit while an amulet was pictured."""
        w = self.p
        w.set_mode('sim')
        pk = w._sim.picker
        for g in ('목걸이', '반지', '허리띠'):
            self.assertIn(g, pk.tree)
            pk.pick_group(g)
            self.assertEqual(pk.base, pk.tree[g][pk.kind][0])          # preview = first base of the group
            self.assertEqual(w._sim.picked_base(), pk.base)
        self.assertNotIn('장신구', pk.tree)
        pk.pick_group('장갑')
        from poe2coach.craft import moddb
        self.assertEqual(moddb.base(w._sim.picked_base()).type, 'Gloves')


class Card(unittest.TestCase):
    def test_ranges_added_to_rolled_numbers(self):
        from poe2coach.ui.item_view import with_ranges

        class D:
            lines = ('Adds (10-15) to (18-26) Physical Damage',)
        self.assertEqual(with_ranges('물리 피해 11~23 추가', 'Adds 11 to 23 Physical Damage', D()),
                         '물리 피해 11(10-15)~23(18-26) 추가')
        self.assertEqual(with_ranges('엉뚱한 줄', 'Adds 11 to 23 Physical Damage', D()), '엉뚱한 줄')


class WeaponDps(unittest.TestCase):
    def test_practice_weapon_dps_from_base_and_local_mods(self):
        from poe2coach.items import reader
        from poe2coach.craft import weapon_dps as W
        it = reader.read('Item Class: Bows\nRarity: Magic\nRecurve Bow of Speed\n--------\nItem Level: 82\n--------\n'
                         '80% increased Physical Damage\n12% increased Attack Speed\n')
        d = W.weapon_dps(it)
        self.assertFalse(d.from_game)
        self.assertAlmostEqual(d.aps, 1.23)
        self.assertAlmostEqual(d.phys, (27 + 56) / 2 * 1.23, places=2)     # base 15-31, x1.8

    def test_quality_multiplies_separately_like_pob2(self):
        # PoB2 Item.lua: round(base * (1 + inc/100) * (1 + quality/100)) per end
        from poe2coach.items import reader
        from poe2coach.craft import weapon_dps as W
        it = reader.read('Item Class: Bows\nRarity: Magic\nWarmonger Bow\n--------\nQuality: +20%\n--------\n'
                         'Item Level: 82\n--------\n100% increased Physical Damage\n')
        d = W.weapon_dps(it)
        self.assertFalse(d.from_game)
        self.assertEqual(d.hits[0][1:], (134, 202))
        self.assertAlmostEqual(d.phys, 201.6, places=2)

    def test_copy_uses_game_numbers(self):
        from poe2coach.items import reader
        from poe2coach.craft import weapon_dps as W
        it = reader.read('Item Class: Bows\nRarity: Magic\nRecurve Bow\n--------\nPhysical Damage: 41-77\n'
                         'Elemental Damage: 10-20\nAttacks per Second: 1.10\n--------\nItem Level: 82\n')
        d = W.weapon_dps(it)
        self.assertTrue(d.from_game)
        self.assertAlmostEqual(d.total, (59 + 15) * 1.1, places=2)

    def test_not_a_weapon(self):
        from poe2coach.items import reader
        from poe2coach.craft import weapon_dps as W
        self.assertIsNone(W.weapon_dps(reader.read(BOOTS)))


if __name__ == '__main__':
    unittest.main()


class RecipeRoute(unittest.TestCase):
    def setUp(self):
        from poe2coach.craft import coach
        rows = coach.possible_targets('Warmonger Bow', 82)
        self.tg = [coach.Target(r['group'], r['side'], None, r['text']) for r in rows
                   if any(k in r['text'] for k in ('물리 피해 (170', '냉기 피해 (72', '투사체 스킬 레벨'))]

    def test_bone_step_followed_and_simulated(self):
        import random
        from poe2coach.craft import coach, moddb, recipes as R, sim
        from poe2coach.items import reader
        r = R.best_for_targets(R.for_base('Bow', None), [t.label for t in self.tg])
        self.assertEqual(r['id'], 'bow_cold_noncrit')
        it = sim.SimItem('Warmonger Bow', 82)
        rng = random.Random(5)
        sim.use(it, 'perfect_transmute', rng)
        ess = [(e, m) for e, m in moddb.essences_for(moddb.base('Warmonger Bow')) if e['name'] == 'Greater Essence of Ice']
        sim.use(it, 'essence', rng, ess[0])
        plan = coach.plan(coach.analyze(reader.read(sim.to_text(it)), self.tg))
        self.assertEqual(coach.follow_recipe(plan, r, 'mid'), 2)
        self.assertTrue(plan.options[0].key.startswith('bone_preserved+sinistral_necromancy'))
        sim.use(it, 'bone_preserved', rng, omens=['sinistral_necromancy'])
        des = [x for x in it.mods if x.desecrated]
        self.assertEqual(len(des), 1)
        self.assertEqual(des[0].side, 'prefix')
        self.assertTrue(reader.read(sim.to_text(it)).mods)

    def test_clearing_is_valued_by_the_next_add(self):
        from poe2coach.craft import coach
        from poe2coach.items import reader
        from poe2coach.craft import sim
        st = coach.analyze(reader.read(sim.to_text(sim.SimItem('Warmonger Bow', 82))), self.tg)
        p = coach.next_add_chance(st, 'prefix')
        self.assertTrue(0 < p < 0.5)
        rows = coach.route_table(st)
        self.assertEqual(len(rows), len(self.tg))
        self.assertTrue(all(v is None or 0 <= v <= 1 for r in rows for v in r['p'].values()))
