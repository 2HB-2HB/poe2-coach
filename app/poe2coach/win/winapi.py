"""Small Windows helpers. Nothing here sends input to the game or reads its memory.

* Hotkeys: RegisterHotKey on a background thread (the OS tells us when the user pressed the combo;
  we never watch other keys and never press keys ourselves).
* game_window(): is the foreground window Path of Exile 2? Only the exe *name* is read.
* read_clipboard(): the text the user copied with Ctrl+C in the game, read once per hotkey press.
* grab(): THE one screen picture of a key press (only while the game is in front). Everything that press needs
  (OCR text near the mouse or of the window, lining up the tree arrows) is read from that same picture.
  Nothing reads the screen on a timer (GGG policy: one read per manual key press).
* ocr_shot(): Windows' own OCR on part of that picture (no second capture).
* AdviceCard: a small window that never takes focus, shown next to the mouse.
"""
from __future__ import annotations

import ctypes
import os
import queue
import subprocess
import time
import threading
from pathlib import Path

IS_WIN = os.name == 'nt'
GAME_EXES = {'pathofexile.exe', 'pathofexilesteam.exe', 'pathofexileeg.exe', 'pathofexile_x64.exe',
             'pathofexile_x64steam.exe', 'pathofexile_x64eg.exe', 'pathofexile2.exe', 'pathofexile2steam.exe',
             'pathofexilex64.exe', 'pathofexile_kg.exe', 'pathofexile_x64_kg.exe', 'pathofexile_x64kg.exe'}

MOD_ALT, MOD_CONTROL, MOD_SHIFT, MOD_NOREPEAT = 0x1, 0x2, 0x4, 0x4000
WM_HOTKEY, WM_QUIT = 0x0312, 0x0012
WM_APP_GAME = 0x8000 + 7          # our own message: game came to the front (wParam 1) / went away (0)

if IS_WIN:
    from ctypes import wintypes as w
    user = ctypes.WinDLL('user32', use_last_error=True)
    kernel = ctypes.WinDLL('kernel32', use_last_error=True)
    gdi = ctypes.WinDLL('gdi32', use_last_error=True)
    user.GetForegroundWindow.restype = w.HWND
    user.GetClassNameW.argtypes = [w.HWND, w.LPWSTR, ctypes.c_int]
    user.GetWindowThreadProcessId.argtypes = [w.HWND, ctypes.POINTER(w.DWORD)]
    user.GetWindowRect.argtypes = [w.HWND, ctypes.POINTER(w.RECT)]
    user.GetCursorPos.argtypes = [ctypes.POINTER(w.POINT)]
    user.RegisterHotKey.argtypes = [w.HWND, ctypes.c_int, w.UINT, w.UINT]
    user.keybd_event.argtypes = [w.BYTE, w.BYTE, w.DWORD, ctypes.c_size_t]
    user.MapVirtualKeyW.argtypes = [w.UINT, w.UINT]
    user.MapVirtualKeyW.restype = w.UINT
    user.GetClipboardSequenceNumber.restype = w.DWORD
    user.UnregisterHotKey.argtypes = [w.HWND, ctypes.c_int]
    user.GetMessageW.argtypes = [ctypes.POINTER(w.MSG), w.HWND, w.UINT, w.UINT]
    user.PostThreadMessageW.argtypes = [w.DWORD, w.UINT, w.WPARAM, w.LPARAM]
    user.CreateWindowExW.argtypes = [w.DWORD, w.LPCWSTR, w.LPCWSTR, w.DWORD, ctypes.c_int, ctypes.c_int, ctypes.c_int,
                                     ctypes.c_int, w.HWND, w.HMENU, w.HINSTANCE, w.LPVOID]
    user.CreateWindowExW.restype = w.HWND
    user.DestroyWindow.argtypes = [w.HWND]
    user.SetWindowTextW.argtypes = [w.HWND, w.LPCWSTR]
    user.SetLayeredWindowAttributes.argtypes = [w.HWND, w.DWORD, w.BYTE, w.DWORD]
    user.SetWindowPos.argtypes = [w.HWND, w.HWND, ctypes.c_int, ctypes.c_int, ctypes.c_int, ctypes.c_int, w.UINT]
    user.ShowWindow.argtypes = [w.HWND, ctypes.c_int]
    user.SendMessageW.argtypes = [w.HWND, w.UINT, w.WPARAM, w.LPARAM]
    user.GetAncestor.argtypes = [w.HWND, w.UINT]
    user.GetAncestor.restype = w.HWND
    user.GetWindowLongW.argtypes = [w.HWND, ctypes.c_int]
    user.GetWindowLongW.restype = ctypes.c_long
    user.SetWindowLongW.argtypes = [w.HWND, ctypes.c_int, ctypes.c_long]
    user.SetWindowLongW.restype = ctypes.c_long
    _setlp = getattr(user, 'SetWindowLongPtrW', user.SetWindowLongW)
    _setlp.argtypes = [w.HWND, ctypes.c_int, ctypes.c_ssize_t]
    _setlp.restype = ctypes.c_ssize_t
    _getlp = getattr(user, 'GetWindowLongPtrW', user.GetWindowLongW)
    _getlp.argtypes = [w.HWND, ctypes.c_int]
    _getlp.restype = ctypes.c_ssize_t
    user.IsWindowVisible.argtypes = [w.HWND]
    user.GetOpenClipboardWindow.restype = w.HWND
    user.IsIconic.argtypes = [w.HWND]
    gdi.GetStockObject.argtypes = [ctypes.c_int]
    gdi.GetStockObject.restype = w.HANDLE
    kernel.OpenProcess.restype = w.HANDLE
    kernel.OpenProcess.argtypes = [w.DWORD, w.BOOL, w.DWORD]
    kernel.CloseHandle.argtypes = [w.HANDLE]
    kernel.QueryFullProcessImageNameW.argtypes = [w.HANDLE, w.DWORD, w.LPWSTR, ctypes.POINTER(w.DWORD)]
    kernel.GetCurrentThreadId.restype = w.DWORD


def on_a_monitor(x, y, width, height=0) -> bool:
    """Is the top of a window at x, y (w x h, desktop pixels) on some monitor, the main one or another?
    (A window left on the right-hand monitor comes back there; one on an unplugged monitor does not.)"""
    if not IS_WIN:
        return -50 < x and -10 < y
    try:
        pt = w.POINT(int(x + min(width, 400) // 2), int(y + 12))      # the title bar: where the player grabs it
        user.MonitorFromPoint.restype = w.HMONITOR
        user.MonitorFromPoint.argtypes = [w.POINT, w.DWORD]
        return bool(user.MonitorFromPoint(pt, 0))                  # MONITOR_DEFAULTTONULL
    except (AttributeError, OSError):
        return False


class _MONITORINFO(ctypes.Structure):
    _fields_ = [('cbSize', ctypes.c_ulong), ('rcMonitor', ctypes.c_long * 4), ('rcWork', ctypes.c_long * 4),
                ('dwFlags', ctypes.c_ulong)]


def work_area_at(x, y):
    """(left, top, right, bottom) of the work area (screen minus taskbar) of the monitor under x, y; None when
    no monitor is there or not on Windows."""
    if not IS_WIN:
        return None
    try:
        user.MonitorFromPoint.restype = w.HMONITOR
        user.MonitorFromPoint.argtypes = [w.POINT, w.DWORD]
        mon = user.MonitorFromPoint(w.POINT(int(x), int(y)), 0)
        if not mon:
            return None
        info = _MONITORINFO()
        info.cbSize = ctypes.sizeof(_MONITORINFO)
        user.GetMonitorInfoW.argtypes = [w.HMONITOR, ctypes.c_void_p]
        if not user.GetMonitorInfoW(mon, ctypes.byref(info)):
            return None
        return tuple(info.rcWork)
    except (AttributeError, OSError):
        return None


def fit_in(area, x, y, width, height):
    """Move a window at x, y so it lies inside area (left, top, right, bottom); top-left wins when too big."""
    l, t, r, b = area
    x = max(l, min(x, r - width))
    y = max(t, min(y, b - height))
    return x, y


def window_dpi(hwnd) -> int:
    """DPI of the monitor a window is on (96 = 100 %), 0 when unknown."""
    if not IS_WIN or not hwnd:
        return 0
    try:
        user.GetDpiForWindow.restype = w.UINT
        user.GetDpiForWindow.argtypes = [w.HWND]
        return int(user.GetDpiForWindow(hwnd))
    except (AttributeError, OSError):
        return 0


def set_dpi_aware():
    if not IS_WIN:
        return
    try:
        if not user.SetProcessDpiAwarenessContext(ctypes.c_void_p(-4)):
            user.SetProcessDPIAware()
    except AttributeError:
        user.SetProcessDPIAware()


# ------------------------------------------------------------------ hotkeys

def parse_combo(text: str):
    """'Ctrl+Alt+I' -> (modifiers, virtual key)."""
    mods, vk = MOD_NOREPEAT, None
    for part in text.replace(' ', '').split('+'):
        p = part.casefold()
        if p in ('ctrl', 'control'):
            mods |= MOD_CONTROL
        elif p == 'alt':
            mods |= MOD_ALT
        elif p == 'shift':
            mods |= MOD_SHIFT
        elif len(part) == 1 and part.isalnum():
            vk = ord(part.upper())
        elif p.startswith('f') and p[1:].isdigit() and 1 <= int(p[1:]) <= 12:
            vk = 0x6F + int(p[1:])
        else:
            raise ValueError(f'단축키를 읽지 못했어요: {text}')
    if vk is None:
        raise ValueError(f'단축키를 읽지 못했어요: {text}')
    if mods == MOD_NOREPEAT and not 0x70 <= vk <= 0x7B:
        raise ValueError(f'글자·숫자 키는 Ctrl/Alt/Shift와 같이 써야 해요 (F1~F12는 혼자 써도 돼요): {text}')
    return mods, vk


def game_only(text: str) -> bool:
    """Any F-key combo (F6, Ctrl+F6, ...): only taken while POE2 is the window in front, so other programs keep
    their F-keys."""
    try:
        _, vk = parse_combo(text)
    except ValueError:
        return False
    return 0x70 <= vk <= 0x7B


def is_game_exe(name: str) -> bool:
    """POE2 by exe name: the known names, or any PathOfExile*.exe (Kakao / Steam / Epic builds differ)."""
    n = (name or '').casefold()
    return n in GAME_EXES or (n.startswith('pathofexile') and n.endswith('.exe'))


GAME_WINDOW_CLASS = 'POEWindowClass'      # the game's window class (same for every client / launcher)
last_front = {'exe': '', 'cls': '', 'game': False}


def window_class(hwnd) -> str:
    if not IS_WIN or not hwnd:
        return ''
    buf = ctypes.create_unicode_buffer(256)
    return buf.value if user.GetClassNameW(hwnd, buf, 256) else ''


def _log(msg):
    import time
    print(f'[hotkey] {time.strftime("%H:%M:%S")} p{os.getpid()} {msg}', flush=True)


class Hotkeys:
    """Registers combos with Windows. Pressed names arrive in `self.events` (a queue the UI polls).

    Combos with Ctrl/Alt/Shift + a letter are registered all the time. F-key combos are registered only while the game
    is the window in front (set_game_front), so F6 still works as usual in a browser or Explorer."""

    def __init__(self, combos: dict, fkeys_always: bool = False):
        self.fkeys_always = fkeys_always       # setting: take bare F-keys all the time (game never detected)
        self.combos = {k: v for k, v in combos.items() if v}   # name -> 'Ctrl+Alt+I' / 'F6' ('' = not used)
        self.events = queue.Queue()
        self.failed = []
        self._thread = None
        self._tid = None
        self._ready = threading.Event()
        self.game_front = False

    def start(self):
        if not IS_WIN:
            return False
        self._thread = threading.Thread(target=self._loop, name='hotkeys', daemon=True)
        self._thread.start()
        self._ready.wait(3)
        return True

    def set_game_front(self, front: bool):
        """Called from the UI poll when the game comes to the front or goes away."""
        front = bool(front)
        if front == self.game_front:
            return
        self.game_front = front
        if IS_WIN and self._tid:
            user.PostThreadMessageW(self._tid, WM_APP_GAME, 1 if front else 0, 0)

    def _loop(self):
        self._tid = kernel.GetCurrentThreadId()
        ids, bare, bare_on = {}, {}, set()
        for i, (name, combo) in enumerate(self.combos.items(), 1):
            try:
                mods, vk = parse_combo(combo)
            except ValueError:
                self.failed.append(combo)
                continue
            if 0x70 <= vk <= 0x7B and not self.fkeys_always:
                bare[i] = (name, mods, vk)
                continue
            if user.RegisterHotKey(None, i, mods, vk):
                ids[i] = name
                _log(f'{name} = {combo} registered (always)')
            else:
                self.failed.append(combo)
                _log(f'{name} = {combo} could not be registered (error {ctypes.get_last_error()})')
        self._ready.set()
        _log(f'hotkey thread {self._tid} ready: always {sorted(ids.values())}, game-only {[b[0] for b in bare.values()]}')
        msg = w.MSG()
        try:
            while user.GetMessageW(ctypes.byref(msg), None, 0, 0) > 0:
                if msg.message == WM_HOTKEY:
                    _log(f'pressed {ids.get(msg.wParam, "?")} (id {msg.wParam})')
                    if msg.wParam in ids:
                        self.events.put(ids[msg.wParam])
                elif msg.message == WM_APP_GAME:
                    _log(f'game {"in front: F-keys on" if msg.wParam else "not in front: F-keys off"}')
                    for i, (name, mods, vk) in bare.items():
                        if msg.wParam and i not in bare_on:
                            if user.RegisterHotKey(None, i, mods, vk):
                                ids[i] = name
                                bare_on.add(i)
                                _log(f'{name} registered')
                            else:
                                err = ctypes.get_last_error()
                                _log(f'{name} key could not be registered (error {err}): another program uses it?')
                                combo = next((c for n, c in self.combos.items() if n == name), name)
                                if combo not in self.failed:
                                    self.failed.append(combo)
                        elif not msg.wParam and i in bare_on:
                            user.UnregisterHotKey(None, i)
                            ids.pop(i, None)
                            bare_on.discard(i)
        finally:
            for i in ids:
                user.UnregisterHotKey(None, i)
            _log(f'hotkey thread {self._tid} stopped')

    def stop(self):
        if IS_WIN and self._tid:
            user.PostThreadMessageW(self._tid, WM_QUIT, 0, 0)
            if self._thread:
                self._thread.join(2)          # wait until the old keys are released before new ones register
        self._tid = None


# ------------------------------------------------------------------ game window

def game_window():
    """(mouse_x, mouse_y, left, top, right, bottom, hwnd) when POE2 is in front and the mouse is on it."""
    if not IS_WIN:
        return None
    hwnd = user.GetForegroundWindow()
    pid = w.DWORD()
    user.GetWindowThreadProcessId(hwnd, ctypes.byref(pid))
    cls = window_class(hwnd)
    if cls != GAME_WINDOW_CLASS:
        proc = kernel.OpenProcess(0x1000, False, pid)    # PROCESS_QUERY_LIMITED_INFORMATION: exe name only
        if not proc:
            _log(f'key pressed but the front window [{cls}] could not be checked (error {ctypes.get_last_error()})')
            return None
        try:
            size = w.DWORD(1024)
            buf = ctypes.create_unicode_buffer(size.value)
            if not kernel.QueryFullProcessImageNameW(proc, 0, buf, ctypes.byref(size)):
                _log(f'key pressed but the front window [{cls}] has no readable exe name')
                return None
            if not is_game_exe(Path(buf.value).name):
                _log(f'key pressed but the front window is {Path(buf.value).name} [{cls}], not the game')
                return None
        finally:
            kernel.CloseHandle(proc)
    pt = w.POINT()
    if not user.GetCursorPos(ctypes.byref(pt)):
        return None
    box = client_box(hwnd)
    if box is None:
        return None
    return (pt.x, pt.y) + box + (hwnd,)


def client_from(left, top, width, height):
    """Client area on the desktop from its top-left corner (ClientToScreen) and size (GetClientRect)."""
    return left, top, left + width, top + height


def client_box(hwnd):
    """(left, top, right, bottom) on the desktop of the part of the window the game draws into (its client area).
    GetWindowRect also holds the title bar and the frame of a windowed game (31 px + 8 px at 100 %, more at 150 %),
    so the game's own height came out too big: the fixed-zoom tree read then used the wrong scale and searched from
    the wrong place (tree not found / nothing read in windowed mode). Borderless or fullscreen: same as the window
    rect. Falls back to the window rect when the client area can't be read."""
    rect = w.RECT()
    try:
        user.GetClientRect.argtypes = [w.HWND, ctypes.POINTER(w.RECT)]
        user.ClientToScreen.argtypes = [w.HWND, ctypes.POINTER(w.POINT)]
        if user.GetClientRect(hwnd, ctypes.byref(rect)) and rect.right > 0 and rect.bottom > 0:
            org = w.POINT(0, 0)
            if user.ClientToScreen(hwnd, ctypes.byref(org)):
                return client_from(org.x, org.y, rect.right, rect.bottom)
    except (AttributeError, OSError):
        pass
    if not user.GetWindowRect(hwnd, ctypes.byref(rect)):
        return None
    return rect.left, rect.top, rect.right, rect.bottom


VK_CONTROL, VK_MENU, VK_C = 0x11, 0x12, 0x43


def fkeys_down() -> bool:
    """Is any F1-F12 key still physically held (the hotkey that was just pressed)? Looks at key state only."""
    if not IS_WIN:
        return False
    return any(user.GetAsyncKeyState(vk) & 0x8000 for vk in range(0x70, 0x7C))


CLOSE_KEYS = (0x01, 0x02, 0x1B)          # left / right mouse button, Esc


def key_states(keys=CLOSE_KEYS) -> dict:
    """{vk: (down now, pressed since the last call)} for these keys/buttons. Key state only: no screen, no
    clipboard. The 'since' bit can be taken by another program (Microsoft docs), so callers also watch 'down'."""
    if not IS_WIN:
        return {vk: (False, False) for vk in keys}
    out = {}
    for vk in keys:
        st = user.GetAsyncKeyState(vk)
        out[vk] = (bool(st & 0x8000), bool(st & 0x0001))
    return out


def copy_diag() -> str:
    """Why a copy may have done nothing, without reading the clipboard: which window holds it open right now,
    which modifier keys are physically down, and which window is in front."""
    if not IS_WIN:
        return 'not windows'
    try:
        held = user.GetOpenClipboardWindow()
        mods = [n for n, vk in (('Shift', 0x10), ('Ctrl', 0x11), ('Alt', 0x12)) if user.GetAsyncKeyState(vk) & 0x8000]
        fg = user.GetForegroundWindow()
        return (f'clipboard held by {window_class(held) if held else "nobody"} · keys down {mods or "none"} · '
                f'front {window_class(fg) if fg else "?"}')
    except Exception as exc:
        return f'diag failed: {exc}'


def send_copy(ctx, advanced=True) -> bool:
    """The ONE game action of a copy-key press: Ctrl(+Alt)+C to the game in front, like Awakened PoE Trade.
    Sent only when POE2 is the foreground window; nothing else is ever sent."""
    if not IS_WIN or not ctx or user.GetForegroundWindow() != ctx[6]:
        return False
    keys = [VK_CONTROL] + ([VK_MENU] if advanced else []) + [VK_C]
    import time
    # Real key timing + hardware scan codes: the game reads keys once per frame, so a press that goes down and up
    # in the same microsecond (no scan code) can be missed, which leaves only Alt seen (advanced tooltip, no copy).
    # 1.0.52: held a little longer (modifiers 30 ms apart, C held 70 ms) so even a 20-30 fps frame sees the
    # whole combination; home logs showed about half of the copies doing nothing with the shorter timing.
    for k in keys:
        user.keybd_event(k, user.MapVirtualKeyW(k, 0) & 0xFF, 0, 0)
        time.sleep(0.03)
    time.sleep(0.07)
    for k in reversed(keys):
        user.keybd_event(k, user.MapVirtualKeyW(k, 0) & 0xFF, 2, 0)      # KEYEVENTF_KEYUP
        time.sleep(0.01)
    note_read('send Ctrl+Alt+C' if advanced else 'send Ctrl+C')
    return True


_front_cache = {}


def game_in_front() -> bool:
    """POE2 is the window in front: the game's window class, or its exe name (cached per window handle)."""
    if not IS_WIN:
        return False
    hwnd = user.GetForegroundWindow()
    if not hwnd:
        return False
    if hwnd in _front_cache:
        return _front_cache[hwnd]
    pid = w.DWORD()
    user.GetWindowThreadProcessId(hwnd, ctypes.byref(pid))
    cls = window_class(hwnd)
    ok = True if cls == GAME_WINDOW_CLASS else None
    name = ''
    proc = kernel.OpenProcess(0x1000, False, pid) if ok is None else None
    if proc:
        try:
            size = w.DWORD(1024)
            buf = ctypes.create_unicode_buffer(size.value)
            if kernel.QueryFullProcessImageNameW(proc, 0, buf, ctypes.byref(size)):
                name = Path(buf.value).name
                ok = is_game_exe(name)
        finally:
            kernel.CloseHandle(proc)
    if ok is None:                      # couldn't ask this time (e.g. the game is still starting): try again later
        return False
    if len(_front_cache) > 200:
        _front_cache.clear()
    _front_cache[hwnd] = ok
    last_front.update(exe=name, cls=cls, game=ok)
    _log(f'front window {name or "?"} [{cls}] -> game={ok}')
    return ok


def own_popup_in_front(main_hwnd=None) -> bool:
    """The window in front is one of the coach's own small windows (card, arrows, marking guide), not the main
    window. Clicking or showing one of those must not switch the F-keys off while playing."""
    if not IS_WIN:
        return False
    hwnd = user.GetForegroundWindow()
    if not hwnd:
        return False
    pid = w.DWORD()
    user.GetWindowThreadProcessId(hwnd, ctypes.byref(pid))
    if pid.value != os.getpid():
        return False
    return not main_hwnd or int(hwnd) != int(main_hwnd)


def toplevel_hwnd(tk_window):
    """Windows handle of a Tk toplevel (the frame Windows sees)."""
    if not IS_WIN:
        return None
    try:
        return user.GetAncestor(tk_window.winfo_id(), 2)       # GA_ROOT
    except Exception:
        return None


def cursor_pos():
    if not IS_WIN:
        return None
    pt = w.POINT()
    return (pt.x, pt.y) if user.GetCursorPos(ctypes.byref(pt)) else None


READS = {'screen': 0, 'clipboard': 0}


def note_read(kind):
    """Every screen/clipboard read leaves a line in log.txt, so a home test can check 0 reads without a key press
    and at most 1 per press."""
    import time
    READS[kind] = READS.get(kind, 0) + 1
    print(f'[read] {time.strftime("%H:%M:%S")} {kind} #{READS[kind]}', flush=True)


def clipboard_seq():
    """Windows' clipboard change counter. Looking at it does NOT read the clipboard's content (not a read)."""
    if not IS_WIN:
        return None
    try:
        return int(user.GetClipboardSequenceNumber())
    except Exception:
        return None


def read_clipboard(tk_root) -> str:
    """The ONLY place the app reads clipboard content (each call is counted in log.txt as [read] clipboard)."""
    note_read('clipboard')
    try:
        return tk_root.clipboard_get()
    except Exception:
        return ''


# ------------------------------------------------------------------ OCR (fallback, once per press)

def ocr(ctx, language='ko-KR', whole=False) -> str:
    """One key press = one screenshot: grab the screen once, then read text around the mouse (or the whole window)."""
    shot = grab(ctx)
    if not shot:
        raise RuntimeError('화면을 읽지 못했어요 (게임 창이 앞에 있어야 해요).')
    return ocr_shot(shot, ctx, language, whole)


class Shot(tuple):
    """(width, height, BGRA) of one screenshot, in desktop coordinates from (0, 0), plus .game = the game window
    box in it (so 'visible' means inside the game, not anywhere on the picture)."""
    game = None


def grab_area(ctx, sw, sh):
    """Area to capture: the main screen, widened right / down so a game on another monitor there is inside
    (review 2026-12-19). A game left of / above the main screen has negative coordinates: None (not supported)."""
    l, t, r, b = ctx[2:6]
    if l < 0 or t < 0:
        return None
    return 0, 0, max(sw, r), max(sh, b)


def game_window_anywhere():
    """The game window's place on the desktop even when the coach is in front (a button in the app): found by
    its window class, geometry only (no screen or clipboard read). Same shape as game_window, mouse = its centre."""
    ctx = game_window()
    if ctx or not IS_WIN:
        return ctx
    try:
        user.FindWindowW.argtypes = [w.LPCWSTR, w.LPCWSTR]
        user.FindWindowW.restype = w.HWND
        hwnd = user.FindWindowW(GAME_WINDOW_CLASS, None)
        if not hwnd or user.IsIconic(hwnd):          # minimised: its rect is (-32000, ...), not a place on screen
            return None
        box = client_box(hwnd)
        if box is None:
            return None
    except Exception:                                   # noqa: BLE001
        return None
    l, t, r, b = box
    return ((l + r) // 2, (t + b) // 2, l, t, r, b, hwnd)


def desk_span(sw, sh, ctx=None):
    """Size of a full-cover window placed at +0+0 so its own coordinates stay desktop coordinates and it still
    covers a game on a monitor right of / below the main one (same area as the F6 capture)."""
    ctx = ctx if ctx is not None else game_window_anywhere()
    area = grab_area(ctx, sw, sh) if ctx else None
    return (area[2], area[3]) if area else (sw, sh)


def game_rect(sw, sh, ctx=None):
    """The game window (l, t, r, b) on the desktop (also when the coach is in front), else the main screen."""
    ctx = ctx if ctx is not None else game_window_anywhere()
    return tuple(ctx[2:6]) if ctx else (0, 0, sw, sh)


def grab(ctx):
    """THE one screen read of a key press: (width, height, BGRA) covering the game window, only while POE2 is in front."""
    if not ctx or not IS_WIN:
        return None
    if user.GetForegroundWindow() != ctx[6]:
        return None
    area = grab_area(ctx, user.GetSystemMetrics(0), user.GetSystemMetrics(1))
    if area is None:
        print('[read] game window is left of / above the main screen: not read (move it to the main screen '
              'or a monitor to its right / below)', flush=True)
        return None
    with hidden_from_capture():
        raw = capture_screen(*area)
    if not raw:
        return None
    shot = Shot(raw)
    shot.game = tuple(ctx[2:6])
    return shot


def ocr_box(ctx, whole=False, shot=None):
    x, y, l, t, r, b = ctx[:6]
    if whole:
        box = (l, t, r, b)
    else:
        box = (max(l, x - 500), max(t, y - 400), min(r, x + 500), min(b, y + 370))
    if shot:
        box = (max(0, box[0]), max(0, box[1]), min(shot[0], box[2]), min(shot[1], box[3]))
    return box


def bmp_bytes(shot, box, zoom=1) -> bytes:
    """24-bit BMP of part of a (width, height, BGRA) screenshot (no extra screen read).
    zoom=2 doubles every pixel: Windows OCR reads the game's small tooltip letters much better that way."""
    import struct
    W, H, data = shot
    x0, y0, x1, y1 = box
    w, h = max(0, x1 - x0), max(0, y1 - y0)
    if not w or not h:
        raise ValueError('빈 영역')
    zoom = 2 if zoom == 2 else 1
    ow, oh = w * zoom, h * zoom
    pad = (-ow * 3) % 4
    rows = []
    for yy in range(y1 - 1, y0 - 1, -1):            # bottom-up rows
        row = bytearray(data[(yy * W + x0) * 4:(yy * W + x1) * 4])
        del row[3::4]
        if zoom == 2:
            big = bytearray(len(row) * 2)
            for c in range(3):
                big[c::6] = row[c::3]
                big[3 + c::6] = row[c::3]
            row = big
        line = bytes(row) + b'\0' * pad
        rows.append(line)
        if zoom == 2:
            rows.append(line)
    pixels = b''.join(rows)
    head = struct.pack('<2sIHHI', b'BM', 54 + len(pixels), 0, 0, 54)
    info = struct.pack('<IiiHHIIiiII', 40, ow, oh, 1, 24, 0, len(pixels), 2835, 2835, 0, 0)
    return head + info + pixels


def parse_ocr_boxes(out: str, box, zoom=1):
    """'l<TAB>t<TAB>r<TAB>b<TAB>text' lines from ocr.ps1 -Boxes -> (plain text, [(l, t, r, b, text)] in screen px)."""
    rows = []
    for line in (out or '').splitlines():
        parts = line.split('\t', 4)
        if len(parts) != 5:
            continue
        try:
            l, t, r, b = (int(v) for v in parts[:4])
        except ValueError:
            continue
        rows.append((box[0] + l // zoom, box[1] + t // zoom, box[0] + r // zoom, box[1] + b // zoom, parts[4]))
    return '\n'.join(r[4] for r in rows), rows


OCR_MAX = 2600          # Windows.Media.Ocr refuses pictures bigger than this on either side (4K screens)


def ocr_tiles(box, limit=OCR_MAX, overlap=120):
    """Split a box into pieces no bigger than `limit` px a side (with some overlap so no line is cut away)."""
    l, t, r, b = box

    def cuts(a, z):
        if z - a <= limit:
            return [(a, z)]
        n = -(-(z - a - overlap) // (limit - overlap))
        step = (z - a - overlap) / n
        return [(int(a + i * step), min(z, int(a + i * step + step + overlap))) for i in range(n)]
    return [(x0, y0, x1, y1) for y0, y1 in cuts(t, b) for x0, x1 in cuts(l, r)]


def ocr_shot(shot, ctx, language='ko-KR', whole=False, boxes=False):
    """Text from an already taken screenshot (Windows OCR on a temp picture; the screen is not read again).
    boxes=True: (text, [(left, top, right, bottom, line text)]) with screen positions of each line.
    A whole window bigger than Windows OCR allows (4K) is read in pieces of the SAME picture."""
    box = ocr_box(ctx, whole, shot)
    if whole and (box[2] - box[0] > OCR_MAX or box[3] - box[1] > OCR_MAX):
        rows, seen = [], set()
        for piece in ocr_tiles(box):
            _t, part = _ocr_box(shot, piece, language, 1, True)
            for row in part:
                key = (row[4], round(row[0] / 40), round(row[1] / 20))
                if key not in seen:                # a line read twice in the overlap counts once
                    seen.add(key)
                    rows.append(row)
        rows.sort(key=lambda r: (r[1], r[0]))
        text = '\n'.join(r[4] for r in rows)
        return (text, rows) if boxes else text
    return _ocr_box(shot, box, language, 1 if whole else 2, boxes)


OCR_MODE = 'compare'     # 'direct' | 'powershell' | 'compare' (direct is used, PowerShell runs after it on the
                         # same picture only to log speed + agreement; set from settings.ocr_engine by the app)


def _ocr_box(shot, box, language, zoom, boxes):
    """One OCR of part of THIS press's picture. Direct WinRT first (fast, in memory); PowerShell when direct is
    off or fails. In 'compare' mode PowerShell also reads the same picture afterwards, in the background, and the
    log gets both times and how much the two agree (numbers only: no screen text in logs)."""
    if OCR_MODE in ('direct', 'compare'):
        try:
            from . import ocr_direct
            rows, ms = ocr_direct.read(shot, box, language, zoom)
        except Exception as exc:                       # noqa: BLE001 - PowerShell below
            if 'DirectLanguageMissing' == type(exc).__name__:
                raise OcrLanguageMissing(f'{language} OCR 없음') from None
            print(f'[read] ocr direct unavailable -> PowerShell ({type(exc).__name__}: {str(exc)[:80]})', flush=True)
        else:
            res = [(box[0] + l // zoom, box[1] + t // zoom, box[0] + r // zoom, box[1] + b // zoom, x)
                   for l, t, r, b, x in rows]
            px = (box[2] - box[0]) * (box[3] - box[1]) * zoom * zoom
            print(f'[read] ocr direct {ms["ocr"]} ms (crop {ms["crop"]} ms, {px // 1000}k px, {len(res)} lines)',
                  flush=True)
            if OCR_MODE == 'compare':
                _compare_later(shot, box, language, zoom, res, ms['crop'] + ms['ocr'])
            text = '\n'.join(r[4] for r in res)
            return (text, res) if boxes else text
    t0 = time.perf_counter()
    out = _ocr_box_ps(shot, box, language, zoom, boxes)
    print(f'[read] ocr powershell {round((time.perf_counter() - t0) * 1000)} ms', flush=True)
    return out


def agreement(a_rows, b_rows) -> dict:
    """How alike two reads of the same picture are, as numbers only (for the log): lines, letters, same text %."""
    import difflib
    ta = '\n'.join(r[4] for r in a_rows)
    tb = '\n'.join(r[4] for r in b_rows)
    sm = difflib.SequenceMatcher(None, ta, tb, autojunk=False)
    return {'lines': (len(a_rows), len(b_rows)), 'chars': (len(ta), len(tb)), 'same': round(sm.ratio() * 100, 1),
            'equal': ta == tb}


COMPARE_MAX = 40          # PowerShell comparisons per run (trial only; review 08cbb16: diagnostic, not forever)
_compare = {'n': 0, 'busy': False}


def _compare_later(shot, box, language, zoom, direct_rows, direct_ms):
    """At most one comparison at a time and COMPARE_MAX per run, so it never competes with the next F6."""
    import threading
    if _compare['busy'] or _compare['n'] >= COMPARE_MAX:
        return
    _compare['busy'] = True
    _compare['n'] += 1

    def go():
        try:
            t0 = time.perf_counter()
            _t, ps_rows = _ocr_box_ps(shot, box, language, zoom, True)
            ms = round((time.perf_counter() - t0) * 1000)
            a = agreement(direct_rows, ps_rows)
            print(f'[read] ocr compare: direct {direct_ms} ms vs powershell {ms} ms · lines {a["lines"][0]}/'
                  f'{a["lines"][1]} · letters {a["chars"][0]}/{a["chars"][1]} · same {a["same"]}%'
                  f'{" (identical)" if a["equal"] else ""}', flush=True)
        except Exception as exc:                       # noqa: BLE001
            print(f'[read] ocr compare: powershell failed ({type(exc).__name__})', flush=True)
        finally:
            _compare['busy'] = False
    threading.Thread(target=go, name='ocr-compare', daemon=True).start()


def _ocr_box_ps(shot, box, language, zoom, boxes):
    import tempfile
    import os
    fd, path = tempfile.mkstemp(prefix='poe2-shot-', suffix='.bmp')
    try:
        with os.fdopen(fd, 'wb') as f:
            f.write(bmp_bytes(shot, box, zoom=zoom))
        script = Path(__file__).with_name('ocr.ps1')
        cmd = ['powershell.exe', '-NoProfile', '-NonInteractive', '-ExecutionPolicy', 'Bypass', '-File', str(script),
               '-X', '0', '-Y', '0', '-W', '1', '-H', '1', '-Language', language, '-ImagePath', path]
        if boxes:
            cmd.append('-Boxes')
        res = subprocess.run(cmd, capture_output=True, timeout=20,
                             creationflags=getattr(subprocess, 'CREATE_NO_WINDOW', 0))
    finally:
        try:
            os.remove(path)
        except OSError:
            pass
    if res.returncode:
        err = res.stderr.decode('utf-8', 'replace')
        print('[read] ocr script failed: ' + ' '.join(err.split())[:300], flush=True)   # script error, no screen text
        raise (OcrLanguageMissing if ocr_language_missing(err) else OcrScriptError)(ocr_error_text(err))
    out = res.stdout.decode('utf-8-sig', 'replace').strip()
    if boxes:
        return parse_ocr_boxes(out, box, zoom)
    return out


class OcrLanguageMissing(RuntimeError):
    """Windows has no OCR for the chosen language (the player can install it)."""


class OcrScriptError(RuntimeError):
    """The coach's OCR script failed for another reason (a coach bug, not a Windows setting)."""


def ocr_language_missing(err: str) -> bool:
    return 'language unavailable' in err or 'OCR language' in err


def ocr_error_text(err: str) -> str:
    """What to tell the player when ocr.ps1 failed: only a missing language really is theirs to fix."""
    if ocr_language_missing(err):
        return ('Windows에 이 언어의 글자 인식(OCR)이 없어요. 설정 > 시간 및 언어 > 언어 및 지역 > 한국어 ⋯ > '
                '언어 옵션 > 광학 문자 인식 → 다운로드 후 다시 해 보세요.')
    return ('글자 인식(OCR) 중에 코치 쪽 오류가 났어요. Windows 설정 문제는 아니에요. log.txt에 남겼으니 '
            '알려 주세요.\n' + err.strip()[:200])


# ------------------------------------------------------------------ advice card

class AdviceCard:
    """A no-activate, click-through text box next to the mouse (never takes focus from the game)."""

    def __init__(self):
        self.hwnd = None

    def show(self, ctx, text, width=440, max_lines=9):
        if not IS_WIN or not ctx:
            return False
        x, y, left, top, right, bottom = ctx[:6]
        if right - left < width + 40 or bottom - top < 200:
            return False
        if self.hwnd is None:
            # WS_EX: NOACTIVATE | LAYERED | TRANSPARENT | TOOLWINDOW | TOPMOST
            self.hwnd = user.CreateWindowExW(0x08080028 | 0x80, 'STATIC', '', 0x80800080, 0, 0, 0, 0,
                                             None, None, None, None)
            if not self.hwnd:
                return False
            user.SendMessageW(self.hwnd, 0x30, gdi.GetStockObject(17) or 0, 0)
            user.SetLayeredWindowAttributes(self.hwnd, 0, 240, 2)
            exclude_from_capture(self.hwnd)
        from textwrap import wrap
        lines = [piece for line in text.splitlines() for piece in (wrap(line, 38) or [''])][:max_lines]
        height = 22 + 18 * len(lines)
        ax = x + 36 if x + 36 + width <= right else x - width - 36
        ay = min(max(y + 32, top), bottom - height)
        ax = min(max(ax, left), right - width)
        user.SetWindowTextW(self.hwnd, '\n'.join(lines))
        # HWND_TOPMOST, SWP_NOACTIVATE | SWP_SHOWWINDOW | SWP_NOOWNERZORDER
        return bool(user.SetWindowPos(self.hwnd, w.HWND(-1), ax, ay, width, height, 0x0010 | 0x0040 | 0x0200))

    def hide(self):
        if self.hwnd:
            user.ShowWindow(self.hwnd, 0)

    def close(self):
        if self.hwnd:
            user.DestroyWindow(self.hwnd)
        self.hwnd = None


# ------------------------------------------------------------------ one screenshot (tree auto align)

def capture_screen(left, top, width, height):
    """(width, height, BGRA bytes) of the screen area, read once with GDI. None if it failed / not Windows."""
    if not IS_WIN or width <= 0 or height <= 0:
        return None
    note_read('screen')

    class BITMAPINFOHEADER(ctypes.Structure):
        _fields_ = [('biSize', w.DWORD), ('biWidth', w.LONG), ('biHeight', w.LONG), ('biPlanes', w.WORD),
                    ('biBitCount', w.WORD), ('biCompression', w.DWORD), ('biSizeImage', w.DWORD),
                    ('biXPelsPerMeter', w.LONG), ('biYPelsPerMeter', w.LONG), ('biClrUsed', w.DWORD),
                    ('biClrImportant', w.DWORD)]

    gdi.CreateCompatibleDC.argtypes = [w.HDC]
    gdi.CreateCompatibleDC.restype = w.HDC
    gdi.CreateCompatibleBitmap.argtypes = [w.HDC, ctypes.c_int, ctypes.c_int]
    gdi.CreateCompatibleBitmap.restype = w.HBITMAP
    gdi.SelectObject.argtypes = [w.HDC, w.HGDIOBJ]
    gdi.SelectObject.restype = w.HGDIOBJ
    gdi.BitBlt.argtypes = [w.HDC, ctypes.c_int, ctypes.c_int, ctypes.c_int, ctypes.c_int, w.HDC, ctypes.c_int,
                           ctypes.c_int, w.DWORD]
    gdi.GetDIBits.argtypes = [w.HDC, w.HBITMAP, w.UINT, w.UINT, ctypes.c_void_p, ctypes.c_void_p, w.UINT]
    gdi.DeleteObject.argtypes = [w.HGDIOBJ]
    gdi.DeleteDC.argtypes = [w.HDC]
    user.GetDC.argtypes = [w.HWND]
    user.GetDC.restype = w.HDC
    user.ReleaseDC.argtypes = [w.HWND, w.HDC]
    screen = user.GetDC(None)
    if not screen:
        return None
    mem = gdi.CreateCompatibleDC(screen)
    bmp = gdi.CreateCompatibleBitmap(screen, width, height)
    try:
        old = gdi.SelectObject(mem, bmp)
        ok = gdi.BitBlt(mem, 0, 0, width, height, screen, left, top, 0x00CC0020)     # SRCCOPY
        gdi.SelectObject(mem, old)
        if not ok:
            return None
        hdr = BITMAPINFOHEADER()
        hdr.biSize = ctypes.sizeof(BITMAPINFOHEADER)
        hdr.biWidth, hdr.biHeight = width, -height            # negative = top-down rows
        hdr.biPlanes, hdr.biBitCount, hdr.biCompression = 1, 32, 0
        buf = ctypes.create_string_buffer(width * height * 4)
        info = ctypes.create_string_buffer(ctypes.sizeof(BITMAPINFOHEADER) + 16)
        ctypes.memmove(info, ctypes.byref(hdr), ctypes.sizeof(BITMAPINFOHEADER))
        lines = gdi.GetDIBits(mem, bmp, 0, height, buf, info, 0)            # DIB_RGB_COLORS
        if lines != height:
            return None
        return width, height, buf.raw
    finally:
        gdi.DeleteObject(bmp)
        gdi.DeleteDC(mem)
        user.ReleaseDC(None, screen)


def keep_on_top(tk_window):
    """Re-assert topmost without activating (the game must keep keyboard focus)."""
    if not IS_WIN:
        return
    hwnd = user.GetAncestor(tk_window.winfo_id(), 2)
    if hwnd:
        # HWND_TOPMOST, SWP_NOSIZE | SWP_NOMOVE | SWP_NOACTIVATE
        user.SetWindowPos(hwnd, w.HWND(-1), 0, 0, 0, 0, 0x0001 | 0x0002 | 0x0010)


def _top_hwnd(tk_window):
    try:
        return user.GetAncestor(tk_window.winfo_id(), 2)
    except Exception:
        return None


def hide_window(tk_window):
    """Hide a Tk toplevel with ShowWindow(SW_HIDE). Elsewhere: withdraw."""
    if not IS_WIN:
        try:
            tk_window.withdraw()
        except Exception:
            pass
        return
    hwnd = _top_hwnd(tk_window)
    if hwnd:
        user.ShowWindow(hwnd, 0)


def show_no_activate(tk_window):
    """Show again without taking focus from the game (SW_SHOWNOACTIVATE). Elsewhere: deiconify."""
    if not IS_WIN:
        try:
            tk_window.deiconify()
        except Exception:
            pass
        return
    hwnd = _top_hwnd(tk_window)
    if hwnd:
        user.ShowWindow(hwnd, 4)


def float_on_top(tk_window, x=None, y=None, width=None, height=None, alpha=None, takes_keys=False) -> str:
    """Put one of our overlay windows (card, arrows) visibly on top of the game, without taking focus.

    Tk makes every Toplevel an *owned* window of the main coach window. When the coach sits minimized or in the
    tray, Windows keeps owned windows hidden as well, so the card said "shown" but nobody saw it. Here the window
    is cut loose from its owner (GWLP_HWNDPARENT = 0), marked as a tool window (no taskbar button), given its
    opacity directly and placed HWND_TOPMOST with SWP_SHOWWINDOW | SWP_NOACTIVATE.
    takes_keys=True is for the alignment window, which must get Enter / arrow keys (the game gets none of them).
    Returns a short diagnostic line for log.txt (visible / rect / owner state); no screen or clipboard is read."""
    if not IS_WIN:
        try:
            if None not in (x, y, width, height):
                tk_window.geometry(f'{width}x{height}+{x}+{y}')
            tk_window.deiconify()
        except Exception:
            pass
        return 'not windows'
    hwnd = _top_hwnd(tk_window)
    if not hwnd:
        return 'no hwnd'
    owner = _getlp(hwnd, -8)
    owner_iconic = bool(owner) and bool(user.IsIconic(owner))
    if owner:
        _setlp(hwnd, -8, 0)                                   # GWLP_HWNDPARENT -> no owner
    ex = user.GetWindowLongW(hwnd, -20)
    want = 0x80 | (0 if takes_keys else 0x08000000) | (0x80000 if alpha is not None else 0)   # TOOL | NOACTIVATE | LAYERED
    if ex & want != want:
        user.SetWindowLongW(hwnd, -20, ex | want)
    if alpha is not None:
        user.SetLayeredWindowAttributes(hwnd, 0, max(0, min(255, int(alpha * 255))), 0x2)   # LWA_ALPHA
    flags = (0 if takes_keys else 0x0010) | 0x0040            # NOACTIVATE | SHOWWINDOW
    if None in (x, y, width, height):
        flags |= 0x0001 | 0x0002                              # NOSIZE | NOMOVE
        x = y = width = height = 0
    user.SetWindowPos(hwnd, w.HWND(-1), int(x), int(y), int(width), int(height), flags)
    exclude_from_capture(hwnd)
    r = w.RECT()
    user.GetWindowRect(hwnd, ctypes.byref(r))
    fg = user.GetForegroundWindow()
    return (f'visible={bool(user.IsWindowVisible(hwnd))} rect=({r.left},{r.top},{r.right},{r.bottom}) '
            f'owner_was={"iconic" if owner_iconic else ("yes" if owner else "none")} '
            f'front={window_class(fg) if fg else "?"}')


_OVERLAYS = set()


def exclude_from_capture(hwnd) -> bool:
    """Remember one of our overlay windows. It is left out of OUR screen read only (hidden_from_capture around
    grab), so the next F6 picture sees the game, not our arrows or cards. The rest of the time the player's own
    screenshots show it (home 1.9.5: the F7 card could not be captured to send a bug report)."""
    if not IS_WIN or not hwnd:
        return False
    _OVERLAYS.add(int(hwnd))
    return True


class hidden_from_capture:
    """Around the one capture of a key press: our overlays get WDA_EXCLUDEFROMCAPTURE (Windows 10 2004+), DWM
    finishes a frame, the picture is taken, then they go back to normal. Older Windows refuses: ignored."""

    def __enter__(self):
        self.done = []
        if not IS_WIN:
            return self
        for key in list(_OVERLAYS):
            try:
                if not user.IsWindow(w.HWND(key)):
                    _OVERLAYS.discard(key)
                    continue
                if user.SetWindowDisplayAffinity(w.HWND(key), 0x11):
                    self.done.append(key)
            except Exception:                           # noqa: BLE001
                pass
        if self.done:
            try:
                ctypes.windll.dwmapi.DwmFlush()         # the next composed frame leaves them out
            except Exception:                           # noqa: BLE001
                pass
        return self

    def __exit__(self, *exc):
        for key in self.done:
            try:
                user.SetWindowDisplayAffinity(w.HWND(key), 0)
            except Exception:                           # noqa: BLE001
                pass
        return False


def make_click_through(tk_window, transparent=True) -> bool:
    """Never take focus; with transparent=True mouse clicks also pass through to the game.
    Returns False if Windows refused."""
    if not IS_WIN:
        return False
    hwnd = user.GetAncestor(tk_window.winfo_id(), 2)
    if not hwnd:
        return False
    flags = 0x80000 | 0x08000000 | (0x20 if transparent else 0)   # LAYERED | NOACTIVATE (| TRANSPARENT)
    user.SetWindowLongW(hwnd, -20, user.GetWindowLongW(hwnd, -20) | flags)
    return user.GetWindowLongW(hwnd, -20) & flags == flags


# ------------------------------------------------------------------ admin rights
# Windows blocks hotkeys and key presses from a normal program to a program running as administrator. The Kakao
# POE2 client runs as administrator (its exe name can't even be read), so the coach must run that way too.

def is_elevated() -> bool:
    if not IS_WIN:
        return False
    try:
        return bool(ctypes.windll.shell32.IsUserAnAdmin())
    except Exception:
        return False


def game_looks_elevated() -> bool:
    """The game window was found by its class but its process could not be opened: it runs as administrator."""
    return bool(last_front.get('game')) and not last_front.get('exe')


_LAYERS = r'Software\Microsoft\Windows NT\CurrentVersion\AppCompatFlags\Layers'


def _launcher_exe():
    from .. import update
    root = update.install_root()
    exe = root / 'POE2Coach.exe' if root else None
    return exe if exe and exe.is_file() else None


def runas_admin_flag() -> bool:
    """Windows' own "always run this program as administrator" flag for POE2Coach.exe (per user)."""
    exe = _launcher_exe()
    if not IS_WIN or not exe:
        return False
    import winreg
    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, _LAYERS) as k:
            val, _t = winreg.QueryValueEx(k, str(exe))
        return 'RUNASADMIN' in str(val).upper()
    except OSError:
        return False


def set_runas_admin_flag(on: bool) -> bool:
    exe = _launcher_exe()
    if not IS_WIN or not exe:
        return False
    import winreg
    with winreg.CreateKey(winreg.HKEY_CURRENT_USER, _LAYERS) as k:
        if on:
            winreg.SetValueEx(k, str(exe), 0, winreg.REG_SZ, '~ RUNASADMIN')
        else:
            try:
                winreg.DeleteValue(k, str(exe))
            except OSError:
                pass
    return True


def run_as_admin(exe, args='') -> bool:
    """Start exe with the Windows administrator prompt (UAC). False if the player said no."""
    if not IS_WIN:
        return False
    r = ctypes.windll.shell32.ShellExecuteW(None, 'runas', str(exe), args or None, str(Path(exe).parent), 1)
    return int(r) > 32
