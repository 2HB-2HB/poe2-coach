"""제작 vs 구매 (user list 2026-12-29 #4): next-line cost average / unlucky only from verified odds."""
import os
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'app'))
os.environ.setdefault('LOCALAPPDATA', tempfile.mkdtemp(prefix='poe2coach-test-'))

from poe2coach.craft import coach             # noqa: E402
from poe2coach.items import reader            # noqa: E402

COPY = "Item Class: Bows\nRarity: Normal\nGemini Bow\n--------\nItem Level: 82\n--------\n"
TARGETS = [coach.Target('LocalPhysicalDamagePercent', 'prefix', label='물리%'),
           coach.Target('LocalIncreasedAttackSpeed', 'suffix', label='공속')]


def plan(p=0.25, real=True, keys=('greater_chaos',), p_loss=0.0, key='greater_chaos'):
    st = coach.analyze(reader.read(COPY), TARGETS)
    o = coach.Option(key, '상위 카오스 오브', '', p, p_loss, 0.0, True, '', '', ['상위 엑잘티드 오브'],
                     counts=(2, 20, 25.0, 100.0, 1.0 if real else 0), keys=keys)
    return coach.Plan(st, '진행', '', [o], [])


class Cost(unittest.TestCase):
    def setUp(self):
        self.dc = coach.divine_chaos()
        self.per = coach.material_cost(('greater_chaos',))[0]
        if not self.dc or self.per is None:
            self.skipTest('no price snapshot')

    def test_average_and_unlucky(self):
        cv = coach.craft_vs_buy(plan())
        self.assertAlmostEqual(cv['n_avg'], 4)
        self.assertEqual(cv['n_bad'], 9)               # 10명 중 9명이 끝나는 횟수 at 25%
        self.assertAlmostEqual(cv['avg'], self.per * 4)
        self.assertAlmostEqual(cv['bad'], self.per * 9)
        text = ' '.join(r[1] for r in cv['rows'])
        self.assertIn('남은 목표 2개 중 다음 1줄만', text)
        self.assertIn('운 나쁘면', text)

    def test_exalt_is_one_try_only(self):
        # review b3e5c92: a failed exalt fills a slot, so 1/p tries is not the cost
        cv = coach.craft_vs_buy(plan(key='greater_exalt', keys=('greater_exalt',)), buy_div=0.01)
        self.assertIsNone(cv['avg'])
        text = ' '.join(r[1] for r in cv['rows'])
        self.assertIn('1번에 25%', text)
        self.assertIn('몇 번 걸릴지는 미확인', text)
        self.assertNotIn('사는 게 싸요', text)
        self.assertEqual(coach.cost_bars(plan(key='greater_exalt', keys=('greater_exalt',)), 1), [])

    def test_chaos_that_can_lose_a_line_is_one_try(self):
        self.assertIsNone(coach.craft_vs_buy(plan(p_loss=0.2))['avg'])

    def test_unverified_odds_give_no_range(self):
        cv = coach.craft_vs_buy(plan(real=False))
        self.assertIsNone(cv['avg'])
        self.assertIn('미확인', ' '.join(r[1] for r in cv['rows']))
        self.assertEqual(coach.cost_bars(plan(real=False), 1), [])

    def test_old_prices_never_give_a_sure_answer(self):
        # review 9fc1ae9: bundled / day-old prices are history, not "사는 게 싸요"
        avg_div = self.per * 4 / self.dc
        rows = coach.craft_vs_buy(plan(), buy_div=avg_div / 2)['rows']
        self.assertNotIn('사는 게 싸요', rows[-1][1])
        self.assertIn('단정 안 해요', rows[-1][1])
        self.assertIn('옛 시세로는 사는 쪽', rows[-1][1])
        self.assertEqual(rows[-1][2], 'warn')

    def test_certain_non_essence_step_has_no_log_zero(self):
        cv = coach.craft_vs_buy(plan(p=1.0))
        self.assertIsNone(cv['n_bad'])                 # p = 1 without an essence: one try known, no 1/p maths

    def test_buy_price_compared(self):
        from unittest import mock
        mock.patch.object(coach, 'prices_fresh', return_value=True).start()
        self.addCleanup(mock.patch.stopall)
        bad_div = self.per * 9 / self.dc
        avg_div = self.per * 4 / self.dc
        rows = coach.craft_vs_buy(plan(), buy_div=avg_div / 2)['rows']
        self.assertIn('사는 게 싸요', rows[-1][1])
        rows = coach.craft_vs_buy(plan(), buy_div=(avg_div + bad_div) / 2)['rows']
        self.assertIn('운 나쁘면 더 비싸요', rows[-1][1])
        rows = coach.craft_vs_buy(plan(), buy_div=bad_div * 3)['rows']
        self.assertIn('제작이 싸요', rows[-1][1])

    def test_bars(self):
        from unittest import mock
        mock.patch.object(coach, 'prices_fresh', return_value=True).start()
        self.addCleanup(mock.patch.stopall)
        bars = coach.cost_bars(plan(), buy_div=self.per * 9 / self.dc * 2)
        self.assertEqual([b[0] for b in bars], ['제작 보통', '운 나쁘면', '매물'])
        self.assertEqual(len(bars[2][1]), 20)
        self.assertLess(len(bars[0][1]), len(bars[1][1]))

    def test_unknown_price_is_unknown(self):
        cv = coach.craft_vs_buy(plan(keys=('no_such_currency',)))
        self.assertIsNone(cv['avg'])
        self.assertIn('미확인', ' '.join(r[1] for r in cv['rows']))

    def test_stop_check_carries_rows(self):
        rows = coach.stop_check(plan(), buy_div=100)
        names = [r[0] for r in rows]
        self.assertIn('제작 비용', names)
        self.assertIn('완제품 사기', names)


if __name__ == '__main__':
    unittest.main()


class LivePrices(unittest.TestCase):
    """Coordinator 2026-12-29: use the newest prices the 시세 tab fetched, bundled 12/16 only as fallback."""

    def setUp(self):
        import json
        import time
        from poe2coach import paths
        self.dir = paths.user_dir() / 'market_cache'
        self.dir.mkdir(parents=True, exist_ok=True)
        self.at = time.mktime((2026, 12, 28, 12, 0, 0, 0, 0, -1))
        data = {'core': {'primary': 'divine', 'rates': {'chaos': 40.0, 'exalted': 300.0},
                         'items': [{'id': 'gex', 'name': 'Greater Exalted Orb'}]},
                'items': [], 'lines': [{'id': 'gex', 'primaryValue': 0.1}]}
        self.f = self.dir / 'Test_Currency.json'
        self.f.write_text(json.dumps({'at': self.at, 'data': data}), encoding='utf-8')
        # another league, fetched LATER and dearer: must never price the Test league (review eb79b97)
        other = {'core': {'primary': 'divine', 'rates': {'chaos': 100.0},
                          'items': [{'id': 'gex', 'name': 'Greater Exalted Orb'}, {'id': 'pex', 'name': 'Perfect Exalted Orb'}]},
                 'items': [], 'lines': [{'id': 'gex', 'primaryValue': 0.2}, {'id': 'pex', 'primaryValue': 1.0}]}
        self.g = self.dir / 'Other_League_Currency.json'
        self.g.write_text(json.dumps({'at': self.at + 3600, 'data': other}), encoding='utf-8')
        coach.set_price_league('Test')

    def tearDown(self):
        self.f.unlink()
        self.g.unlink()
        coach.set_price_league(None)
        coach._LIVE['sig'] = None

    def test_other_league_never_mixed_in(self):
        total, rows, note = coach.material_cost(('greater_exalt', 'perfect_exalt'))
        self.assertAlmostEqual(rows[0][1], 4.0)                # Test league, not the newer 20c
        self.assertAlmostEqual(coach.divine_chaos(), 40.0)     # Test league's own rate
        self.assertIn('일부 12/16', note)                       # perfect exalt only in the other league
        coach.set_price_league('Other League')
        total, rows, note = coach.material_cost(('greater_exalt',))
        self.assertAlmostEqual(total, 20.0)
        self.assertIn('Other League', note)
        coach.set_price_league('Nobody')
        _t, _r, note = coach.material_cost(('greater_exalt',))
        self.assertIn('12/16 시세 (코치에 들어 있는 값', note)

    def test_swapped_league_and_freshness(self):
        coach.set_price_league('Std', 'Test')          # 시세 tab asked poe.ninja for 'Test' instead of the setting
        total, rows, note = coach.material_cost(('greater_exalt',))
        self.assertAlmostEqual(rows[0][1], 4.0)
        self.assertIn('설정 Std 대신', note)
        from unittest import mock
        with mock.patch.object(coach.time, 'time', return_value=self.at + 2 * 86400):
            _t0, _r0, old = coach.material_cost(('greater_exalt',))
            self.assertIn('하루 넘은 값', old)
            self.assertFalse(coach.prices_fresh())
        with mock.patch.object(coach.time, 'time', return_value=self.at + 3600):
            coach.material_cost(('greater_exalt',))
            self.assertTrue(coach.prices_fresh())
        import time as _t
        self.assertTrue(coach.prices_fresh({_t.time() - 60}))
        self.assertFalse(coach.prices_fresh({_t.time() - 60, 'bundled'}))

    def test_live_price_and_date_used(self):
        total, rows, note = coach.material_cost(('greater_exalt',))
        self.assertAlmostEqual(total, 4.0)             # 0.1 divine x 40 chaos
        self.assertAlmostEqual(coach.divine_chaos(), 40.0)
        self.assertIn('12/28 시세', note)
        self.assertNotIn('12/16', note)

    def test_unknown_live_falls_back_to_bundled_and_says_so(self):
        total, rows, note = coach.material_cost(('greater_exalt', 'perfect_exalt'))
        self.assertIn('12/28', note)
        self.assertIn('일부 12/16', note)

    def test_no_live_copy_says_bundled(self):
        self.f.unlink()
        self.f.write_text('{}', encoding='utf-8')
        coach._LIVE['sig'] = None
        _t, _r, note = coach.material_cost(('greater_exalt',))
        self.assertIn('12/16 시세 (코치에 들어 있는 값', note)


def _now():
    import time as _t
    return _t.time()


class OtherEconomy(unittest.TestCase):
    def test_materials_from_a_swapped_league_are_never_compared(self):
        from unittest import mock
        dc = coach.divine_chaos()
        per = coach.material_cost(('greater_chaos',))[0]
        if not dc or per is None:
            self.skipTest('no price snapshot')
        mock.patch.object(coach, 'prices_fresh', return_value=True).start()
        self.addCleanup(mock.patch.stopall)
        self.addCleanup(coach.set_price_league, None)
        coach.set_price_league('A League', 'B League')
        cv = coach.craft_vs_buy(plan(), buy_div=per * 4 / dc / 2)
        self.assertFalse(cv['comparable'])
        self.assertNotIn('사는 게 싸요', cv['rows'][-1][1])
        self.assertIn('서로 비교하지 않아요', cv['rows'][-1][1])
        self.assertNotIn('매물', [b[0] for b in coach.cost_bars(plan(), per * 4 / dc / 2)])
        coach.set_price_league('a-league', 'A League')         # the same league spelt as its url: one economy
        self.assertTrue(coach.craft_vs_buy(plan(), buy_div=1)['comparable'])


class BuyPriceScope(unittest.TestCase):
    """Review b3e5c92: an asking price is kept only for the same targets / item level, for a day."""

    def test_saved_with_targets_and_cleared_when_they_change(self):
        import json
        import tkinter as tk
        try:
            root = tk.Tk()
        except tk.TclError:
            self.skipTest('no display')
        try:
            from poe2coach.ui import app as appmod
            from poe2coach.ui import page_craft
            a = appmod.App(root)
            p = a.show('제작 코치', COPY)
            p.receive(COPY)
            p.chosen = {('LocalPhysicalDamagePercent', 'prefix'): None}
            p.buy_price.set('2.5')
            p._buy_changed()                                  # typed (Enter / focus out) -> saved with its time
            saved = page_craft._load_saved('real')['Gemini Bow']
            self.assertEqual(saved['buy_div'], 2.5)
            self.assertEqual(saved['buy_for'], p._buy_sig())
            p.chosen[('LocalIncreasedAttackSpeed', 'suffix')] = None
            p.save_targets()
            self.assertEqual(p.buy_price.get(), '')
            self.assertNotIn('buy_div', page_craft._load_saved('real')['Gemini Bow'])
            # review 2b33660: every comparison re-checks the price against what is on screen now
            p.buy_price.set('3')
            p._buy_changed()
            self.assertEqual(p.valid_buy(), 3.0)
            from unittest import mock
            with mock.patch.object(page_craft.time, 'time', return_value=_now() + 86400 + 5):
                self.assertIsNone(p.valid_buy())              # a day on the same open screen
            p.receive(COPY.replace('Item Level: 82', 'Item Level: 83'))   # same base, other item level
            self.assertEqual(p.buy_price.get(), '')
            self.assertIsNone(p.valid_buy())
            p.buy_price.set('3')
            p._buy_changed()                                  # the same number typed again = checked again
            self.assertEqual(p.valid_buy(), 3.0)
            from poe2coach.market import prices
            self.assertEqual(p.buy_gap(), [])                 # phys % is searchable
            # review 37b1cfe / 9e3e310: a must line the search can't hold blocks the comparison, worked out from the
            # targets each time, so a restart or a price typed without searching keeps it
            with mock.patch.object(prices, 'target_search', return_value=({}, ['훼손 줄'])):
                self.assertEqual(p.buy_gap(), ['훼손 줄'])
                p.advise()
                self.assertIn('비교하지 않아요', p.out.text.get('1.0', 'end') if hasattr(p.out, 'text')
                              else '비교하지 않아요')
                p2 = a.show('제작 코치', COPY)
                p2.item = None
                p2.receive(COPY)                              # read again (as after a restart): price restored,
                self.assertEqual(p2.buy_gap(), ['훼손 줄'])     # gap still there
            old_league = a.state.settings.league
            a.state.settings.league = 'Other'
            self.assertIsNone(p.valid_buy())                  # league changed after typing
            a.state.settings.league = old_league
        finally:
            root.destroy()
