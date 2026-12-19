"""Item tab inventory: a game-like 12 x 5 grid. Every item read with F7 or pasted lands in it with its real
size and picture; click = show it, right-click = take it out. Kept in user_dir/item_inventory.json (only the
copied item texts, nothing from the screen)."""
from __future__ import annotations

import json
import tkinter as tk

from .. import paths
from .common import COLORS, FONT
from .game_icons import big_meta, meta

COLS, ROWS = 12, 5
CELL = 46
RARITY_TINT = {'Normal': '#2a2c31', 'Magic': '#1d2444', 'Rare': '#3a3216', 'Unique': '#3e2814', 'Currency': '#262a30'}
RARITY_LINE = {'Normal': '#6a6d74', 'Magic': '#5664b8', 'Rare': '#a08838', 'Unique': '#a8703a', 'Currency': '#6a6d74'}


def _file():
    return paths.user_dir() / 'item_inventory.json'


def load() -> list:
    try:
        data = json.loads(_file().read_text(encoding='utf-8'))
        return [d for d in data.get('items', []) if isinstance(d, dict) and d.get('text')]
    except (OSError, ValueError, AttributeError):
        return []


def save(items):
    try:
        f = _file()
        f.parent.mkdir(parents=True, exist_ok=True)
        f.write_text(json.dumps({'items': items}, ensure_ascii=False), encoding='utf-8')
    except OSError:
        pass


def cells_of(base: str, text: str = '') -> tuple:
    """Inventory size (w, h) in cells: from the big item art (64 px a cell), else the small sheet (30 px)."""
    r = big_meta().get('items', {}).get(base or '')
    if r:
        c = big_meta().get('cell', 64) or 64
        return max(1, min(2, round(r[2] / c))), max(1, min(4, round(r[3] / c)))
    r = meta().get('items', {}).get(base or '')
    if r:
        c = meta().get('cell', 30) or 30
        return max(1, min(2, round(r[2] / c))), max(1, min(4, round(r[3] / c)))
    return 1, 1


def free_spot(items, w, h, skip=None):
    """First free place, column by column from the top-left like the game; None when full."""
    taken = set()
    for it in items:
        if it is skip:
            continue
        for dx in range(it['w']):
            for dy in range(it['h']):
                taken.add((it['x'] + dx, it['y'] + dy))
    for x in range(COLS - w + 1):
        for y in range(ROWS - h + 1):
            if all((x + dx, y + dy) not in taken for dx in range(w) for dy in range(h)):
                return x, y
    return None


class InventoryGrid(tk.Canvas):
    def __init__(self, parent, icons, on_select, on_change=None):
        super().__init__(parent, width=COLS * CELL + 4, height=ROWS * CELL + 4, bg='#0d1015', highlightthickness=1,
                         highlightbackground=COLORS['line'])
        self.icons, self.on_select, self.on_change = icons, on_select, on_change
        self.items = load()
        self.selected = None
        self._pics = []
        self.bind('<Button-1>', self._click)
        self.bind('<Button-3>', self._menu)
        self.bind('<Motion>', self._hover)
        self.draw()

    # ------------------------------------------------------------------ data
    def add(self, text, item) -> dict | None:
        """Put a read item in (the same copied text again = the one already there). None when the grid is full."""
        for it in self.items:
            if it['text'] == text:
                self.selected = it
                self.draw()
                return it
        base = item.base or ''
        rarity = item.rarity or 'Normal'
        if 'Stackable' in text or '중첩' in text or 'Currency' in text.split('\n', 1)[0]:
            rarity = 'Currency'
        w, h = cells_of(base, text)
        spot = free_spot(self.items, w, h)
        if spot is None:
            return None
        it = {'text': text, 'base': base, 'name': item.name or '', 'rarity': rarity, 'x': spot[0], 'y': spot[1],
              'w': w, 'h': h}
        self.items.append(it)
        self.selected = it
        save(self.items)
        self.draw()
        if self.on_change:
            self.on_change()
        return it

    def remove(self, it):
        if it in self.items:
            self.items.remove(it)
            if self.selected is it:
                self.selected = None
            save(self.items)
            self.draw()
            if self.on_change:
                self.on_change()

    def clear(self):
        self.items, self.selected = [], None
        save(self.items)
        self.draw()
        if self.on_change:
            self.on_change()

    def at(self, ex, ey):
        cx, cy = int((ex - 2) // CELL), int((ey - 2) // CELL)
        for it in self.items:
            if it['x'] <= cx < it['x'] + it['w'] and it['y'] <= cy < it['y'] + it['h']:
                return it
        return None

    # ------------------------------------------------------------------ drawing
    def _picture(self, it, box):
        if it['rarity'] == 'Currency':
            img = self.icons.currency(it['base'], min(box))
            if img is not None:
                return img
        img = self.icons.item_big(it['base'], box) if it['base'] else None
        if img is None and it['rarity'] == 'Unique':
            img = self.icons.item(it['text'], box)
        return img

    def draw(self):
        self.delete('all')
        self._pics = []
        for x in range(COLS):
            for y in range(ROWS):
                x0, y0 = 2 + x * CELL, 2 + y * CELL
                self.create_rectangle(x0, y0, x0 + CELL - 1, y0 + CELL - 1, fill='#141821', outline='#232a36')
        for it in self.items:
            x0, y0 = 2 + it['x'] * CELL, 2 + it['y'] * CELL
            x1, y1 = x0 + it['w'] * CELL - 1, y0 + it['h'] * CELL - 1
            sel = it is self.selected
            self.create_rectangle(x0, y0, x1, y1, fill=RARITY_TINT.get(it['rarity'], '#262a30'),
                                  outline=COLORS['gold'] if sel else RARITY_LINE.get(it['rarity'], '#6a6d74'),
                                  width=2 if sel else 1)
            img = self._picture(it, (it['w'] * CELL - 6, it['h'] * CELL - 6))
            if img is not None:
                self._pics.append(img)
                self.create_image((x0 + x1) / 2, (y0 + y1) / 2, image=img)
            else:
                from .. import datastore
                self.create_text((x0 + x1) / 2, (y0 + y1) / 2, text=datastore.ko_name(it['base']) or '?',
                                 fill=COLORS['fg'], font=(FONT[0], 8), width=it['w'] * CELL - 6)
        if not self.items:
            self.create_text((COLS * CELL) / 2 + 2, (ROWS * CELL) / 2 + 2, fill=COLORS['dim'], font=FONT,
                             text='비어 있어요. 게임에서 아이템에 마우스를 올리고 F7,\n또는 복사한 뒤 위의 "붙여넣기"를 누르면 여기에 들어와요.',
                             justify='center')

    # ------------------------------------------------------------------ mouse
    def _click(self, e):
        it = self.at(e.x, e.y)
        if it is not None:
            self.selected = it
            self.draw()
            self.on_select(it)

    def _hover(self, e):
        it = self.at(e.x, e.y)
        self.configure(cursor='hand2' if it else '')

    def _menu(self, e):
        it = self.at(e.x, e.y)
        if it is None:
            return
        m = tk.Menu(self, tearoff=0)
        m.add_command(label='인벤토리에서 빼기', command=lambda: self.remove(it))
        m.tk_popup(e.x_root, e.y_root)
