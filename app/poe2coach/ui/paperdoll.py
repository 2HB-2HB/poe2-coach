"""Game-like equipment panel: the build's items in the inventory layout (weapons at the sides, helmet on top,
body armour in the middle, rings and amulet beside it, gloves / belt / boots below, flasks and charms at the
bottom). Each slot shows the item's Korean name in its rarity colour; hover or click reports the slot."""
from __future__ import annotations

import tkinter as tk

from .. import datastore
from .common import FONT, COLORS

# slot -> (x0, y0, x1, y1) in a 10 x 10 grid
LAYOUT = {
    'Weapon 1': (0.0, 0.0, 2.2, 4.4), 'Weapon 2': (7.8, 0.0, 10.0, 4.4),
    'Helmet': (3.9, 0.0, 6.1, 2.0), 'Amulet': (6.4, 1.0, 7.5, 2.0),
    'Ring 1': (2.5, 2.9, 3.6, 3.9), 'Body Armour': (3.9, 2.2, 6.1, 5.4), 'Ring 2': (6.4, 2.9, 7.5, 3.9),
    'Gloves': (0.4, 4.8, 2.6, 6.8), 'Belt': (3.9, 5.7, 6.1, 6.6), 'Boots': (7.4, 4.8, 9.6, 6.8),
    'Flask 1': (1.0, 7.3, 2.2, 9.6), 'Charm 1': (3.2, 7.9, 4.3, 9.0), 'Charm 2': (4.45, 7.9, 5.55, 9.0),
    'Charm 3': (5.7, 7.9, 6.8, 9.0), 'Flask 2': (7.8, 7.3, 9.0, 9.6),
}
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
        self.hits = {}
        self.bind('<Configure>', lambda _e: self.draw())
        self.bind('<Button-1>', self._click)

    def set(self, items: dict):
        self.items = dict(items or {})
        self.draw()

    def _click(self, e):
        for it in reversed(self.find_overlapping(e.x - 1, e.y - 1, e.x + 1, e.y + 1)):
            slot = self.hits.get(it)
            if slot:
                self.sel = slot
                self.draw()
                if self.on_pick:
                    self.on_pick(slot)
                return

    def draw(self):
        self.delete('all')
        self.hits = {}
        w, h = max(200, self.winfo_width()), max(200, self.winfo_height())
        u = min(w / 10.4, h / 10.0)
        ox = (w - 10 * u) / 2
        for slot, (x0, y0, x1, y1) in LAYOUT.items():
            it = self.items.get(slot)
            X0, Y0, X1, Y1 = ox + x0 * u, 4 + y0 * u, ox + x1 * u, 4 + y1 * u
            if it is not None:
                rarity, name = item_name(it.text)
                col = RARITY_COL.get(rarity, RARITY_COL['NORMAL'])
                fill = '#202838'
            else:
                rarity, name, col, fill = '', '', '#3a4352', COLORS['panel']
            picked = slot == self.sel
            r = self.create_rectangle(X0, Y0, X1, Y1, fill=fill, outline=COLORS['gold'] if picked else col,
                                      width=3 if picked else (2 if it is not None else 1))
            self.hits[r] = slot
            self.create_text(X0 + 4, Y0 + 3, anchor='nw', text=SHORT.get(slot, slot), fill=COLORS['dim'],
                             font=(FONT[0], 8))
            if name and (X1 - X0) >= 56:
                size = 9 if (X1 - X0) > 70 else 8
                t = self.create_text((X0 + X1) / 2, (Y0 + Y1) / 2 + 5, text=name, fill=col, width=X1 - X0 - 6,
                                     justify='center', font=(FONT[0], size))
                self.hits[t] = slot
