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
        self.assertEqual({k: v['added'] for k, v in got.items() if not k.startswith('_')},
                         {'fubgun_trap_endgame': 3, 'scorpius_eclipse': 2, 'other_odd': 1})
        self.assertEqual(got['_bad'], 1)                        # broken.build reported, not hidden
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
        self.assertEqual(L.take_inbox(), {'fubgun_trap_leveling': {'added': 1, 'same': 0}})
        self.assertFalse(list(L.inbox().iterdir()))
        self.assertTrue((L.folder() / 'inbox_done' / 'a.build').is_file())   # kept, not deleted

    def test_reimport_merges_never_drops(self):
        with tempfile.TemporaryDirectory() as d:
            p = Path(d) / 'pack.zip'
            pack(p)
            L.import_path(p)
            L.set_saved('fubgun_trap_endgame', 'abc123abc123')
            one = Path(d) / 'lvl 75 Cluster Swap.build'
            one.write_bytes(mk('lvl 75 Cluster Swap', 'Fubgun'))          # same content again
            rep = L.import_path(one)
            self.assertEqual(rep['fubgun_trap_endgame'], {'added': 0, 'same': 1})
            self.assertEqual(len(L.files_of('fubgun_trap_endgame')), 3)
            self.assertEqual(L.index()['fubgun_trap_endgame']['saved_id'], 'abc123abc123')
            other = json.loads(mk('lvl 75 Cluster Swap', 'Fubgun'))
            other['passives'] = other['passives'][:-1]                   # same name, other content
            one.write_bytes(json.dumps(other).encode())
            rep = L.import_path(one)
            self.assertEqual(rep['fubgun_trap_endgame']['added'], 1)
            self.assertEqual(len(L.files_of('fubgun_trap_endgame')), 4)  # both kept
            self.assertEqual(L.index()['fubgun_trap_endgame']['saved_id'], 'abc123abc123')   # link kept
            e = next(x for x in L.entries() if x['id'] == 'fubgun_trap_endgame')
            self.assertEqual(e['new_files'], 1)                                              # card will ask
            L.set_saved('fubgun_trap_endgame', 'def456def456')
            self.assertEqual(L.index()['fubgun_trap_endgame']['new_files'], 0)

    def test_multi_select_is_one_import(self):
        with tempfile.TemporaryDirectory() as d:
            paths = []
            for n in ('lvl 65+ Concussive', 'lvl 90 Cluster traps'):
                q = Path(d) / f'{n}.build'
                q.write_bytes(mk(n, 'Fubgun'))
                paths.append(q)
            rep, skipped = L.import_paths(paths)
        self.assertEqual(rep['fubgun_trap_endgame']['added'], 2)
        self.assertEqual(len(L.files_of('fubgun_trap_endgame')), 2)
        self.assertIn('새로 넣은 .build 2개', L.summary(rep, skipped))

    def test_one_bad_pick_keeps_the_rest(self):
        with tempfile.TemporaryDirectory() as d:
            good = Path(d) / 'lvl 65+ Concussive.build'
            good.write_bytes(mk('lvl 65+ Concussive', 'Fubgun'))
            bad = Path(d) / 'broken.zip'
            bad.write_bytes(b'PK not a zip')
            for order in ([good, bad], [bad, good]):
                rep, skipped = L.import_paths(order)
                self.assertIn('fubgun_trap_endgame', rep)
                self.assertIn(('broken.zip', '읽지 못한 ZIP/파일'), skipped)
        self.assertEqual(len(L.files_of('fubgun_trap_endgame')), 1)

    def test_inbox_keeps_what_failed(self):
        (L.inbox() / 'bad.build').write_bytes(b'nope')
        with zipfile.ZipFile(L.inbox() / 'empty.zip', 'w') as z:
            z.writestr('readme.txt', 'x')
        L.take_inbox()
        self.assertEqual(sorted(p.name for p in L.inbox().iterdir()), ['bad.build', 'empty.zip'])

    def test_other_author_not_pulled_in_by_folder_vote(self):
        with tempfile.TemporaryDirectory() as d:
            p = Path(d) / 'p.zip'
            with zipfile.ZipFile(p, 'w') as z:
                z.writestr('box/a.build', mk('lvl 65+ Concussive', 'Fubgun'))
                z.writestr('box/b.build', mk('lvl 75 Cluster Swap', 'Fubgun'))
                z.writestr('box/c.build', mk('Stage X', 'Nobody', 'Shadow1'))
            rep = L.import_path(p)
        self.assertEqual(rep['fubgun_trap_endgame']['added'], 2)
        self.assertIn('other_box', rep)

    def test_limits_are_listed(self):
        with tempfile.TemporaryDirectory() as d:
            p = Path(d) / 'p.zip'
            with zipfile.ZipFile(p, 'w') as z:
                z.writestr('big.build', b'x' * (L.MAX_FILE + 1))
            got = L.read_files(p)
        self.assertEqual(len(got), 0)
        self.assertEqual(got.skipped[0][1], '파일이 너무 커요')

    def test_bad_names_never_leave_the_folder(self):
        self.assertEqual(L.files_of('../x'), [])


class OpenGuideSafety(unittest.TestCase):
    """Review 2eb6521: a failed open never renames or relinks the build that was open."""
    def test_saved_builds_never_auto_deleted(self):
        """Review 6253168: making a new copy past 30 saved builds must not delete the oldest (or any)."""
        from poe2coach import builds_store
        import shutil
        shutil.rmtree(builds_store.folder(), ignore_errors=True)
        ids = [builds_store.save_code(f'code{i}', f'b{i}') for i in range(30)]
        builds_store.set_current(ids[0], 2, 'stage', key='abcabcabcabc')
        new = builds_store.save_files([('x.build', '{}')], 'copy')
        have = {i['id'] for i in builds_store.items()}
        self.assertTrue(set(ids) <= have and new in have)
        self.assertTrue(all(builds_store.load(b) for b in ids))
        old = next(i for i in builds_store.items() if i['id'] == ids[0])
        self.assertEqual((old['stage'], old['stage_key']), (2, 'abcabcabcabc'))

    def test_failed_apply_keeps_current(self):
        from poe2coach.ui import page_build
        from poe2coach import builds_store
        import shutil
        shutil.rmtree(L.folder(), ignore_errors=True)
        (L.inbox() / 'a.build').write_bytes(mk('lvl 1-5', 'Fubgun'))
        L.take_inbox()
        pg = type('Pg', (), {})()
        pg.current_id = 'keepme000000'
        pg.apply_game_builds = lambda files: False
        renamed = []
        orig = builds_store.rename
        builds_store.rename = lambda *a: renamed.append(a)
        try:
            page_build.BuildPage.open_library_guide(pg, 'fubgun_trap_leveling')
        finally:
            builds_store.rename = orig
        self.assertEqual(renamed, [])
        self.assertIsNone(L.index()['fubgun_trap_leveling']['saved_id'])
        self.assertEqual(pg.current_id, 'keepme000000')

    def test_new_stages_ask_and_keep_stage(self):
        """Review 34ecfad: stages added later keep the link; 'yes' makes a widened copy on the saved stage title."""
        from poe2coach.ui import page_build
        from poe2coach import builds_store
        import shutil
        shutil.rmtree(L.folder(), ignore_errors=True)
        sid = builds_store.save_files([('a.build', 'x')], 'old')
        builds_store.set_current(sid, 1, 'lvl 75 Cluster Swap')
        (L.inbox() / 'a.build').write_bytes(mk('lvl 75 Cluster Swap', 'Fubgun'))
        L.take_inbox()
        L.set_saved('fubgun_trap_endgame', sid)
        (L.inbox() / 'b.build').write_bytes(mk('lvl 90 Cluster traps', 'Fubgun'))
        L.take_inbox()
        pg = type('Pg', (), {})()
        pg.current_id, pg.state, calls = sid, type('S', (), {'build_xml': None})(), []
        pg.open_saved = lambda *a, **k: calls.append('old')
        pg.fill_saved = lambda: None

        def apply(files, stage_title=None, stage_key=None, mine=False):
            calls.append(stage_title)
            pg.current_id = builds_store.save_files([('b.build', 'y')], 'new')
            return True
        pg.apply_game_builds = apply
        orig = page_build.messagebox.askyesnocancel
        try:
            page_build.messagebox.askyesnocancel = lambda *a, **k: False
            page_build.BuildPage.open_library_guide(pg, 'fubgun_trap_endgame')
            self.assertEqual(calls, ['old'])
            self.assertEqual(L.index()['fubgun_trap_endgame']['new_files'], 0)
            L.index()  # no more asking until new files come
            (L.inbox() / 'c.build').write_bytes(mk('lvl 65+ Concussive', 'Fubgun'))
            L.take_inbox()
            calls.clear()
            page_build.messagebox.askyesnocancel = lambda *a, **k: True
            page_build.BuildPage.open_library_guide(pg, 'fubgun_trap_endgame')
        finally:
            page_build.messagebox.askyesnocancel = orig
        self.assertEqual(calls, ['lvl 75 Cluster Swap'])
        self.assertNotEqual(L.index()['fubgun_trap_endgame']['saved_id'], sid)
        self.assertIsNotNone(builds_store.load(sid))             # old build untouched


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
