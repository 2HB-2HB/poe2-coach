"""Game pictures for gems and items (skill / support gem icons, item base and unique art).

data/game_icons/ is made once by tools/game_icons.py (Path of Exile 2 art (c) Grinding Gear Games, via poe2db.tw).
Pictures are cut from the two sheets and sized with Pillow when it is there (the app ships it); without Pillow,
Tk cuts them at their stored size. Missing art -> None, and the caller draws its plain shape instead.
"""
from __future__ import annotations

import json
import re
import tkinter as tk
from pathlib import Path

try:
    from PIL import Image, ImageDraw, ImageTk
except Exception:                       # noqa: BLE001 - optional
    Image = ImageDraw = ImageTk = None

DIR = Path(__file__).resolve().parents[1] / 'data' / 'game_icons'
_meta = None


def meta() -> dict:
    global _meta
    if _meta is None:
        try:
            _meta = json.loads((DIR / 'icons.json').read_text(encoding='utf-8'))
        except (OSError, ValueError):
            _meta = {'gems': {}, 'items': {}, 'gem': 48, 'cell': 30}
    return _meta


def _norm(s: str) -> str:
    return re.sub(r'\s+', ' ', (s or '').strip()).casefold()


_lookup = {}


def _index(kind: str) -> dict:
    if kind not in _lookup:
        _lookup[kind] = {_norm(k): k for k in meta().get(kind, {})}
    return _lookup[kind]


def gem_key(name: str):
    """Icon name for a gem as PoB names it ('Ice Shot', 'Brutality I', 'Fork', 'Barrage Support' ...)."""
    idx = _index('gems')
    n = _norm(name)
    for cand in (n, re.sub(r' support$', '', n), n + ' support'):
        if cand in idx:
            return idx[cand]
    return None


def item_key(text: str):
    """Icon name for an item from its PoB / copied text: unique name, else the base type."""
    rarity, lines = 'NORMAL', []
    for ln in (text or '').splitlines():
        ln = ln.strip()
        if ln.startswith('Rarity:'):
            rarity = ln.split(':', 1)[1].strip().upper()
            continue
        if not ln or ln.startswith('Item Class') or ln.startswith('{'):
            continue
        lines.append(ln)
        if len(lines) >= 2:
            break
    if not lines:
        return None
    idx = _index('items')
    if rarity == 'UNIQUE' and _norm(lines[0]) in idx:
        return idx[_norm(lines[0])]
    for ln in (lines[1:2] if rarity in ('RARE', 'UNIQUE') else []) + lines[:1]:
        if _norm(ln) in idx:
            return idx[_norm(ln)]
    # magic names wrap the base in affixes ("Mystic Dualstring Bow of the Bear"): longest base inside the line
    best = None
    low = _norm(lines[0])
    for k, real in idx.items():
        if k in low and (best is None or len(k) > len(best[0])):
            best = (k, real)
    return best[1] if best else None


_cur = None


def currency_meta() -> dict:
    """currency.json: English name -> [x, y] tile in currency.png (crafting currency, omens, bones)."""
    global _cur
    if _cur is None:
        try:
            _cur = json.loads((DIR / 'currency.json').read_text(encoding='utf-8'))
        except (OSError, ValueError):
            _cur = {'size': 48, 'at': {}}
    return _cur


_sheets = {}


def sheet_meta(name: str) -> dict:
    if name not in _sheets:
        try:
            _sheets[name] = json.loads((DIR / f'{name}.json').read_text(encoding='utf-8'))
        except (OSError, ValueError):
            _sheets[name] = {'size': 48, 'at': {}}
    return _sheets[name]


_tips = None


def tips_meta() -> dict:
    global _tips
    if _tips is None:
        try:
            _tips = json.loads((DIR / 'tips.json').read_text(encoding='utf-8'))
        except (OSError, ValueError):
            _tips = {'size': 64, 'at': {}}
    return _tips


_big = None


def big_meta() -> dict:
    """items_big.json: base name -> [x, y, w, h] in items_big.webp (64 px per inventory cell)."""
    global _big
    if _big is None:
        try:
            _big = json.loads((DIR / 'items_big.json').read_text(encoding='utf-8'))
        except (OSError, ValueError):
            _big = {'cell': 64, 'items': {}}
    return _big


class Icons:
    """Per Tk root: cuts and caches PhotoImages. size = (w, h) box to fit into."""

    def __init__(self, root):
        self.root = root
        self.cache = {}
        self.sheets = {}

    def _sheet(self, name):
        if name not in self.sheets:
            f = DIR / name
            try:
                if Image is not None:
                    self.sheets[name] = Image.open(f).convert('RGBA')
                else:
                    self.sheets[name] = tk.PhotoImage(master=self.root, file=str(f))
            except Exception:                                   # noqa: BLE001
                self.sheets[name] = None
        return self.sheets[name]

    def _cut(self, sheet_name, rect, box, dim=False, round_=False):
        key = (sheet_name, tuple(rect), tuple(box), dim, round_)
        if key in self.cache:
            return self.cache[key]
        sheet = self._sheet(sheet_name)
        img = None
        if sheet is not None:
            x, y, w, h = rect
            if Image is not None:
                im = sheet.crop((x, y, x + w, y + h))
                s = min(box[0] / w, box[1] / h)
                im = im.resize((max(1, round(w * s)), max(1, round(h * s))), Image.LANCZOS)
                if dim:
                    a = im.getchannel('A')
                    im = Image.blend(im, Image.new('RGBA', im.size, (20, 24, 32, 255)), 0.55)
                    im.putalpha(a)
                if round_:                                       # support gems sit in round sockets
                    m = Image.new('L', im.size, 0)
                    ImageDraw.Draw(m).ellipse((0, 0, im.width - 1, im.height - 1), fill=255)
                    im.putalpha(Image.composite(im.getchannel('A'), m, m))
                img = ImageTk.PhotoImage(im, master=self.root)
            else:
                img = tk.PhotoImage(master=self.root)
                img.tk.call(img, 'copy', sheet, '-from', x, y, x + w, y + h)
        self.cache[key] = img
        return img

    def gem(self, name, size=40, dim=False, round_=False):
        m = meta()
        k = gem_key(name)
        if not k:
            return None
        x, y = m['gems'][k]
        return self._cut('gems.png', (x, y, m['gem'], m['gem']), (size, size), dim, round_)

    def item(self, text, box):
        k = item_key(text)
        if not k:
            return None
        return self._cut('items.png', meta()['items'][k], box)

    def item_big(self, base, box):
        """Large, full-colour picture of a base item (craft coach); falls back to the small sheet."""
        rect = big_meta()['items'].get(base or '')
        if rect and Image is not None:
            img = self._cut('items_big.webp', rect, box)
            if img is not None:
                return img
        return self.item(f'Rarity: Normal\n{base}', box) if base else None

    def rune(self, en_name, size=24, dim=False):
        """Rune / soul core pictures from runes.png (tools/rune_data.py)."""
        m = sheet_meta('runes')
        xy = m['at'].get(en_name or '')
        if not xy:
            return None
        return self._cut('runes.png', (xy[0], xy[1], m['size'], m['size']), (size, size), dim)

    def tip(self, en_name, size=40, dim=False):
        """팁 tab pictures (liquid emotions, reward items) from tips.png."""
        m = tips_meta()
        xy = m['at'].get(en_name)
        if not xy:
            return None
        return self._cut('tips.png', (xy[0], xy[1], m['size'], m['size']), (size, size), dim)

    def currency(self, en_name, size=32, dim=False):
        m = currency_meta()
        xy = m['at'].get(en_name)
        if not xy:
            return None
        return self._cut('currency.png', (xy[0], xy[1], m['size'], m['size']), (size, size), dim)
