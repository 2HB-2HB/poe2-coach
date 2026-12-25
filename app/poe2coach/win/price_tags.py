"""Price tags next to each row of a reward list on the game screen (expedition recipes, rune lists...).

Same kind of window as the advice card (small, alpha, click-through), so it shows over the borderless game.
Every tag window is created and mapped once at start-up (mapping during a game key press can steal focus).
Nothing here reads the screen: the caller gives the rows it already read from the key press's one picture.
"""
from __future__ import annotations

import time
import tkinter as tk

from . import winapi

POOL = 20
BG = '#121722'
BORDER = '#3c5a8c'
GOLD = '#ffc653'
NAME = '#e8e8e8'
PRICE = '#7fc8ff'
FONT = 'Malgun Gothic'
ALPHA = 0.94


def layout(tags, screen, height=None, gap=14):
    """[(tag, x, y, w, h)]: one column right of the rows (left of them when there's no room), each tag
    vertically centred on its row. screen = (left, top, right, bottom)."""
    if not tags:
        return []
    left, top, right, bottom = screen
    if all(g.get('at') for g in tags):
        # tags pinned on points of the screen (temple console cells): centred on each point
        h = height or 30
        fs = max(11, int(h * 0.45))
        out = []
        for g in tags:
            w = int(fs * 0.9 * (len(g['label']) + len(g.get('price') or '')) + 24)
            x = int(min(max(left, g['at'][0] - w // 2), right - w))
            y = int(min(max(top, g['at'][1] - h // 2), bottom - h))
            out.append((g, x, y, w, h))
        return out
    rows_h = [g['box'][3] - g['box'][1] for g in tags]
    h = height or max(22, min(40, int(sorted(rows_h)[len(rows_h) // 2] * 1.3)))
    fs = max(11, int(h * 0.45))
    widths = [int(fs * 0.62 * (len(g['label']) + len(g['price'])) + fs * 2.2 + 24) for g in tags]
    w = min(max(widths), int((right - left) * 0.35))
    col = max(g['box'][2] for g in tags) + gap
    if col + w > right:
        col = min(g['box'][0] for g in tags) - gap - w
    col = max(left, col)
    out = []
    for g in tags:
        cy = (g['box'][1] + g['box'][3]) // 2
        y = int(min(max(top, cy - h // 2), bottom - h))
        out.append((g, int(col), y, w, h))
    return out


class PriceTags:
    def __init__(self, root: tk.Tk):
        self.root = root
        self.pool = []
        self.shown = False
        self._job = None
        self.shown_at = 0.0
        self.states = winapi.key_states           # key-state check (tests swap it)
        self._held = set()                        # buttons already down when the tags came up
        self.token = 0                            # one per F6 press
        self._pending = None                      # {'token', 'held', 'cancelled'} while that press is read

    # ------------------------------------------------------------ an F6 press still being read (review 4a3af22)
    def begin(self):
        """F6 pressed: a new request. While its picture is read and priced, a new click / Esc or the game leaving
        the front means the reward window is gone, so its card and tags are not shown when the answer comes."""
        self.token += 1
        held = {vk for vk, (down, _s) in self.states().items() if down}   # also clears old 'since' bits
        self._pending = {'token': self.token, 'held': held, 'cancelled': False}
        return self.token

    def cancel_pending(self, why=''):
        if self._pending and not self._pending['cancelled']:
            self._pending['cancelled'] = True
            print(f'[card] reward answer dropped: {why}', flush=True)

    def still_wanted(self, token) -> bool:
        """The answer of press `token` may be shown: it's the newest press and nothing closed its window."""
        p = self._pending
        return bool(p and p['token'] == token and not p['cancelled'])

    def done(self, token):
        if self._pending and self._pending['token'] == token:
            self._pending = None

    def _watch_pending(self):
        p = self._pending
        if not p or p['cancelled']:
            return
        for vk, (down, since) in self.states().items():
            if vk in p['held']:
                if not down:
                    p['held'].discard(vk)
                continue
            if down or since:
                self.cancel_pending('click/Esc while reading')
                return

    def tick(self):
        """Called often by the app. The tags go away on the first NEW click or Esc after they appear: picking a
        reward or closing the window is a click/Esc, and walking off is a click too (home 2026-12-24: tags stayed
        over the map after the expedition window closed). A button already held when they appeared counts only
        after it is let go; a quick new press right after is not thrown away (review 18fdbfd). Only key state is
        looked at; the screen is never read again."""
        if self._pending is not None and not self.shown:
            self._watch_pending()
            return
        if not self.shown:
            return
        for vk, (down, since) in self.states().items():
            if vk in self._held:
                if not down:
                    self._held.discard(vk)        # let go: the next press is a new one
                continue
            if down or since:
                self.hide()
                return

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
        winapi.make_click_through(w)
        return w, c

    def ensure(self):
        if not self.pool:
            self.pool = [self._window() for _ in range(POOL)]

    def show(self, tags, screen, seconds=25):
        self.ensure()
        self.hide()
        placed = layout(tags[:POOL], screen)
        for (w, c), (g, x, y, wd, h) in zip(self.pool, placed):
            c.delete('all')
            c.configure(width=wd, height=h)
            best = g.get('best')
            c.create_rectangle(1, 1, wd - 2, h - 2, outline=GOLD if best else BORDER, width=3 if best else 1,
                               fill=BG)
            fs = max(11, int(h * 0.45))
            c.create_text(10, h / 2, anchor='w', text=g['label'], fill=GOLD if best else NAME,
                          font=(FONT, -fs, 'bold' if best else 'normal'))
            c.create_text(wd - 10, h / 2, anchor='e', text=g.get('price') or '',
                          fill=GOLD if best else (PRICE if g.get('total') is not None else '#8b93a3'),
                          font=(FONT, -fs, 'bold'))
            w.geometry(f'{wd}x{h}+{x}+{y}')
            w.update_idletasks()
            w.lift()
            try:
                w.attributes('-alpha', ALPHA)
                w.attributes('-topmost', True)
            except tk.TclError:
                pass
            winapi.float_on_top(w, x, y, wd, h, alpha=ALPHA)
        self.shown = bool(placed)
        self.shown_at = time.monotonic()
        self._held = {vk for vk, (down, _s) in self.states().items() if down}   # also clears old 'since' bits
        print(f'[card] price tags: {len(placed)} rows, best {sum(1 for g in tags if g.get("best"))}', flush=True)
        if seconds:
            self._job = self.root.after(int(seconds * 1000), self.hide)
        return len(placed)

    def hide(self):
        if self._job is not None:
            try:
                self.root.after_cancel(self._job)
            except (tk.TclError, ValueError):
                pass
            self._job = None
        for w, _c in self.pool:
            try:
                w.attributes('-alpha', 0.0)
                w.geometry('10x10+-4000+-4000')
            except tk.TclError:
                pass
        self.shown = False
