"""PoB2 v0.27+ keeps campaign quest rewards as tree nodes; OCR script/error wording (home 2026-12-21)."""
import re
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'app'))

from poe2coach.engine import pob          # noqa: E402
from poe2coach.win import winapi          # noqa: E402

TREE = '''return {
\tnodes={
\t\t[7753]={
\t\t\tconnections={
\t\t\t},
\t\t\tisFreeAllocate=true,
\t\t\tisQuestReward=true,
\t\t\tname="Uhtred's Boon",
\t\t\tstats={
\t\t\t\t[1]="+10 to Spirit"
\t\t\t},
\t\t},
\t\t[7855]={
\t\t\tisMultipleChoiceVariant=true,
\t\t\tisQuestReward=true,
\t\t\tname="Tattoo of Ngamahu",
\t\t},
\t\t[14354]={
\t\t\tisQuestReward=true,
\t\t\tname="Gemrot Skull",
\t\t},
\t\t[100]={
\t\t\tname="Plain",
\t\t},
\t}
}
'''


class QuestNodes(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        src = Path(self.tmp.name) / 'src'
        (src / 'TreeData' / '1_0').mkdir(parents=True)
        (src / 'TreeData' / '1_0' / 'tree.lua').write_text(TREE, encoding='utf-8')
        self.src = src

    def tearDown(self):
        self.tmp.cleanup()

    def test_found(self):
        free, every = pob.quest_nodes(self.src)
        self.assertEqual(free, ('7753', '14354'))           # the tattoo is a choice: left to the player
        self.assertEqual(every, {'7753', '7855', '14354'})

    def test_old_pob_has_none(self):
        self.assertEqual(pob.quest_nodes(Path(self.tmp.name) / 'nothing'), ((), frozenset()))

    def test_added_once_only_to_1_0_specs(self):
        free, every = pob.quest_nodes(self.src)
        xml = b'<B><Spec treeVersion="1_0" nodes="1,2"/><Spec nodes="5" treeVersion="0_4"/></B>'
        out = pob.with_quest_rewards(xml, free, every)
        self.assertIn(b'nodes="1,2,7753,14354"', out)
        self.assertIn(b'nodes="5"', out)
        own = b'<Spec treeVersion="1_0" nodes="1,7855"/>'           # the player's own quest choice: untouched
        self.assertEqual(pob.with_quest_rewards(own, free, every), own)

    def test_engine_prepare(self):
        e = pob.Engine(self.src.parent)
        self.assertIn(b'7753', e.prepare(b'<Spec treeVersion="1_0" nodes="1"/>'))


class Ocr(unittest.TestCase):
    def test_loop_names_do_not_reuse_int_params(self):
        """PowerShell names ignore case: a loop variable $w was the [int]$W parameter (OcrWord -> Int32 error)."""
        text = (ROOT / 'app' / 'poe2coach' / 'win' / 'ocr.ps1').read_text(encoding='utf-8-sig')
        params = {p.lower() for p in re.findall(r'\[\w+\]\$(\w+)', text.split('\n', 1)[0])}
        loops = {v.lower() for v in re.findall(r'foreach\s*\(\s*\$(\w+)\s+in', text, re.I)}
        self.assertFalse(params & loops, params & loops)

    def test_error_wording(self):
        self.assertIn('다운로드', winapi.ocr_error_text('Windows OCR language unavailable. Install ...'))
        msg = winapi.ocr_error_text('ForEach-Object : cannot convert OcrWord to Int32')
        self.assertIn('Windows 설정 문제는 아니에요', msg)
        self.assertNotIn('다운로드', msg)


    def test_kinds(self):
        self.assertTrue(winapi.ocr_language_missing('Windows OCR language unavailable.'))
        self.assertFalse(winapi.ocr_language_missing('cannot convert OcrWord to Int32'))
        self.assertTrue(issubclass(winapi.OcrLanguageMissing, RuntimeError))
        src = (ROOT / 'app' / 'poe2coach' / 'ui' / 'app.py').read_text(encoding='utf-8')
        self.assertIn("isinstance(exc, winapi.OcrLanguageMissing)", src)   # F6 keeps which failure it was



class F6NodeNeedsTreeWindow(unittest.TestCase):
    def test_near_node_name_alone_is_not_enough(self):
        """Character window stat words are also small-node names: F6 must see the tree window in the same picture."""
        src = (ROOT / 'app' / 'poe2coach' / 'ui' / 'app.py').read_text(encoding='utf-8')
        body = src.split('def _smart_rest', 1)[1].split('def _ask_marks', 1)[0]
        self.assertIn("if near and not tree_open", body)
        self.assertNotIn('self._ask_marks(ctx, cands, text, shot, None)', body)


if __name__ == '__main__':
    unittest.main()
