import json
import os
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'app'))

from poe2coach import sync   # noqa: E402


class Merge(unittest.TestCase):
    def test_one_side_changes_win(self):
        base = {'gear/Helmet': sync._h({'a': 1}), 'gear/Boots': sync._h({'b': 1})}
        local = {'gear/Helmet': {'a': 2}, 'gear/Boots': {'b': 1}}
        remote = {'gear/Helmet': {'a': 1}, 'gear/Boots': {'b': 3}}
        out, to_apply, conflicts = sync.merge(base, local, remote)
        self.assertEqual(out['gear/Helmet'], {'a': 2})        # mine goes up
        self.assertEqual(to_apply, {'gear/Boots': {'b': 3}})   # theirs comes down
        self.assertEqual(conflicts, [])

    def test_both_changed_is_never_overwritten(self):
        base = {'gear/Helmet': sync._h({'a': 1})}
        out, to_apply, conflicts = sync.merge(base, {'gear/Helmet': {'a': 2}}, {'gear/Helmet': {'a': 3}})
        self.assertEqual(conflicts, ['gear/Helmet'])
        self.assertEqual(out['gear/Helmet'], {'a': 3})        # the remote keeps its own
        self.assertEqual(to_apply, {})                          # this PC keeps its own

    def test_first_sync_new_on_both_is_conflict_but_logs_add_up(self):
        out, to_apply, conflicts = sync.merge({}, {'gear/Ring': {'x': 1}, 'loot/aa': {'t': 1}},
                                              {'gear/Ring': {'x': 2}, 'loot/bb': {'t': 2}})
        self.assertEqual(conflicts, ['gear/Ring'])
        self.assertIn('loot/aa', out)
        self.assertEqual(to_apply, {'loot/bb': {'t': 2}})

    def test_removed_on_one_side(self):
        base = {'gear/Belt': sync._h({'z': 1})}
        out, to_apply, conflicts = sync.merge(base, {}, {'gear/Belt': {'z': 1}})
        self.assertNotIn('gear/Belt', out)
        self.assertEqual(conflicts, [])

    def test_repo_name(self):
        self.assertEqual(sync.clean_repo('https://github.com/me/poe2-coach-sync.git'), 'me/poe2-coach-sync')
        self.assertEqual(sync.clean_repo('me/poe2-coach-sync'), 'me/poe2-coach-sync')
        self.assertEqual(sync.clean_repo('not a repo'), '')


class Files(unittest.TestCase):
    def setUp(self):
        self.old = os.environ.get('LOCALAPPDATA')
        os.environ['LOCALAPPDATA'] = tempfile.mkdtemp()

    def tearDown(self):
        if self.old is None:
            os.environ.pop('LOCALAPPDATA', None)
        else:
            os.environ['LOCALAPPDATA'] = self.old

    def test_collect_apply_round_trip(self):
        from poe2coach import gear_store, loot_store
        gear_store.put('Helmet', 'Rarity: RARE\nX\nY', '투구')
        loot_store.add_loot('Divine', 'Currency', 1.0, league='L', map_id=None)
        recs = sync.collect()
        self.assertIn('gear/Helmet', recs)
        self.assertTrue(any(k.startswith('loot/') for k in recs))
        sync.apply({'gear/Helmet': None, 'gear/Boots': {'text': 'B', 'name': '신발', 'saved': 1}})
        self.assertEqual(sorted(gear_store.load()), ['Boots'])

    def test_key_never_in_config_or_records(self):
        from poe2coach.win import secret
        secret.save('github_pat_SECRET123')
        self.assertEqual(secret.load(), 'github_pat_SECRET123')
        sync.save_config({'repo': 'me/r', 'on': True})
        self.assertNotIn('SECRET123', json.dumps(sync.config()))
        self.assertNotIn('SECRET123', json.dumps(sync.collect(), ensure_ascii=False))


class TwoPCs(unittest.TestCase):
    """Home and work, sharing one fake remote file."""

    def setUp(self):
        self.old = os.environ.get('LOCALAPPDATA')
        self.home, self.work = tempfile.mkdtemp(), tempfile.mkdtemp()
        self.remote = {'records': None, 'sha': None, 'by': None, 'n': 0}
        r = self.remote

        def fetch(repo, token):
            if r['records'] is None:
                return {}, None, {}
            return json.loads(json.dumps(r['records'])), r['sha'], {'by': r['by'], 'at': 1}

        def put(repo, token, records, sha, device):
            if sha != r['sha']:
                return None
            r['n'] += 1
            r.update(records=json.loads(json.dumps(records)), sha=f's{r["n"]}', by=device)
            return r['sha']
        self._f, self._p, self._c = sync.fetch, sync.put, sync.check_repo
        sync.fetch, sync.put = fetch, put
        self.private = True

        def check_repo(repo, token):
            if not self.private:
                raise sync.SyncError('공개 저장소예요')
            return {'private': True}
        sync.check_repo = check_repo

    def tearDown(self):
        sync.fetch, sync.put, sync.check_repo = self._f, self._p, self._c
        if self.old is None:
            os.environ.pop('LOCALAPPDATA', None)
        else:
            os.environ['LOCALAPPDATA'] = self.old

    def on(self, pc, device):
        os.environ['LOCALAPPDATA'] = pc
        from poe2coach.win import secret
        if not secret.load():
            secret.save('k')
            sync.save_config({'repo': 'me/r', 'on': True, 'device': device})

    def test_repo_made_public_later_sends_nothing_and_turns_off(self):
        from poe2coach import gear_store
        self.on(self.home, '집')
        gear_store.put('Helmet', 'HOME HELMET', '투구')
        sync.run()
        n = self.remote['n']
        self.private = False                                   # the player made the repo public afterwards
        gear_store.put('Helmet', 'SECRET HELMET', '투구')
        with self.assertRaises(sync.SyncError):
            sync.run()
        self.assertEqual(self.remote['n'], n)                  # no PUT
        self.assertFalse(sync.config()['on'])                  # off until the player reconnects
        self.assertFalse(sync.ready())

    def test_home_gear_shows_at_work_and_both_changes_kept(self):
        from poe2coach import gear_store
        self.on(self.home, '집')
        gear_store.put('Helmet', 'HOME HELMET', '투구')
        sync.run()
        self.on(self.work, '회사')
        sync.run()
        self.assertEqual(gear_store.load()['Helmet']['text'], 'HOME HELMET')
        gear_store.put('Boots', 'WORK BOOTS', '신발')           # work plans boots
        sync.run()
        self.on(self.home, '집')
        gear_store.put('Helmet', 'NEW HOME HELMET', '투구')     # home changes the helmet (offline)
        self.on(self.work, '회사')
        gear_store.put('Helmet', 'WORK HELMET', '투구')         # ...and work too
        sync.run()
        self.on(self.home, '집')
        res = sync.run()
        self.assertEqual(res['conflicts'], ['gear/Helmet'])
        g = gear_store.load()
        self.assertEqual(g['Helmet']['text'], 'NEW HOME HELMET')  # mine kept
        self.assertEqual(g['Boots']['text'], 'WORK BOOTS')        # the other change came down
        self.assertEqual(sync.config()['conflicts']['gear/Helmet']['remote']['text'], 'WORK HELMET')
        sync.resolve('gear/Helmet', 'mine')
        sync.run()
        self.on(self.work, '회사')
        sync.run()
        self.assertEqual(gear_store.load()['Helmet']['text'], 'NEW HOME HELMET')


class ConnectWindowDefault(unittest.TestCase):
    """User 2026-12-28 (work PC): the repo box was empty. It now starts on the coach owner's poe2-coach-sync;
    the key is never filled in (it is pasted once per PC and stays on that PC)."""

    def setUp(self):
        self.old = os.environ.get('LOCALAPPDATA')
        os.environ['LOCALAPPDATA'] = tempfile.mkdtemp()

    def tearDown(self):
        if self.old is None:
            os.environ.pop('LOCALAPPDATA', None)
        else:
            os.environ['LOCALAPPDATA'] = self.old

    def test_repo_prefilled_key_empty(self):
        import tkinter as tk
        from poe2coach import sync
        from poe2coach.update import REPO
        from poe2coach.ui.sync_view import SetupWindow
        self.assertEqual(sync.default_repo(), REPO.split('/')[0] + '/poe2-coach-sync')
        self.assertEqual(sync.clean_repo(sync.default_repo()), sync.default_repo())
        try:
            root = tk.Tk()
        except tk.TclError:
            self.skipTest('no display')
        self.addCleanup(root.destroy)
        w = SetupWindow(root, None)
        self.assertEqual(w.repo.get(), sync.default_repo())
        self.assertEqual(w.key.get(), '')
        self.assertEqual(w.repo_url(), 'https://github.com/' + sync.default_repo())
        self.assertIn('poe2-coach-sync', w.repo_link.cget('text'))
        w.repo.set('https://github.com/someone/other-sync.git')         # the link follows the box
        self.assertEqual(w.repo_url(), 'https://github.com/someone/other-sync')
        w.repo.set('')
        self.assertEqual(w.repo_link.cget('text'), '')


if __name__ == '__main__':
    unittest.main()
