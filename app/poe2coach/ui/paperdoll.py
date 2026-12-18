"""Game-like equipment panel: the build's items in the inventory layout (weapons at the sides, helmet on top,
body armour in the middle, rings and amulet beside it, gloves / belt / boots below, flasks and charms at the
bottom). Each slot shows the item's Korean name in its rarity colour; hover or click reports the slot."""
from __future__ import annotations

import tkinter as tk

from .. import datastore
from .common import FONT, COLORS
from .game_icons import Icons

# slot -> (x0, y0, x1, y1) in inventory cells, like the game's equipment window (weapons 2x4, helmet / gloves /
# boots 2x2, body 2x3, belt 2x1, rings / amulet / charms 1x1, flasks 1x2). Width 9, height 9.5.
LAYOUT = {
    'Weapon 1': (0.0, 0.0, 2.0, 4.0), 'Weapon 2': (7.0, 0.0, 9.0, 4.0),
    'Helmet': (3.5, 0.0, 5.5, 2.0), 'Amulet': (5.85, 1.0, 6.85, 2.0),
    'Ring 1': (2.15, 3.0, 3.15, 4.0), 'Body Armour': (3.5, 2.2, 5.5, 5.2), 'Ring 2': (5.85, 3.0, 6.85, 4.0),
    'Gloves': (0.6, 4.4, 2.6, 6.4), 'Belt': (3.5, 5.4, 5.5, 6.4), 'Boots': (6.4, 4.4, 8.4, 6.4),
    'Flask 1': (1.1, 7.3, 2.1, 9.3), 'Charm 1': (3.0, 7.8, 4.0, 8.8), 'Charm 2': (4.0, 7.8, 5.0, 8.8),
    'Charm 3': (5.0, 7.8, 6.0, 8.8), 'Flask 2': (6.9, 7.3, 7.9, 9.3),
}
GRID_W, GRID_H = 9.0, 9.3
SHORT = {'Weapon 1': '무기', 'Weapon 2': '보조', 'Helmet': '투구', 'Amulet': '목걸이', 'Ring 1': '반지',
         'Body Armour': '갑옷', 'Ring 2': '반지', 'Gloves': '장갑', 'Belt': '허리띠', 'Boots': '신발',
         'Flask 1': '생명력', 'Flask 2': '마나', 'Charm 1': '호신부', 'Charm 2': '호신부', 'Charm 3': '호신부'}
RARITY_COL = {'UNIQUE': '#c8803c', 'RARE': '#e3c75a', 'MAGIC': '#7ea6ec', 'NORMAL': '#c8ccd2'}


def item_name(text: str) -> tuple:
    """(rarity, display name in Korean) from an item's text."""
    rarity, lines = 'NORMAL', []
    for ln in (text or '').splitlines():
        ln = ln.strip()
        if ln.startswith('Rarity:'):
            rarity = ln.split(':', 1)[1].strip().upper()
            continue
        if ln.startswith('Item Class') or not ln:
            continue
        lines.append(ln)
        if len(lines) >= 2:
            break
    name = lines[0] if lines else ''
    if rarity == 'RARE' and len(lines) > 1:
        return rarity, datastore.ko_name(lines[1])             # random rare name: show the base in Korean
    if rarity == 'UNIQUE':
        ko = datastore.ko_name(name)
        return rarity, ko if ko != name or len(lines) < 2 else f'{name} ({datastore.ko_name(lines[1])})'
    return rarity, datastore.ko_name(name)


class Paperdoll(tk.Canvas):
    def __init__(self, parent, on_pick=None, **kw):
        super().__init__(parent, bg=COLORS['bg'], highlightthickness=0, **kw)
        self.on_pick = on_pick
        self.items = {}
        self.sel = None
        self.hover = None
        self.hits = {}
        self.icons = Icons(self)
        self.bind('<Configure>', lambda _e: self.draw())
        self.bind('<Button-1>', self._click)
        self.bind('<Motion>', self._motion)
        self.bind('<Leave>', lambda _e: self._set_hover(None))

    def set(self, items: dict):
        self.items = dict(items or {})
        self.draw()

    def _slot_at(self, e):
        for it in reversed(self.find_overlapping(e.x - 1, e.y - 1, e.x + 1, e.y + 1)):
            slot = self.hits.get(it)
            if slot:
                return slot
        return None

    def _click(self, e):
        slot = self._slot_at(e)
        if slot:
            self.sel = slot
            self.draw()
            if self.on_pick:
                self.on_pick(slot)

    def _motion(self, e):
        self._set_hover(self._slot_at(e))

    def _set_hover(self, slot):
        if slot != self.hover:
            self.hover = slot
            self._caption()

    def _caption(self):
        self.delete('caption')
        slot = self.hover or self.sel
        if not slot:
            return
        it = self.items.get(slot)
        if it is not None:
            rarity, name = item_name(it.text)
            text, col = f'{SHORT.get(slot, slot)} · {name}', RARITY_COL.get(rarity, RARITY_COL['NORMAL'])
        else:
            text, col = f'{SHORT.get(slot, slot)} · 비어 있음', COLORS['dim']
        self.create_text(self.winfo_width() / 2, self.winfo_height() - 4, anchor='s', text=text, fill=col,
                         font=(FONT[0], 10, 'bold'), tags=('caption',))

    def draw(self):
        self.delete('all')
        self.hits = {}
        w, h = max(200, self.winfo_width()), max(200, self.winfo_height())
        u = min((w - 8) / GRID_W, (h - 30) / GRID_H)           # same size for every cell, room for the caption
        ox, oy = (w - GRID_W * u) / 2, 4
        for slot, (x0, y0, x1, y1) in LAYOUT.items():
            it = self.items.get(slot)
            X0, Y0, X1, Y1 = ox + x0 * u + 1, oy + y0 * u + 1, ox + x1 * u - 1, oy + y1 * u - 1
            if it is not None:
                rarity, _name = item_name(it.text)
                col = RARITY_COL.get(rarity, RARITY_COL['NORMAL'])
                fill = '#1a2130'
            else:
                col, fill = '#3a4352', COLORS['panel']
            picked = slot == self.sel
            r = self.create_rectangle(X0, Y0, X1, Y1, fill=fill, outline=COLORS['gold'] if picked else col,
                                      width=3 if picked else (2 if it is not None else 1))
            self.hits[r] = slot
            pic = self.icons.item(it.text, (int(X1 - X0 - 6), int(Y1 - Y0 - 6))) if it is not None else None
            if pic is not None:
                self.hits[self.create_image((X0 + X1) / 2, (Y0 + Y1) / 2, image=pic)] = slot
            elif it is not None and (X1 - X0) >= 56:              # no art for it: its name, as before
                _r, name = item_name(it.text)
                self.hits[self.create_text((X0 + X1) / 2, (Y0 + Y1) / 2, text=name, fill=col,
                                           width=X1 - X0 - 6, justify='center', font=(FONT[0], 8))] = slot
            elif (X1 - X0) >= 44:                                    # empty slot, room for its label
                self.hits[self.create_text((X0 + X1) / 2, (Y0 + Y1) / 2, text=SHORT.get(slot, slot),
                                           fill=COLORS['dim'], font=(FONT[0], 8))] = slot
            else:                                                    # small empty slot: a faint +, like the game
                self.hits[self.create_text((X0 + X1) / 2, (Y0 + Y1) / 2, text='+', fill='#4a5568',
                                           font=(FONT[0], 10))] = slot
        self._caption()
