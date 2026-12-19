"""Level guide drawn as pictures instead of a text list (user: "텍스트를 이미지화"):
a level timeline with the guide's stages, and one card per tip with gem icons / item art and a check box.

Checks are kept per guide in user_dir/guide_done.json. Nothing here reads the game screen.
"""
from __future__ import annotations

import hashlib
import json
import re
import tkinter as tk
from tkinter import ttk

from .. import datastore
from ..paths import user_dir
from .common import COLORS, FONT, FONT_B
from .game_icons import Icons, gem_key
from .gem_tip import GemTip

KIND_COL = {'젬': '#7fb8ff', '장비': '#e8b64c', '패시브': '#6fd08c', '퀘스트': '#f0c060'}
CARD_BG, CARD_DONE = '#1b2230', '#161b25'
DONE_FILE = 'guide_done.json'


# ---------------------------------------------------------------- checks
def tip_key(t) -> str:
    """One tip at one place in the guide: the same words in another level range are a separate check."""
    return hashlib.sha1(f'{t.min}-{t.max}|{t.kind}|{t.text}'.encode('utf-8')).hexdigest()[:12]


def done_slot(gid: str, char: str = '') -> str:
    """Checks are kept per character (saved build profile); old files (guide id only) are not copied over."""
    return f'{gid}@{char}' if char else gid


def load_done(gid: str) -> set:
    try:
        d = json.loads((user_dir() / DONE_FILE).read_text(encoding='utf-8'))
    except (OSError, ValueError):
        return set()
    return set(d.get(gid, []))


def save_done(gid: str, done: set):
    f = user_dir() / DONE_FILE
    try:
        d = json.loads(f.read_text(encoding='utf-8'))
    except (OSError, ValueError):
        d = {}
    d[gid] = sorted(done)
    f.parent.mkdir(parents=True, exist_ok=True)
    f.write_text(json.dumps(d, ensure_ascii=False), encoding='utf-8')


# ---------------------------------------------------------------- names in plain text tips
_ko_gems = None


def _gem_names_ko() -> list:
    """(Korean name, English name) for every gem that has an icon, longest first (text-only guides)."""
    global _ko_gems
    if _ko_gems is None:
        from .game_icons import meta
        en2ko = datastore.en_to_ko_names()
        pairs = {}
        for en in meta().get('gems', {}):
            ko = en2ko.get(en) or en2ko.get(re.sub(r' Support$', '', en))
            if ko and len(ko) >= 2:
                pairs[ko] = en
        _ko_gems = sorted(pairs.items(), key=lambda p: -len(p[0]))
    return _ko_gems


def gems_in(tip) -> list:
    """English gem names of a tip: from the guide data, else found in its Korean/English text (in order)."""
    if tip.gems:
        return list(tip.gems)
    text = tip.text.split('—')[0]
    found = []
    for ko, en in _gem_names_ko():
        i = text.find(ko)
        if i >= 0 and not any(a <= i < b for _e, a, b in found):
            found.append((en, i, i + len(ko)))
    return [en for en, _a, _b in sorted(found, key=lambda f: f[1])][:6]


def short_stage(titles: list) -> list:
    """Drop the words every stage title starts or ends with ('- [1.0] Ice Shot Deadeye Level…'), keep the rest."""
    titles = [re.sub(r'^\s*\d+\.\s+', '', t) for t in titles]
    if len(titles) < 2:
        return titles
    if all(' - ' in t for t in titles):                 # 'lvl 42-59 - [1.0] Ice Shot Deadeye Level' (cut short)
        tails = [t.split(' - ', 1)[1] for t in titles]
        n = min(len(x) for x in tails)
        same = 0
        while same < n and len({x[same] for x in tails}) == 1:
            same += 1
        if same >= 8:
            titles = [t.split(' - ', 1)[0] for t in titles]
    words = [t.split() for t in titles]
    pre = 0
    while all(len(w) > pre + 1 for w in words) and len({w[pre] for w in words}) == 1 \
            and not re.search(r'\d', words[0][pre]):
        pre += 1
    suf = 0
    while all(len(w) > pre + suf + 1 for w in words) and len({w[-1 - suf] for w in words}) == 1 \
            and not re.search(r'\d', words[0][-1 - suf]):
        suf += 1
    out = []
    for w in words:
        s = ' '.join(w[pre:len(w) - suf]).strip(' -·|')
        out.append(re.sub(r'(\d+) to (\d+)', r'\1~\2', s))
    return out


# ---------------------------------------------------------------- timeline
class Timeline(tk.Canvas):
    """Levels 1..top as a bar: stage blocks, a dot per tip start, the current level; click = go to that level."""

    def __init__(self, parent, on_pick):
        super().__init__(parent, height=62, bg=COLORS['bg'], highlightthickness=0)
        self.on_pick = on_pick
        self.stages, self.marks, self.level, self.top = [], [], 1, 90
        self.real = None                     # registered character level (None = not registered)
        self.bind('<Configure>', lambda _e: self.draw())
        self.bind('<Button-1>', self._click)

    def set(self, level, stages, marks, real=None):
        """level = the level being looked at, real = my registered character level (None = not registered).
        stages: [(lo, hi, label)], marks: [(level, colour)]"""
        self.level, self.stages, self.marks, self.real = level, stages, marks, real
        hi = max([b for _a, b, _l in stages if b < 100] + [m for m, _c in marks if m < 100] + [level, real or 1, 60])
        self.top = min(100, max(60, ((hi + 9) // 10) * 10))
        self.draw()

    def _x(self, lv):
        w = max(200, self.winfo_width())
        return 12 + (w - 24) * (min(max(lv, 1), self.top) - 1) / max(1, self.top - 1)

    def draw(self):
        self.delete('all')
        w = max(200, self.winfo_width())
        y0, y1 = 22, 40
        self.create_rectangle(12, y0, w - 12, y1, fill='#202838', outline=COLORS['line'])
        cols = ['#2c3a52', '#33405a']
        for i, (a, b, label) in enumerate(self.stages):
            x0, x1 = self._x(a), self._x(min(b, self.top))
            cur = a <= self.level <= b
            self.create_rectangle(x0, y0, x1, y1, fill='#4a3d1e' if cur else cols[i % 2],
                                  outline=COLORS['gold'] if cur else COLORS['line'])
            # level range only (names overlapped, review 2026-12-19); the stage you are in also gets its name
            # when it fits on one line
            rng = f'{a}–{min(b, 100)}' if b < 100 else f'{a}+'
            text = f'{rng} {label}' if cur and label and (x1 - x0) > 9 * (len(rng) + len(label) + 1) else rng
            if x1 - x0 > 7 * len(text) + 6:
                self.create_text((x0 + x1) / 2, (y0 + y1) / 2, text=text, fill=COLORS['gold'] if cur else COLORS['dim'],
                                 font=(FONT[0], 8))
        for lv, col in self.marks:
            x = self._x(lv)
            self.create_oval(x - 2, y1 + 4, x + 2, y1 + 8, fill=col, outline='')
        for lv in range(10, self.top + 1, 10):
            x = self._x(lv)
            self.create_text(x, y1 + 16, text=str(lv), fill=COLORS['dim'], font=(FONT[0], 8))
        if self.real:                                    # my character: solid gold
            xr = self._x(self.real)
            self.create_line(xr, y0 - 6, xr, y1 + 2, fill=COLORS['gold'], width=3)
            if self.real != self.level:
                self.create_text(xr, 9, text=f'내 캐릭터 {self.real}', fill=COLORS['gold'], font=FONT_B)
        if self.real != self.level:                      # only looking ahead/back: a thin blue line
            x = self._x(self.level)
            self.create_line(x, y0 - 6, x, y1 + 2, fill=COLORS['blue'], width=2, dash=(3, 2))
            self.create_text(x, 9, text=f'미리보기 {self.level}', fill=COLORS['blue'], font=FONT_B)
        else:
            self.create_text(self._x(self.real), 9, text=f'내 캐릭터 {self.real}', fill=COLORS['gold'], font=FONT_B)

    def _click(self, e):
        w = max(200, self.winfo_width())
        lv = round(1 + (e.x - 12) / max(1, w - 24) * (self.top - 1))
        self.on_pick(max(1, min(100, lv)))


# ---------------------------------------------------------------- cards
class Cards(ttk.Frame):
    """Scrollable list of sections with tip cards. sections: [(title, colour, [tip], folded?)]"""

    ICON = 34

    def __init__(self, parent, on_toggle):
        super().__init__(parent)
        self.on_toggle = on_toggle
        self.c = tk.Canvas(self, bg=COLORS['bg'], highlightthickness=0)
        sb = ttk.Scrollbar(self, orient='vertical', command=self.c.yview)
        self.c.configure(yscrollcommand=sb.set)
        sb.pack(side='right', fill='y')
        self.c.pack(side='left', fill='both', expand=True)
        self.icons = Icons(self.c)
        self.sections, self.done, self.folded = [], set(), {}
        self.hits = []                    # (x0, y0, x1, y1, action)
        self.c.bind('<Configure>', lambda _e: self.draw())
        self.c.bind('<Button-1>', self._click)
        self.gem_at = []                  # (x0, y0, x1, y1, gem name) in canvas units, for hover tooltips
        self.tip = GemTip(self.c)
        self.c.bind('<Motion>', self._hover)
        self.c.bind('<Leave>', lambda _e: self.tip.hide())
        self.c.bind('<MouseWheel>', lambda e: self.c.yview_scroll(-1 if e.delta > 0 else 1, 'units'))
        self.c.bind('<Button-4>', lambda _e: self.c.yview_scroll(-1, 'units'))
        self.c.bind('<Button-5>', lambda _e: self.c.yview_scroll(1, 'units'))

    def set(self, sections, done):
        self.sections, self.done = sections, done
        for title, _col, _tips, folded in sections:
            self.folded.setdefault(title, folded)
        self.draw()
        self.c.yview_moveto(0)

    def draw(self):
        c = self.c
        c.delete('all')
        self.hits = []
        self.gem_at = []
        w = max(300, c.winfo_width())
        y = 6
        for title, col, tips, _f in self.sections:
            if not tips and not isinstance(tips, str):
                continue
            folded = self.folded.get(title)
            if isinstance(tips, str):                       # a plain line (notes, empty states)
                t = c.create_text(8, y, anchor='nw', text=tips, fill=col, font=FONT, width=w - 20)
                y = c.bbox(t)[3] + 10
                continue
            arrow = '▸' if folded else '▾'
            t = c.create_text(6, y, anchor='nw', text=f'{arrow} {title} ({len(tips)})', fill=col,
                              font=(FONT[0], 12, 'bold'))
            bb = c.bbox(t)
            self.hits.append((0, bb[1], w, bb[3], ('fold', title)))
            y = bb[3] + 6
            if folded:
                y += 4
                continue
            for tip in tips:
                y = self._card(tip, y, w) + 6
            y += 8
        c.configure(scrollregion=(0, 0, w, y + 10))

    def _card(self, tip, y, w):
        c = self.c
        done = tip_key(tip) in self.done
        x0, x1 = 8, w - 10
        col = KIND_COL.get(tip.kind, COLORS['dim'])
        box = c.create_rectangle(x0, y, x1, y + 10, fill=CARD_DONE if done else CARD_BG, outline=COLORS['line'])
        c.create_rectangle(x0, y, x0 + 4, y + 10, fill=col, outline='', tags=('bar',))
        bar = c.find_withtag('bar')[-1]
        c.dtag(bar, 'bar')
        # check box
        cb = (x0 + 14, y + 12, x0 + 34, y + 32)
        c.create_rectangle(*cb, outline=COLORS['good'] if done else COLORS['dim'], width=2,
                           fill='#1f3a2a' if done else CARD_BG)
        if done:
            c.create_text((cb[0] + cb[2]) / 2, (cb[1] + cb[3]) / 2, text='✔', fill=COLORS['good'], font=FONT_B)
        x = x0 + 46
        # pictures
        pics_bottom = y + 8
        if tip.kind == '장비' or tip.item:
            name = tip.item or ''
            img = None
            if name:
                img = self.icons.item(name if '\n' in name else 'Rarity: Normal\n' + name, (32, 40))
            if img is not None:
                c.create_image(x + 16, y + 6 + 20, image=img)
                x += 40
                pics_bottom = y + 6 + 40
        gems = gems_in(tip) if tip.kind in ('젬', '') else []
        for i, g in enumerate(gems):
            size = self.ICON if i == 0 else 26
            img = self.icons.gem(g, size, round_=i > 0, dim=done)
            if img is None or not gem_key(g):
                continue
            c.create_image(x + size / 2, y + 8 + self.ICON / 2, image=img, tags=('gem',))
            self.gem_at.append((x, y + 8, x + size, y + 8 + self.ICON, g))
            x += size + 4
            pics_bottom = max(pics_bottom, y + 8 + self.ICON)
        if x > x0 + 46:
            x += 8
        # text
        head = f'{tip.kind or "팁"}' + (f' · {tip.when}' if tip.when else '') + \
            (f' · {tip.min}~{tip.max}레벨' if not tip.when and tip.max < 100 else '')
        t1 = c.create_text(x, y + 8, anchor='nw', text=head, fill=col, font=(FONT[0], 8))
        main, _, rest = tip.text.partition(' — ')
        t2 = c.create_text(x, c.bbox(t1)[3] + 1, anchor='nw', text=main, width=x1 - x - 10,
                           fill=COLORS['dim'] if done else COLORS['fg'], font=FONT_B if not done else FONT)
        bottom = c.bbox(t2)[3]
        if rest and not done:
            t3 = c.create_text(x, bottom + 2, anchor='nw', text=rest, width=x1 - x - 10, fill=COLORS['dim'],
                               font=(FONT[0], 9))
            bottom = c.bbox(t3)[3]
        bottom = max(bottom, pics_bottom, cb[3]) + 6
        c.coords(box, x0, y, x1, bottom)
        c.coords(bar, x0, y, x0 + 4, bottom)
        self.hits.append((x0, y, x1, bottom, ('tip', tip)))
        return bottom

    def _hover(self, e):
        x, y = self.c.canvasx(e.x), self.c.canvasy(e.y)
        for x0, y0, x1, y1, g in self.gem_at:
            if x0 <= x <= x1 and y0 <= y <= y1:
                self.tip.show(g, e.x_root, e.y_root)
                return
        self.tip.hide()

    def _click(self, e):
        x, y = self.c.canvasx(e.x), self.c.canvasy(e.y)
        for x0, y0, x1, y1, act in self.hits:
            if x0 <= x <= x1 and y0 <= y <= y1:
                if act[0] == 'fold':
                    self.folded[act[1]] = not self.folded.get(act[1])
                    self.draw()
                else:                                  # anywhere on the card = check / uncheck
                    self.on_toggle(act[1])
                return

