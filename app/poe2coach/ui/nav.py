"""Left-side menu: the four groups with their pages listed under them (replaces two rows of tabs).
Folds to icons only for small windows (the name then shows in the status line on hover)."""
from __future__ import annotations

import tkinter as tk

from .common import COLORS, FONT, FONT_B

SEL_BG = '#2b2a24'


class Nav(tk.Frame):
    WIDE, NARROW = 150, 46

    def __init__(self, parent, groups, on_pick, icon=None, hint=None):
        """groups = [(group name, [(page title, shown name, icon name)])]; on_pick(title) when one is clicked."""
        super().__init__(parent, bg=COLORS['panel'], width=self.WIDE)
        self.pack_propagate(False)
        self.on_pick, self.hint = on_pick, hint
        self.rows = {}             # title -> (row frame, bar, label, shown name)
        self.heads = []
        self.folded = False
        self.current = None
        for gname, pages in groups:
            h = tk.Label(self, text=gname, bg=COLORS['panel'], fg=COLORS['dim'], font=(FONT[0], FONT[1] - 1),
                         anchor='w', padx=12, pady=2)
            h.pack(fill='x', pady=(10, 2))
            self.heads.append((h, gname))
            for title, shown, icon_name in pages:
                row = tk.Frame(self, bg=COLORS['panel'], cursor='hand2', takefocus=1, highlightthickness=1,
                               highlightbackground=COLORS['panel'], highlightcolor=COLORS['gold'])
                row.pack(fill='x')
                bar = tk.Frame(row, bg=COLORS['panel'], width=3)
                bar.pack(side='left', fill='y')
                img = icon(icon_name) if icon else None
                lab = tk.Label(row, text=' ' + shown, image=img or '', compound='left', anchor='w',
                               bg=COLORS['panel'], fg=COLORS['fg'], font=FONT, padx=10, pady=5)
                lab.image = img
                lab.pack(side='left', fill='x', expand=True)
                for w in (row, lab):
                    w.bind('<Button-1>', lambda _e, t=title: self.on_pick(t))
                    w.bind('<Enter>', lambda _e, t=title: self._hover(t, True))
                    w.bind('<Leave>', lambda _e, t=title: self._hover(t, False))
                # keyboard: Tab reaches each page, Enter/Space opens it, the focused row is outlined in gold
                for key in ('<Return>', '<space>', '<KP_Enter>'):
                    row.bind(key, lambda _e, t=title: self.on_pick(t))
                row.bind('<FocusIn>', lambda _e, t=title: self._hover(t, True))
                row.bind('<FocusOut>', lambda _e, t=title: self._hover(t, False))
                row.bind('<Up>', lambda _e: (_e.widget.tk_focusPrev().focus_set(), 'break')[1])
                row.bind('<Down>', lambda _e: (_e.widget.tk_focusNext().focus_set(), 'break')[1])
                self.rows[title] = (row, bar, lab, shown)
        self.fold_btn = tk.Label(self, text='◀ 메뉴 접기', bg=COLORS['panel'], fg=COLORS['dim'], font=FONT,
                                 cursor='hand2', anchor='w', padx=12, pady=6, takefocus=1, highlightthickness=1,
                                 highlightbackground=COLORS['panel'], highlightcolor=COLORS['gold'])
        for key in ('<Return>', '<space>'):
            self.fold_btn.bind(key, lambda _e: self.fold(not self.folded))
        self.fold_btn.pack(side='bottom', fill='x')
        self.fold_btn.bind('<Button-1>', lambda _e: self.fold(not self.folded))

    def _paint(self, title, hover=False):
        row, bar, lab, _shown = self.rows[title]
        sel = title == self.current
        bg = SEL_BG if sel else ('#222b3b' if hover else COLORS['panel'])
        for w in (row, lab):
            w.configure(bg=bg)
        lab.configure(fg=COLORS['gold'] if sel else COLORS['fg'], font=FONT_B if sel else FONT)
        bar.configure(bg=COLORS['gold'] if sel else bg)

    def _hover(self, title, on):
        self._paint(title, on)
        if on and self.folded and self.hint:
            self.hint(self.rows[title][3])

    def select(self, title):
        old, self.current = self.current, title
        if old in self.rows:
            self._paint(old)
        if title in self.rows:
            self._paint(title)

    def fold(self, folded):
        """Icons only (small windows) or icons with names."""
        self.folded = folded
        self.configure(width=self.NARROW if folded else self.WIDE)
        for _title, (_row, _bar, lab, shown) in self.rows.items():
            lab.configure(text='' if folded else ' ' + shown, padx=8 if folded else 10)
        for h, gname in self.heads:
            h.configure(text='' if folded else gname)
        self.fold_btn.configure(text='▶' if folded else '◀ 메뉴 접기')
