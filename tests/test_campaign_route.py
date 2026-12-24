"""Tips tab act map from data/campaign_route.json (main-quest order, 2026-12-24)."""
import json
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'app'))

from poe2coach import tips as T    # noqa: E402


class Route(unittest.TestCase):
    def test_every_reward_is_on_the_map(self):
        for act in T.tips()['campaign_rewards']['acts']:
            refs = set()
            for st in T._steps(T.route_of(act['act'])):
                refs.update(st.get('reward_refs') or [])
                for sd in st.get('sides') or []:
                    refs.update(sd.get('reward_refs') or [])
            self.assertEqual(refs, set(range(len(act['rewards']))), act['act'])

    def test_league_zones_left_out(self):
        bad = {z['area'] for z in T.route_data()['excluded_zones']}
        for a in T.route_data()['acts']:
            for st in T._steps(a['route']):
                self.assertNotIn(st['area'], bad)

    def test_act4_islands_in_the_players_order(self):
        g = next(r for r in T.route_of(4) if r.get('lanes'))
        self.assertEqual([lane[0]['zone_kr'] for lane in g['lanes']],
                         ['혈족의 섬', '히네코라의 눈', '닻의 만', '와카파누 섬', '버려진 감옥', '때까치 섬'])
        story = [li['story'] for li in g['lane_info']]
        self.assertEqual(story, ['unconfirmed', 'no', 'unconfirmed', 'required', 'required', 'required'])
        after = [st['zone_kr'] for st in T.route_of(4)[T.route_of(4).index(g) + 1:]]
        self.assertLess(after.index('아라스타스'), after.index('응가카누'))

    def test_cumulative_points(self):
        self.assertEqual([T.act_cumulative(i)['passive'] for i in range(1, 7)], [4, 8, 12, 16, 20, 24])
        self.assertEqual(T.act_cumulative(6)['spirit'], 100)

    def test_where_am_i(self):
        act, st, nxt = T.where_on_route('G1_11')
        self.assertEqual((act, st['zone_kr'], nxt['zone_kr']), (1, '사냥터', '오검 농지'))
        self.assertIsNone(T.where_on_route('G1_town'))             # towns: every act passes them
        self.assertIsNone(T.where_on_route('Conquerors_Prison'))

    def test_categories(self):
        act2 = next(a for a in T.tips()['campaign_rewards']['acts'] if a['act'] == 2)
        st = next(s for s in T._steps(T.route_of(2)) if s['zone_kr'] == '배반자의 통로')
        self.assertIn('전직', T.step_category(st, act2))
        side = {'recommended': False, 'reward_refs': []}
        self.assertEqual(T.step_category(side, act2, side=True), ['선택'])


if __name__ == '__main__':
    unittest.main()
