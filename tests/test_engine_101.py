"""PoB2 v0.28.0 engine (2.9.5): 1.0.1 numbers, which engine folder is used, tree file, download filter."""
import hashlib
import os
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'app'))

from poe2coach.engine import pob  # noqa: E402

POB = os.environ.get('POE2COACH_POB') or (str(ROOT / 'pob2') if (ROOT / 'pob2' / 'src').is_dir() else '')
TREE = os.environ.get('POE2COACH_TREE', '')


def fake_pob(root: Path, version: str, complete=True) -> Path:
    src = root / 'src'
    for n in ('HeadlessWrapper.lua', 'Launch.lua', 'Modules/Main.lua', 'Modules/CalcOffence.lua'):
        if complete:
            (src / n).parent.mkdir(parents=True, exist_ok=True)
            (src / n).write_text('--', encoding='utf-8')
    (src / 'TreeData' / '1_0').mkdir(parents=True, exist_ok=True)
    (root / 'runtime' / 'lua').mkdir(parents=True, exist_ok=True)
    (root / 'runtime' / 'lua' / 'dkjson.lua').write_text('--', encoding='utf-8')
    (root / 'POE2COACH_VERSION.txt').write_text(version, encoding='utf-8')
    return root


class PickEngine(unittest.TestCase):
    def setUp(self):
        from poe2coach.ui.common import pick_pob
        self.pick = pick_pob
        self.tmp = Path(tempfile.mkdtemp())
        self.bundled = fake_pob(self.tmp / 'bundled', 'v0.28.0')
        self.lj = self.tmp / 'luajit'
        self.lj.write_text('', encoding='utf-8')

    def test_no_setting_uses_bundled(self):
        self.assertEqual(self.pick('', self.bundled, self.lj), self.bundled)

    def test_older_download_loses_to_new_installer(self):
        old = fake_pob(self.tmp / 'mine', 'v0.26.0')
        self.assertEqual(self.pick(str(old), self.bundled, self.lj, own=old), self.bundled)

    def test_newer_download_kept(self):
        mine = fake_pob(self.tmp / 'mine', 'v0.29.0')
        self.assertEqual(self.pick(str(mine), self.bundled, self.lj, own=mine), mine)

    def test_older_folder_picked_by_hand_kept(self):
        """The way back: 이전 엔진으로 (pob2.prev) or any folder picked by hand is used as chosen."""
        prev = fake_pob(self.tmp / 'pob2.prev', 'v0.26.0')
        self.assertEqual(self.pick(str(prev), self.bundled, self.lj, own=self.tmp / 'own'), prev)

    def test_previous_engine_found(self):
        from poe2coach.ui.common import previous_pob
        b = fake_pob(self.tmp / 'inst' / 'pob2', 'v0.28.0')
        self.assertIsNone(previous_pob(b))
        prev = fake_pob(self.tmp / 'inst' / 'pob2.prev', 'v0.26.0')
        self.assertEqual(previous_pob(b), prev)

    def test_same_version_keeps_setting(self):
        mine = fake_pob(self.tmp / 'mine', 'v0.28.0')
        self.assertEqual(self.pick(str(mine), self.bundled, self.lj), mine)

    def test_broken_setting_falls_back(self):
        broken = fake_pob(self.tmp / 'mine', 'v0.30.0', complete=False)
        self.assertEqual(self.pick(str(broken), self.bundled, self.lj), self.bundled)

    def test_broken_bundled_keeps_setting(self):
        """The way back: a working older engine chosen in settings is used if the new bundled one is broken."""
        mine = fake_pob(self.tmp / 'mine', 'v0.26.0')
        broken = fake_pob(self.tmp / 'b2', 'v0.28.0', complete=False)
        self.assertEqual(self.pick(str(mine), broken, self.lj), mine)


class EngineNote(unittest.TestCase):
    """Settings say which engine is really used and why (review ae3ea53)."""
    def setUp(self):
        from poe2coach.ui.common import engine_note
        self.note = engine_note
        self.tmp = Path(tempfile.mkdtemp())
        self.bundled = fake_pob(self.tmp / 'inst' / 'pob2', 'v0.28.0')
        self.lj = self.tmp / 'luajit'
        self.lj.write_text('', encoding='utf-8')

    def test_bundled(self):
        self.assertEqual(self.note('', self.bundled, self.lj), '내장 엔진 사용 중 (공식 PoB2 v0.28.0)')

    def test_old_download_replaced(self):
        own = fake_pob(self.tmp / 'own', 'v0.26.0')
        n = self.note(str(own), self.bundled, self.lj, own=own)
        self.assertIn('v0.28.0', n)
        self.assertIn('v0.26.0', n)
        self.assertIn('설정 폴더 대신', n)

    def test_broken_folder(self):
        broken = fake_pob(self.tmp / 'x', 'v0.29.0', complete=False)
        self.assertIn('쓸 수 없는 상태', self.note(str(broken), self.bundled, self.lj))

    def test_download_missing_files_is_broken_not_older(self):
        """Review 2e87e50: HeadlessWrapper.lua there but other files missing -> 'cannot be used', not 'older'."""
        own = fake_pob(self.tmp / 'own', 'v0.26.0')
        (own / 'src' / 'Launch.lua').unlink()
        n = self.note(str(own), self.bundled, self.lj, own=own)
        self.assertIn('쓸 수 없는 상태', n)
        self.assertNotIn('새것', n)

    def test_previous(self):
        prev = fake_pob(self.tmp / 'inst' / 'pob2.prev', 'v0.26.0')
        self.assertIn('이전 엔진 사용 중 (공식 PoB2 v0.26.0)', self.note(str(prev), self.bundled, self.lj))

    def test_installer_keeps_old_engine_until_copy_is_good(self):
        """Review 2e87e50: the old engine is copied BEFORE anything is removed; a failed copy stops the update
        with the old install untouched (and restarts the old coach), never deletes pob2 or a good pob2.prev."""
        nsi = (ROOT / 'installer' / 'poe2coach.nsi').read_text(encoding='utf-8')
        fn = nsi[nsi.index('Function KeepPrevEngine'):nsi.index('FunctionEnd', nsi.index('Function KeepPrevEngine'))]
        fail = fn[fn.index('keep_failed:'):]                  # the one way out when keeping fails
        self.assertIn('Abort', fail)
        self.assertNotIn('RMDir', fail)                        # nothing removed on the way out
        self.assertLess(fn.rindex('Return'), fn.index('keep_failed:'))
        copy_fail = fn[fn.index('${If} ${Errors}'):fn.index('pob2.prev.old')]
        self.assertIn('Goto keep_failed', copy_fail)
        self.assertNotIn('RMDir /r "$INSTDIR\\pob2"\n', fn)

    def test_installer_never_deletes_the_old_backup_before_the_new_one_is_in(self):
        """Reviews dbe5903, d7d2aba: the old pob2.prev is renamed aside (pob2.prev.old), never deleted, until the new
        copy is in place; a failed rename puts it back and stops before pob2 is removed."""
        nsi = (ROOT / 'installer' / 'poe2coach.nsi').read_text(encoding='utf-8')
        fn = nsi[nsi.index('Function KeepPrevEngine'):nsi.index('FunctionEnd', nsi.index('Function KeepPrevEngine'))]
        rec_end = fn.index('; from here a .old')                            # only a pob2.prev that is not a whole
        self.assertNotIn('RMDir /r "$INSTDIR\\pob2.prev"\n', fn[rec_end:])  # engine is ever removed (recovery)
        aside = fn.index('Rename "$INSTDIR\\pob2.prev" "$INSTDIR\\pob2.prev.old"')
        promote = fn.index('Rename "$INSTDIR\\pob2.prev.new" "$INSTDIR\\pob2.prev"')
        back = fn.rindex('Rename "$INSTDIR\\pob2.prev.old" "$INSTDIR\\pob2.prev"')
        drop = fn.rindex('RMDir /r "$INSTDIR\\pob2.prev.old"')
        self.assertLess(aside, promote)
        self.assertLess(promote, back)
        self.assertLess(back, drop)                                         # .old dropped only after success
        self.assertIn('Goto keep_failed', fn[aside:promote])
        self.assertIn('Goto keep_failed', fn[promote:drop])
        self.assertIn('pob2.prev.old', nsi[nsi.index('Section "Uninstall"'):])

    def test_installer_recovers_a_lone_old_backup_before_dropping_anything(self):
        """Review 2785fdf: after a failed restore or a killed run, a good .old without a good pob2.prev is the only
        backup: it goes back to pob2.prev before any .old is deleted, and a failure stops without deleting it."""
        nsi = (ROOT / 'installer' / 'poe2coach.nsi').read_text(encoding='utf-8')
        fn = nsi[nsi.index('Function KeepPrevEngine'):nsi.index('FunctionEnd', nsi.index('Function KeepPrevEngine'))]
        recover = fn.index('Rename "$INSTDIR\\pob2.prev.old" "$INSTDIR\\pob2.prev"')
        first_drop = fn.index('RMDir /r "$INSTDIR\\pob2.prev.old"')
        self.assertLess(recover, first_drop)
        block = fn[fn.index('${If} ${FileExists} "$INSTDIR\\pob2.prev.old\\src\\HeadlessWrapper.lua"'):first_drop]
        self.assertIn('${AndIfNot} ${FileExists} "$INSTDIR\\pob2.prev\\src\\HeadlessWrapper.lua"', block)
        self.assertIn('Goto keep_failed', block)
        self.assertNotIn('RMDir /r "$INSTDIR\\pob2.prev.old"', block)

class DownloadFilter(unittest.TestCase):
    def test_tree_pictures_and_dll(self):
        names = ('src/HeadlessWrapper.lua', 'src/TreeData/1_0/tree.lua', 'src/TreeData/1_0/skills-3.webp',
                 'src/TreeData/0_4/tree.lua', 'src/TreeData/0_4/bg.png', 'runtime/lua/dkjson.lua',
                 'runtime/lua51.dll', 'runtime/vcruntime140_1.dll', 'runtime/Path of Building-PoE2.exe',
                 'manifest.xml')
        have = {n for n in names if pob.keep_file(Path(n))}
        self.assertIn('src/TreeData/1_0/tree.lua', have)
        self.assertIn('src/TreeData/0_4/tree.lua', have)
        self.assertIn('runtime/vcruntime140_1.dll', have)
        self.assertIn('manifest.xml', have)
        self.assertNotIn('src/TreeData/1_0/skills-3.webp', have)
        self.assertNotIn('src/TreeData/0_4/bg.png', have)
        self.assertNotIn('runtime/Path of Building-PoE2.exe', have)

    def test_pinned(self):
        self.assertEqual(pob.PINNED_TAG, 'v0.28.0')


class TreeFile(unittest.TestCase):
    def test_both_trees_accepted(self):
        from poe2coach.passive import tree
        self.assertIn('765bcfa6f95d7361d8f0dbd820a38b32fe0a02ecf616bfbac75eba4b8e0f5966', tree.TREE_SHAS)
        self.assertIn(tree.TREE_SHA, tree.TREE_SHAS)
        self.assertIn('1a72b08b', tree.TREE_URL)

    @unittest.skipUnless(TREE and Path(TREE).is_file(), 'tree file not configured')
    def test_configured_tree_known(self):
        from poe2coach.passive import tree
        self.assertIn(hashlib.sha256(Path(TREE).read_bytes()).hexdigest(), tree.TREE_SHAS)


@unittest.skipUnless(POB and pob.newer(pob.Engine(Path(POB or '.')).version(), 'v0.27.9'), 'PoB2 v0.28+ not configured')
class Numbers101(unittest.TestCase):
    """The 1.0.1 examples from the gem descriptions (poe2db 1.0.1, 2.9.4) are what the engine calculates with."""
    def skills(self, name):
        return (Path(POB) / 'src' / 'Data' / 'Skills' / name).read_text(encoding='utf-8')

    def test_multitrap(self):
        s = self.skills('sup_dex.lua')
        block = s[s.index('name = "Multitrap"'):][:1500]
        self.assertIn('{ "base_number_of_additional_traps_to_attempt_to_throw", 2 }', block)
        self.assertIn('{ "support_multithrow_damage_+%_final", -20 }', block)

    def test_cyclone_level20(self):
        s = self.skills('act_str.lua')
        block = s[s.index('name = "Cyclone"'):][:8000]
        self.assertRegex(block, r'\[20\] = \{[^}]*baseMultiplier = 0\.72,')

    def test_total_cast_time_rule(self):
        parser = (Path(POB) / 'src' / 'Modules' / 'ModParser.lua').read_text(encoding='utf-8', errors='replace')
        self.assertIn('total cast time', parser.lower())


if __name__ == '__main__':
    unittest.main()
