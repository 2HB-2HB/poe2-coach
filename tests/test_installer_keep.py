"""Installer KeepPrevEngine run as a failure matrix (review 16037d8), with tests/nsis_keep_sim.py on real folders.

A = the engine now installed (pob2), B = an older whole engine already kept (pob2.prev or pob2.prev.old).
Whatever fails or stops, pob2 stays A, and a whole B is never lost unless a whole A took its place as pob2.prev.
"""
import itertools
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'tests'))
sys.path.insert(0, str(ROOT / 'app'))

from nsis_keep_sim import Aborted, Killed, Sim  # noqa: E402

NSI = (ROOT / 'installer' / 'poe2coach.nsi').read_text(encoding='utf-8')
FILES = ('src/HeadlessWrapper.lua', 'src/Launch.lua', 'src/Modules/Main.lua', 'src/Modules/CalcOffence.lua',
         'runtime/lua/dkjson.lua', 'runtime/lua51.dll', 'src/TreeData/1_0/tree.lua')


def engine(root: Path, tag: str, missing=()):
    for f in FILES:
        if f in missing:
            continue
        p = root / f
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(tag, encoding='utf-8')


def whole(root: Path):
    """'A'/'B' when every file is there with one tag, else None."""
    tags = {(root / f).read_text(encoding='utf-8') for f in FILES if (root / f).is_file()}
    n = sum((root / f).is_file() for f in FILES)
    return tags.pop() if n == len(FILES) and len(tags) == 1 else None


# starting states: (pob2.prev, pob2.prev.old) each None / 'B' whole / 'half' (HeadlessWrapper only, the review's
# mixed case) / 'wrapper-B' (B files but CalcOffence missing)
STATES = [None, 'B', 'half', 'nocalc', 'nomain']


def make(d: Path, prev, old):
    engine(d / 'pob2', 'A')
    for name, st in (('pob2.prev', prev), ('pob2.prev.old', old)):
        if st == 'B':
            engine(d / name, 'B')
        elif st == 'half':
            engine(d / name, 'B', missing=FILES[1:])
        elif st == 'nocalc':
            engine(d / name, 'B', missing=('src/Modules/CalcOffence.lua',))
        elif st == 'nomain':                  # review f17a2ac: both old markers there, Main.lua missing
            engine(d / name, 'B', missing=('src/Modules/Main.lua',))


class KeepPrevEngineMatrix(unittest.TestCase):
    def run_case(self, prev, old, **kw):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        d = Path(tmp.name)
        make(d, prev, old)
        sim = Sim(NSI, d, **kw)
        try:
            sim.call('KeepPrevEngine')
            out = 'ok'
        except Aborted:
            out = 'abort'
        except Killed:
            out = 'killed'
        return d, out, sim

    def check(self, d, out, had_b, label):
        self.assertEqual(whole(d / 'pob2'), 'A', label)                        # the install itself untouched
        kept = {whole(d / 'pob2.prev'), whole(d / 'pob2.prev.old')}
        if out == 'ok':
            self.assertEqual(whole(d / 'pob2.prev'), 'A', label)               # success = A is the way back
            self.assertFalse((d / 'pob2.prev.new').exists(), label)
            self.assertFalse((d / 'pob2.prev.old').exists(), label)
        elif had_b:
            self.assertIn('B', kept, label)                                   # stopped: the old way back kept

    def test_every_start_state_with_no_failure_ends_with_a_as_the_way_back(self):
        for prev, old in itertools.product(STATES, STATES):
            d, out, _ = self.run_case(prev, old)
            self.assertEqual(out, 'ok', (prev, old))
            self.check(d, out, 'B' in (prev, old), (prev, old))

    def test_review_mixed_state_keeps_the_whole_old_backup(self):
        """pob2.prev has only HeadlessWrapper.lua, pob2.prev.old is a whole B, and promoting fails: B survives."""
        for prev in ('half', 'nocalc', 'nomain'):
            for n in range(1, 6):
                d, out, _ = self.run_case(prev, 'B', fail_rename={n})
                self.check(d, out, True, (prev, n, out))
                self.assertNotEqual(out, 'killed')

    def test_any_single_rename_or_copy_failure(self):
        for prev, old in itertools.product(STATES, STATES):
            for n in range(1, 6):
                for kw in ({'fail_rename': {n}}, {'fail_copy': {n}}):
                    d, out, _ = self.run_case(prev, old, **kw)
                    self.check(d, out, 'B' in (prev, old), (prev, old, kw, out))

    def test_killed_at_any_step_then_run_again(self):
        """A run stopped at any disk change, then a normal run: the second run still ends with A kept, and at
        no point in between is a whole B (or, once it's in, the whole A copy) the only copy deleted."""
        for prev, old in itertools.product(STATES, STATES):
            for k in range(1, 14):
                d, out, _ = self.run_case(prev, old, kill_at=k)
                self.check(d, out, 'B' in (prev, old), (prev, old, k, out))
                if out != 'killed':
                    continue
                sim = Sim(NSI, d)
                sim.call('KeepPrevEngine')
                self.check(d, 'ok', True, (prev, old, k, 'rerun'))

    def test_a_broken_install_is_not_kept(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        d = Path(tmp.name)
        engine(d / 'pob2', 'A', missing=('src/Modules/CalcOffence.lua',))
        engine(d / 'pob2.prev', 'B')
        Sim(NSI, d).call('KeepPrevEngine')
        self.assertEqual(whole(d / 'pob2.prev'), 'B')                          # half A never replaces whole B


class PreviousEngineChoice(unittest.TestCase):
    def test_way_back_needs_the_same_files_as_the_installer(self):
        from poe2coach.engine.pob import ENGINE_DIRS, ENGINE_FILES, WINDOWS_FILES, whole_engine
        from poe2coach.ui.common import previous_pob
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        d = Path(tmp.name)
        engine(d / 'pob2', 'A')
        for miss in ('src/Modules/CalcOffence.lua', 'src/Modules/Main.lua', 'src/Launch.lua', 'runtime/lua/dkjson.lua'):
            import shutil
            shutil.rmtree(d / 'pob2.prev', ignore_errors=True)
            engine(d / 'pob2.prev', 'B', missing=(miss,))
            self.assertIsNone(previous_pob(d / 'pob2'), miss)
        shutil.rmtree(d / 'pob2.prev')
        engine(d / 'pob2.prev', 'B')
        self.assertEqual(previous_pob(d / 'pob2'), d / 'pob2.prev')
        (d / 'pob2.prev' / 'runtime' / 'lua51.dll').unlink()
        self.assertFalse(whole_engine(d / 'pob2.prev', windows=True))          # Windows needs the DLL too
        fn = NSI[NSI.index('Function IsWholeEngine'):]
        fn = fn[:fn.index('FunctionEnd')]
        for f in ENGINE_FILES + WINDOWS_FILES:                                  # one list on both sides
            self.assertIn('"$R7\\' + f.replace('/', '\\') + '"', fn)
        for p in ENGINE_DIRS:
            self.assertIn('"$R7\\' + p.replace('/', '\\') + '\\*.*"', fn)

    def test_engine_check_passes_exactly_when_whole(self):
        from poe2coach.engine.pob import Engine, EngineError, whole_engine
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        d = Path(tmp.name)
        engine(d / 'ok', 'A')
        engine(d / 'bad', 'A', missing=('src/Modules/Main.lua',))
        lj = d / 'luajit'
        lj.write_text('')
        self.assertTrue(whole_engine(d / 'ok'))
        Engine(d / 'ok', luajit=lj).check()
        self.assertFalse(whole_engine(d / 'bad'))
        with self.assertRaises(EngineError):
            Engine(d / 'bad', luajit=lj).check()


if __name__ == '__main__':
    unittest.main()
