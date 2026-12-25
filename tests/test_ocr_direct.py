"""Direct WinRT OCR (2.2.5): same picture in memory, PowerShell only as fallback / comparison (user 2026-12-25)."""
import sys
import time
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'app'))

from poe2coach.win import ocr_direct, winapi  # noqa: E402


def _shot(W=6, H=4):
    data = bytearray()
    for y in range(H):
        for x in range(W):
            data += bytes((x, y, 10 + x, 0))       # B, G, R, A=0 like GDI
    return (W, H, bytes(data))


class Crop(unittest.TestCase):
    def test_crop_top_down(self):
        w, h, b = ocr_direct.crop_bgra(_shot(), (1, 1, 4, 3))
        self.assertEqual((w, h), (3, 2))
        self.assertEqual(b[:4], bytes((1, 1, 11, 0)))            # first pixel = (x1, y1), rows top-down
        self.assertEqual(b[-4:], bytes((3, 2, 13, 0)))

    def test_zoom_doubles_each_pixel(self):
        w, h, b = ocr_direct.crop_bgra(_shot(), (0, 0, 2, 1), zoom=2)
        self.assertEqual((w, h), (4, 2))
        px = [b[i:i + 4] for i in range(0, len(b), 4)]
        self.assertEqual(px[0], px[1])
        self.assertEqual(px[2], px[3])
        self.assertEqual(px[:4], px[4:])                           # row doubled too

    def test_same_pixels_as_the_bmp_path(self):
        shot = _shot(7, 5)
        box = (2, 1, 6, 4)
        w, h, b = ocr_direct.crop_bgra(shot, box)
        bmp = winapi.bmp_bytes(shot, box)
        pad = (-w * 3) % 4
        rows = [bmp[54 + i * (w * 3 + pad):54 + i * (w * 3 + pad) + w * 3] for i in range(h)][::-1]   # BMP bottom-up
        bgr = b''.join(bytes(px for j, px in enumerate(b[r * w * 4:(r + 1) * w * 4]) if j % 4 != 3) for r in range(h))
        self.assertEqual(b''.join(rows), bgr)

    def test_not_windows_is_unavailable(self):
        if sys.platform == 'win32':
            self.skipTest('Windows')
        self.assertFalse(ocr_direct.available())


class Route(unittest.TestCase):
    def setUp(self):
        self.mode = winapi.OCR_MODE

    def tearDown(self):
        winapi.OCR_MODE = self.mode

    def test_direct_rows_go_to_screen_coords(self):
        winapi.OCR_MODE = 'direct'
        with mock.patch.object(ocr_direct, 'read', return_value=([(10, 20, 50, 40, '레벨 62')], {'crop': 1, 'ocr': 9})):
            text, rows = winapi._ocr_box(_shot(), (100, 200, 300, 400), 'ko-KR', 2, True)
        self.assertEqual(text, '레벨 62')
        self.assertEqual(rows, [(105, 210, 125, 220, '레벨 62')])

    def test_falls_back_to_powershell(self):
        winapi.OCR_MODE = 'direct'
        with mock.patch.object(ocr_direct, 'read', side_effect=ocr_direct.DirectUnavailable('x')), \
                mock.patch.object(winapi, '_ocr_box_ps', return_value='글자') as ps:
            self.assertEqual(winapi._ocr_box(_shot(), (0, 0, 2, 2), 'ko-KR', 1, False), '글자')
        ps.assert_called_once()

    def test_missing_language_is_told_not_hidden(self):
        winapi.OCR_MODE = 'direct'
        with mock.patch.object(ocr_direct, 'read', side_effect=ocr_direct.DirectLanguageMissing('ko-KR')):
            with self.assertRaises(winapi.OcrLanguageMissing):
                winapi._ocr_box(_shot(), (0, 0, 2, 2), 'ko-KR', 1, False)

    def test_compare_logs_numbers_only(self):
        winapi.OCR_MODE = 'compare'
        out = []
        with mock.patch.object(ocr_direct, 'read', return_value=([(0, 0, 5, 5, '비밀 글자')], {'crop': 1, 'ocr': 5})), \
                mock.patch.object(winapi, '_ocr_box_ps', return_value=('비밀 글자', [(0, 0, 5, 5, '비밀 글자')])), \
                mock.patch('builtins.print', side_effect=lambda *a, **k: out.append(' '.join(map(str, a)))):
            self.assertEqual(winapi._ocr_box(_shot(), (0, 0, 2, 2), 'ko-KR', 1, False), '비밀 글자')
            for _ in range(50):
                if any('compare' in o for o in out):
                    break
                time.sleep(0.02)
        log = '\n'.join(out)
        self.assertIn('ocr compare', log)
        self.assertIn('identical', log)
        self.assertNotIn('비밀', log)                     # never the screen text

    def test_agreement(self):
        a = winapi.agreement([(0, 0, 1, 1, '물리 피해')], [(0, 0, 1, 1, '물리 피해')])
        self.assertTrue(a['equal'])
        b = winapi.agreement([(0, 0, 1, 1, '물리 피해')], [(0, 0, 1, 1, '물?피해')])
        self.assertFalse(b['equal'])
        self.assertLess(b['same'], 100)


class Worker(unittest.TestCase):
    def _worker(self):
        w = ocr_direct._Worker.__new__(ocr_direct._Worker)
        import queue as q
        w.jobs = q.Queue(maxsize=2)
        w.busy_since = 0.0
        return w

    def test_stuck_call_fails_fast(self):
        w = self._worker()
        w.busy_since = time.perf_counter() - 30
        with self.assertRaises(ocr_direct.DirectUnavailable):
            w.call(lambda: 1, 5)

    def test_queue_full_fails_fast(self):
        w = self._worker()
        w.jobs.put_nowait((None, {}))
        w.jobs.put_nowait((None, {}))
        with self.assertRaises(ocr_direct.DirectUnavailable):
            w.call(lambda: 1, 5)

    def test_compare_one_at_a_time_and_capped(self):
        winapi._compare.update(n=0, busy=True)
        with mock.patch('threading.Thread') as th:
            winapi._compare_later(_shot(), (0, 0, 1, 1), 'ko-KR', 1, [], 1)
            th.assert_not_called()
            winapi._compare.update(n=winapi.COMPARE_MAX, busy=False)
            winapi._compare_later(_shot(), (0, 0, 1, 1), 'ko-KR', 1, [], 1)
            th.assert_not_called()
        winapi._compare.update(n=0, busy=False)


if __name__ == '__main__':
    unittest.main()
