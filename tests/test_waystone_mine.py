"""Waystone danger warning from MY build's PoB2 numbers (user list 2026-12-29, #2 위험한 지도 경고)."""
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'app'))

from poe2coach import waystone as W   # noqa: E402
from test_waystone import ws          # noqa: E402

CAPPED = {'FireResist': 75, 'ColdResist': 75, 'LightningResist': 75,
          'FireResistOverCap': 30, 'ColdResistOverCap': 25, 'LightningResistOverCap': 4}


def hit(r, rid):
    return next(h for h in r['hits'] if h['id'] == rid)


class Mine(unittest.TestCase):
    def test_max_res_below_cap_is_worse_and_says_which(self):
        r = W.check(ws('플레이어 저항 최대치 -10%'), stats=CAPPED)
        h = hit(r, 'max_res')
        self.assertTrue(h['worse'])
        self.assertEqual(h['sev'], h['base_sev'] + 2)
        self.assertIn('번개 75%→69%', h['mine'])
        self.assertNotIn('화염', h['mine'])

    def test_overcap_covers_max_res(self):
        st = dict(CAPPED, LightningResistOverCap=15)
        h = hit(W.check(ws('플레이어 저항 최대치 -10%'), stats=st), 'max_res')
        self.assertFalse(h['worse'])
        self.assertEqual(h['sev'], h['base_sev'] - 1)
        self.assertIn('15%', h['mine'])

    def test_crit_matters_only_for_crit_builds(self):
        line = '치명타 명중으로 받는 추가 피해 30% 감소'
        lo = hit(W.check(ws(line), stats=dict(CAPPED, CritChance=5)), 'crit_reduced')
        hi = hit(W.check(ws(line), stats=dict(CAPPED, CritChance=45)), 'crit_reduced')
        self.assertLess(lo['sev'], hi['sev'])
        self.assertTrue(hi['worse'])

    def test_evasive_needs_hit_chance(self):
        r = W.check(ws('회피하는 몬스터'), stats=dict(CAPPED, HitChance=80))
        self.assertTrue(hit(r, 'evasive')['worse'])
        r = W.check(ws('회피하는 몬스터'), stats=dict(CAPPED))      # no hit roll (spell)
        self.assertFalse(hit(r, 'evasive')['worse'])

    def test_my_numbers_allow_green_for_any_build(self):
        r = W.check(ws('몬스터 피해 20% 증가'), build_fit=False, stats=CAPPED)
        self.assertEqual(r['build_fit'], 'mine')
        self.assertEqual(r['verdict'], 'go')
        self.assertEqual(W.basis(r), W.BASIS_MINE)

    def test_unknown_still_not_green_with_stats(self):
        r = W.check(ws('몬스터 피해 20% 증가', '처음 보는 이상한 줄 30%'), stats=CAPPED)
        self.assertEqual(r['verdict'], 'check')

    def test_no_stats_keeps_old_rule(self):
        r = W.check(ws('몬스터 피해 20% 증가'), build_fit=False)
        self.assertEqual(r['verdict'], 'check')
        self.assertNotIn('mine', r['hits'][0])
        self.assertEqual(W.basis(r), W.BASIS)

    def test_missing_resist_numbers_say_nothing(self):
        h = hit(W.check(ws('플레이어 저항 최대치 -10%'), stats={'CritChance': 10}), 'max_res')
        self.assertEqual(h['mine'], '')
        self.assertEqual(h['sev'], h['base_sev'])


class Card(unittest.TestCase):
    def test_game_card_names_my_danger(self):
        from poe2coach.ui.page_waystone import card_rows
        rows = card_rows(W.check(ws('플레이어 저항 최대치 -10%'), stats=CAPPED))
        text = ' '.join(r[0] for r in rows)
        self.assertIn('▲ 최대 저항', text)
        self.assertIn(W.BASIS_MINE, text)


if __name__ == '__main__':
    unittest.main()
