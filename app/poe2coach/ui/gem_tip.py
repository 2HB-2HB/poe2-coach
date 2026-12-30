"""Game-like gem tooltip: Korean game text (data/gem_tooltips.json, from poe2db) in a small dark popup next to
the mouse. Level ranges like "(5—20)" are the game's level-1 to max values."""
from __future__ import annotations

import re
import tkinter as tk

from .. import datastore
from .common import px, FONT

BG, EDGE = '#0d0f13', '#5a4a2c'
COL = {'name': '#e8d7a8', 'type': '#b5a37a', 'prop': '#c8c8c8', 'req': '#9a9a9a', 'desc': '#d7c49a',
       'head': '#e8d7a8', 'mod': '#8c9cff', 'qhead': '#9a9a9a', 'quality': '#8c9cff', 'extra': '#e3c75a'}
_tips = None
_meta = {}


def tips() -> dict:
    global _tips, _meta
    if _tips is None:
        try:
            data = datastore.load('gem_tooltips.json')
            _tips = data['gems']
            _meta = {k: data.get(k) for k in ('_patch', '_fetched')}
        except (OSError, KeyError, ValueError):
            _tips = {}
    return _tips


def source_line() -> str:
    """Which game patch the tooltip text is from; unknown patch = said so, never assumed current."""
    tips()
    patch, day = _meta.get('_patch'), _meta.get('_fetched')
    if not patch:
        return '설명 기준 패치 미확인 (poe2db)'
    return f'설명: poe2db {patch} 기준' + (f' · {day[5:7]}/{day[8:10]} 받음' if day and len(day) >= 10 else '')


def find(name: str):
    t = tips()
    if not name:
        return None
    for n in (name, re.sub(r' Support$', '', name), name + ' Support'):
        if n in t:
            return t[n]
    low = datastore.fold(name)                 # PoB2 "Morrigan's Insight" = poe2db "Mórrigan's Insight"
    return next((v for k, v in t.items() if datastore.fold(k) == low), None)


class GemTip:
    """One popup per owner widget; show(name, x_root, y_root, extra) / hide()."""

    def __init__(self, owner):
        self.owner = owner
        self.win = None
        self.key = None

    def hide(self):
        if self.win is not None:
            self.win.destroy()
            self.win = None
        self.key = None

    def show(self, name, x, y, extra=''):
        key = (name, extra)
        if key == self.key and self.win is not None:
            self._place(x, y)
            return
        self.hide()
        tip = find(name)
        if tip is None:
            return
        self.key = key
        w = tk.Toplevel(self.owner)
        w.overrideredirect(True)
        try:
            w.attributes('-topmost', True)
        except tk.TclError:
            pass
        w.configure(bg=EDGE)
        box = tk.Frame(w, bg=BG, padx=10, pady=8)
        box.pack(padx=1, pady=1)

        def line(text, kind, bold=False, pad=0, anchor='w'):
            tk.Label(box, text=text, bg=BG, fg=COL[kind], justify='left' if anchor == 'w' else 'center',
                     wraplength=px(380), font=(FONT[0], 10 if kind != 'name' else 12, 'bold' if bold else 'normal'),
                     anchor=anchor).pack(fill='x', anchor=anchor, pady=(pad, 0))

        # the same Korean name as every list in the app (the game's 1.0 name, datastore.ko_name)
        line(datastore.ko_name(name) or tip.get('ko') or name, 'name', bold=True, anchor='center')
        sub = tip.get('type', '')
        line(f'{sub} · {name}' if sub else name, 'type', anchor='center')
        tk.Frame(box, bg=EDGE, height=1).pack(fill='x', pady=4)
        if extra:
            line(extra, 'extra', bold=True)
        for kind, text in tip.get('lines', []):
            if kind == 'sep':
                tk.Frame(box, bg='#2a2f38', height=1).pack(fill='x', pady=4)
            else:
                line(text, kind, bold=kind == 'head', pad=4 if kind in ('head', 'qhead') else 0)
        tk.Frame(box, bg='#2a2f38', height=1).pack(fill='x', pady=(6, 2))
        tk.Label(box, text=source_line(), bg=BG, fg='#6f7682', font=(FONT[0], 8), anchor='e').pack(fill='x')
        self.win = w
        self._place(x, y)

    def _bounds(self):
        """Where the tip may go: the coach window's own box (so it stays on the coach's monitor; the screen size
        Tk reports is only the main monitor, home 2026-12-25: the tip was cut at the edge of the other monitor)."""
        try:
            top = self.owner.winfo_toplevel()
            l, t = top.winfo_rootx(), top.winfo_rooty()
            return l, t, l + top.winfo_width(), t + top.winfo_height()
        except tk.TclError:
            w = self.win
            return 0, 0, w.winfo_screenwidth(), w.winfo_screenheight()

    def _place(self, x, y):
        w = self.win
        w.update_idletasks()
        tw, th = w.winfo_reqwidth(), w.winfo_reqheight()
        nx, ny = tip_spot(x, y, tw, th, self._bounds())
        w.geometry(f'+{nx}+{ny}')
        w.lift()


def tip_spot(x, y, tw, th, bounds):
    """Top-left corner for a tw x th tip near the mouse (x, y), inside bounds (l, t, r, b) when it fits: right of
    the mouse, else left of it, else pushed inside."""
    l, t, r, b = bounds
    if x + 18 + tw <= r:
        nx = x + 18
    elif x - 18 - tw >= l:
        nx = x - 18 - tw
    else:
        nx = max(l, r - tw)
    ny = min(max(t, y - 10), max(t, b - th - 4))
    return nx, ny

