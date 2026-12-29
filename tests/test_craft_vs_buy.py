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


def plan(p=0.25, real=True, keys=('greater_exalt',), p_loss=0.0):
    st = coach.analyze(reader.read(COPY), TARGETS)
    o = coach.Option('greater_exalt', '상위 엑잘티드 오브', '', p, p_loss, 0.0, True, '', '', ['상위 엑잘티드 오브'],
                     counts=(2, 20, 25.0, 100.0, 1.0 if real else 0), keys=keys)
    return coach.Plan(st, '진행', '', [o], [])


class Cost(unittest.TestCase):
    def setUp(self):
        self.dc = coach.divine_chaos()
        self.per = coach.material_cost(('greater_exalt',))[0]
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

    def test_unverified_odds_give_no_range(self):
        cv = coach.craft_vs_buy(plan(real=False))
        self.assertIsNone(cv['avg'])
        self.assertIn('미확인', ' '.join(r[1] for r in cv['rows']))
        self.assertEqual(coach.cost_bars(plan(real=False), 1), [])

    def test_buy_price_compared(self):
        bad_div = self.per * 9 / self.dc
        avg_div = self.per * 4 / self.dc
        rows = coach.craft_vs_buy(plan(), buy_div=avg_div / 2)['rows']
        self.assertIn('사는 게 싸요', rows[-1][1])
        rows = coach.craft_vs_buy(plan(), buy_div=(avg_div + bad_div) / 2)['rows']
        self.assertIn('운 나쁘면 더 비싸요', rows[-1][1])
        rows = coach.craft_vs_buy(plan(), buy_div=bad_div * 3)['rows']
        self.assertIn('제작이 싸요', rows[-1][1])

    def test_bars(self):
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

    def tearDown(self):
        self.f.unlink()
        coach._LIVE['sig'] = None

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
