import os
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'app'))

try:
    import tkinter as tk
    _r = tk.Tk()
    _r.destroy()
    HAS_TK = True
except Exception:
    HAS_TK = False

FIX = Path(__file__).resolve().parent / 'fixtures' / 'deadeye-10div-t15.code'
STATS = {'CombinedDPS': 60000, 'Life': 1500, 'EnergyShield': 1600, 'Evasion': 5000, 'Armour': 0,
         'FireResist': 75, 'ColdResist': 60, 'LightningResist': 75, 'ChaosResist': 10}


class _Eng:
    def __init__(self, delay=0.0, fail=False):
        self.delay, self.fail = delay, fail

    def evaluate(self, xmls):
        import time
        time.sleep(self.delay)
        if self.fail:
            raise RuntimeError('boom')
        return [{'stats': dict(STATS)} for _ in xmls]


class _PartialEng:
    """Mine: resists only, no DPS numbers; reference: nothing (review 83c6c3b)."""
    def evaluate(self, xmls):
        out = [{'stats': {'FireResist': 75, 'ColdResist': 75, 'LightningResist': 75}}, {'stats': {}}]
        return (out + [{'stats': dict(out[0]['stats'])} for _ in xmls])[:len(xmls)]


@unittest.skipUnless(HAS_TK, 'no display')
class PartialStats(unittest.TestCase):
    """Through calc_gap with a partial engine answer: "판단 보류", never "16티어까지 새로 모자란 건 없어요"."""

    def setUp(self):
        self.old = os.environ.get('LOCALAPPDATA')
        os.environ['LOCALAPPDATA'] = tempfile.mkdtemp()
        from poe2coach.ui import common
        from poe2coach.build import pob_code
        self.common = common
        self.root = tk.Tk()
        self.st = common.AppState(self.root)
        self.st.engine = lambda: _PartialEng()
        self.st.build_xml = pob_code.decode(FIX.read_text(encoding='utf-8').strip())
        self.calls = []
        self._run_bg = common.run_bg
        common.run_bg = lambda root, work, done, fail=None, state=None, busy='', alive=None: self.calls.append((work, done, fail))
        from poe2coach.ui.page_waystone import WaystonePage
        self.page = WaystonePage(self.root, self.st)
        self.page._gap_init()

    def tearDown(self):
        self.common.run_bg = self._run_bg
        self.root.destroy()
        if self.old is None:
            os.environ.pop('LOCALAPPDATA', None)
        else:
            os.environ['LOCALAPPDATA'] = self.old

    def test_no_dps_is_pending(self):
        self.page.gap_tier = 1
        self.page.calc_gap()
        work, done, _f = self.calls[-1]
        done(work())
        lad = self.page.gap['ladder']
        self.assertIsNone(lad['wall'])
        c = tk.Canvas(self.root, width=900, height=200)
        self.page._draw_ladder_steps(c, 0, 0, 880, lad, 1)
        text = ' '.join(c.itemcget(i, 'text') for i in c.find_all() if c.type(i) == 'text')
        self.assertIn('보류', text)
        self.assertNotIn('새로 모자란 건 없어요', text)


@unittest.skipUnless(HAS_TK, 'no display')
class LateAnswers(unittest.TestCase):
    """review 0aca719: slow T10, fast T11, then T10 finishes -> the screen keeps T11."""

    def setUp(self):
        self.old = os.environ.get('LOCALAPPDATA')
        os.environ['LOCALAPPDATA'] = tempfile.mkdtemp()
        from poe2coach.ui import common
        from poe2coach.build import pob_code
        self.common = common
        self.root = tk.Tk()
        self.st = common.AppState(self.root)
        self.st.engine = lambda: _Eng()
        self.st.build_xml = pob_code.decode(FIX.read_text(encoding='utf-8').strip())
        self.calls = []
        self._run_bg = common.run_bg
        common.run_bg = lambda root, work, done, fail=None, state=None, busy='', alive=None: self.calls.append((work, done, fail))
        from poe2coach.ui.page_waystone import WaystonePage
        self.page = WaystonePage(self.root, self.st)
        self.page._gap_init()

    def tearDown(self):
        self.common.run_bg = self._run_bg
        self.root.destroy()
        if self.old is None:
            os.environ.pop('LOCALAPPDATA', None)
        else:
            os.environ['LOCALAPPDATA'] = self.old

    def ask(self, tier):
        self.page.gap_tier = tier
        self.page.calc_gap()
        return self.calls[-1]

    def test_newest_request_wins_whatever_order_they_finish(self):
        slow, fast = self.ask(10), self.ask(11)
        fast[1](fast[0]())
        self.assertEqual(self.page.gap['tier'], 11)
        slow[1](slow[0]())                          # T10 finishes last
        self.assertEqual(self.page.gap['tier'], 11)

    def test_same_conditions_twice_keeps_the_second(self):
        a, b = self.ask(15), self.ask(15)
        rb = b[0]()
        b[1](rb)
        first = self.page.gap
        a[1](a[0]())
        self.assertIs(self.page.gap, first)

    def test_mine_flag_is_taken_at_start(self):
        self.st.settings.build_is_mine = False
        a = self.ask(15)
        self.st.settings.build_is_mine = True       # changed while calculating
        a[1](a[0]())
        self.assertFalse(self.page.gap['mine'])      # the result says what it was computed from


@unittest.skipUnless(HAS_TK, 'no display')
class WhoseGear(unittest.TestCase):
    """home 1.8.9: a guide .build file ticked "내 캐릭터" must not call its gear or passives mine."""

    def setUp(self):
        self.old = os.environ.get('LOCALAPPDATA')
        os.environ['LOCALAPPDATA'] = tempfile.mkdtemp()
        from poe2coach.ui import common
        self.root = tk.Tk()
        self.st = common.AppState(self.root)
        self.st.build_xml = b'<x/>'
        self.page = type('P', (), {'game_builds': []})()
        self.st.app = type('A', (), {'pages': {'빌드': self.page}})()

    def tearDown(self):
        self.root.destroy()
        if self.old is None:
            os.environ.pop('LOCALAPPDATA', None)
        else:
            os.environ['LOCALAPPDATA'] = self.old

    def test_build_file_is_never_my_gear(self):
        self.st.settings.build_is_mine = True
        self.page.game_builds = ['stage']
        self.assertFalse(self.st.gear_is_mine())
        s = self.st.input_summary()
        self.assertIn('패시브: 빌드 파일', s)
        self.assertIn('장비: 빌드 파일 장비', s)
        self.st.gear_put = 3
        self.assertIn('내 장비 3칸 + 나머지는 빌드 파일 장비', self.st.input_summary())

    def test_my_own_code_is_mine(self):
        self.st.settings.build_is_mine = True
        self.page.game_builds = []
        self.assertTrue(self.st.gear_is_mine())
        self.assertIn('장비: 내 캐릭터 장비', self.st.input_summary())


@unittest.skipUnless(HAS_TK, 'no display')
class LateAnswersRealQueue(unittest.TestCase):
    """review d578430: the real run_bg queue; a late T10 (success or failure) leaves T11's card and status alone."""

    def setUp(self):
        self.old = os.environ.get('LOCALAPPDATA')
        os.environ['LOCALAPPDATA'] = tempfile.mkdtemp()
        from poe2coach.ui import common
        from poe2coach.build import pob_code
        self.common = common
        self.root = tk.Tk()
        self.st = common.AppState(self.root)
        self.st.build_xml = pob_code.decode(FIX.read_text(encoding='utf-8').strip())
        from poe2coach.ui import page_waystone
        self.pw = page_waystone
        self.page = page_waystone.WaystonePage(self.root, self.st)
        self.page._gap_init()

    def tearDown(self):
        self.root.destroy()
        if self.old is None:
            os.environ.pop('LOCALAPPDATA', None)
        else:
            os.environ['LOCALAPPDATA'] = self.old

    def go(self, tier, eng):
        import time
        self.st.engine = lambda: eng
        self.page.gap_tier = tier
        self.page.calc_gap()
        time.sleep(0.3)                              # its thread has picked its engine

    def pump_until(self, cond, secs=20):
        import time
        end = time.time() + secs
        while time.time() < end and not cond():
            self.common.pump_results()
            self.root.update()
            time.sleep(0.05)

    def _run(self, late_fails):
        import time
        from tkinter import messagebox
        shown = []
        old = messagebox.showwarning
        messagebox.showwarning = lambda *a, **k: shown.append(a)
        try:
            self.go(10, _Eng(delay=2.0, fail=late_fails))
            self.go(11, _Eng())
            self.pump_until(lambda: self.page.gap is not None)
            self.assertEqual(self.page.gap['tier'], 11)
            self.st.status('T11 card')
            time.sleep(2.2)                          # T10 finishes now
            self.pump_until(lambda: False, secs=1)
            self.assertEqual(self.page.gap['tier'], 11)
            self.assertEqual(self.st.status_var.get(), 'T11 card')
            self.assertEqual(shown, [])
        finally:
            messagebox.showwarning = old

    def test_late_success(self):
        self._run(False)

    def test_late_failure(self):
        self._run(True)


if __name__ == '__main__':
    unittest.main()
