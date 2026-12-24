"""Guide .build files travel to the other PC through the player's own private sync (user 2026-12-24: loaded build
files go to GitHub). Content-keyed records, added only, never deleted by the other side."""
import json
import os
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'app'))

from poe2coach import build_library as L, sync  # noqa: E402


def _raw(name):
    return json.dumps({'name': name, 'author': 'someone', 'ascendancy': 'Infiltrator', 'passives': [],
                       'skills': []}).encode()


class SyncLibrary(unittest.TestCase):
    def setUp(self):
        self.old = os.environ.get('LOCALAPPDATA')
        self.a, self.b = tempfile.mkdtemp(), tempfile.mkdtemp()

    def tearDown(self):
        if self.old is None:
            os.environ.pop('LOCALAPPDATA', None)
        else:
            os.environ['LOCALAPPDATA'] = self.old

    def _on(self, pc):
        os.environ['LOCALAPPDATA'] = pc

    def test_files_reach_the_other_pc_once(self):
        self._on(self.a)
        L.import_files([('pack', 'Act 1.build', _raw('Act 1')), ('pack', 'Endgame.build', _raw('Endgame'))])
        rec = sync.collect()
        libs = {k: v for k, v in rec.items() if k.startswith('lib/')}
        self.assertEqual(len(libs), 2)
        self.assertEqual(sum(1 for k in rec if k.startswith('libinfo/')), 1)
        self._on(self.b)
        out, to_apply, conflicts = sync.merge({}, sync.collect(), rec)
        self.assertEqual(conflicts, [])
        sync.apply(to_apply)
        gid = next(iter(L.index()))
        self.assertEqual(sorted(n for n, _r in L.files_of(gid)), ['Act 1.build', 'Endgame.build'])
        sync.apply(to_apply)                                   # twice: same content is kept once
        self.assertEqual(len(L.files_of(gid)), 2)
        self.assertEqual({k for k in sync.collect() if k.startswith('lib')}, {k for k in rec if k.startswith('lib')})

    def test_removal_from_other_pc_deletes_nothing(self):
        self._on(self.b)
        L.import_files([('pack', 'Act 1.build', _raw('Act 1'))])
        key = next(k for k in sync.collect() if k.startswith('lib/'))
        sync.apply({key: None})
        gid = next(iter(L.index()))
        self.assertEqual(len(L.files_of(gid)), 1)

    def test_not_a_build_is_refused(self):
        self._on(self.b)
        self.assertFalse(L.add_synced('x', {'name': 'a.build', 'text': 'hello'}))
        self.assertFalse(L.add_synced('../etc', {'name': 'a.build', 'text': _raw('A').decode()}))

    def test_card_info_never_a_conflict(self):
        out, to_apply, conflicts = sync.merge({'libinfo/g': 'h0'}, {'libinfo/g': {'title': 'A'}},
                                              {'libinfo/g': {'title': 'B'}})
        self.assertEqual(conflicts, [])
        self.assertEqual(out['libinfo/g'], {'title': 'A'})


if __name__ == '__main__':
    unittest.main()
