"""A line the coach translated but the PoB2 engine can't apply is reported per slot (review ad6c151): the bundled
v0.26.0 has no rule for "Spells have +0.1 seconds to Total Cast Time"."""
import os
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'app'))
FIX = ROOT / 'tests' / 'fixtures'

from poe2coach.build import pob_code  # noqa: E402

POB = os.environ.get('POE2COACH_POB') or (str(ROOT / 'pob2') if (ROOT / 'pob2' / 'src').is_dir() else '')
LUAJIT = os.environ.get('POE2COACH_LUAJIT') or None

GLOVES = """Rarity: Unique
Doedre's Tenure
Stitched Gloves
Energy Shield: 30
--------
+25 to maximum Energy Shield
100% increased Spell Damage
+12 to Intelligence
Spells have +0.1 seconds to Total Cast Time"""


class Helper(unittest.TestCase):
    def test_engine_ignored(self):
        try:
            from poe2coach.ui.page_build import engine_ignored
        except ImportError:                      # no tkinter
            self.skipTest('no tkinter')
        self.assertEqual(engine_ignored({'ignored': {'Gloves': 1}}), {'Gloves': 1})
        self.assertEqual(engine_ignored({'ignored': []}), {})
        self.assertEqual(engine_ignored(None), {})


class Verdict(unittest.TestCase):
    """Review 9bed4c8: a line PoB2 skips on the item worn in the compared slot holds the swap verdict."""
    def res(self, **kw):
        rows = [{'key': 'CombinedDPS', 'pct': 10.0, 'before': 100, 'after': 110, 'name': 'DPS'},
                {'key': 'TotalEHP', 'pct': 0.0, 'before': 100, 'after': 100, 'name': 'EHP'}]
        return dict(rows=rows, mine=True, **kw)

    def test_slot_warning_holds(self):
        from poe2coach import evaluate
        v = evaluate.swap_verdict(self.res(slot_warnings=['Spells have +0.1 seconds to Total Cast Time']))
        self.assertEqual(v['style'], 'warn')
        self.assertIn('엔진 미지원 1줄', v['short'])

    def test_other_slot_makes_reference_verdict(self):
        """Review 0559fc0: a fixed cast time on another slot can flip the result, so no green verdict."""
        from poe2coach import evaluate
        v = evaluate.swap_verdict(self.res(baseline_warnings=['x'], slot_warnings=[]))
        self.assertEqual(v['short'], '참고 · 교체 추천')
        self.assertEqual(v['style'], 'warn')
        self.assertEqual(evaluate.swap_verdict(self.res())['style'], 'good')

    def test_reference_shows_both(self):
        from poe2coach.ui import page_build

        class P:
            game_builds = None
            mine = type('V', (), {'get': lambda self: True})()
            state = type('S', (), {'gear_partial': {'Ring 1': 2}, 'build_stats': {'ignored': {'Gloves': 1}}})()
        text = page_build.BuildPage._reference(P())
        self.assertIn('미번역 2줄', text)
        self.assertIn('계산 엔진이 모르는 옵션 1줄', text)
        P.state = type('S', (), {'gear_partial': {}, 'build_stats': {'ignored': {}}})()
        self.assertEqual(page_build.BuildPage._reference(P()), '')


@unittest.skipUnless(POB and (LUAJIT or os.name == 'nt'), 'PoB2 engine not configured')
class Engine(unittest.TestCase):
    def test_unparsed_line_counted(self):
        from poe2coach.engine import pob
        e = pob.Engine(Path(POB), Path(LUAJIT) if LUAJIT else None)
        xml = (FIX / 'ranger62.xml').read_bytes()
        plain, gloved = e.evaluate([xml, pob_code.with_items(xml, {'Gloves': GLOVES})])
        self.assertFalse(plain.get('ignored'))
        parser = (Path(POB) / 'src' / 'Modules' / 'ModParser.lua').read_text(encoding='utf-8', errors='replace')
        if 'total cast time' in parser.lower():
            self.assertFalse(gloved.get('ignored'))           # a newer engine applies it
        else:
            self.assertEqual(gloved.get('ignored'), {'Gloves': 1})

    def test_compare_against_unknown_line(self):
        from poe2coach.engine import pob
        e = pob.Engine(Path(POB), Path(LUAJIT) if LUAJIT else None)
        gloved = pob_code.with_items((FIX / 'ranger62.xml').read_bytes(), {'Gloves': GLOVES})
        res = e.compare_item(gloved, GLOVES.replace("Doedre's Tenure", "Doedre's Tenure Copy").replace(
            '\nSpells have +0.1 seconds to Total Cast Time', ''), 'Gloves')
        parser = (Path(POB) / 'src' / 'Modules' / 'ModParser.lua').read_text(encoding='utf-8', errors='replace')
        if 'total cast time' in parser.lower():
            self.assertFalse(res.get('slot_warnings'))
        else:
            self.assertEqual(len(res.get('slot_warnings') or []), 1, res)
            self.assertFalse(res.get('baseline_warnings'))         # the slot's own line is not counted twice

    def test_two_unknown_lines_counted(self):
        """Review 0559fc0: every skipped line of the worn item counts, not only the first."""
        from poe2coach.engine import pob
        e = pob.Engine(Path(POB), Path(LUAJIT) if LUAJIT else None)
        two = GLOVES + '\nThis Line Means Nothing To Path Of Building'
        gloved = pob_code.with_items((FIX / 'ranger62.xml').read_bytes(), {'Gloves': two})
        res = e.compare_item(gloved, GLOVES.replace("Doedre's Tenure", "Doedre's Tenure Copy").replace(
            '\nSpells have +0.1 seconds to Total Cast Time', ''), 'Gloves')
        parser = (Path(POB) / 'src' / 'Modules' / 'ModParser.lua').read_text(encoding='utf-8', errors='replace')
        want = 1 if 'total cast time' in parser.lower() else 2
        self.assertEqual(len(res.get('slot_warnings') or []), want, res)


if __name__ == '__main__':
    unittest.main()
