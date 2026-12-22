"""Item tab result area: small cards instead of one long text box (user ask 2026-12-19). Empty = one short line;
with an item = conclusion card, valuable-mods checklist, PoB2 comparison with +/- bars, unread lines."""
from __future__ import annotations

import tkinter as tk
from tkinter import ttk

from .common import px, COLORS, FONT, FONT_B

STYLE = {'good': '#7fe0a0', 'bad': '#ff8a80', 'warn': '#f0c060', 'dim': '#a3acba', 'body': '#e6e9ee',
         'gold': '#e8b64c', 'blue': '#8fb3ff', 'bold': '#e6e9ee'}
CARD_BG = '#1b2230'


class ResultCards(ttk.Frame):
    def __init__(self, parent):
        super().__init__(parent)
        self.cv = tk.Canvas(self, bg=COLORS['bg'], highlightthickness=0)
        self.sb = ttk.Scrollbar(self, orient='vertical', command=self.cv.yview)
        self.cv.configure(yscrollcommand=self.sb.set)
        self.cv.pack(side='left', fill='both', expand=True)
        self.inner = tk.Frame(self.cv, bg=COLORS['bg'])
        self.win = self.cv.create_window(0, 0, window=self.inner, anchor='nw')
        self.inner.bind('<Configure>', lambda _e: self._fit())
        self.cv.bind('<Configure>', lambda e: (self.cv.itemconfigure(self.win, width=e.width), self._fit()))
        for ev in ('<MouseWheel>', '<Button-4>', '<Button-5>'):
            self.bind_all(ev, self._wheel, add='+')
        self.cards = {}

    def _fit(self):
        from .common import fit_scroll
        fit_scroll(self.cv)
        bb = self.cv.bbox('all')
        tall = bool(bb and bb[3] > self.cv.winfo_height())
        if tall and not self.sb.winfo_ismapped():
            self.sb.pack(side='right', fill='y', before=self.cv)
        elif not tall and self.sb.winfo_ismapped():
            self.sb.pack_forget()

    def _wheel(self, e):
        w = e.widget
        if isinstance(w, str) or not str(w).startswith(str(self)):
            return
        from .common import scroll_wheel
        scroll_wheel(self.cv, e)

    # ------------------------------------------------------------------ building
    def clear(self):
        for w in self.inner.winfo_children():
            w.destroy()
        self.cards = {}
        self.cv.yview_moveto(0)

    def empty(self, text, style='dim'):
        self.clear()
        tk.Label(self.inner, text=text, bg=COLORS['bg'], fg=STYLE.get(style, STYLE['dim']), font=FONT,
                 anchor='w', justify='left').pack(fill='x', padx=4, pady=4)

    def card(self, key, title, accent='#3a4352', side=None):
        """A card with a coloured left edge; returns its body frame. side='left'/'right' puts two cards in a row."""
        old = self.cards.get(key)
        if old is not None:
            for w in old['body'].winfo_children():
                w.destroy()
            old['title'].configure(text=title)
            old['edge'].configure(bg=accent)
            return old['body']
        parent = self.inner
        if side:
            row = getattr(self, '_row', None)
            if side == 'left' or row is None or not row.winfo_exists():
                row = tk.Frame(self.inner, bg=COLORS['bg'])
                row.pack(fill='x', pady=(0, 8))
                self._row = row
            parent = row
        outer = tk.Frame(parent, bg=CARD_BG)
        if side:
            outer.pack(side='left', fill='both', expand=True, padx=(0, 8) if side == 'left' else 0)
        else:
            outer.pack(fill='x', pady=(0, 8))
        edge = tk.Frame(outer, bg=accent, width=4)
        edge.pack(side='left', fill='y')
        box = tk.Frame(outer, bg=CARD_BG, padx=12, pady=8)
        box.pack(side='left', fill='both', expand=True)
        t = tk.Label(box, text=title, bg=CARD_BG, fg=COLORS['dim'], font=(FONT[0], FONT[1] - 1), anchor='w')
        t.pack(fill='x')
        body = tk.Frame(box, bg=CARD_BG)
        body.pack(fill='both', expand=True)
        self.cards[key] = {'body': body, 'title': t, 'edge': edge}
        return body

    def line(self, body, text, style='body', big=False):
        font = (FONT[0], FONT[1] + 3, 'bold') if big else (FONT_B if style == 'bold' else FONT)
        lab = tk.Label(body, text=text, bg=CARD_BG, fg=STYLE.get(style, STYLE['body']), font=font, anchor='w',
                       justify='left', wraplength=px(900))
        lab.pack(fill='x', pady=1)
        # wrap at the card's real width (home 1.7.8: the verdict line was cut off at the right on 1280x800)
        lab.bind('<Configure>', lambda e: e.width > 40 and abs(int(str(lab.cget('wraplength')) or 0) - (e.width - 6)) > 4
                 and lab.configure(wraplength=e.width - 6))
        return lab

    def bar(self, body, name, before, after, pct, good_up=True):
        """One stat row: name · before → after · a +/- bar around zero (±20% fills it) · the % text."""
        row = tk.Frame(body, bg=CARD_BG)
        row.pack(fill='x', pady=1)
        tk.Label(row, text=name, bg=CARD_BG, fg=STYLE['body'], font=FONT, width=12, anchor='w').pack(side='left')
        tk.Label(row, text=f'{before} → {after}', bg=CARD_BG, fg=STYLE['dim'], font=FONT, width=20,
                 anchor='w').pack(side='left')
        w, h = 160, 12
        c = tk.Canvas(row, width=w, height=h, bg=CARD_BG, highlightthickness=0)
        c.pack(side='left', padx=6)
        c.create_rectangle(0, 2, w, h - 2, fill='#262f40', outline='')
        c.create_line(w / 2, 0, w / 2, h, fill='#55607a')
        p = pct or 0
        up = (p > 0) == good_up
        col = STYLE['good'] if p and up else (STYLE['bad'] if p else STYLE['dim'])
        span = max(-1.0, min(1.0, p / 20.0)) * (w / 2)
        if span:
            c.create_rectangle(w / 2, 2, w / 2 + span, h - 2, fill=col, outline='')
        txt = f'{p:+.1f}%' if pct is not None else '-'
        tk.Label(row, text=txt, bg=CARD_BG, fg=col, font=FONT_B, width=8, anchor='w').pack(side='left')

    def buttons(self, body):
        row = tk.Frame(body, bg=CARD_BG)
        row.pack(fill='x', pady=(6, 0))
        return row
