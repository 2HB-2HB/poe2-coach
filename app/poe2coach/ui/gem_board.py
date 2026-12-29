"""Game-like skill panel: each skill gem (game icon, else a hexagon in gem colour) with its support sockets in a row.
Used by the 젬 tab (edit) and the 빌드 tab (view). Drawing only; clicks report (group number, socket number),
socket 0 = the skill gem itself."""
from __future__ import annotations

import tkinter as tk
from tkinter import ttk

from .. import datastore
from ..build import gem_fit
from .common import FONT, FONT_B, COLORS, px
from .game_icons import Icons
from .gem_tip import GemTip

GEM_COL = {'str': ('#b8453a', '#e07a6e'), 'dex': ('#3f9a4a', '#77cf7f'), 'int': ('#3d6fc4', '#7ea6ec'),
           '': ('#8a8f99', '#c4c8cf')}
ROW_H = 118


def ko(name: str) -> str:
    return datastore.ko_name(name) or name


def both(name: str) -> str:
    k = ko(name)
    return k if k == name else f'{k} ({name})'


def parts(g):
    """(active gem or None, [support gems in order])"""
    act = next((x for x in g.gems if not x.support), None)
    return act, [x for x in g.gems if x.support]


WS_COL = {1: '#e0604f', 2: '#a9cf4a'}       # weapon set I / II, like the game's red I and green II


class SkillBoard(ttk.Frame):
    def __init__(self, parent, on_click=None, on_hover=None, on_right=None, empty='빌드를 불러오면 스킬 젬이 여기 나와요.',
                 on_weapon=None):
        super().__init__(parent)
        self.on_click, self.on_hover, self.on_right, self.empty = on_click, on_hover, on_right, empty
        self.on_weapon = on_weapon      # click on a skill's weapon-set chip (user 2026-12-29 "무기 패시브")
        self.mine_sets = {}             # skill group -> my own weapon-set choice (chip drawn gold)
        self.rows = []              # (y0, y1, group number): a click anywhere in a skill's box picks that skill
        self.groups, self.main, self.sel = [], None, (None, None)
        self.cv = tk.Canvas(self, bg=COLORS['bg'], highlightthickness=0)
        self.cv.snap_y = self._snap_y        # a restored scroll starts at a skill box's top
        sb = ttk.Scrollbar(self, orient='vertical', command=self.cv.yview)
        self.cv.configure(yscrollcommand=sb.set)
        self.cv.pack(side='left', fill='both', expand=True)
        sb.pack(side='left', fill='y')
        self.cv.bind('<Button-1>', self._click)
        self.cv.bind('<Motion>', self._hover)
        self.cv.bind('<Button-3>', self._right)
        self.cv.bind('<Leave>', lambda _e: self.tip.hide())
        self.tip = GemTip(self)
        self.cv.bind('<MouseWheel>', lambda e: self.cv.yview_scroll(-1 if e.delta > 0 else 1, 'units'))
        self.cv.bind('<Button-4>', lambda e: self.cv.yview_scroll(-1, 'units'))
        self.cv.bind('<Button-5>', lambda e: self.cv.yview_scroll(1, 'units'))
        self.cv.bind('<Configure>', lambda _e: self.draw())
        self.hits = {}
        self.icons = Icons(self.cv)

    def set(self, groups, main=None, sel=(None, None)):
        self.groups, self.main, self.sel = list(groups or []), main, sel
        self.draw()

    def _snap_y(self, top):
        tops = [0] + [y0 - px(6) for y0, _y1, _gi in self.rows]
        return min(tops, key=lambda t: abs(t - top))

    def group(self, gi):
        return next((g for g in self.groups if g.index == gi), None)

    def _item_at(self, e):
        x, y = self.cv.canvasx(e.x), self.cv.canvasy(e.y)
        for it in reversed(self.cv.find_overlapping(x - 2, y - 2, x + 2, y + 2)):
            if it in self.hits:
                return self.hits[it]
        for y0, y1, gi in self.rows:
            if y0 <= y <= y1:
                return (gi, 0)
        return None

    def _click(self, e):
        x, y = self.cv.canvasx(e.x), self.cv.canvasy(e.y)
        for it in reversed(self.cv.find_overlapping(x - 2, y - 2, x + 2, y + 2)):
            gi = getattr(self, 'ws_hits', {}).get(it)
            if gi is not None and self.on_weapon:
                self.on_weapon(gi)
                return
        hit = self._item_at(e)
        if hit and self.on_click:
            self.on_click(*hit)

    def _right(self, e):
        hit = self._item_at(e)
        if hit and hit[1] and self.on_right:          # right-click a socketed support: take it out
            self.on_right(*hit)

    def _hover(self, e):
        hit = self._item_at(e)
        if self.on_hover:
            self.on_hover(hit)
        gem = self.gem_at(hit) if hit else None
        if gem is None or (hit[1] == 0 and not self._on_gem(e)):
            self.tip.hide()
            return
        extra = f'이 빌드: 레벨 {gem.level}' + (f' · 품질 {gem.quality}' if gem.quality else '')
        self.tip.show(gem.name, e.x_root, e.y_root, extra)

    def _on_gem(self, e):
        """Over the skill gem picture itself (not just anywhere in its box)."""
        y = self.cv.canvasy(e.y)
        return e.x < px(70) and any(y0 <= y <= y0 + px(56) for y0, _y1, _gi in self.rows)

    def gem_at(self, hit):
        g = self.group(hit[0])
        if g is None:
            return None
        act, sups = parts(g)
        if hit[1] == 0:
            return act
        return sups[hit[1] - 1] if hit[1] <= len(sups) else None

    def draw(self):
        c = self.cv
        c.delete('all')
        self.hits = {}
        self.ws_hits = {}
        self.rows = []
        groups = [g for g in self.groups if any(not x.support for x in g.gems)]
        if not groups:
            c.create_text(20, 30, anchor='w', text=self.empty, fill=COLORS['dim'], font=FONT)
            c.configure(scrollregion=(0, 0, 400, 100))
            return
        main = self.main
        s = px                      # drawn at the 1280x800 size, grown with the window size like the letters
        ROW_H = s(118)
        y = s(10)
        width = max(s(260), c.winfo_width())
        for g in groups:
            act, sups = parts(g)
            data = gem_fit.gem_data(act.gem_id, act.name) if act else None
            dark, light = GEM_COL[gem_fit.colour(data)]
            chosen_row = self.sel[0] == g.index
            box = c.create_rectangle(s(6), y, width - s(8), y + ROW_H - s(8), fill=COLORS['panel'],
                                     outline=COLORS['gold'] if chosen_row else COLORS['line'],
                                     width=2 if chosen_row else 1)
            # skill gem: the game's skill icon in a gem-coloured frame (hexagon when there is no art)
            cx, cy, r = s(42), y + s(30), s(20)
            pic = self.icons.gem(act.name, s(40), dim=not act.enabled) if act else None
            if pic is not None:
                it = c.create_rectangle(cx - s(23), cy - s(23), cx + s(23), cy + s(23), fill='#0c0f14', outline=light, width=2)
                c.create_image(cx, cy, image=pic)
            else:
                pts = [cx - r, cy, cx - r / 2, cy - r * 0.87, cx + r / 2, cy - r * 0.87, cx + r, cy, cx + r / 2,
                       cy + r * 0.87, cx - r / 2, cy + r * 0.87]
                it = c.create_polygon(pts, fill=dark, outline=light, width=2)
            self.hits[it] = (g.index, 0)
            name = both(act.name) if act else g.title
            off = '' if act is None or act.enabled else '  (꺼짐)'
            c.create_text(s(72), y + s(20), anchor='w', text=name + off, fill=COLORS['fg'], font=FONT_B)
            lv = f'레벨 {act.level}' + (f' · 품질 {act.quality}' if act and act.quality else '') if act else ''
            c.create_text(s(72), y + s(38), anchor='w', text=lv + ('   ★ 주 스킬' if g.index == main else ''),
                          fill=COLORS['dim'], font=FONT)
            if self.on_weapon:          # which weapon set this skill is used with: I red, II green (game colours)
                ws = getattr(g, 'weapon_set', None)
                txt, col = {1: ('무기 I', WS_COL[1]), 2: ('무기 II', WS_COL[2])}.get(ws, ('무기 I·II 공용', COLORS['dim']))
                mine = g.index in self.mine_sets
                x1 = width - s(16)
                t = c.create_text(x1 - s(8), y + s(20), anchor='e', text=txt + (' ✓' if mine else ''), fill=col,
                                  font=FONT_B if mine else FONT)
                bx = c.bbox(t)
                r_ = c.create_rectangle(bx[0] - s(6), bx[1] - s(3), bx[2] + s(6), bx[3] + s(3),
                                        outline=COLORS['gold'] if mine else COLORS['line'], fill=COLORS['panel'])
                c.tag_raise(t)
                self.ws_hits[t] = self.ws_hits[r_] = g.index
            # support sockets under it
            sx = s(72)
            for si in range(1, gem_fit.MAX_SUPPORTS + 1):
                x0, y0 = sx + (si - 1) * s(36), y + s(52)
                sup = sups[si - 1] if si <= len(sups) else None
                picked = self.sel == (g.index, si)
                if sup is not None:
                    sd = gem_fit.gem_data(sup.gem_id, sup.name)
                    d2, l2 = GEM_COL[gem_fit.colour(sd)]
                    fill, line = (d2, l2) if sup.enabled else ('#3a3f48', l2)
                else:
                    fill, line = COLORS['input'], '#4a5568'
                it = c.create_oval(x0, y0, x0 + s(26), y0 + s(26), fill=fill, outline=COLORS['gold'] if picked else line,
                                   width=3 if picked else 2)
                self.hits[it] = (g.index, si)
                pic = self.icons.gem(sup.name, s(22), dim=not sup.enabled, round_=True) if sup is not None else None
                if pic is not None:
                    self.hits[c.create_image(x0 + s(13), y0 + s(13), image=pic)] = (g.index, si)
                if sup is None:
                    t = c.create_text(x0 + s(13), y0 + s(13), text='+', fill='#6b7689', font=FONT_B)
                    self.hits[t] = (g.index, si)
                if si > 1:
                    c.create_line(x0 - s(10), y0 + s(13), x0, y0 + s(13), fill='#4a5568', width=2)
            bottom = y + ROW_H - s(8)
            if sups:
                names = ', '.join(ko(s.name) for s in sups)
                t = c.create_text(sx, y + s(81), anchor='nw', text=names, fill=COLORS['dim'], font=(FONT[0], 9),
                                  width=max(s(80), width - sx - s(16)))
                bottom = max(bottom, c.bbox(t)[3] + s(8))       # narrow window: names wrap, the box grows with them
            c.coords(box, s(6), y, width - s(8), bottom)
            self.rows.append((y, bottom, g.index))
            y = bottom + s(8)
        c.configure(scrollregion=(0, 0, width, y + s(10)))
