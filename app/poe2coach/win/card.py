"""In-game advice card: a dark, game-styled box next to the copied item that never takes focus.

Rows are (text, style). Styles: title, good, bad, warn, gold, blue, dim, body, prefix, suffix, sep.
Size follows the game window height (designed at 1440p), height fits the content, and the card is put
on the other side of the screen centre from the mouse so it does not cover the game's item tooltip.
"""
from __future__ import annotations

import tkinter as tk

from . import winapi

BG = '#0e0c09'
BORDER = '#8a6d3b'
COLORS = {
    'title': '#f2d58a', 'good': '#7fdc8e', 'bad': '#f07a6a', 'warn': '#f3c35b', 'gold': '#e6c06a',
    'blue': '#8fb7ff', 'dim': '#9b958a', 'body': '#e9e4da', 'prefix': '#a9c4ff', 'suffix': '#a9c4ff',
}
FONT = 'Malgun Gothic'


def layout(ctx_rect, mouse, card_w, card_h, margin):
    """Where to put the card: opposite half from the mouse, near the mouse height, inside the game window."""
    left, top, right, bottom = ctx_rect
    mx, my = mouse
    width = right - left
    if mx >= left + width / 2:          # item/tooltip on the right -> card left of the screen centre
        x = left + int(width * 0.62) - card_w - margin * 4
    else:
        x = left + int(width * 0.38) + margin * 4
    x = max(left + margin, min(x, right - card_w - margin))
    y = my - card_h // 3
    y = max(top + margin, min(y, bottom - card_h - margin))
    return int(x), int(y)


class Card:
    def __init__(self, root: tk.Misc):
        self.root = root
        self.win = None
        self.body = None
        self._after = None
        self.visible = False
        self.ctx = None
        self.rows = []

    def _ensure(self):
        if self.win is not None:
            return
        w = tk.Toplevel(self.root)
        w.withdraw()
        w.overrideredirect(True)
        w.configure(bg=BORDER)
        try:
            w.attributes('-topmost', True)
            w.attributes('-alpha', 0.0)
        except tk.TclError:
            pass
        self.body = tk.Frame(w, bg=BG)
        self.body.pack(fill='both', expand=True, padx=2, pady=2)
        w.geometry('10x10+-4000+-4000')
        w.deiconify()                    # mapped once, off screen and invisible; later only moved/faded
        w.update_idletasks()
        winapi.make_click_through(w)
        self.win = w

    def show(self, ctx, rows, seconds=12):
        """ctx = winapi.game_window() tuple. Returns True when shown."""
        if not ctx:
            return False
        self._ensure()
        self.ctx, self.rows = ctx, list(rows)
        mx, my, left, top, right, bottom = ctx[:6]
        scale = max(0.75, min(2.0, (bottom - top) / 1440))
        card_w = int(600 * scale)
        pad = int(14 * scale)
        for child in self.body.winfo_children():
            child.destroy()
        inner = tk.Frame(self.body, bg=BG)
        inner.pack(fill='both', expand=True, padx=pad, pady=int(pad * 0.8))
        for text, style in self.rows:
            if style == 'sep':
                tk.Frame(inner, bg=BORDER, height=max(1, int(scale))).pack(fill='x', pady=int(6 * scale))
                continue
            size = 25 if style == 'title' else (17 if style == 'dim' else 20)
            weight = 'bold' if style in ('title', 'good', 'bad', 'gold') else 'normal'
            tk.Label(inner, text=text, bg=BG, fg=COLORS.get(style, COLORS['body']), anchor='w', justify='left',
                     font=(FONT, -int(size * scale), weight), wraplength=card_w - 2 * pad - 4).pack(fill='x')
        self.win.update_idletasks()
        card_h = self.win.winfo_reqheight()
        x, y = layout((left, top, right, bottom), (mx, my), card_w, card_h, int(8 * scale))
        self.win.geometry(f'{card_w}x{card_h}+{x}+{y}')
        try:
            self.win.attributes('-alpha', 0.94)
            self.win.attributes('-topmost', True)
        except tk.TclError:
            pass
        winapi.keep_on_top(self.win)
        self.visible = True
        if self._after:
            self.root.after_cancel(self._after)
        self._after = self.root.after(int(seconds * 1000), self.hide)
        return True

    def update(self, extra_rows, seconds=12):
        """Add rows (e.g. the PoB2 comparison) to the card if it is still up."""
        if self.visible and self.ctx:
            rows = list(self.rows)
            rows[1:1] = list(extra_rows)
            self.show(self.ctx, rows, seconds)

    def hide(self):
        self._after = None
        self.visible = False
        if self.win is not None:
            try:
                self.win.attributes('-alpha', 0.0)
            except tk.TclError:
                pass
            self.win.geometry('10x10+-4000+-4000')

    def close(self):
        if self.win is not None:
            self.win.destroy()
        self.win = None
