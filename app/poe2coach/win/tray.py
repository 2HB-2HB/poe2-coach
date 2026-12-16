"""Tray icon (notification area) for the coach window.

The icon lives on its own small thread with a hidden window and its own message loop, like the hotkeys.
Clicks arrive in `self.events`: 'open' (left click) or ('menu', x, y) (right click), which the app's poll handles
on the Tk thread (the menu itself is a dark Tk popup, ui/tray_menu.py, not the plain Windows menu). Nothing here reads the screen or the clipboard, and nothing is sent to the game.
"""
from __future__ import annotations

import ctypes
import queue
import threading

from .winapi import IS_WIN

WM_TRAY = 0x8000 + 21              # our callback message (WM_APP + 21)
WM_LBUTTONUP, WM_LBUTTONDBLCLK, WM_RBUTTONUP, WM_CONTEXTMENU = 0x0202, 0x0203, 0x0205, 0x007B
WM_DESTROY, WM_CLOSE = 0x0002, 0x0010
NIM_ADD, NIM_MODIFY, NIM_DELETE = 0, 1, 2
NIF_MESSAGE, NIF_ICON, NIF_TIP, NIF_INFO = 0x1, 0x2, 0x4, 0x10
IMAGE_ICON, LR_LOADFROMFILE = 1, 0x10
IDI_APPLICATION = 32512

if IS_WIN:
    from ctypes import wintypes as w

    LRESULT = ctypes.c_ssize_t
    WNDPROC = ctypes.WINFUNCTYPE(LRESULT, w.HWND, w.UINT, w.WPARAM, w.LPARAM)

    class WNDCLASSEXW(ctypes.Structure):
        _fields_ = [('cbSize', w.UINT), ('style', w.UINT), ('lpfnWndProc', WNDPROC), ('cbClsExtra', ctypes.c_int),
                    ('cbWndExtra', ctypes.c_int), ('hInstance', w.HINSTANCE), ('hIcon', w.HICON),
                    ('hCursor', w.HANDLE), ('hbrBackground', w.HBRUSH), ('lpszMenuName', w.LPCWSTR),
                    ('lpszClassName', w.LPCWSTR), ('hIconSm', w.HICON)]

    class GUID(ctypes.Structure):
        _fields_ = [('a', ctypes.c_ulong), ('b', ctypes.c_ushort), ('c', ctypes.c_ushort), ('d', ctypes.c_ubyte * 8)]

    class NOTIFYICONDATAW(ctypes.Structure):
        _fields_ = [('cbSize', w.DWORD), ('hWnd', w.HWND), ('uID', w.UINT), ('uFlags', w.UINT),
                    ('uCallbackMessage', w.UINT), ('hIcon', w.HICON), ('szTip', w.WCHAR * 128),
                    ('dwState', w.DWORD), ('dwStateMask', w.DWORD), ('szInfo', w.WCHAR * 256),
                    ('uVersion', w.UINT), ('szInfoTitle', w.WCHAR * 64), ('dwInfoFlags', w.DWORD),
                    ('guidItem', GUID), ('hBalloonIcon', w.HICON)]

    user = ctypes.WinDLL('user32', use_last_error=True)
    shell = ctypes.WinDLL('shell32', use_last_error=True)
    kernel = ctypes.WinDLL('kernel32', use_last_error=True)
    user.DefWindowProcW.argtypes = [w.HWND, w.UINT, w.WPARAM, w.LPARAM]
    user.DefWindowProcW.restype = LRESULT
    user.RegisterClassExW.argtypes = [ctypes.POINTER(WNDCLASSEXW)]
    user.RegisterClassExW.restype = w.ATOM
    user.CreateWindowExW.argtypes = [w.DWORD, w.LPCWSTR, w.LPCWSTR, w.DWORD, ctypes.c_int, ctypes.c_int, ctypes.c_int,
                                     ctypes.c_int, w.HWND, w.HMENU, w.HINSTANCE, w.LPVOID]
    user.CreateWindowExW.restype = w.HWND
    user.DestroyWindow.argtypes = [w.HWND]
    user.PostMessageW.argtypes = [w.HWND, w.UINT, w.WPARAM, w.LPARAM]
    user.GetMessageW.argtypes = [ctypes.POINTER(w.MSG), w.HWND, w.UINT, w.UINT]
    user.TranslateMessage.argtypes = [ctypes.POINTER(w.MSG)]
    user.DispatchMessageW.argtypes = [ctypes.POINTER(w.MSG)]
    user.DispatchMessageW.restype = LRESULT
    user.LoadImageW.argtypes = [w.HINSTANCE, w.LPCWSTR, w.UINT, ctypes.c_int, ctypes.c_int, w.UINT]
    user.LoadImageW.restype = w.HANDLE
    user.LoadIconW.argtypes = [w.HINSTANCE, w.LPVOID]
    user.LoadIconW.restype = w.HICON
    user.DestroyIcon.argtypes = [w.HICON]
    user.PostQuitMessage.argtypes = [ctypes.c_int]
    user.GetSystemMetrics.argtypes = [ctypes.c_int]
    user.SetForegroundWindow.argtypes = [w.HWND]
    user.GetCursorPos.argtypes = [ctypes.POINTER(w.POINT)]
    user.RegisterWindowMessageW.argtypes = [w.LPCWSTR]
    user.RegisterWindowMessageW.restype = w.UINT
    shell.Shell_NotifyIconW.argtypes = [w.DWORD, ctypes.POINTER(NOTIFYICONDATAW)]
    shell.Shell_NotifyIconW.restype = w.BOOL
    kernel.GetModuleHandleW.argtypes = [w.LPCWSTR]
    kernel.GetModuleHandleW.restype = w.HMODULE


def click_action(lparam: int) -> str:
    """Mouse message on the icon -> event name: left click/double click opens; right click shows the menu."""
    msg = lparam & 0xFFFF
    if msg in (WM_LBUTTONUP, WM_LBUTTONDBLCLK):
        return 'open'
    if msg in (WM_RBUTTONUP, WM_CONTEXTMENU):
        return 'menu'
    return ''


class Tray:
    def __init__(self, icon_path: str, tip: str):
        self.icon_path = str(icon_path)
        self.tip = tip[:127]
        self.events = queue.Queue()
        self.hwnd = None
        self._thread = None
        self._ready = threading.Event()
        self._proc = None          # keep the callback alive
        self._hicon = None
        self._balloon = None

    def start(self) -> bool:
        if not IS_WIN:
            return False
        self._thread = threading.Thread(target=self._loop, name='tray', daemon=True)
        self._thread.start()
        self._ready.wait(3)
        return bool(self.hwnd)

    def notify(self, title: str, text: str):
        """One balloon (e.g. 'still running in the tray'). Safe from any thread."""
        if IS_WIN and self.hwnd:
            self._balloon = (title[:63], text[:255])
            user.PostMessageW(self.hwnd, WM_TRAY + 1, 0, 0)

    def stop(self):
        if IS_WIN and self.hwnd:
            user.PostMessageW(self.hwnd, WM_CLOSE, 0, 0)
            if self._thread:
                self._thread.join(2)
        self.hwnd = None

    # ------------------------------------------------------------------ tray thread
    def _data(self, flags):
        nid = NOTIFYICONDATAW()
        nid.cbSize = ctypes.sizeof(NOTIFYICONDATAW)
        nid.hWnd = self.hwnd
        nid.uID = 1
        nid.uFlags = flags
        nid.uCallbackMessage = WM_TRAY
        nid.hIcon = self._hicon
        nid.szTip = self.tip
        return nid

    def _add(self):
        shell.Shell_NotifyIconW(NIM_ADD, ctypes.byref(self._data(NIF_MESSAGE | NIF_ICON | NIF_TIP)))

    def _menu(self):
        pt = w.POINT()
        user.GetCursorPos(ctypes.byref(pt))
        user.SetForegroundWindow(self.hwnd)          # our process may take focus, so the Tk popup can close on click-away
        self.events.put(('menu', pt.x, pt.y))

    def _loop(self):
        hinst = kernel.GetModuleHandleW(None)
        taskbar_created = user.RegisterWindowMessageW('TaskbarCreated')

        def proc(hwnd, msg, wparam, lparam):
            try:
                if msg == WM_TRAY:
                    act = click_action(lparam)
                    if act == 'menu':
                        self._menu()
                    elif act:
                        self.events.put(act)
                    return 0
                if msg == WM_TRAY + 1 and self._balloon:
                    nid = self._data(NIF_INFO)
                    nid.szInfoTitle, nid.szInfo = self._balloon
                    shell.Shell_NotifyIconW(NIM_MODIFY, ctypes.byref(nid))
                    return 0
                if msg == WM_TRAY + 2:                 # a second start of the coach: show this one instead
                    self.events.put('open')
                    return 0
                if msg == taskbar_created:           # Explorer restarted: put the icon back
                    self._add()
                    return 0
                if msg == WM_CLOSE:
                    shell.Shell_NotifyIconW(NIM_DELETE, ctypes.byref(self._data(0)))
                    user.DestroyWindow(hwnd)
                    return 0
                if msg == WM_DESTROY:
                    user.PostQuitMessage(0)
                    return 0
            except Exception as exc:                   # a tray problem must never take the app down
                print('tray:', exc)
            return user.DefWindowProcW(hwnd, msg, wparam, lparam)

        self._proc = WNDPROC(proc)
        wc = WNDCLASSEXW()
        wc.cbSize = ctypes.sizeof(WNDCLASSEXW)
        wc.lpfnWndProc = self._proc
        wc.hInstance = hinst
        wc.lpszClassName = 'POE2CoachTray'
        user.RegisterClassExW(ctypes.byref(wc))        # fails harmlessly if already registered (app restart of tray)
        self.hwnd = user.CreateWindowExW(0, 'POE2CoachTray', 'POE2 Coach tray', 0, 0, 0, 0, 0,
                                         None, None, hinst, None)
        if not self.hwnd:
            self._ready.set()
            return
        size = user.GetSystemMetrics(49) or 16             # SM_CXSMICON: tray icon size at this DPI
        self._hicon = user.LoadImageW(None, self.icon_path, IMAGE_ICON, size, size, LR_LOADFROMFILE) or \
            user.LoadIconW(None, ctypes.c_void_p(IDI_APPLICATION))
        self._add()
        self._ready.set()
        msg = w.MSG()
        while user.GetMessageW(ctypes.byref(msg), None, 0, 0) > 0:
            user.TranslateMessage(ctypes.byref(msg))
            user.DispatchMessageW(ctypes.byref(msg))
