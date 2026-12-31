"""Review 4aacdae: gear with an untranslated line is left out of PoB2 in part, so the build tab's result line says
"참고값 · 미번역 N줄 제외" for every calculation of that gear (restart, stage change, setting switch), never the
green "내 캐릭터 기준"; a fully read replacement clears it; a loose jewel never counts."""
import os
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'app'))

try:
    import tkinter as tk
    _r = tk.Tk()
    _r.destroy()
    HAS_TK = True
except Exception:
    HAS_TK = False

FIX = ROOT / 'tests' / 'fixtures' / 'deadeye-10div-t15.code'
HELM = ('아이템 종류: 투구\n아이템 희귀도: 희귀\n폭풍 왕관\n악령술의 티아라\n--------\n아이템 레벨: 80\n--------\n'
        '최대 생명력 +80\n냉기 저항 +35%\n')
ODD = HELM + '코치가 모르는 신비한 옵션 3\n'
JEWEL = ('아이템 종류: 주얼\n아이템 희귀도: 희귀\n둠 별\n루비\n--------\n아이템 레벨: 80\n--------\n'
         '최대 생명력 4% 증가\n코치가 모르는 신비한 옵션 3\n--------\n패시브 스킬 트리의 할당된 주얼 소켓에 장착합니다.\n')


@unittest.skipUnless(HAS_TK, 'no display')
class PartialGear(unittest.TestCase):
    def setUp(self):
        self.old = os.environ.get('LOCALAPPDATA')
        os.environ['LOCALAPPDATA'] = tempfile.mkdtemp()
        from poe2coach.ui import common
        from poe2coach.build import pob_code
        self.pob = pob_code
        self.root = tk.Tk()
        self.st = common.AppState(self.root)
        self.st.settings.use_my_gear = True
        self.st.settings.build_is_mine = True
        self.xml = pob_code.decode(FIX.read_text(encoding='utf-8').strip())

    def tearDown(self):
        self.root.destroy()
        if self.old is None:
            os.environ.pop('LOCALAPPDATA', None)
        else:
            os.environ['LOCALAPPDATA'] = self.old

    def load(self):
        self.st.set_build(self.xml, self.pob.summary(self.xml))

    def test_partial_kept_on_every_calculation_and_cleared_by_full_copy(self):
        from poe2coach import gear_store
        gear_store.put('Helmet', ODD, '폭풍 왕관')
        gear_store.put('Jewel ?1', JEWEL, '둠 별')                  # loose: not calculated, never counted
        for _ in range(2):                                         # a reload (restart / stage change) says it again
            self.load()
            self.assertEqual(self.st.gear_partial, {'Helmet': 1})
            self.assertIn('미번역 1줄 제외', self.st.input_summary())
        detail = gear_store.unread_detail({'Helmet'})                # the "which lines?" list (home 2.9.5)
        self.assertEqual(list(detail), ['Helmet'])
        self.assertEqual(len(detail['Helmet']), 1)
        from poe2coach.ui.page_build import BuildPage
        page = BuildPage.__new__(BuildPage)
        page.state, page.game_builds = self.st, []
        page.mine = tk.BooleanVar(self.root, value=True)
        ref = page._reference()
        self.assertIn('참고값', ref)
        self.assertIn('투구', ref)
        gear_store.put('Helmet', HELM, '폭풍 왕관')                  # fully read copy: the warning goes
        self.load()
        self.assertEqual(self.st.gear_partial, {})
        self.assertEqual(page._reference(), '')

    def test_switched_off_gear_has_no_warning(self):
        from poe2coach import gear_store
        gear_store.put('Helmet', ODD, '폭풍 왕관')
        self.st.settings.use_my_gear = False
        self.load()
        self.assertEqual(self.st.gear_partial, {})


if __name__ == '__main__':
    unittest.main()
