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
DOTS = 48                # small dots that draw the route line between the badges
ALPHA = 0.92
DOT_ALPHA = 0.85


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


def plan_trail(trail, fit_to_screen, screen, scale=1.0, skip=(), limit=DOTS):
    """Dots along the route, nearest part first: [(kind, (bx, by), size)]. kind 'node' = a node on the route
    (bigger), 'line' = the line between nodes. trail = per step, world points from the taken neighbour to it.
    skip = screen centres already covered by a numbered badge (no dot drawn under it)."""
    left, top, right, bottom = screen
    line_px, node_px = max(8, int(10 * scale)), max(14, int(18 * scale))
    gap = max(16, int(24 * scale))
    keep = max(20, int(30 * scale))
    out, last = [], None

    def free(x, y):
        return all((x - sx) ** 2 + (y - sy) ** 2 > keep ** 2 for sx, sy in skip)

    for seg in trail:
        pts = [fit_to_screen(p) for p in seg]
        for i, (x, y) in enumerate(pts):
            is_node = i == len(pts) - 1
            if not (left <= x <= right and top <= y <= bottom):
                continue
            if i == 0 and len(pts) > 1:
                last = (x, y)                       # the taken neighbour: already lit in the game
                continue
            if not is_node and last and (x - last[0]) ** 2 + (y - last[1]) ** 2 < gap ** 2:
                continue
            if is_node and last and (x - last[0]) ** 2 + (y - last[1]) ** 2 < (gap * 0.5) ** 2:
                out = [o for o in out if not (o[0] == 'line' and o[3] == last)]   # node wins over a line dot
            last = (x, y)
            if not free(x, y):
                continue
            size = node_px if is_node else line_px
            out.append(('node' if is_node else 'line', (int(x - size / 2), int(y - size / 2)), size, (x, y)))
            if len(out) >= limit:
                return [o[:3] for o in out]
    return [o[:3] for o in out]


class Badges:
    def __init__(self, root: tk.Tk):
        self.root = root
        self.pool = []
        self.dots = []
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
        self.dots = [self._window() for _ in range(DOTS)]

    def _place(self, wc, x, y, wdt, hgt, alpha=ALPHA):
        w, _c = wc
        w.geometry(f'{wdt}x{hgt}+{x}+{y}')
        w.update_idletasks()
        w.lift()
        try:
            w.attributes('-alpha', alpha)
            w.attributes('-topmost', True)
        except tk.TclError:
            pass
        return winapi.float_on_top(w, x, y, wdt, hgt, alpha=alpha)

    def show(self, items, note, screen, scale=1.0, trail=()):
        """items from plan(); note = one line of text for the corner badge; trail from plan_trail()."""
        self.ensure()
        self.hide()
        for wc, (kind, (bx, by), size) in zip(self.dots, trail):     # the line first, badges on top of it
            _w, c = wc
            c.delete('all')
            c.configure(width=size, height=size, bg='#3a2a08' if kind == 'node' else BG)
            if kind == 'node':
                c.create_oval(1, 1, size - 1, size - 1, outline=GOLD, width=max(2, size // 6), fill='#3a2a08')
            else:
                c.create_oval(0, 0, size, size, outline='', fill=GOLD)
            self._place(wc, bx, by, size, size, DOT_ALPHA)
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
        print(f'[overlay] badges shown: {len(items)} on screen, route dots {min(len(trail), len(self.dots))} '
              f'({diag})', flush=True)
        return True

    def hide(self):
        for w, _c in self.pool + self.dots + ([self.note] if self.note else []):
            try:
                w.attributes('-alpha', 0.0)
                w.geometry('10x10+-4000+-4000')
            except tk.TclError:
                pass
        self.shown = False
