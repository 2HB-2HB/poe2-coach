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


if __name__ == '__main__':
    unittest.main()
