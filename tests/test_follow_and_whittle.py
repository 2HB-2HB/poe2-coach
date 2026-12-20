"""Arrow follow (wheel factor learning), whittling guard, reward list away from the mouse."""
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'app'))


class Wheel(unittest.TestCase):
    def test_two_agreeing_estimates_set_the_factor(self):
        from poe2coach.win import mouse_follow as mf
        s, f = mf.learn_wheel([], 1.1 ** 3, 3)
        self.assertEqual(f, 0.0)                         # one estimate is not enough
        s, f = mf.learn_wheel(s, 1.1 ** -2, -2)
        self.assertAlmostEqual(f, 1.1, places=3)
        s, f = mf.learn_wheel(s, 1.3 ** 2, 2)            # a third that disagrees: the agreeing pair is gone
        self.assertEqual(f, 0.0)
        s, f = mf.learn_wheel(s, 1.0, 0)                 # no notches: nothing learned
        self.assertEqual(len(s), 3)

    def test_follow_off_by_default(self):
        from poe2coach.ui.common import Settings
        self.assertFalse(Settings().follow_mouse)
        self.assertTrue(Settings().client_log)         # game log on by default (user 2026-12-20)


class Whittle(unittest.TestCase):
    def test_not_offered_when_a_wanted_line_is_lowest(self):
        from poe2coach.craft import coach
        from poe2coach.items import reader
        text = ('Item Class: Rings\nRarity: Rare\nX Y\nRuby Ring\n--------\nItem Level: 82\n--------\n'
                '+12 to maximum Life\n+8% to Cold Resistance\n+30% to Fire Resistance\n+25 to Strength\n'
                '+20 to Dexterity\n+120 to Accuracy Rating\n')
        it = reader.read(text)
        rows = coach.possible_targets(it.base, 82)
        life = [r for r in rows if r['group'].endswith('IncreasedLife') or '최대 생명력' in r['text']][:1]
        self.assertTrue(life)
        st = coach.analyze(it, [coach.Target(life[0]['group'], life[0]['side'], None, life[0]['text'])])
        keys = [o.key for o in coach.plan(st).options]
        low = min(s.mod.level for s in st.slots if s.mod)
        life_slot = [s for s in st.slots if s.mod and s.mod.group == life[0]['group']]
        if life_slot and life_slot[0].mod.level == low:
            self.assertNotIn('chaos+whittling', keys)


class RewardAway(unittest.TestCase):
    def test_single_list_only_when_every_row_stacks(self):
        from poe2coach.market import reward_pick as R
        col = [{'box': (100, 100 + 30 * i, 300, 120 + 30 * i), 'en': f'A{i}', 'total': i + 1, 'count_read': True} for i in range(3)]
        tags, sure = R.single_list(col)
        self.assertTrue(sure)
        self.assertEqual(len(tags), 3)
        inv = col + [{'box': (900, 500, 1000, 520), 'en': 'Inv', 'total': 99, 'count_read': True}]
        self.assertEqual(R.single_list(inv), ([], False))


if __name__ == '__main__':
    unittest.main()


class WhittleGuessedLevel(unittest.TestCase):
    def test_guessed_level_holds_whittling(self):
        from poe2coach.craft import coach, moddb
        from poe2coach.items import reader
        # +999 Life fits no tier: the level is a guess (highest candidate), so whittling must not be offered
        text = ('Item Class: Rings\nRarity: Rare\nX Y\nRuby Ring\n--------\nItem Level: 82\n--------\n'
                '+999 to maximum Life\n+8% to Cold Resistance\n+30% to Fire Resistance\n+25 to Strength\n'
                '+20 to Dexterity\n+120 to Accuracy Rating\n')
        it = reader.read(text)
        m, exact, sure = moddb.match_detail(it.base, '+999 to maximum Life', 'prefix')
        self.assertIsNotNone(m)
        self.assertFalse(sure)
        rows = coach.possible_targets(it.base, 82)
        res = [r for r in rows if '냉기 저항' in r['text']][:1]
        st = coach.analyze(it, [coach.Target(res[0]['group'], res[0]['side'], None, res[0]['text'])])
        self.assertIn(False, [s.level_sure for s in st.slots if s.mod])
        self.assertNotIn('chaos+whittling', [o.key for o in coach.plan(st).options])

    def test_affix_name_not_in_data_is_not_sure(self):
        from poe2coach.craft import moddb
        _m, _e, sure = moddb.match_detail('Ruby Ring', '+12 to maximum Life', 'prefix', 'Nonexistent Name')
        self.assertFalse(sure)


WHITTLE_RING = """Item Class: Rings
Rarity: Rare
Simulated Item
Ruby Ring
--------
Item Level: 82
--------
+25% to Fire Resistance (implicit)
--------
{ Prefix Modifier "Crackling" (Tier: 4) }
Adds 1 to 27 Lightning damage to Attacks
{ Prefix Modifier "Sanguine" (Tier: 3) }
+34 to maximum Life
{ Prefix Modifier "Magpie's" (Tier: 1) }
10% increased Rarity of Items found
{ Suffix Modifier "of the Hearth" (Tier: 3) }
19% increased Mana Regeneration Rate
15% increased Light Radius
{ Suffix Modifier "of Analysis" (Tier: 1) }
Spell Skills have 7% increased Area of Effect
{ Suffix Modifier "of the Brute" (Tier: 1) }
+7 to Strength
"""


class WhittleControl(unittest.TestCase):
    """Same item, an unmet target: whittling is a candidate when every level is certain, and held when one
    line's numbers fit no tier (review f4bb32d asked for the control)."""

    def _keys(self, text):
        from poe2coach.craft import coach
        from poe2coach.items import reader
        it = reader.read(text)
        rows = coach.possible_targets(it.base, 82)
        t = [r for r in rows if r['group'] == 'AllAttributes'][:1]
        st = coach.analyze(it, [coach.Target(t[0]['group'], t[0]['side'], None, t[0]['text'])])
        self.assertTrue(st.missing())
        return st, [o.key for o in coach.plan(st).options]

    def test_control_offers_whittling(self):
        st, keys = self._keys(WHITTLE_RING)
        self.assertTrue(all(s.level_sure for s in st.slots if s.mod))
        self.assertIn('chaos+whittling', keys)

    def test_one_guessed_level_holds_it(self):
        st, keys = self._keys(WHITTLE_RING.replace('+34 to maximum Life', '+9999 to maximum Life'))
        self.assertIn(False, [s.level_sure for s in st.slots if s.mod])
        self.assertNotIn('chaos+whittling', keys)

    def test_whittling_odds_hidden_without_weights(self):
        from poe2coach.craft import coach
        st, _keys = self._keys(WHITTLE_RING)
        plan = coach.plan(st)
        w = next(o for o in plan.options if o.key == 'chaos+whittling')
        plan.options.remove(w)
        plan.options.insert(0, w)
        a = coach.short(plan)
        self.assertNotIn('%', a.get('odds') or '')
        self.assertIn('미검증', a.get('odds') or '')


class OneTryCost(unittest.TestCase):
    def test_unknown_price_is_not_dropped(self):
        from poe2coach.craft import coach
        total, rows, _n = coach.material_cost(['chaos', 'omen_not_in_any_list'])
        self.assertIsNone(total)                                # partly known = no total
        self.assertEqual(len(rows), 2)
        self.assertIsNone(rows[1][1])

    def test_stop_check_says_one_try(self):
        from poe2coach.craft import coach
        from poe2coach.items import reader
        it = reader.read(WHITTLE_RING)
        rows = coach.possible_targets(it.base, 82)
        t = [r for r in rows if r['group'] == 'AllAttributes'][:1]
        st = coach.analyze(it, [coach.Target(t[0]['group'], t[0]['side'], None, t[0]['text'])])
        plan = coach.plan(st)
        self.assertTrue(plan.options)
        plan.options[0].keys = ('chaos', 'omen_not_in_any_list')      # fixed inputs: one known, one unknown price
        out = coach.stop_check(plan)
        cont = [x for x in out if x[0] == '계속 제작']
        self.assertTrue(cont)                                            # the cost row must be there
        self.assertIn('1회 재료비', cont[0][1])
        self.assertIn('가격 모름', cont[0][1])
        self.assertTrue('1회 최소' in cont[0][1] or '가격 미확인' in cont[0][1])
        buy = [x for x in out if x[0] == '완제품 사기'][0][1]
        self.assertNotIn('남은 재료비보다 싸면', buy)
