"""Campaign zone guide: data, last area from the end of the log, and the 레벨 가이드 zone cards."""
import os
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'app'))

from poe2coach import campaign as C  # noqa: E402

T = '2026/12/19 12:00:00 123456 cff945b9 '


def area(aid, lvl, seed):
    return f'{T}[DEBUG Client 1234] Generating level {lvl} area "{aid}" with seed {seed}'


class Data(unittest.TestCase):
    def test_zones_and_rewards(self):
        z = C.zone('G1_11')
        self.assertEqual(z['kr'], '사냥터')
        self.assertEqual(C.act_label(z), '1장')
        self.assertIn('까마귀종', z['bosses_kr'])
        r = C.key_rewards(z)
        self.assertEqual(r[0]['kind'], 'passive')
        self.assertIn('까마귀종', C.reward_line(r[0]))
        self.assertIsNone(C.zone('MapBluff'))
        self.assertIsNone(C.zone('HideoutFelled'))
        # every zone has a Korean name and no page junk in the boss list
        for k, a in C.data()['areas'].items():
            self.assertTrue(a['kr'], k)
            self.assertNotIn('Tags', a['bosses_kr'], k)
        # passive points of act 1: Crowbell + Una's lute; required quests in order with Korean names
        act1 = [a['kr'] for _k, a, r in C.act_rewards(z) if r['kind'] == 'passive']
        self.assertEqual(act1, ['사냥터', '오검 농지'])
        cis = C.key_rewards(C.zone('G5_3_1'))          # quest item reward (review c35f41a)
        self.assertEqual([r['kind'] for r in cis], ['life'])
        self.assertIn('엘위니언', C.reward_line(cis[0]))
        act5 = [k for k, _a, r in C.act_rewards(C.zone('G5_4')) if k == 'G5_3_1']
        self.assertEqual(len(act5), 1)
        qs = C.required_quests(z)
        self.assertEqual(qs[0], '클리어펠을 향해')
        self.assertTrue(all(q for q in qs))

    def test_last_area_from_end_of_file(self):
        p = Path(tempfile.mkdtemp()) / 'Client.txt'
        p.write_text('\n'.join([area('G1_1', 1, 1), 'noise', area('G1_2', 2, 5), 'more']) + '\n', encoding='utf-8')
        self.assertEqual(C.last_area(p), ('G1_2', 2))
        self.assertIsNone(C.last_area(p.with_name('none.txt')))


class Page(unittest.TestCase):
    def test_zone_cards_and_ticks(self):
        import tkinter as tk
        os.environ['LOCALAPPDATA'] = tempfile.mkdtemp()
        try:
            root = tk.Tk()
        except tk.TclError:
            self.skipTest('no display')
        try:
            from poe2coach.ui.app import App
            app = App(root)
            p = Path(tempfile.mkdtemp()) / 'Client.txt'
            p.write_text(area('G1_town', 15, 3) + '\n', encoding='utf-8')
            app.state.settings.client_log_path = str(p)
            app.start_client_log()
            self.assertEqual(app.state.zone, 'G1_town')       # known at start from the end of the file
            with open(p, 'a', encoding='utf-8') as f:
                f.write(area('G1_11', 10, 9) + '\n')
            app._client_log_tick()
            self.assertEqual((app.state.zone, app.state.zone_level), ('G1_11', 10))
            self.assertIn('꼭 챙기기', app.state.status_var.get())
            g = app.pages['레벨 가이드']
            g.show()
            titles = [s[0] for s in g.cards.sections]
            self.assertTrue(titles[0].startswith('지금 지역: 사냥터'))
            here = g.cards.sections[0][2]
            tip = next(t for t in here if '꼭 챙기기' in t.when)
            g._toggle_done(tip)
            titles = [s[0] for s in g.cards.sections]
            self.assertTrue(any(t.endswith('챙긴 것') for t in titles))
        finally:
            root.destroy()


if __name__ == '__main__':
    unittest.main()
