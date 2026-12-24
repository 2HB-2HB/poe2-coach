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

    def test_act4_rule_keeps_order_and_story_apart(self):
        """Review a6bc89a: 4장 joins after the story islands; 히네코라 is never an open pick before Matiki."""
        g = next(r for r in T.route_of(4) if r.get('lanes'))
        self.assertIn('스토리 필수 갈래 3곳', T.group_rule(g))
        self.assertNotIn('모두 끝내면', T.group_rule(g))
        self.assertIn('필수인지 미확인: 혈족의 섬, 닻의 만', T.group_rule(g))
        self.assertIn('보상용: 히네코라의 눈', T.group_rule(g))
        self.assertNotIn('나머지', T.group_rule(g))
        self.assertIn('와카파누 섬', T.group_join(g))
        self.assertNotIn('히네코라', T.group_join(g))
        for area in ('G4_1_2', 'G4_5_2', 'G4_7'):                 # lane ends: optional + story islands
            (v,) = T.where_on_route(area)['visits']
            self.assertIn('히네코라의 눈 (마티키 구출·대화 후)', v['next_note'])
            self.assertIn('스토리 필수 갈래를 끝냈으면 킹스마치', v['next_note'])
        cem = next(r for r in T.route_of(1) if r.get('lanes'))   # all-lanes groups keep the old rule
        self.assertIn('모두 끝내면', T.group_rule(cem))

    def test_cumulative_points(self):
        self.assertEqual([T.act_cumulative(i)['passive'] for i in range(1, 7)], [4, 8, 12, 16, 20, 24])
        self.assertEqual(T.act_cumulative(6)['spirit'], 100)

    def test_where_am_i(self):
        pos = T.where_on_route('G1_11')
        self.assertEqual(pos['act'], 1)
        (v,) = pos['visits']
        self.assertEqual((v['step']['zone_kr'], v['next']['zone_kr']), ('사냥터', '오검 농지'))
        self.assertIsNone(T.where_on_route('G1_town'))             # towns: every act passes them
        self.assertIsNone(T.where_on_route('Conquerors_Prison'))

    def test_revisited_area_has_no_single_next(self):
        """Review 21a7c78: the log gives only the area id, so a twice-visited area never claims one next zone."""
        for area in ('G1_4', 'G1_7', 'G3_3', 'G6_1'):
            pos = T.where_on_route(area)
            self.assertEqual(len(pos['visits']), 2, area)
        g = T.where_on_route('G1_4')['visits']
        self.assertEqual([v['next']['zone_kr'] for v in g], ['붉은 계곡', '으스스한 덩굴'])
        first, again = T.where_on_route('G6_1')['visits']
        self.assertIsNone(first['next'])                           # the three dreams come in any order
        self.assertIn('순서 자유', first['next_note'])

    def test_any_order_group_never_forced(self):
        before = T.where_on_route('G1_7')['visits'][0]            # just before the two cemetery keys
        self.assertIsNone(before['next'])
        self.assertIn('순서 자유', before['next_note'])
        for area in ('G1_9', 'G1_8'):                              # either key first: no fixed next
            (v,) = T.where_on_route(area)['visits']
            self.assertIsNone(v['next'])
            self.assertIn('아직 안 간 곳', v['next_note'])
        (v,) = T.where_on_route('G4_1_1')['visits']                # inside a lane the order holds
        self.assertEqual(v['next']['area'], 'G4_1_2')
        (v,) = T.where_on_route('G4_1_2')['visits']                # lane end: any other island
        self.assertIsNone(v['next'])

    def test_categories(self):
        act2 = next(a for a in T.tips()['campaign_rewards']['acts'] if a['act'] == 2)
        st = next(s for s in T._steps(T.route_of(2)) if s['zone_kr'] == '배반자의 통로')
        self.assertIn('전직', T.step_category(st, act2))
        side = {'recommended': False, 'reward_refs': []}
        self.assertEqual(T.step_category(side, act2, side=True), ['선택'])


class MapPage(unittest.TestCase):
    """Review 8796a8f: one act at a time, a picked act stays, following moves with the game log, nothing lost."""
    @classmethod
    def setUpClass(cls):
        import os
        import tempfile
        os.environ['LOCALAPPDATA'] = tempfile.mkdtemp()
        try:
            import tkinter as tk
            cls.root = tk.Tk()
        except Exception as e:                       # no display
            raise unittest.SkipTest(str(e))
        from poe2coach.ui import page_tips
        from poe2coach.ui.common import Settings

        class State:
            settings = Settings()
            zone = None

            def on_build(self, fn):
                pass
        cls.State = State
        cls.page_tips = page_tips

    @classmethod
    def tearDownClass(cls):
        cls.root.destroy()

    def page(self):
        st = self.State()
        st.settings = type(st.settings)()
        st.settings.save = lambda: None
        pg = self.page_tips.TipsPage(self.root, st)
        pg.pack(fill='both', expand=True)
        self.root.geometry('1100x700')
        self.root.update()
        return pg, st

    def texts(self, c):
        return ' '.join(c.itemcget(i, 'text') for i in c.find_all() if c.type(i) == 'text')

    def test_tabs_follow_and_pick(self):
        pg, st = self.page()
        st.zone = 'G4_2_2'
        pg.zone_changed()
        self.root.update()
        self.assertEqual(pg._act_no(), 4)                       # following: moved to act 4
        self.assertIn('여정의 끝', self.texts(pg.acts.c))
        self.assertTrue(pg.acts.c.find_withtag('here'))
        pg.pick_act(2)
        st.zone = 'G1_11'
        pg.zone_changed()
        self.root.update()
        self.assertEqual(pg._act_no(), 2)                       # picked by hand: stays
        self.assertIn('사냥터', self.texts(pg.acts_head))       # but the header still says where I am
        pg.go_here()
        self.assertEqual(pg._act_no(), 1)

    def test_header_fits_narrow(self):
        """Review a6bc89a: all six act tabs and the header lines stay inside the header at a narrow width."""
        pg, st = self.page()
        st.zone = 'G4_7'
        for w in (700, 1100):
            self.root.geometry(f'{w}x700')
            self.root.update()
            pg._draw_head()
            h = pg.acts_head
            W = h.winfo_width()
            for n in range(1, 7):
                bb = h.bbox(f'acttab{n}')
                self.assertTrue(bb and bb[2] <= W, (w, n, bb, W))
            for i in h.find_all():
                if h.type(i) == 'text':
                    self.assertLessEqual(h.bbox(i)[2], W + 2, (w, h.itemcget(i, 'text')))
            tabs = h.bbox('acttab6')
            btn = h.bbox('hbtn')
            self.assertFalse(btn[0] < tabs[2] and btn[1] < tabs[3], (w, tabs, btn))   # no overlap

    def test_hide_keeps_rewards_and_ascend(self):
        pg, st = self.page()
        pg.pick_act(1)
        before = self.texts(pg.acts.c)
        self.assertIn('진흙 토굴', before)
        pg._toggle_optional()
        after = self.texts(pg.acts.c)
        self.assertNotIn('진흙 토굴', after)                     # reward-less side trip hidden
        self.assertIn('프레이쏜', after)                         # spirit +30 side trip kept
        pg.pick_act(2)
        self.assertIn('세케마의 시련', self.texts(pg.acts.c))    # ascendancy trial kept

    def test_reward_click_ticks(self):
        pg, st = self.page()
        pg.pick_act(1)
        self.assertIn('1장 6', self.texts(pg.acts_head))
        act = pg._acts_list()[0]
        pg._toggle_done(act['rewards'][0])
        self.assertIn(pg._done_key(act['rewards'][0]), pg._done())
        self.assertIn('1장 5', self.texts(pg.acts_head))        # tab count follows the tick


if __name__ == '__main__':
    unittest.main()
