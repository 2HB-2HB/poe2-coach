"""Game-like equipment panel: the build's items in the inventory layout (weapons at the sides, helmet on top,
body armour in the middle, rings and amulet beside it, gloves / belt / boots below, flasks and charms at the
bottom). Each slot shows the item's Korean name in its rarity colour; hover or click reports the slot."""
from __future__ import annotations

import re
import tkinter as tk

from .. import datastore
from .common import px, FONT, COLORS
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
         'Flask 1': '생명력 플라스크', 'Flask 2': '마나 플라스크', 'Charm 1': '호신부', 'Charm 2': '호신부', 'Charm 3': '호신부'}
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


SKIP = ('Rarity', 'Item Class', 'Implicits', 'Quality', 'LevelReq', 'Sockets', 'Rune')
BASE_KO = {'Armour': '방어도', 'Evasion': '회피', 'Energy Shield': '에너지 보호막', 'Ward': '와드',
           'Block': '막기 확률', 'Spirit': '정신력', 'Physical Damage': '물리 피해', 'Elemental Damage': '원소 피해',
           'Critical Hit Chance': '치명타 확률', 'Attacks per Second': '초당 공격 횟수', 'Reload Time': '재장전 시간',
           'Charm Slots': '호신부 칸'}
SKIP_TEXT = ('Item Level', 'Unique ID', 'Variant', 'Selected', 'Has Alt Variant', 'Catalyst', '--------', 'Requirements',
             'Level:', 'Str:', 'Dex:', 'Int:', 'Sockets:', 'Stack Size', 'Weapon Range', 'Corrupted', 'Mirrored',
             'Sanctified', 'Unidentified', 'Unmodifiable', 'Twice Corrupted', '# 미확인')
KO_KIND = {'implicit': 'implicit', 'rune': 'rune', 'enchant': 'enchant', 'base': 'base', 'crafted': 'crafted',
           'fractured': 'fractured', 'desecrated': 'desecrated'}
_MARK_TAIL = re.compile(r'\s+\((?:고정|고정 속성|타락 고정|인챈트|룬|분열|분열됨|제작|제작됨|훼손|훼손됨|훼손된|모독|모독됨|모독된|'
                        r'implicit|rune|enchant)\)$')
_RANGE = re.compile(r'(?<=\d)\((?:[+-]?\d+(?:\.\d+)?)\s*[-~]\s*(?:[+-]?\d+(?:\.\d+)?)\)')


def korean_lines(text: str):
    """[(line, kind, in_calc)] straight from a Korean game copy, every mod line kept (2.7.2, user "옵션이 몇개 짤려서
    보여"): lines with no English stay in Korean and say they are left out of the calculation. None = not Korean."""
    from ..items import korean
    if not korean.is_korean(text or ''):
        return None
    try:
        tr = korean.translate(text)
    except Exception:
        return None
    out = []
    for line, kind, ok in tr.shown:
        line = _RANGE.sub('', _MARK_TAIL.sub('', line)).strip()
        out.append((line, KO_KIND.get(kind, ''), ok))
    return out


def registered_korean(slot: str, item) -> str:
    """The Korean copy registered for this slot when it is the item drawn there (same base), else ''."""
    try:
        from .. import gear_store
        from ..items import reader
        v = gear_store.load().get(slot)
        if not v:
            return ''
        it = reader.read(v['text'])
        lines = [ln.strip() for ln in (getattr(item, 'text', '') or '').splitlines()]
        return v['text'] if it.base and it.base in lines else ''
    except Exception:
        return ''


def item_lines(text: str) -> list:
    """[(Korean line, kind)] of an item's mods; kind = 'rune' / 'enchant' / 'implicit' / ''."""
    from ..craft import moddb
    rarity, _n = item_name(text)
    lines = [ln for ln in text.splitlines()[1:] if ln.strip() and not ln.startswith(SKIP)]
    out = []
    for ln in lines[2 if rarity in ('UNIQUE', 'RARE') else 1:]:
        tags = re.findall(r'\{(\w+)[^}]*\}', ln)
        t = re.sub(r'^(\{[^}]*\})+', '', ln).strip()
        if not t or t.startswith(SKIP_TEXT):
            continue
        kind = next((k for k in ('rune', 'enchant', 'implicit') if k in tags), '')
        mk = re.search(r'\s+\((implicit|rune|enchant|crafted|fractured|desecrated)\)$', t)
        if mk:                                               # "… (implicit)" from a translated copy
            kind = kind or (mk.group(1) if mk.group(1) in ('implicit', 'rune', 'enchant') else '')
            t = t[:mk.start()]
        m = re.match(r'([A-Za-z ]+):\s*(.+)$', t)
        if m and m.group(1) in BASE_KO:                      # base numbers: "Evasion: 758"
            out.append((f'{BASE_KO[m.group(1)]}: {m.group(2)}', 'base'))
            continue
        out.append((moddb.ko_line(t), kind))
    return out


class ItemTip:
    """Game-like hover card for an equipped item: name in its rarity colour, then the mods in Korean."""
    KIND_COL = {'implicit': '#8fb3ff', 'rune': '#a9a9ff', 'enchant': '#b4e3ff', 'base': '#c8ccd2', '': '#e6e9ee',
                'crafted': '#b9a2ff', 'fractured': '#d9c48c', 'desecrated': '#c58fd8'}

    PIN_TAP = 0.35      # Alt shorter than this = stays pinned until the next Alt (no need to hold while reading)

    def __init__(self, owner):
        self.owner, self.win, self.key = owner, None, None
        self.pinned = self.sticky = False
        self._alt_down = None
        self._args = None
        from .keyword_tip import KeywordTip
        self.kw = KeywordTip(owner)
        top = owner.winfo_toplevel()
        # Alt pins the card like the game's tooltip (Alt = hold, short tap = stays until the next tap); Esc or a
        # click anywhere else in the coach lets go. Only while the coach window has the keyboard; the in-game card
        # is click-through and untouched. 'break' keeps Alt from moving focus to a window menu.
        for seq, fn in (('<KeyPress-Alt_L>', self._alt_press), ('<KeyPress-Alt_R>', self._alt_press),
                        ('<KeyRelease-Alt_L>', self._alt_release), ('<KeyRelease-Alt_R>', self._alt_release),
                        ('<Escape>', lambda _e: self.unpin()), ('<Button-1>', lambda _e: self.unpin())):
            top.bind(seq, fn, add='+')
        top.bind('<FocusOut>', lambda e: self._focus_out(e, top), add='+')

    def _focus_out(self, e, top):
        if e.widget is not top:
            return
        self._alt_down = None                       # Alt+Tab etc.: the release never comes here
        if not self.pinned:
            return

        def check():
            # another program got the keyboard (click elsewhere, Alt+Tab): let go, sticky too, so a pinned card
            # never stays over the game (review 2026-12-29 08:30). Focus moving inside the coach keeps it.
            try:
                inside = top.focus_get() is not None
            except (KeyError, tk.TclError):
                inside = False
            if not inside:
                self.unpin()
        top.after(60, check)

    def _alt_press(self, _e=None):
        if self._alt_down is not None:
            return 'break'                          # key repeat while held
        import time
        self._alt_down = time.monotonic()
        if self.win is None:
            return None
        if self.sticky:                             # second tap: let go
            self._alt_down = None
            self.unpin()
            return 'break'
        self._set_pin(True)
        return 'break'

    def _alt_release(self, _e=None):
        import time
        down, self._alt_down = self._alt_down, None
        if not self.pinned or self.sticky:
            return 'break' if self.win is not None else None
        if down is not None and time.monotonic() - down < self.PIN_TAP:
            self.sticky = True                      # a tap: stays pinned
            self._footer()
        else:
            self.unpin()                            # held and let go: like the game
        return 'break'

    def _set_pin(self, on):
        self.pinned = on
        if not on:
            self.sticky = False
        if self.win is not None:
            try:
                self.win.configure(bg=COLORS['gold'] if on else self._col)
            except tk.TclError:
                pass
            self._footer()

    def unpin(self):
        if not self.pinned:
            return
        self._set_pin(False)
        self.kw.hide()
        self.hide()

    def hide(self, force=False):
        if self.pinned and not force:
            return                                  # pinned: the mouse may be on its way into the card
        self.kw.hide()
        if self.win is not None:
            self.win.destroy()
        self.win, self.key = None, None
        self.pinned = self.sticky = False

    def _footer(self):
        lab = getattr(self, '_foot', None)
        if lab is None:
            return
        try:
            if self.pinned:
                lab.configure(text='📌 고정됨 · ' + ('Alt 한 번 더' if self.sticky else 'Alt 떼기') + ' / Esc / 바깥 클릭으로 풀기',
                              fg=COLORS['gold'])
            else:
                lab.configure(text=self._foot_text, fg=COLORS['dim'])
        except tk.TclError:
            pass

    def show(self, slot, item, x, y, notes=None):
        if self.pinned:
            return                                  # pinned: other slots under the mouse don't replace it
        if self.key == slot and self.win is not None:
            self._place(x, y)
            return
        self.hide()
        rarity, name = item_name(item.text)
        col = RARITY_COL.get(rarity, RARITY_COL['NORMAL'])
        w = tk.Toplevel(self.owner)
        w.overrideredirect(True)
        try:
            w.attributes('-topmost', True)
        except tk.TclError:
            pass
        w.configure(bg=col)
        self._col = col
        box = tk.Frame(w, bg='#10141b', padx=10, pady=8)
        box.pack(padx=1, pady=1)
        tk.Label(box, text=name, bg='#10141b', fg=col, font=(FONT[0], 11, 'bold'), justify='center').pack(fill='x')
        sub = SHORT.get(slot, slot)
        if str(slot).startswith('Jewel '):
            sub = '쥬얼 · 트리 소켓에 들어감' if str(slot)[6:].isdigit() else '쥬얼 · 트리 소켓 없음'
        tk.Label(box, text=sub, bg='#10141b', fg=COLORS['dim'], font=(FONT[0], 9)).pack(fill='x')
        tk.Frame(box, bg='#2a2f38', height=1).pack(fill='x', pady=4)
        if notes:                                   # tier gap: what one more mod here would give (a what-if)
            tk.Label(box, text='이 칸에 옵션 하나 붙이면 (가상)', bg='#10141b', fg=COLORS['gold'],
                     font=(FONT[0], 9, 'bold')).pack(fill='x')
            fg = {'good': COLORS['good'], 'warn': '#f0954a'}
            for text, kind in notes:
                tk.Label(box, text=text, bg='#10141b', fg=fg.get(kind, COLORS['dim']), font=(FONT[0], 9),
                         justify='center', wraplength=px(360)).pack(fill='x')
            tk.Frame(box, bg='#2a2f38', height=1).pack(fill='x', pady=4)
        ko = korean_lines(registered_korean(slot, item))
        rows = [(t, k, True) for t, k in item_lines(item.text)] if ko is None else ko
        last = None
        left_out = 0
        explained = 0
        from .keyword_tip import attach
        for text, kind, ok in rows:
            if last is not None and (kind in ('', 'crafted', 'fractured', 'desecrated')) != (
                    last in ('', 'crafted', 'fractured', 'desecrated')):
                tk.Frame(box, bg='#2a2f38', height=1).pack(fill='x', pady=3)
            if not ok:
                left_out += 1
            lab = tk.Label(box, text=text + ('  (계산 제외)' if not ok else ''), bg='#10141b',
                           fg=self.KIND_COL.get(kind, '#e6e9ee') if ok else '#f0954a', font=(FONT[0], 10),
                           justify='center', wraplength=px(360))
            lab.pack(fill='x')
            explained += attach(lab, text, self.kw, active=lambda: self.pinned)
            last = kind
        if not rows:
            tk.Label(box, text='(옵션 정보 없음)', bg='#10141b', fg=COLORS['dim'], font=(FONT[0], 9)).pack(fill='x')
        if left_out:
            tk.Label(box, text=f'주황 {left_out}줄: 코치가 번역 못 해서 계산(PoB2)에 안 들어가요', bg='#10141b',
                     fg='#f0954a', font=(FONT[0], 8), wraplength=px(360)).pack(fill='x', pady=(6, 0))
        tk.Label(box, text='오른쪽 클릭: 이 쥬얼 등록 빼기' if str(slot).startswith('Jewel ') else '오른쪽 클릭: 이 칸 빼고 계산',
                 bg='#10141b', fg=COLORS['dim'],
                 font=(FONT[0], 8)).pack(fill='x', pady=(6, 0))
        self._foot_text = ('Alt: 카드 고정 → 밑줄 옵션에 마우스를 올리면 게임 설명' if explained else
                           'Alt: 카드 고정 (이 아이템엔 게임 설명이 붙은 옵션이 없어요)')
        self._foot = tk.Label(box, text=self._foot_text, bg='#10141b', fg=COLORS['dim'], font=(FONT[0], 8))
        self._foot.pack(fill='x')
        self.win, self.key = w, slot
        self._place(x, y)

    def _place(self, x, y):
        w = self.win
        w.update_idletasks()
        sw, sh = w.winfo_screenwidth(), w.winfo_screenheight()
        tw, th = w.winfo_reqwidth(), w.winfo_reqheight()
        nx = x + 18 if x + 18 + tw < sw else max(0, x - 18 - tw)
        ny = min(max(0, y - 10), max(0, sh - th - 4))
        w.geometry(f'+{nx}+{ny}')


def doll_sockets(it) -> list:
    """Socket contents for a picture: from a read copy (it.sockets) or PoB text ('Sockets: S S', 'Rune: X')."""
    got = getattr(it, 'sockets', None)
    if got is not None:
        return list(got)
    text = getattr(it, 'text', '') or ''
    m = re.search(r'^Sockets:\s*(.*)$', text, re.M)
    n = len(m.group(1).split()) if m else 0
    names = [x.strip() for x in re.findall(r'^Rune:\s*(.+)$', text, re.M)]
    if not names and re.search(r'\((?:rune)\)\s*$', text, re.M | re.I):
        # registered gear goes into the build as the copied text: "... (rune)" effect lines, no "Rune:" names
        # (home 2.9.5: every socket of my gear drawn empty). Same reading as the item tab: a name only when
        # exactly one rune fits, '' = filled but not known (never guessed).
        try:
            from ..items import reader, sockets
            got = sockets.socketed(reader.read(text))
            if got:
                return got
        except Exception:
            pass
        # unreadable copy: the socket count from the text and the rune lines as filled, unnamed sockets
        filled = len(re.findall(r'\((?:rune)\)\s*$', text, re.M | re.I))
        n = n or filled
        return ([''] * min(filled, n) + [None] * n)[:n]
    n = n or len(names)
    return (names + [None] * n)[:n]


def draw_sockets(canvas, icons, cx, cy, socks, size, vertical=False, tags=()):
    """Socket circles over an item picture, like the game: empty = dark ring, filled = the rune's picture
    (a light-blue gem shape when the rune is not known). Centred on (cx, cy). Returns the items drawn."""
    out = []
    if not socks:
        return out
    gap = size + max(2, size // 5)
    n = len(socks)
    for i, name in enumerate(socks):
        off = (i - (n - 1) / 2) * gap
        x, y = (cx, cy + off) if vertical else (cx + off, cy)
        r = size / 2
        out.append(canvas.create_oval(x - r, y - r, x + r, y + r, fill='#0b0e14', outline='#8a7a55', width=2,
                                      tags=tags))
        if name is None:
            out.append(canvas.create_oval(x - r / 2.4, y - r / 2.4, x + r / 2.4, y + r / 2.4, outline='#3c4456',
                                          tags=tags))
            continue
        img = icons.rune(name, int(size - 2)) if name and hasattr(icons, 'rune') else None
        if img is not None:
            out.append(canvas.create_image(x, y, image=img, tags=tags))
        else:
            out.append(canvas.create_polygon(x, y - r * 0.6, x + r * 0.6, y, x, y + r * 0.6, x - r * 0.6, y,
                                             fill='#9fd4ff', outline='#d8f0ff', tags=tags))
    return out


class Paperdoll(tk.Canvas):
    def __init__(self, parent, on_pick=None, on_remove=None, remove_text='{slot} 빼고 다시 계산', hover_tip=True,
                 **kw):
        """remove_text = right-click label; hover_tip=False when the page shows the item itself on click."""
        super().__init__(parent, bg=COLORS['bg'], highlightthickness=0, **kw)
        self.remove_text, self.hover_tip = remove_text, hover_tip
        self.on_pick = on_pick
        self.on_remove = on_remove          # right-click "빼고 계산": on_remove(slot); on_remove(None) = put back
        self.removed = set()
        self.tip = ItemTip(self)
        self.items = {}
        self.marks = {}                 # slot -> [(glyph, colour, text)]: "change this slot" badges (tier gap)
        self.steps = {}                 # slot -> [(number, colour)]: "먼저 할 것" step numbers (tier gap)
        self.notes = {}                 # slot -> [(text, 'good'/'warn'/'body')]: shown on the hover card
        self.owner = None               # None = don't say; else {slot: True (my registered gear) / False (build's)}
        self.sel = None
        self.hover = None
        self.hits = {}
        self.icons = Icons(self)
        self.bind('<Configure>', lambda _e: self.draw())
        self.bind('<Button-1>', self._click)
        self.bind('<Motion>', self._motion)
        self.bind('<Leave>', lambda _e: (self._set_hover(None), self.tip.hide()))
        self.bind('<Button-3>', self._menu)

    def set(self, items: dict):
        self.items = dict(items or {})
        self.tip.hide(force=True)          # new gear / build: a pinned card of the old item must not stay
        self.draw()

    def set_marks(self, marks: dict):
        """Badges on slots worth changing: {slot: [(glyph, colour, '+210')]}; the first colour frames the slot."""
        self.marks = dict(marks or {})
        self.draw()

    def set_steps(self, steps: dict):
        """Step numbers on slots: {slot: [(1, colour), (3, colour)]}; the item picture stays uncovered."""
        self.steps = dict(steps or {})
        self.draw()

    def _draw_owner(self, slot, X0, Y0, X1, Y1):
        """Small mark in the top-right corner (home 1.9.1: the '✓ 내 것' tags covered the items): a green tick =
        my registered gear, an empty ring = the build's item. The hover card says which in words."""
        if self.owner is None or self.owner.get(slot) is None:      # None = say nothing for this slot
            return
        mine = bool(self.owner.get(slot))
        r = 6
        cx, cy = X1 - r - 2, Y0 + r + 2
        if mine:
            o = self.create_oval(cx - r, cy - r, cx + r, cy + r, fill=COLORS['good'], outline=COLORS['bg'])
            t = self.create_line(cx - 3, cy, cx - 1, cy + 2.5, cx + 3, cy - 2.5, fill='#0f141d', width=1.6,
                                 capstyle='round', joinstyle='round')
            self.hits[t] = slot
        else:
            o = self.create_oval(cx - r + 1, cy - r + 1, cx + r - 1, cy + r - 1, fill=COLORS['bg'],
                                 outline='#7d8696', width=1.4)
        self.hits[o] = slot

    def _draw_steps(self, slot, X0, Y0, X1, Y1):
        """Numbered circles sitting on the slot's top-left corner, outside the picture, plus a thin frame."""
        st = self.steps.get(slot)
        if not st:
            return
        self.create_rectangle(X0 - 1, Y0 - 1, X1 + 1, Y1 + 1, outline=st[0][1], width=2)
        r = 8
        for k, (n, col) in enumerate(st[:3]):                       # on the top edge, mostly above the picture
            cx, cy = X0 + 3 + k * (2 * r + 1), Y0 - 3
            o = self.create_oval(cx - r, cy - r, cx + r, cy + r, fill=col, outline=COLORS['bg'], width=2)
            t = self.create_text(cx, cy, text=str(n), fill='#0f141d', font=(FONT[0], 9, 'bold'))
            self.hits[o] = slot
            self.hits[t] = slot

    def _draw_marks(self, slot, X0, Y0, X1, Y1):
        ms = self.marks.get(slot)
        if not ms:
            return
        col = ms[0][1]
        self.create_rectangle(X0 - 2, Y0 - 2, X1 + 2, Y1 + 2, outline=col, width=4)
        y = Y0 + 3
        for glyph, c, text in ms[:3]:
            t = self.create_text(X0 + 6, y, anchor='nw', text=f'{glyph} {text}', fill='#0f141d',
                                 font=(FONT[0], 9, 'bold'))
            bb = self.bbox(t)
            r = self.create_rectangle(bb[0] - 3, bb[1] - 1, bb[2] + 3, bb[3] + 1, fill=c, outline='')
            self.tag_raise(t, r)
            self.hits[r] = slot
            self.hits[t] = slot
            y = bb[3] + 3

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
        slot = self._slot_at(e)
        self._set_hover(slot)
        it = self.items.get(slot) if slot else None
        if it is None or not self.hover_tip:
            self.tip.hide()
        else:
            self.tip.show(slot, it, e.x_root, e.y_root, notes=self.notes.get(slot))

    def _menu(self, e):
        slot = self._slot_at(e)
        if not self.on_remove:
            return
        self.tip.hide(force=True)
        m = tk.Menu(self, tearoff=0)
        if slot and self.items.get(slot) is not None:
            self.sel = slot
            self.draw()
            m.add_command(label=self.remove_text.format(slot=SHORT.get(slot, slot)), command=lambda: self.on_remove(slot))
        if self.removed:
            m.add_command(label='뺀 장비 모두 되돌리기', command=lambda: self.on_remove(None))
        if not m.index('end') is None:
            m.tk_popup(e.x_root, e.y_root)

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
        u = min((w - 8) / GRID_W, (h - 36) / GRID_H)           # same size for every cell, room for the caption
        ox, oy = (w - GRID_W * u) / 2, 10                    # room above for step numbers on the top row
        later = []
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
            if it is not None:                                       # sockets and what sits in them
                socks = doll_sockets(it)
                sz = max(10, min(22, int(min(X1 - X0, Y1 - Y0) / 3.2)))
                tall = (Y1 - Y0) > (X1 - X0) * 1.4
                for d in draw_sockets(self, self.icons, (X0 + X1) / 2, (Y0 + Y1) / 2, socks, sz, vertical=tall):
                    self.hits[d] = slot
                later.append((slot, X0, Y0, X1, Y1))         # "change this slot" badges, drawn on top at the end
            elif (X1 - X0) >= 44:                                    # empty slot, room for its label
                self.hits[self.create_text((X0 + X1) / 2, (Y0 + Y1) / 2, text=SHORT.get(slot, slot),
                                           fill=COLORS['dim'], font=(FONT[0], 8))] = slot
            else:                                                    # small empty slot: a faint +, like the game
                self.hits[self.create_text((X0 + X1) / 2, (Y0 + Y1) / 2, text='+', fill='#4a5568',
                                           font=(FONT[0], 10))] = slot
        for args in later:
            self._draw_owner(*args)
            self._draw_marks(*args)
            self._draw_steps(*args)
        self._caption()


class JewelStrip(tk.Canvas):
    """Registered jewels as a row of gems under the equipment window (2.7.3): colour = rarity, hollow = no tree
    socket yet (kept, not in the calculation). Hover = the same card as the gear slots, right click = remove."""
    R = 15

    def __init__(self, parent, on_remove=None, **kw):
        super().__init__(parent, height=px(62), bg=COLORS.get('bg', '#0b0e13'), highlightthickness=0, **kw)
        self.on_remove = on_remove
        self.rows = []                      # [(slot, item with .text, placed)]
        self.tip = ItemTip(self)
        self.bind('<Motion>', self._motion)
        self.bind('<Leave>', lambda _e: self.tip.hide())
        self.bind('<Button-3>', self._menu)

    def set(self, rows):
        self.rows = list(rows)
        self.tip.hide(force=True)
        self.draw()

    def _spot(self, i):
        r = px(self.R)
        return px(12) + r + i * (2 * r + px(30)), px(6) + r

    def draw(self):
        self.delete('all')
        if not self.rows:
            self.create_text(px(8), px(20), anchor='w', text='💎 쥬얼: 등록한 쥬얼 없음 (내 장비 등록 켜고 쥬얼에 F7)',
                             fill=COLORS['dim'], font=(FONT[0], 9))
            return
        r = px(self.R)
        for i, (slot, it, placed) in enumerate(self.rows):
            x, y = self._spot(i)
            rarity, name = item_name(it.text)
            if rarity == 'RARE':                                # its own name, not the base (Ruby, Emerald...)
                own = [ln.strip() for ln in it.text.splitlines() if ln.strip() and not ln.startswith(('Rarity', 'Item Class'))]
                name = own[0] if own else name
            col = RARITY_COL.get(rarity, RARITY_COL['NORMAL'])
            pts = [x, y - r, x + r, y, x, y + r, x - r, y]
            self.create_polygon(pts, fill=col if placed else '', outline=col, width=2)
            self.create_text(x, y + r + px(9), text=(name[:7] + '…') if len(name) > 8 else name,
                             fill=COLORS['dim'] if placed else '#f0954a', font=(FONT[0], 8))
        self.configure(width=max(px(200), self._spot(len(self.rows))[0]))

    def _at(self, e):
        r = px(self.R)
        for i, row in enumerate(self.rows):
            x, y = self._spot(i)
            if abs(e.x - x) <= r + 4 and abs(e.y - y) <= r + 4:
                return row
        return None

    def _motion(self, e):
        row = self._at(e)
        if row is None:
            self.tip.hide()
            return
        slot, it, placed = row
        notes = None if placed else [('트리 소켓이 없어 계산엔 아직 안 들어가요', 'warn')]
        self.tip.show(slot, it, e.x_root, e.y_root, notes=notes)

    def _menu(self, e):
        row = self._at(e)
        if row is None or not self.on_remove:
            return
        self.tip.hide(force=True)
        m = tk.Menu(self, tearoff=0)
        m.add_command(label='이 쥬얼 등록 빼기', command=lambda s=row[0]: self.on_remove(s))
        m.tk_popup(e.x_root, e.y_root)
