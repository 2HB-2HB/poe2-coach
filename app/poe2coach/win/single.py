"""One coach at a time.

With the tray, the window's X only hides the app, so a second click on the desktop shortcut would start a second
coach (two tray icons, hotkeys fighting). The first coach holds a named mutex; a second start asks the first one to
show its window (through its tray window) and exits. An update restart sets POE2COACH_RESTART and waits for the old
coach to finish quitting instead.
"""
from __future__ import annotations

import ctypes
import os

from .winapi import IS_WIN

MUTEX_NAME = 'Local\\POE2Coach.single-instance'
RESTART_ENV = 'POE2COACH_RESTART'
ERROR_ALREADY_EXISTS = 183
WAIT_OBJECT_0, WAIT_ABANDONED = 0x0, 0x80
WM_TRAY_SHOW = 0x8000 + 23            # tray.py: bring the window up

if IS_WIN:
    from ctypes import wintypes as w
    kernel = ctypes.WinDLL('kernel32', use_last_error=True)
    user = ctypes.WinDLL('user32', use_last_error=True)
    kernel.CreateMutexW.argtypes = [w.LPVOID, w.BOOL, w.LPCWSTR]
    kernel.CreateMutexW.restype = w.HANDLE
    kernel.WaitForSingleObject.argtypes = [w.HANDLE, w.DWORD]
    kernel.WaitForSingleObject.restype = w.DWORD
    kernel.CloseHandle.argtypes = [w.HANDLE]
    user.FindWindowW.argtypes = [w.LPCWSTR, w.LPCWSTR]
    user.FindWindowW.restype = w.HWND
    user.PostMessageW.argtypes = [w.HWND, w.UINT, w.WPARAM, w.LPARAM]

_held = None


def acquire(wait_seconds: float = 0.0) -> bool:
    """True when this coach is the only one (keeps the mutex until the process ends)."""
    global _held
    if not IS_WIN:
        return True
    h = kernel.CreateMutexW(None, True, MUTEX_NAME)
    if not h:
        return True                              # can't tell: never block the app over this
    if ctypes.get_last_error() != ERROR_ALREADY_EXISTS:
        _held = h
        return True
    r = kernel.WaitForSingleObject(h, int(max(0.0, wait_seconds) * 1000))
    if r in (WAIT_OBJECT_0, WAIT_ABANDONED):     # the other coach has quit (or crashed): ours now
        _held = h
        return True
    kernel.CloseHandle(h)
    return False


def wake_existing() -> bool:
    """Ask the running coach to show its window. False when it has no tray window to ask."""
    if not IS_WIN:
        return False
    hwnd = user.FindWindowW('POE2CoachTray', None)
    return bool(hwnd) and bool(user.PostMessageW(hwnd, WM_TRAY_SHOW, 0, 0))


def is_restart() -> bool:
    """Started by our own updater (the old coach is still closing). Read once, then cleared."""
    return bool(os.environ.pop(RESTART_ENV, ''))


def restart_env() -> dict:
    env = dict(os.environ)
    env[RESTART_ENV] = '1'
    return env


def start_decision(restart: bool, first_try: bool, woke: bool, second_try: bool) -> str:
    """'run' / 'woke' (other coach shown, exit quietly) / 'busy' (tell the player it is already running)."""
    if first_try:
        return 'run'
    if restart:
        return 'run' if second_try else 'busy'
    if woke:
        return 'woke'
    return 'run' if second_try else 'busy'


def release():
    """Let go of the one-coach lock now (we are about to start a new coach and quit)."""
    global _held
    if IS_WIN and _held:
        try:
            ctypes.windll.kernel32.ReleaseMutex(_held)
        except Exception:
            pass
        kernel.CloseHandle(_held)
    _held = None
