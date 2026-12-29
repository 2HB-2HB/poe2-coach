"""Waystone danger warning from MY build's PoB2 numbers (user list 2026-12-29, #2 위험한 지도 경고)."""
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'app'))

from poe2coach import waystone as W   # noqa: E402
from test_waystone import ws          # noqa: E402

CAPPED = {'FireResist': 75, 'ColdResist': 75, 'LightningResist': 75,
          'FireResistOverCap': 30, 'ColdResistOverCap': 25, 'LightningResistOverCap': 4,
          'FireResistTotal': 105, 'ColdResistTotal': 100, 'LightningResistTotal': 79,
          'MissingFireResist': 0, 'MissingColdResist': 0, 'MissingLightningResist': 0,
          'CritChance': 10, 'TotalEHP': 20000}


def hit(r, rid):
    return next(h for h in r['hits'] if h['id'] == rid)


class Mine(unittest.TestCase):
    def test_max_res_lowers_every_capped_resist_overcap_or_not(self):
        # review b3e5c92: a lower MAXIMUM is not covered by overcap: 75 -> 65 for all three
        h = hit(W.check(ws('플레이어 저항 최대치 -10%'), stats=CAPPED, stats_mine=True), 'max_res')
        self.assertTrue(h['worse'])
        for k in ('화염 75%→65%', '냉기 75%→65%', '번개 75%→65%'):
            self.assertIn(k, h['mine'])

    def test_max_res_from_a_higher_maximum(self):
        st = dict(CAPPED, FireResist=80, FireResistTotal=110, MissingFireResist=0)
        h = hit(W.check(ws('플레이어 저항 최대치 -10%'), stats=st, stats_mine=True), 'max_res')
        self.assertIn('화염 80%→70%', h['mine'])

    def test_max_res_under_cap_already(self):
        st = dict(CAPPED, ColdResist=60, ColdResistTotal=60, MissingColdResist=15, ColdResistOverCap=0)
        h = hit(W.check(ws('플레이어 저항 최대치 -10%'), stats=st, stats_mine=True), 'max_res')
        self.assertNotIn('냉기', h['mine'])           # 60 stays under the new 65 maximum

    def test_max_res_unknown_maximum_is_not_lowered(self):
        st = {k: v for k, v in CAPPED.items() if not k.startswith('Missing')}
        st.update(LightningResistOverCap=0, LightningResist=70)
        h = hit(W.check(ws('플레이어 저항 최대치 -10%'), stats=st, stats_mine=True), 'max_res')
        self.assertEqual((h['sev'], h['mine']), (h['base_sev'], ''))

    def test_crit_matters_only_for_crit_builds(self):
        line = '치명타 명중으로 받는 추가 피해 30% 감소'
        lo = hit(W.check(ws(line), stats=dict(CAPPED, CritChance=5), stats_mine=True), 'crit_reduced')
        hi = hit(W.check(ws(line), stats=dict(CAPPED, CritChance=45), stats_mine=True), 'crit_reduced')
        self.assertLess(lo['sev'], hi['sev'])
        self.assertTrue(hi['worse'])

    def test_evasive_needs_hit_chance(self):
        r = W.check(ws('회피하는 몬스터'), stats=dict(CAPPED, HitChance=80), stats_mine=True)
        self.assertTrue(hit(r, 'evasive')['worse'])
        h = hit(W.check(ws('회피하는 몬스터'), stats=dict(CAPPED), stats_mine=True), 'evasive')   # missing is not "a spell"
        self.assertFalse(h['worse'])
        self.assertEqual(h['sev'], h['base_sev'])
        self.assertIn('확인 필요', h['mine'])

    def test_my_numbers_allow_green_for_any_build(self):
        r = W.check(ws('몬스터 피해 20% 증가'), build_fit=False, stats=CAPPED, stats_mine=True)
        self.assertEqual(r['build_fit'], 'mine')
        self.assertEqual(r['verdict'], 'go')
        self.assertEqual(W.basis(r), W.BASIS_MINE)

    def test_reference_build_numbers_never_open_green(self):
        # review 9fc1ae9: the same 8 numbers from a guide / other player's build are not MY numbers
        r = W.check(ws('몬스터 피해 20% 증가'), build_fit=False, stats=CAPPED)
        self.assertNotEqual(r['build_fit'], 'mine')
        self.assertEqual(r['verdict'], 'check')
        self.assertFalse(r['mine'])
        self.assertEqual(W.basis(r), W.BASIS_REF)
        h = hit(W.check(ws('플레이어 저항 최대치 -10%'), stats=CAPPED), 'max_res')
        self.assertTrue(h['worse'])                     # more danger still shown, labelled as the reference build's
        self.assertEqual(h['who'], '참고 빌드')
        low = dict(CAPPED, HitChance=100)
        calm = hit(W.check(ws('회피하는 몬스터'), stats=low, stats_mine=True), 'evasive')
        ref = hit(W.check(ws('회피하는 몬스터'), stats=low), 'evasive')
        self.assertGreaterEqual(ref['sev'], ref['base_sev'])  # a guide's numbers never calm a line
        self.assertLessEqual(calm['sev'], ref['sev'])

    def test_incomplete_numbers_do_not_open_green(self):
        r = W.check(ws('몬스터 피해 20% 증가'), build_fit=False, stats={'CritChance': 10}, stats_mine=True)
        self.assertEqual(r['verdict'], 'check')
        self.assertNotEqual(r['build_fit'], 'mine')

    def test_unknown_still_not_green_with_stats(self):
        r = W.check(ws('몬스터 피해 20% 증가', '처음 보는 이상한 줄 30%'), stats=CAPPED, stats_mine=True)
        self.assertEqual(r['verdict'], 'check')

    def test_no_stats_keeps_old_rule(self):
        r = W.check(ws('몬스터 피해 20% 증가'), build_fit=False)
        self.assertEqual(r['verdict'], 'check')
        self.assertNotIn('mine', r['hits'][0])
        self.assertEqual(W.basis(r), W.BASIS)

    def test_missing_resist_numbers_say_nothing(self):
        h = hit(W.check(ws('플레이어 저항 최대치 -10%'), stats={'CritChance': 10}, stats_mine=True), 'max_res')
        self.assertEqual(h['mine'], '')
        self.assertEqual(h['sev'], h['base_sev'])


class Card(unittest.TestCase):
    def test_game_card_names_my_danger(self):
        from poe2coach.ui.page_waystone import card_rows
        rows = card_rows(W.check(ws('플레이어 저항 최대치 -10%'), stats=CAPPED, stats_mine=True))
        text = ' '.join(r[0] for r in rows)
        self.assertIn('▲ 최대 저항', text)
        self.assertIn('65%', text)
        self.assertIn(W.BASIS_MINE, text)


if __name__ == '__main__':
    unittest.main()
