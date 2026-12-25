"""Atziri's Temple planner: room data, placement rules, tiers from neighbours, generator power, suggestions."""
import os
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'app'))

from poe2coach import temple as T    # noqa: E402


def path_up(g, cells):
    for c in cells:
        g.place(c, 'Path')


class Data(unittest.TestCase):
    def test_rooms_and_icons(self):
        ty = T.types()
        self.assertEqual(T.kr('Smithy'), '대장간')
        self.assertEqual(T.room_name('Smithy', 3), '황금 대장간')
        self.assertEqual(T.find_type('청동세공실'), 'Smithy')
        self.assertEqual(T.find_type('Royal Access Chamber'), 'Royal Access Chamber')
        self.assertIsNone(T.find_type('없는 방'))
        for t, e in ty.items():
            if e['icon']:
                self.assertTrue((ROOT / 'app' / 'poe2coach' / 'data' / 'temple' / 'icons' / e['icon']).exists(), t)
            for tier in e['tiers'].values():
                for line in tier['effects']:
                    self.assertNotRegex(line, r'^map |Upgraded by|\[\d+\]', t)     # no raw stat ids left
        cards = T.card_types()
        self.assertIn('Path', cards)
        self.assertNotIn('Entrance', cards)
        self.assertLess(cards.index('Smithy'), cards.index('Currency Vault'))      # rooms before restricted


class Rules(unittest.TestCase):
    def setUp(self):
        self.g = T.Grid(entrance=(8, 4), atziri=(0, 4))

    def test_path_must_join_the_network(self):
        self.assertTrue(T.can_place(self.g, (7, 4), 'Path')[0])
        self.assertFalse(T.can_place(self.g, (5, 4), 'Path')[0])
        self.g.place((7, 4), 'Smithy')
        # a room does not carry the path on
        self.assertFalse(T.can_place(self.g, (6, 4), 'Path')[0])

    def test_rooms_next_to_path_or_partner(self):
        path_up(self.g, [(7, 4), (6, 4)])
        self.assertTrue(T.can_place(self.g, (6, 3), 'Smithy')[0])
        self.g.place((6, 3), 'Smithy')
        self.assertTrue(T.can_place(self.g, (5, 3), 'Golem Works')[0])        # partner (upgrades the smithy)
        self.assertFalse(T.can_place(self.g, (5, 3), 'Garrison')[0])          # not a partner, no path
        self.assertFalse(T.can_place(self.g, self.g.atziri, 'Path')[0])

    def test_only_one_armoury_per_garrison(self):
        path_up(self.g, [(7, 4), (6, 4), (5, 4)])
        self.g.place((6, 3), 'Garrison')
        self.g.place((7, 3), 'Armoury')
        ok, why = T.can_place(self.g, (5, 3), 'Armoury')
        self.assertFalse(ok)
        self.assertIn('하나만', why)


class Tiers(unittest.TestCase):
    def setUp(self):
        self.g = T.Grid(entrance=(8, 4), atziri=(0, 4))
        path_up(self.g, [(7, 4), (6, 4), (5, 4), (4, 4)])

    def test_commander_counts_garrisons(self):
        g = self.g
        g.place((5, 3), 'Commander')
        g.place((6, 3), 'Garrison')
        self.assertEqual(T.evaluate(g)[(5, 3)]['tier'], 1)
        g.place((4, 3), 'Garrison')
        self.assertEqual(T.evaluate(g)[(5, 3)]['tier'], 2)
        g.place((5, 2), 'Garrison')
        ev = T.evaluate(g)
        self.assertEqual(ev[(5, 3)]['tier'], 3)
        self.assertEqual(ev[(6, 3)]['tier'], 2)                     # garrison raised by the commander

    def test_power_and_cap(self):
        g = self.g
        g.place((6, 3), 'Smithy')
        g.place((5, 3), 'Golem Works')
        ev = T.evaluate(g)
        self.assertFalse(ev[(6, 3)]['powered'])
        self.assertEqual(ev[(6, 3)]['tier'], 1)                     # unpowered golem works gives nothing
        g.place((6, 5), 'Generator')
        g.place((4, 5), 'Generator')
        ev = T.evaluate(g)
        self.assertTrue(ev[(6, 3)]['powered'])
        self.assertTrue(ev[(5, 3)]['powered'])
        self.assertEqual(ev[(6, 3)]['tier'], 3)                     # golem works +1, power +1
        g.cells[(6, 3)]['tier'] = 4                                  # set by hand, cap 3
        self.assertEqual(T.evaluate(g)[(6, 3)]['tier'], 3)
        g.max_tier = 4
        self.assertEqual(T.evaluate(g)[(6, 3)]['tier'], 4)

    def test_generator_range_grows_with_tier(self):
        g = self.g
        g.place((7, 5), 'Generator')
        g.place((3, 4), 'Path')
        g.place((2, 4), 'Path')
        g.place((2, 3), 'Synthflesh Lab')                            # distance 1+5+2... = 7 from the generator
        self.assertFalse(T.evaluate(g)[(2, 3)]['powered'])
        g.place((2, 5), 'Generator')
        self.assertTrue(T.evaluate(g)[(2, 3)]['powered'])

    def test_garrison_needs_both_kinds_for_t3(self):
        g = self.g
        g.place((5, 3), 'Garrison')
        g.place((5, 2), 'Commander')
        g.place((4, 3), 'Commander')
        self.assertEqual(T.evaluate(g)[(5, 3)]['tier'], 2)          # two commanders: still T2
        g.remove((4, 3))
        g.place((4, 3), 'Armoury')
        self.assertEqual(T.evaluate(g)[(5, 3)]['tier'], 3)          # commander + armoury

    def test_power_runs_through_rooms_not_past_users(self):
        g = self.g
        g.place((7, 5), 'Generator')
        g.place((6, 5), 'Synthflesh Lab')                            # takes power, does not pass it
        ev = T.evaluate(g)
        self.assertTrue(ev[(6, 5)]['powered'])
        g.place((5, 5), 'Flesh Surgeon')
        g.place((5, 6), 'Smithy')                                    # only reachable through the lab: no power
        ev = T.evaluate(g)
        self.assertFalse(ev[(5, 6)]['powered'])
        self.assertEqual(ev[(5, 5)]['tier'], 3)                      # lab is T2 (surgeon) -> surgeon T3

    def test_generator_tier_by_kinds(self):
        g = self.g
        g.place((5, 3), 'Generator')
        g.place((5, 2), 'Thaumaturge')
        g.place((4, 3), 'Thaumaturge')
        self.assertEqual(T.evaluate(g)[(5, 3)]['tier'], 2)
        g.remove((4, 3))
        g.place((4, 3), 'Sacrificial Chamber')
        self.assertEqual(T.evaluate(g)[(5, 3)]['tier'], 3)

    def test_alchemy_two_thaumaturges(self):
        g = self.g
        g.place((5, 3), 'Alchemy Lab')
        g.place((5, 2), 'Thaumaturge')
        g.place((4, 3), 'Thaumaturge')
        self.assertEqual(T.evaluate(g)[(5, 3)]['tier'], 3)


class Suggest(unittest.TestCase):
    def test_atziri_goal_walks_the_path(self):
        g = T.Grid()            # game spots: entrance below (8, 4), Atziri above (0, 4), both outside the grid
        self.assertEqual((g.entrance, g.atziri), ((9, 4), (-1, 4)))
        self.assertEqual(T.route_steps(g), 9)
        recs = T.recommend(g, ['Path', 'Garrison'], 'atziri')
        self.assertEqual(recs[0]['card'], 'Path')
        self.assertEqual(recs[0]['cell'], (8, 4))
        self.assertTrue(any('앗지리까지' in n for n in recs[0]['notes']))

    def test_suggestions_are_legal_and_explained(self):
        g = T.Grid(entrance=(8, 4), atziri=(0, 4))
        path_up(g, [(7, 4), (6, 4), (5, 4)])
        g.place((6, 3), 'Smithy')
        g.place((5, 5), 'Generator')
        for goal in T.GOALS:
            recs = T.recommend(g, ['Path', 'Golem Works', 'Garrison', 'Alchemy Lab', 'Thaumaturge', 'Smithy'], goal)
            self.assertTrue(recs, goal)
            for r in recs:
                self.assertTrue(T.can_place(g, r['cell'], r['card'])[0])
                self.assertTrue(r['notes'])
        recs = T.recommend(g, ['Smithy', 'Thaumaturge'], 'infuser')
        self.assertEqual(recs[0]['card'], 'Smithy')

    def test_unsure_cells_skipped_before_each_cards_pick(self):
        g = T.Grid()
        path_up(g, [(8, 4), (7, 4), (6, 4)])
        best = [r['cell'] for r in T.recommend(g, ['Path'], 'atziri', per_card=2)]
        self.assertEqual(len(best), 2)
        recs = T.recommend(g, ['Path'], 'atziri', per_card=2, skip=best)
        self.assertTrue(recs)
        self.assertFalse(set(best) & {r['cell'] for r in recs})

    def test_save_roundtrip(self):
        old = os.environ.get('LOCALAPPDATA')
        os.environ['LOCALAPPDATA'] = tempfile.mkdtemp()
        try:
            g = T.Grid(entrance=(8, 8), atziri=(0, 0), max_tier=4)
            g.place((7, 8), 'Path')
            g.place((7, 7), 'Smithy', tier=2)
            T.save(g, ['Path', 'Smithy', '', '', '', ''], 'rarity')
            d = T.load()
            self.assertEqual(d['grid'].to_dict(), g.to_dict())
            self.assertEqual(d['goal'], 'rarity')
            self.assertEqual(d['cards'][:2], ['Path', 'Smithy'])
        finally:
            if old is None:
                os.environ.pop('LOCALAPPDATA', None)
            else:
                os.environ['LOCALAPPDATA'] = old

    def test_old_placeholder_spots_move(self):
        g = T.Grid.from_dict({'entrance': [8, 8], 'atziri': [0, 0], 'cells': []})
        self.assertEqual((g.entrance, g.atziri), (T.DEFAULT_ENTRANCE, T.DEFAULT_ATZIRI))
        g = T.Grid.from_dict({'entrance': [8, 7], 'atziri': [0, 0], 'cells': []})     # moved by hand: kept
        self.assertEqual(g.entrance, (8, 7))
        g = T.Grid.from_dict({'layout': 2, 'entrance': [8, 4], 'atziri': [0, 4], 'cells': []})
        self.assertEqual(g.atziri, (-1, 4))                                       # 1.0.92 spot moved too
        g = T.Grid.from_dict({'layout': 3, 'entrance': [8, 4], 'atziri': [-1, 4], 'cells': []})
        self.assertEqual(g.entrance, (9, 4))                                      # 2.3.1: measured spot
        g = T.Grid.from_dict({'layout': 4, 'entrance': [8, 8], 'atziri': [0, 0], 'cells': []})
        self.assertEqual(g.entrance, (8, 8))

    def test_planner_reads_no_screen(self):
        src = (T.paths.PACKAGE / 'temple.py').read_text(encoding='utf-8')
        for bad in ('grab(', 'capture_screen', 'ImageGrab'):
            self.assertNotIn(bad, src)
        src = (ROOT / 'app' / 'poe2coach' / 'ui' / 'page_temple.py').read_text(encoding='utf-8')
        for word in ('grab(', 'capture_screen', 'read_clipboard', 'after(1000'):
            self.assertNotIn(word, src)


class Page(unittest.TestCase):
    def test_click_places_and_undo(self):
        try:
            import tkinter as tk
            root = tk.Tk()
        except Exception as exc:                    # noqa: BLE001
            self.skipTest(f'no display: {exc}')
        old = os.environ.get('LOCALAPPDATA')
        os.environ['LOCALAPPDATA'] = tempfile.mkdtemp()
        try:
            from poe2coach.ui.page_temple import TemplePage

            class S:
                def status(self, _t):
                    pass
            p = TemplePage(root, S())
            p.pack()
            root.update()
            g = p.grid_
            cell = (g.entrance[0] - 1, g.entrance[1])
            x, y = p.centre(cell)
            p.click(type('E', (), {'x': x, 'y': y})())
            self.assertEqual(p.grid_.type_at(cell), 'Path')
            far = (g.atziri[0] + 2, g.atziri[1] + 2)
            x, y = p.centre(far)
            p.click(type('E', (), {'x': x, 'y': y})())
            self.assertIsNone(p.grid_.type_at(far))              # not next to the path: refused
            self.assertIn('안 돼', p.msg.get())
            p.add_card('대장간')
            self.assertTrue(p.recs)
            rec = p.recs[0]
            p.place_rec(rec)
            self.assertEqual(p.grid_.type_at(rec['cell']), 'Smithy')
            self.assertEqual(p.hand, [])                                # the card was used
            p.undo()
            self.assertEqual(p.hand, ['Smithy'])                        # undo gives the card back too
            p.undo()
            self.assertIsNone(p.grid_.type_at(cell))
            self.assertEqual(T.load()['grid'].to_dict(), p.grid_.to_dict())
            # an F6 read with a 확인 필요 cell: saved, never suggested, back after undo, cleared only by a real edit
            g2 = T.Grid()
            g2.place((8, 4), 'Path')
            p.apply_read(g2, ['Path', 'Garrison'], {(7, 4)})
            self.assertEqual(T.load()['unsure'], {(7, 4)})
            self.assertTrue(p.recs)
            self.assertNotIn((7, 4), [r['cell'] for r in p.recs])
            p.set_pick('Garrison')
            far = (2, 2)
            x, y = p.centre(far)
            p.click(type('E', (), {'x': x, 'y': y})())                 # refused elsewhere: (7, 4) stays unsure
            self.assertEqual(p.unsure, {(7, 4)})
            p.set_pick('Path')
            x, y = p.centre((7, 4))
            p.click(type('E', (), {'x': x, 'y': y})())
            self.assertEqual((p.grid_.type_at((7, 4)), p.unsure), ('Path', set()))
            p.undo()
            self.assertEqual((p.grid_.type_at((7, 4)), p.unsure), (None, {(7, 4)}))
            p.undo()                                                    # back to before the read
            self.assertEqual((p.unsure, p.hand), (set(), []))
        finally:
            root.destroy()
            if old is None:
                os.environ.pop('LOCALAPPDATA', None)
            else:
                os.environ['LOCALAPPDATA'] = old


if __name__ == '__main__':
    unittest.main()
