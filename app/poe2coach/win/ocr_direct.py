"""Windows OCR called straight from the coach's own Python (PyWinRT), no PowerShell (user 2026-12-25).

The old way started powershell.exe for every read, compiled a C# snippet, loaded WinRT, made a new OCR engine,
wrote the picture to a temp BMP and read it back. Here one worker thread keeps its COM apartment, event loop and
one OCR engine per language, and the picture goes over in memory (BGRA of the SAME screenshot; no new screen read).

Results have the same shape as ocr.ps1 -Boxes: [(left, top, right, bottom, text)] in picture pixels.
Anything missing (no PyWinRT in this install, no OCR language, a WinRT error) raises, and the caller falls back to
the PowerShell way, so a broken direct path never leaves the player without a read.
"""
from __future__ import annotations

import queue
import sys
import threading
import time
from array import array


class DirectUnavailable(RuntimeError):
    """PyWinRT could not load here (not Windows, not bundled, wrong build)."""


class DirectLanguageMissing(RuntimeError):
    """Windows has no OCR engine for that language."""


_lock = threading.Lock()
_worker = None
_broken = ''              # set once loading failed: never try again in this run


def crop_bgra(shot, box, zoom=1) -> tuple[int, int, bytes]:
    """(width, height, top-down BGRA bytes) of part of a (W, H, BGRA) screenshot. zoom=2 doubles every pixel
    (Windows OCR reads small tooltip letters better), done with C-level array slicing, not a Python pixel loop."""
    W, H, data = shot
    x0, y0, x1, y1 = box
    w, h = max(0, x1 - x0), max(0, y1 - y0)
    if not w or not h:
        raise ValueError('빈 영역')
    zoom = 2 if zoom == 2 else 1
    rows = []
    for yy in range(y0, y1):
        row = bytes(data[(yy * W + x0) * 4:(yy * W + x1) * 4])
        if zoom == 2:
            src = array('I')
            src.frombytes(row)
            big = array('I', bytes(len(row) * 2))
            big[0::2] = src
            big[1::2] = src
            row = big.tobytes()
            rows.append(row)
        rows.append(row)
    return w * zoom, h * zoom, b''.join(rows)


def lines_of(result) -> list:
    """OcrResult -> [(l, t, r, b, text)] in picture px, one per line with words (same rule as ocr.ps1)."""
    out = []
    for line in result.lines:
        words = list(line.words)
        if not words:
            continue
        l = t = float('inf')
        r = b = 0.0
        for w in words:
            q = w.bounding_rect
            l, t = min(l, q.x), min(t, q.y)
            r, b = max(r, q.x + q.width), max(b, q.y + q.height)
        out.append((int(l), int(t), int(r), int(b), line.text))
    return out


class _Worker(threading.Thread):
    """One thread for every WinRT call: apartment, asyncio loop and engines are made once and reused."""

    def __init__(self):
        super().__init__(name='ocr-direct', daemon=True)
        self.jobs = queue.Queue(maxsize=2)            # bounded: a stuck WinRT call never piles up reads
        self.busy_since = 0.0                          # perf_counter of the job being run, 0 = idle
        self.ready = threading.Event()
        self.error = None
        self.engines = {}

    def run(self):
        import asyncio
        try:
            from winrt import runtime
            try:
                runtime.init_apartment(runtime.ApartmentType.MULTI_THREADED)
            except OSError:
                pass                                   # already initialised on this thread: fine
            from winrt.windows.media.ocr import OcrEngine
            from winrt.windows.globalization import Language
            from winrt.windows.graphics.imaging import SoftwareBitmap, BitmapPixelFormat, BitmapAlphaMode
            self.mods = (OcrEngine, Language, SoftwareBitmap, BitmapPixelFormat, BitmapAlphaMode)
            self.max_side = int(OcrEngine.max_image_dimension)
            self.loop = asyncio.new_event_loop()
        except Exception as exc:                       # noqa: BLE001 - any load problem = use PowerShell
            self.error = exc
            self.ready.set()
            return
        self.ready.set()
        while True:
            job = self.jobs.get()
            if job is None:
                return
            fn, box = job
            if time.perf_counter() > box['deadline']:
                box['err'] = TimeoutError('expired before start')    # the caller gave up: don't read it at all
                box['done'].set()
                continue
            self.busy_since = time.perf_counter()
            try:
                box['res'] = fn()
            except BaseException as exc:               # noqa: BLE001 - handed to the caller
                box['err'] = exc
            finally:
                self.busy_since = 0.0
            box['done'].set()

    def engine(self, language):
        OcrEngine, Language = self.mods[0], self.mods[1]
        if language not in self.engines:
            self.engines[language] = OcrEngine.try_create_from_language(Language(language))
        eng = self.engines[language]
        if eng is None:
            raise DirectLanguageMissing(language)
        return eng

    def recognize(self, w, h, bgra, language):
        _e, _l, SoftwareBitmap, BitmapPixelFormat, BitmapAlphaMode = self.mods
        eng = self.engine(language)
        # screenshots from GDI have alpha 0: IGNORE keeps the picture opaque
        bmp = SoftwareBitmap.create_copy_from_buffer(bgra, BitmapPixelFormat.BGRA8, w, h, BitmapAlphaMode.IGNORE)

        async def go():
            return await eng.recognize_async(bmp)
        try:
            return lines_of(self.loop.run_until_complete(go()))
        finally:
            try:
                bmp.close()
            except Exception:                          # noqa: BLE001
                pass

    def stuck(self, limit) -> bool:
        """A call has been running longer than limit seconds: treat the direct way as down until it returns."""
        return bool(self.busy_since) and time.perf_counter() - self.busy_since > limit

    def call(self, fn, timeout):
        if self.stuck(timeout):
            raise DirectUnavailable('previous direct OCR still running')
        box = {'done': threading.Event(), 'deadline': time.perf_counter() + timeout}
        try:
            self.jobs.put_nowait((fn, box))
        except queue.Full:
            raise DirectUnavailable('direct OCR queue full') from None
        if not box['done'].wait(timeout):
            raise TimeoutError('direct OCR took too long')
        if 'err' in box:
            raise box['err']
        return box['res']


def _get_worker(wait=10.0):
    global _worker, _broken
    if _broken:
        raise DirectUnavailable(_broken)
    if sys.platform != 'win32':
        _broken = 'not Windows'
        raise DirectUnavailable(_broken)
    with _lock:
        if _worker is None:
            _worker = _Worker()
            _worker.start()
    if not _worker.ready.wait(wait):
        raise DirectUnavailable('worker did not start')
    if _worker.error is not None:
        _broken = f'{type(_worker.error).__name__}: {str(_worker.error)[:80]}'
        raise DirectUnavailable(_broken)
    return _worker


def warm_up():
    """Load PyWinRT on the worker in the background (at start, no screen read), so the first F6 is fast too."""
    threading.Thread(target=lambda: _safe(_get_worker, 30.0), name='ocr-warm', daemon=True).start()


def _safe(fn, *a):
    try:
        fn(*a)
    except Exception:                                  # noqa: BLE001
        pass


def available() -> bool:
    try:
        _get_worker(0.0 if _worker is None else 5.0)
        return True
    except Exception:                                  # noqa: BLE001
        return False


def read(shot, box, language='ko-KR', zoom=1, timeout=15.0):
    """[(l, t, r, b, text)] in picture px of the cropped (and zoomed) part, plus timings {'crop', 'ocr'} in ms."""
    t0 = time.perf_counter()
    w, h, bgra = crop_bgra(shot, box, zoom)
    t1 = time.perf_counter()
    wk = _get_worker()
    if max(w, h) > wk.max_side:
        raise ValueError(f'picture too big for Windows OCR ({w}x{h} > {wk.max_side})')
    rows = wk.call(lambda: wk.recognize(w, h, bgra, language), timeout)
    t2 = time.perf_counter()
    return rows, {'crop': round((t1 - t0) * 1000), 'ocr': round((t2 - t1) * 1000)}
