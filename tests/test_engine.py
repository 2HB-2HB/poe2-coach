"""PoB2 engine tests. Need a PoB2 folder and (off Windows) a LuaJIT with PoB2's syntax:
set POE2COACH_POB and (Linux) POE2COACH_LUAJIT. On Windows only POE2COACH_POB (or the bundled pob2 folder)."""
import os
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'app'))
FIX = ROOT / 'tests' / 'fixtures'

from poe2coach.engine import pob                                       # noqa: E402
from poe2coach.build import pob_code                                    # noqa: E402
from poe2coach.items import reader                                      # noqa: E402

POB = os.environ.get('POE2COACH_POB') or (str(ROOT / 'pob2') if (ROOT / 'pob2' / 'src').is_dir() else '')
LUAJIT = os.environ.get('POE2COACH_LUAJIT') or None


@unittest.skipUnless(POB and (LUAJIT or os.name == 'nt'), 'PoB2 engine not configured')
class Engine(unittest.TestCase):
    def setUp(self):
        self.e = pob.Engine(Path(POB), Path(LUAJIT) if LUAJIT else None)
        self.xml = (FIX / 'ranger62.xml').read_bytes()

    def test_eval_and_level(self):
        a, b = self.e.evaluate([self.xml, pob_code.with_level(self.xml, 70)])
        self.assertGreater(a['stats']['CombinedDPS'], 0)
        self.assertGreater(b['stats']['Life'], a['stats']['Life'])

    def test_compare_korean_quiver(self):
        it = reader.read((FIX / 'poe2-quiver-ko-1-0-detailed.txt').read_text(encoding='utf-8'))
        r = self.e.compare_item(self.xml, reader.english_for_pob(it), 'Weapon 2')
        self.assertIn('CombinedDPS', r['delta'])
        self.assertGreater(r['delta']['CombinedDPS']['diff'], 0)


if __name__ == '__main__':
    unittest.main()
