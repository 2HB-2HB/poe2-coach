"""Small badges on top of the game (the passive route), drawn the same way as the advice card.

Why: home tests showed the advice card (a small window with plain alpha) is visible over the borderless game,
while the full-screen colour-key arrow window said "visible" in the log but nobody could see it. So the route is
now shown as a few small alpha windows: a numbered gold circle on each next node (1, 2, 3), a green ring on the
goal, and one note badge. Each badge is created and mapped once (off screen, fully transparent) when the coach
starts, because mapping a window for the first time during a game key press can pull focus away from the game.
Later they are only moved, filled and faded in. Nothing here reads the screen or the clipboard.
"""
from __future__ import annotations

import tkinter as tk

from . import winapi

BG = '#0f1218'
GOLD = '#ffc653'
GREEN = '#7dff8a'
AQUA = '#72ebf5'
FONT = 'Malgun Gothic'
POOL = 8                 # step badges + goal badges
ALPHA = 0.92


def badge_box(x, y, size, screen):
    """Top-left corner of a size x size badge centred on (x, y), kept on screen. None when the point is off it."""
    left, top, right, bottom = screen
    if not (left <= x <= right and top <= y <= bottom):
        return None
    bx = int(min(max(left, x - size / 2), right - size))
    by = int(min(max(top, y - size / 2), bottom - size))
    return bx, by


def plan(steps, goals, fit_to_screen, screen, size, max_steps=3):
    """[(kind, text, (bx, by))] for the visible next steps and goals; plus how many steps were off screen.
    steps = [(label, world_xy)], goals = [(label, world_xy)]."""
    out, off = [], 0
    for i, (_label, p) in enumerate(steps[:max_steps], 1):
        x, y = fit_to_screen(p)
        box = badge_box(x, y, size, screen)
        if box is None:
            off += 1
            continue
        out.append(('step', str(i), box))
    for label, p in goals:
        x, y = fit_to_screen(p)
        box = badge_box(x, y, size, screen)
        if box is not None:
            out.append(('goal', label, box))
    return out[:POOL], off


class Badges:
    def __init__(self, root: tk.Tk):
        self.root = root
        self.pool = []
        self.note = None
        self.shown = False

    def _window(self):
        w = tk.Toplevel(self.root)
        w.withdraw()
        w.overrideredirect(True)
        try:
            w.attributes('-topmost', True)
            w.attributes('-alpha', 0.0)
        except tk.TclError:
            pass
        w.configure(bg=BG)
        c = tk.Canvas(w, bg=BG, highlightthickness=0, width=10, height=10)
        c.pack(fill='both', expand=True)
        w.geometry('10x10+-4000+-4000')
        w.deiconify()
        w.update_idletasks()
        winapi.make_click_through(w)          # clicks go to the game
        return w, c

    def ensure(self):
        """Create and map every badge window once (call at start-up, while the coach is in front)."""
        if self.pool:
            return
        self.pool = [self._window() for _ in range(POOL)]
        self.note = self._window()

    def _place(self, wc, x, y, wdt, hgt):
        w, _c = wc
        w.geometry(f'{wdt}x{hgt}+{x}+{y}')
        w.update_idletasks()
        w.lift()
        try:
            w.attributes('-alpha', ALPHA)
            w.attributes('-topmost', True)
        except tk.TclError:
            pass
        return winapi.float_on_top(w, x, y, wdt, hgt, alpha=ALPHA)

    def show(self, items, note, screen, scale=1.0):
        """items from plan(); note = one line of text for the corner badge."""
        self.ensure()
        self.hide()
        size = max(32, int(48 * scale))
        diag = ''
        for wc, (kind, text, (bx, by)) in zip(self.pool, items):
            _w, c = wc
            c.delete('all')
            c.configure(width=size, height=size)
            col = GOLD if kind == 'step' else GREEN
            c.create_oval(3, 3, size - 3, size - 3, outline=col, width=max(3, int(4 * scale)), fill='#221b26')
            c.create_text(size / 2, size / 2, text=text if kind == 'step' else '★', fill='white',
                          font=('Segoe UI', -int(size * 0.45), 'bold'))
            diag = self._place(wc, bx, by, size, size)
        if note:
            _w, c = self.note
            c.delete('all')
            fs = max(13, int(18 * scale))
            wdt, hgt = int(fs * 0.8 * max(len(ln) for ln in note.splitlines()) + 30), int(fs * 1.6 *
                                                                                          len(note.splitlines()) + 16)
            wdt = min(wdt, int((screen[2] - screen[0]) * 0.6))
            c.configure(width=wdt, height=hgt)
            c.create_rectangle(1, 1, wdt - 2, hgt - 2, outline='#8a6a2c', width=2)
            c.create_text(14, 9, anchor='nw', text=note, fill=AQUA, font=(FONT, -fs, 'bold'), width=wdt - 24)
            d2 = self._place(self.note, screen[0] + 24, screen[1] + 80, wdt, hgt)
            diag = diag or d2
        self.shown = True
        print(f'[overlay] badges shown: {len(items)} on screen ({diag})', flush=True)
        return True

    def hide(self):
        for w, _c in self.pool + ([self.note] if self.note else []):
            try:
                w.attributes('-alpha', 0.0)
                w.geometry('10x10+-4000+-4000')
            except tk.TclError:
                pass
        self.shown = False
