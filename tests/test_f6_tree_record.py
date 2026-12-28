"""Home 2026-12-28 ("패시브트리가 인식이 잘안되더라"): every F6 tree read, failed ones too, keeps its picture and
what happened in captures/passive (not 'other'), so a bad read can be looked at later."""
import os
import sys
import tempfile
import time
import types
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'app'))

SHOT = (40, 30, bytes([10, 20, 30, 255]) * 40 * 30)
CTX = (5, 6, 0, 0, 40, 30, 1)


def _wait(cond):
    for _ in range(100):
        if cond():
            return True
        time.sleep(0.05)
    return False


class MoveAfterSave(unittest.TestCase):
    def setUp(self):
        os.environ['LOCALAPPDATA'] = tempfile.mkdtemp()

    def test_kind_known_after_picture_was_kept(self):
        from poe2coach.win import capture_log as C
        r = C.Record(SHOT, CTX, 'other')
        r.save()
        self.assertTrue(_wait(lambda: r.path is not None and C.picture_of(r.path.with_suffix('.json'))))
        r.set_kind('passive')
        r.add(tree_read={'found': 0, 'why': 'not_found'})
        self.assertFalse(list(C.folder('other').glob('*')))
        js = list(C.folder('passive').glob('*.json'))
        self.assertEqual(len(js), 1)
        self.assertTrue(C.picture_of(js[0]))
        f, d = C.latest('passive')
        self.assertEqual(d['kind'], 'passive')
        self.assertEqual(d['tree_read']['why'], 'not_found')

    def test_kind_changed_while_saving(self):
        from poe2coach.win import capture_log as C
        r = C.Record(SHOT, CTX, 'other')
        r.save()
        r.set_kind('passive')                       # maybe before, maybe while the picture is written
        self.assertTrue(_wait(lambda: r.path is not None and C.picture_of(r.path.with_suffix('.json'))))
        self.assertTrue(_wait(lambda: list(C.folder('passive').glob('*.json'))))
        self.assertFalse(list(C.folder('other').glob('*.json')) if C.folder('other').exists() else [])


class FixedReadNotes(unittest.TestCase):
    def setUp(self):
        os.environ['LOCALAPPDATA'] = tempfile.mkdtemp()

    def _page(self, rec):
        pg = types.SimpleNamespace(key='A', read_nodes=set(), marking=False, marks=[],
                                   state=types.SimpleNamespace(status=lambda m: None,
                                                               app=types.SimpleNamespace(_rec=rec)))
        pg.tree = lambda: object()
        pg._read_class = lambda: 'Monk'
        pg.tree_key = lambda: pg.key
        pg._saved_cls = 'A'
        pg.pin_key = lambda: None
        return pg

    def _run(self, pg, locate, read, min_nodes=8):
        from poe2coach.ui import page_passive, common
        from poe2coach.passive import snap
        fails = []
        o1, o2, o3 = snap.locate_fixed, snap.read_tree, page_passive.run_bg
        try:
            snap.locate_fixed = locate
            snap.read_tree = read

            def run_bg(widget, work, done, fail=None, **k):
                try:
                    r = work()
                except Exception as exc:          # noqa: BLE001
                    fail(exc)
                    return
                done(r)
            page_passive.run_bg = run_bg
            page_passive.PassivePage.read_fixed(pg, SHOT, lambda: fails.append(1), min_nodes=min_nodes)
        finally:
            snap.locate_fixed, snap.read_tree, page_passive.run_bg = o1, o2, o3
        return fails

    def test_not_found_is_kept_in_passive(self):
        from poe2coach.win import capture_log as C
        rec = C.Record(SHOT, CTX, 'other')
        rec.set_kind('passive')                      # the app does this when the tree window was on screen
        rec.save()
        fails = self._run(self._page(rec), lambda t, s: None, None)
        self.assertEqual(fails, [1])
        self.assertTrue(_wait(lambda: rec.path is not None))
        f, d = C.latest('passive')
        self.assertEqual(d['tree_read']['why'], 'not_found')
        self.assertFalse(d['tree_read']['saved'])
        self.assertEqual(d['tree_read']['cls'], 'Monk')

    def test_too_few_nodes_moves_to_passive(self):
        from poe2coach.win import capture_log as C
        from poe2coach.passive.overlay_math import Fit
        rec = C.Record(SHOT, CTX, 'other')
        rec.save()
        self.assertTrue(_wait(lambda: rec.path is not None))
        fit = Fit(0.14393, 100.0, 50.0, 1.5)
        fails = self._run(self._page(rec), lambda t, s: fit, lambda *a, **k: ({1, 2, 3}, fit), min_nodes=20)
        self.assertEqual(fails, [1])
        f, d = C.latest('passive')
        self.assertEqual(d['tree_read']['why'], 'too_few_nodes')
        self.assertEqual(d['tree_read']['found'], 3)
        self.assertEqual(d['tree_read']['nodes'], [1, 2, 3])
        self.assertEqual(d['tree_read']['fit'][0], 0.14393)
        self.assertTrue(C.picture_of(f))

    def test_error_is_kept(self):
        from poe2coach.win import capture_log as C
        rec = C.Record(SHOT, CTX, 'passive')
        rec.save()

        def boom(t, s):
            raise RuntimeError('bad picture')
        fails = self._run(self._page(rec), boom, None)
        self.assertEqual(fails, [1])
        self.assertTrue(_wait(lambda: rec.path is not None))
        f, d = C.latest('passive')
        self.assertEqual(d['tree_read']['why'], 'error')

    def test_found_goes_to_finish_with_note(self):
        from poe2coach.win import capture_log as C
        from poe2coach.passive.overlay_math import Fit
        rec = C.Record(SHOT, CTX, 'other')
        rec.save()
        pg = self._page(rec)
        got = []
        pg._read_finish = lambda *a, **k: (got.append(1), pg._read_note(saved=True, total=30))
        fit = Fit(0.14393, 100.0, 50.0, 1.5)
        self._run(pg, lambda t, s: fit, lambda *a, **k: (set(range(30)), fit))
        self.assertEqual(got, [1])
        self.assertTrue(_wait(lambda: rec.path is not None and rec.path.parent.name == 'passive'))
        f, d = C.latest('passive')
        self.assertTrue(d['tree_read']['saved'])
        self.assertEqual(d['tree_read']['found'], 30)


if __name__ == '__main__':
    unittest.main()
