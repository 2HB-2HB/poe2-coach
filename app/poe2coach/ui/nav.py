"""Left-side menu: the four groups with their pages listed under them (replaces two rows of tabs).
Folds to icons only for small windows (the name then shows in the status line on hover)."""
from __future__ import annotations

import tkinter as tk

from .common import COLORS, FONT, FONT_B, px

SEL_BG = '#2b2a24'
MENU_FG = '#c3ccd9'                # quiet blue-grey menu text; gold only for the selected page


class Nav(tk.Frame):
    WIDE, NARROW = 150, 46

    def __init__(self, parent, groups, on_pick, icon=None, hint=None, order=None, on_order=None,
                 group_order=None, closed=None, on_view=None):
        """groups = [(group name, [(page title, shown name, icon name)])]; on_pick(title) when one is clicked.
        order = saved page order (titles); on_order(titles) after the user drags a page to a new place
        (user ask: change the menu order). Pages move inside their own group.
        group_order = saved group order (names), closed = folded group names; on_view(dict) after a group moves,
        folds or the whole menu folds (user ask 2026-12-19: groups movable too, folds kept after a restart)."""
        self.WIDE, self.NARROW = px(type(self).WIDE), px(type(self).NARROW)
        super().__init__(parent, bg=COLORS['panel'], width=self.WIDE)
        self.pack_propagate(False)
        self.on_pick, self.hint, self.on_order, self.on_view = on_pick, hint, on_order, on_view
        self.default = [(g, [t for t, _s, _i in pages]) for g, pages in groups]
        rank = {t: i for i, t in enumerate(order or [])}
        grank = {g: i for i, g in enumerate(group_order or [])}
        groups = sorted(groups, key=lambda gp: grank.get(gp[0], 999))
        groups = [(g, sorted(pages, key=lambda p: rank.get(p[0], 999))) for g, pages in groups]
        names = {g for g, _p in groups}
        self.closed = {g for g in (closed or []) if g in names}
        self.groups = [(g, [t for t, _s, _i in pages]) for g, pages in groups]
        self._drag = None
        self.rows = {}             # title -> (row frame, bar, label, shown name)
        self.heads = []
        self.folded = False
        self.current = None
        for gname, pages in groups:
            h = tk.Label(self, text=gname, bg=COLORS['panel'], fg=COLORS['dim'], font=(FONT[0], FONT[1] - 1),
                         anchor='w', padx=12, pady=2, cursor='hand2')
            h.bind('<ButtonPress-1>', lambda e, g=gname: self._gpress(g, e))
            h.bind('<B1-Motion>', lambda e, g=gname: self._gmove(g, e))
            h.bind('<ButtonRelease-1>', lambda e, g=gname: self._grelease(g, e))
            h.bind('<Button-3>', lambda e, g=gname: self._gmenu(g, e))
            self.heads.append((h, gname))
            for title, shown, icon_name in pages:
                row = tk.Frame(self, bg=COLORS['panel'], cursor='hand2', takefocus=1, highlightthickness=1,
                               highlightbackground=COLORS['panel'], highlightcolor=COLORS['gold'])
                bar = tk.Frame(row, bg=COLORS['panel'], width=3)
                bar.pack(side='left', fill='y')
                img = icon(icon_name) if icon else None
                lab = tk.Label(row, text='  ' + shown, image=img or '', compound='left', anchor='w',
                               bg=COLORS['panel'], fg=MENU_FG, font=FONT, padx=12, pady=6)
                lab.image = img
                lab.pics = (img, (icon(icon_name + '-sel') if icon else None) or img)   # gold when selected
                lab.pack(side='left', fill='x', expand=True)
                for w in (row, lab):
                    w.bind('<ButtonPress-1>', lambda e, t=title: self._press(t, e))
                    w.bind('<B1-Motion>', lambda e, t=title: self._move(t, e))
                    w.bind('<ButtonRelease-1>', lambda e, t=title: self._release(t, e))
                    w.bind('<Button-3>', lambda e, t=title: self._menu(t, e))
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
        self._layout()

    # ------------------------------------------------------------------ groups: fold, move
    def _head_text(self, g):
        if self.folded:
            return ''
        return ('▸ ' if g in self.closed else '▾ ') + g

    def view(self) -> dict:
        return {'groups': [g for g, _ts in self.groups], 'closed': sorted(self.closed), 'folded': self.folded}

    def _view_changed(self):
        if self.on_view:
            self.on_view(self.view())

    def toggle_group(self, g):
        if g in self.closed:
            self.closed.discard(g)
        else:
            self.closed.add(g)
        self._layout()
        self._view_changed()

    def move_group(self, g, step):
        names = [x for x, _ts in self.groups]
        if g not in names:
            return
        i = names.index(g)
        j = max(0, min(len(names) - 1, i + step))
        if j != i:
            self.groups.insert(j, self.groups.pop(i))
            self._layout()
            self._view_changed()

    def _gpress(self, g, e):
        self._gdrag = (g, e.y_root, False)

    def _gmove(self, g, e):
        d = getattr(self, '_gdrag', None)
        if not d:
            return
        _g, y0, moved = d
        if not moved and abs(e.y_root - y0) < 8:
            return
        self._gdrag = (g, y0, True)
        self.configure(cursor='sb_v_double_arrow')
        under = self.winfo_containing(e.x_root, e.y_root)
        target = None
        for h, other in self.heads:
            if under is h:
                target = other
        for title, (row, _b, lab, _s) in self.rows.items():
            if under in (row, lab):
                target = self.groups[self._where(title)[0]][0]
        if target and target != g:
            names = [x for x, _ts in self.groups]
            self.move_group(g, names.index(target) - names.index(g))

    def _grelease(self, g, _e):
        d, self._gdrag = getattr(self, '_gdrag', None), None
        self.configure(cursor='')
        if d and d[2]:
            return
        if not self.folded:
            self.toggle_group(g)

    def _gmenu(self, g, e):
        m = tk.Menu(self, tearoff=0)
        m.add_command(label='묶음 접기' if g not in self.closed else '묶음 펼치기', command=lambda: self.toggle_group(g))
        m.add_separator()
        m.add_command(label='묶음 위로', command=lambda: self.move_group(g, -1))
        m.add_command(label='묶음 아래로', command=lambda: self.move_group(g, 1))
        m.add_separator()
        m.add_command(label='기본 순서로', command=self.reset_order)
        m.tk_popup(e.x_root, e.y_root)

    # ------------------------------------------------------------------ order (drag, right-click menu)
    def _layout(self):
        for h, _g in self.heads:
            h.pack_forget()
        for row, *_ in self.rows.values():
            row.pack_forget()
        heads = dict((g, h) for h, g in self.heads)
        for g, titles in self.groups:
            heads[g].configure(text=self._head_text(g))
            heads[g].pack(fill='x', pady=(10, 2), before=self.fold_btn)
            if g in self.closed and not self.folded:
                continue
            for t in titles:
                self.rows[t][0].pack(fill='x', before=self.fold_btn)

    def order(self) -> list:
        return [t for _g, ts in self.groups for t in ts]

    def _where(self, title):
        for gi, (_g, ts) in enumerate(self.groups):
            if title in ts:
                return gi, ts.index(title)
        return None, None

    def move(self, title, step):
        gi, i = self._where(title)
        if gi is None:
            return
        ts = self.groups[gi][1]
        j = max(0, min(len(ts) - 1, i + step))
        if j != i:
            ts.insert(j, ts.pop(i))
            self._layout()
            if self.on_order:
                self.on_order(self.order())

    def reset_order(self):
        self.groups = [(g, list(ts)) for g, ts in self.default]
        self._layout()
        if self.on_order:
            self.on_order(None)
        self._view_changed()

    def _press(self, title, e):
        self._drag = (title, e.y_root, False)

    def _move(self, title, e):
        if not self._drag:
            return
        t, y0, moved = self._drag
        if not moved and abs(e.y_root - y0) < 8:
            return
        self._drag = (t, y0, True)
        self.configure(cursor='sb_v_double_arrow')
        under = self.winfo_containing(e.x_root, e.y_root)
        for other, (row, _b, lab, _s) in self.rows.items():
            if under in (row, lab) and other != t:
                gi, i = self._where(t)
                gj, j = self._where(other)
                if gi == gj:                                   # inside the same group only
                    self.move(t, j - i)
                break

    def _release(self, title, _e):
        d, self._drag = self._drag, None
        self.configure(cursor='')
        if d and d[2]:
            return                                             # it was a drag, not a click
        self.on_pick(title)

    def _menu(self, title, e):
        m = tk.Menu(self, tearoff=0)
        m.add_command(label='위로', command=lambda: self.move(title, -1))
        m.add_command(label='아래로', command=lambda: self.move(title, 1))
        g = self.groups[self._where(title)[0]][0]
        m.add_separator()
        m.add_command(label=f'"{g}" 묶음 위로', command=lambda: self.move_group(g, -1))
        m.add_command(label=f'"{g}" 묶음 아래로', command=lambda: self.move_group(g, 1))
        m.add_separator()
        m.add_command(label='기본 순서로', command=self.reset_order)
        m.tk_popup(e.x_root, e.y_root)

    def _paint(self, title, hover=False):
        row, bar, lab, _shown = self.rows[title]
        sel = title == self.current
        bg = SEL_BG if sel else ('#222b3b' if hover else COLORS['panel'])
        for w in (row, lab):
            w.configure(bg=bg)
        lab.configure(fg=COLORS['gold'] if sel else MENU_FG, font=FONT_B if sel else FONT)
        pics = getattr(lab, 'pics', None)
        if pics and pics[0] is not None:
            lab.configure(image=pics[1] if sel else pics[0])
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

    def fold(self, folded, save=True):
        """Icons only (small windows) or icons with names. Kept after a restart (on_view)."""
        self.folded = folded
        self.configure(width=self.NARROW if folded else self.WIDE)
        for _title, (_row, _bar, lab, shown) in self.rows.items():
            lab.configure(text='' if folded else '  ' + shown, padx=8 if folded else 12)
        self.fold_btn.configure(text='▶' if folded else '◀ 메뉴 접기')
        self._layout()
        if save:
            self._view_changed()
