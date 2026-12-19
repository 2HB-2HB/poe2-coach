"""F6 records: the press's own picture + what was read, newest 20 per kind, viewer opens them."""
import os
import sys
import tempfile
import time
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'app'))


class Records(unittest.TestCase):
    def setUp(self):
        os.environ['LOCALAPPDATA'] = tempfile.mkdtemp()

    def _wait(self, kind, n):
        from poe2coach.win import capture_log as C
        for _ in range(100):
            if len(list(C.folder(kind).glob('*.json'))) == n and (kind == 'item' or all(
                    C.picture_of(j) for j in C.folder(kind).glob('*.json'))):
                return
            time.sleep(0.05)

    def test_save_add_and_trim(self):
        from poe2coach.win import capture_log as C
        shot = (40, 30, bytes([10, 20, 30, 255]) * 40 * 30)
        ctx = (5, 6, 0, 0, 40, 30, 1)
        r = C.Record(shot, ctx, 'other')
        r.set_kind('reward')
        r.add(near_text='무언가')
        r.save()
        self._wait('reward', 1)
        r.add(reward={'near': ['Chaos Orb'], 'tags': [{'box': [1, 2, 10, 8], 'best': True}]})
        f, d = C.latest()
        self.assertEqual(d['kind'], 'reward')
        self.assertEqual(d['near_text'], '무언가')
        self.assertEqual(d['reward']['near'], ['Chaos Orb'])
        self.assertTrue(C.picture_of(f))
        for i in range(C.KEEP + 3):
            x = C.Record(shot, ctx, 'reward')
            x.stamp = f'29990101-000000-{i:03d}'
            x.save()
        time.sleep(0.5)
        self._wait('reward', C.KEEP)
        self.assertEqual(len(list(C.folder('reward').glob('*.json'))), C.KEEP)

    def test_viewer_opens(self):
        import tkinter as tk
        from poe2coach.win import capture_log as C
        try:
            root = tk.Tk()
        except tk.TclError:
            self.skipTest('no display')
        try:
            from poe2coach.ui.capture_view import CaptureView
            v = CaptureView(root)
            self.assertFalse(v.files)
            r = C.Record((40, 30, bytes(4 * 40 * 30)), (5, 6, 0, 0, 40, 30, 1), 'passive')
            r.add(marking={'node_names': ['A'], 'where': 'near'}, near_box=[0, 0, 20, 20],
                  whole_lines=[[1, 1, 9, 5, 'x']])
            r.save()
            self._wait('passive', 1)
            v = CaptureView(root)
            self.assertEqual(len(v.files), 1)
            root.update()
            self.assertIn('패시브', v.head.cget('text'))
            r = C.Record((40, 30, bytes(4 * 40 * 30)), (5, 6, 0, 0, 40, 30, 1), 'reward')
            r.add(raw_tags=[{'en': 'Chaos Orb', 'label': '2x 카오스 오브', 'count': 2, 'count_read': True,
                             'price': '20c', 'best': True, 'box': [1, 1, 20, 8]}],
                  reward={'unsure': False, 'tags': []}, league='Conquerors of Wraeclast')
            r.stamp = '29990101-000000-000'
            r.save()
            self._wait('reward', 1)
            v = CaptureView(root)
            text = v.txt.get('1.0', 'end')
            self.assertIn('① 목록 영역: 찾음', text)
            self.assertIn('2개', text)
            self.assertIn('★ 2x 카오스 오브: 20c', text)
            r = C.Record(None, (5, 6, 0, 0, 40, 30, 1), 'item')
            r.add(press='item', copied_ok=True, clipboard='Item Class: Rings', clipboard_chars=17,
                  parsed={'name': 'X', 'base': 'Ruby Ring', 'rarity': 'Rare', 'ilvl': 82, 'mods': ['a'], 'unread': []},
                  price={'value': 3, 'unit': 'chaos', 'source': 'poe.ninja'})
            r.stamp = '29990102-000000-000'
            r.save()
            self._wait('item', 1)
            v = CaptureView(root)
            text = v.txt.get('1.0', 'end')
            self.assertIn('Ruby Ring', text)
            self.assertIn('복사 성공', text)
            f, d = C.latest('item')
            self.assertIn('app_version', d)
            self.assertNotIn('picture', d)
        finally:
            root.destroy()


if __name__ == '__main__':
    unittest.main()
