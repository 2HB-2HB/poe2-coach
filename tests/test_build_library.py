"""Build library: guide list (links only) + the player's own .build copies on this PC."""
import io
import json
import os
import sys
import tempfile
import unittest
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'app'))

os.environ['LOCALAPPDATA'] = tempfile.mkdtemp()
from poe2coach import build_library as L          # noqa: E402
from poe2coach.build import game_build as G      # noqa: E402

BASE = json.loads((ROOT / 'tests' / 'fixtures' / 'plan-22-30.build').read_text(encoding='utf-8-sig'))


def mk(name, author, asc='Shadow2'):
    return json.dumps(dict(BASE, name=name, author=author, ascendancy=asc)).encode()


def pack(path):
    inner = io.BytesIO()
    with zipfile.ZipFile(inner, 'w') as z:
        for n in ('lvl 65+ Concussive', 'lvl 75 Cluster Swap', 'lvl 90 Cluster traps'):
            z.writestr(f'{n}.build', mk(n, 'Fubgun'))
    with zipfile.ZipFile(path, 'w') as z:
        z.writestr('fubgun_endgame.zip', inner.getvalue())
        z.writestr('Scorpius/ACT 1.build', mk('ACT 1', 'Scorpius', 'Shadow1'))
        z.writestr('Scorpius/notes.txt', 'x')
        z.writestr('Scorpius/ENDGAME.build', mk('ENDGAME', 'Scorpius', 'Shadow1'))
        z.writestr('odd/thing.build', mk('Stage A', 'Someone'))
        z.writestr('odd/broken.build', b'not json')


class Library(unittest.TestCase):
    def setUp(self):
        import shutil
        shutil.rmtree(L.folder(), ignore_errors=True)

    def test_guides_are_links_only(self):
        gs = L.guides()
        self.assertGreaterEqual(len(gs), 8)
        for g in gs:
            self.assertTrue(g['url'].startswith('https://'))
            self.assertIn(g['group'], ('Infiltrator', 'Assassin'))
        data = (ROOT / 'app' / 'poe2coach' / 'data')
        self.assertFalse(list(data.rglob('*.build')))         # no third-party .build files shipped

    def test_nested_zip_split_by_guide_and_kept(self):
        with tempfile.TemporaryDirectory() as d:
            p = Path(d) / 'pack.zip'
            pack(p)
            got = L.import_path(p)
        self.assertEqual(got, {'fubgun_trap_endgame': 3, 'scorpius_eclipse': 2, 'other_odd': 1})
        ents = {e['id']: e for e in L.entries()}
        self.assertEqual(ents['fubgun_trap_endgame']['have'], 3)
        self.assertEqual(ents['goratha_shrapnel_dart']['have'], 0)
        self.assertEqual(ents['other_odd']['group'], '가져온 다른 가이드')
        names = [n for n, _r in L.files_of('fubgun_trap_endgame')]
        self.assertIn('lvl 75 Cluster Swap.build', names)
        L.set_saved('fubgun_trap_endgame', 'abc123abc123')
        self.assertEqual(L.index()['fubgun_trap_endgame']['saved_id'], 'abc123abc123')   # survives a restart

    def test_inbox_is_taken_and_emptied(self):
        (L.inbox() / 'a.build').write_bytes(mk('lvl 1-5', 'Fubgun'))
        self.assertEqual(L.take_inbox(), {'fubgun_trap_leveling': 1})
        self.assertFalse(list(L.inbox().iterdir()))

    def test_bad_names_never_leave_the_folder(self):
        self.assertEqual(L.files_of('../x'), [])


class StageOrder(unittest.TestCase):
    def order(self, names):
        gbs = [G.parse(mk(n, 'x'), f'{n}.build') for n in names]
        return [g.name for g in G.sort_stages(gbs)]

    def test_named_stages(self):
        self.assertEqual(self.order(['ASPIRATIONAL', 'ENDGAME', 'ACT 2', 'Late Endgame', 'ACT 1', 'ACT 5&6']),
                         ['ACT 1', 'ACT 2', 'ACT 5&6', 'ENDGAME', 'Late Endgame', 'ASPIRATIONAL'])
        self.assertEqual(self.order(['Uber endgame', 'Starter', 'Aspirational', 'Endgame', 'Midgame']),
                         ['Starter', 'Midgame', 'Endgame', 'Uber endgame', 'Aspirational'])
        self.assertEqual(self.order(['minmax endgame', 'endgame', 'campaign']), ['campaign', 'endgame', 'minmax endgame'])
        self.assertEqual(self.order(['lvl 90 Cluster traps', 'lvl 65+ Concussive', 'lvl 75 Cluster Swap']),
                         ['lvl 65+ Concussive', 'lvl 75 Cluster Swap', 'lvl 90 Cluster traps'])


class OldSaveIndex(unittest.TestCase):
    """A stage index saved before the new stage order still opens the same stage (by its old-order title)."""
    def test_old_index_maps_by_title(self):
        sys.path.insert(0, str(ROOT / 'tests'))
        from test_game_build_stages import PageStages
        t = PageStages('test_reopen_keeps_the_saved_stage')
        try:
            PageStages.setUpClass()
        except unittest.SkipTest:
            self.skipTest('tree data missing')
        names = ['Early', 'non-crit Midgame', 'non-crit Hybrid swap']
        files = [(f'{n}.build', mk(n, 'Fubgun', 'Ranger1')) for n in names]
        pg = t.page(50)
        pg.apply_game_builds(files, save=False, stage=1)          # old order: Early, Hybrid swap, Midgame
        self.assertEqual(pg.stage_rows[pg.stage.current()][1], 'non-crit Hybrid swap')
        pg = t.page(50)
        pg.apply_game_builds(files, save=False, stage=0, stage_title='non-crit Midgame')
        self.assertEqual(pg.stage_rows[pg.stage.current()][1], 'non-crit Midgame')


if __name__ == '__main__':
    unittest.main()
