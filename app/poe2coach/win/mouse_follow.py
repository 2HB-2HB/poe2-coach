"""Passive-tree arrows follow the tree while the player drags or scrolls it (user's choice 2026-12-19, OFF by
default; idea from ePOE's public guide, no code).

A low-level mouse hook only WATCHES the mouse: every event is passed on untouched (CallNextHookEx), nothing is
blocked, changed or sent, and the screen is not read (0 reads, so the one-read-per-key-press rule holds). The hook
runs only while the setting is on and the arrows are on screen; the app applies the movement only while the game
is in front.

Wheel: how much one notch zooms is not known in advance. It is learned from F6 realignments: scale after / scale
before, over the notches scrolled in between. Two estimates that agree set the factor, a third checks it. Until
then a wheel turn hides the arrows and asks for F6.
"""
from __future__ import annotations

import ctypes
import queue
import threading

from .winapi import IS_WIN

DRAG_MIN = 4                 # px: shorter = a click (allocating a node), not a drag
AGREE = 0.04                 # two wheel estimates within 4 % set the factor


class MouseWatch:
    """Thread with a WH_MOUSE_LL hook. events: ('down', x, y) / ('drag', x, y) once past DRAG_MIN /
    ('up', dx, dy) / ('wheel', notches, x, y)."""

    def __init__(self):
        self.events = queue.Queue()
        self._tid = None
        self._thread = None
        self._proc = None

    @property
    def running(self):
        return self._thread is not None and self._thread.is_alive()

    def start(self):
        if not IS_WIN or self.running:
            return self.running
        ready = threading.Event()
        self._thread = threading.Thread(target=self._run, args=(ready,), daemon=True)
        self._thread.start()
        ready.wait(2)
        return self.running

    def stop(self):
        if self._tid:
            ctypes.windll.user32.PostThreadMessageW(self._tid, 0x0012, 0, 0)     # WM_QUIT
        self._tid = None
        self._thread = None

    def _run(self, ready):
        from ctypes import wintypes as w
        user = ctypes.WinDLL('user32', use_last_error=True)
        kernel = ctypes.WinDLL('kernel32', use_last_error=True)

        class MSLL(ctypes.Structure):
            _fields_ = [('pt', w.POINT), ('mouseData', w.DWORD), ('flags', w.DWORD), ('time', w.DWORD),
                        ('extra', ctypes.c_size_t)]
        LRESULT = ctypes.c_ssize_t
        HOOKPROC = ctypes.WINFUNCTYPE(LRESULT, ctypes.c_int, w.WPARAM, w.LPARAM)
        user.CallNextHookEx.argtypes = [w.HHOOK, ctypes.c_int, w.WPARAM, w.LPARAM]
        user.CallNextHookEx.restype = LRESULT
        user.SetWindowsHookExW.argtypes = [ctypes.c_int, HOOKPROC, w.HINSTANCE, w.DWORD]
        user.SetWindowsHookExW.restype = w.HHOOK
        down = [None, False]                      # start point, drag announced

        def proc(code, wparam, lparam):
            try:
                if code >= 0:
                    m = ctypes.cast(lparam, ctypes.POINTER(MSLL)).contents
                    if not (m.flags & 1):         # LLMHF_INJECTED: not a real hand movement
                        x, y = m.pt.x, m.pt.y
                        if wparam == 0x0201:      # WM_LBUTTONDOWN
                            down[0], down[1] = (x, y), False
                            self.events.put(('down', x, y))
                        elif wparam == 0x0200 and down[0] is not None and not down[1]:
                            if abs(x - down[0][0]) + abs(y - down[0][1]) >= DRAG_MIN:
                                down[1] = True
                                self.events.put(('drag', x, y))
                        elif wparam == 0x0202 and down[0] is not None:   # WM_LBUTTONUP
                            dx, dy = x - down[0][0], y - down[0][1]
                            down[0] = None
                            self.events.put(('up', dx, dy))
                        elif wparam == 0x020A:    # WM_MOUSEWHEEL
                            delta = ctypes.c_short(m.mouseData >> 16).value
                            self.events.put(('wheel', delta / 120.0, x, y))
            except Exception:
                pass
            return user.CallNextHookEx(None, code, wparam, lparam)   # always passed on, never blocked

        self._proc = HOOKPROC(proc)
        hook = user.SetWindowsHookExW(14, self._proc, kernel.GetModuleHandleW(None), 0)   # WH_MOUSE_LL
        self._tid = kernel.GetCurrentThreadId()
        ready.set()
        if not hook:
            print('[follow] mouse hook refused', flush=True)
            self._tid = None
            return
        print('[follow] watching mouse movement (no screen read)', flush=True)
        msg = w.MSG()
        while user.GetMessageW(ctypes.byref(msg), None, 0, 0) > 0:
            pass
        user.UnhookWindowsHookEx(hook)
        print('[follow] stopped', flush=True)


def learn_wheel(samples: list, ratio: float, notches: float):
    """One F6 realignment after `notches` unmodelled wheel notches changed the scale by `ratio`.
    Returns (samples, factor or 0.0). factor = per-notch zoom once two estimates agree (a third checks it)."""
    if not notches or ratio <= 0 or abs(notches) > 40:
        return samples, factor_of(samples)
    est = ratio ** (1.0 / notches)
    if not 0.5 < est < 2.0 or abs(est - 1) < 0.005:
        return samples, factor_of(samples)
    samples = (list(samples) + [round(est, 5)])[-3:]
    return samples, factor_of(samples)


def factor_of(samples) -> float:
    """Mean of the newest estimates that agree with each other (at least 2), else 0.0 (not known)."""
    s = list(samples)[-3:]
    for group in (s, s[-2:]):
        if len(group) >= 2 and max(group) / min(group) - 1 <= AGREE:
            return sum(group) / len(group)
    return 0.0
