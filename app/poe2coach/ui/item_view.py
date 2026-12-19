"""Game-like item window: a large item picture beside a tooltip drawn like the game's (rarity-coloured name band,
item level, implicit lines, then each prefix / suffix with its tier, empty slots shown as such).

ItemView.set(item, base_def, targets=None) takes a read Item (items.model.Item) — the real copied item or the
simulator's virtual one — so crafting in the simulator and reading a game item look the same.
"""
from __future__ import annotations

import re
import tkinter as tk

from .. import datastore
from .common import COLORS, FONT

BG = '#0b0d11'
RARITY = {   # name colour, header band, frame line
    'Normal': ('#d6d6d6', '#2a2a2c', '#5a5a5e'),
    'Magic': ('#8f9bff', '#1c2240', '#4a57a8'),
    'Rare': ('#f2d65c', '#3a3114', '#8c7430'),
    'Unique': ('#d08a43', '#3d2612', '#94602e'),
}
RARITY_KO = {'Normal': '일반', 'Magic': '마법', 'Rare': '희귀', 'Unique': '고유'}
MOD_COL = '#9aa8ff'           # explicit mods: blue like the game
IMPLICIT_COL = '#c7d2ff'
DIM = '#7d8594'
HANGUL = re.compile('[가-힣]')


class ItemView(tk.Frame):
    PIC_W, PIC_H = 150, 220

    def __init__(self, parent, icons, on_mod=None, **kw):
        super().__init__(parent, bg=COLORS['bg'], **kw)
        self.icons = icons
        self.on_mod = on_mod
        self.slot = tk.Frame(self, bg='#141922', highlightthickness=2, highlightbackground='#3a4352',
                             width=self.PIC_W + 16, height=self.PIC_H + 16)
        self.slot.pack(side='left', anchor='n')
        self.slot.pack_propagate(False)
        self.pic = tk.Label(self.slot, bg='#141922')
        self.pic.place(relx=0.5, rely=0.5, anchor='center')
        self.tip = tk.Frame(self, bg='#3a4352', padx=1, pady=1)
        self.tip.pack(side='left', anchor='n', padx=(12, 0), fill='x', expand=True)
        self.body = None
        self.set(None)

    # ------------------------------------------------------------------ drawing
    def _line(self, parent, text, fg, font=None, pady=0):
        tk.Label(parent, text=text, bg=BG, fg=fg, font=font or (FONT[0], 10), justify='center',
                 wraplength=420).pack(fill='x', pady=pady)

    def _dps_line(self, body, item):
        """Weapons: DPS like the game tooltip, plus the change since the last item of the same base was shown
        (so each orb in practice shows what it did). Copies use the game's own numbers."""
        from ..craft import weapon_dps as W
        try:
            d = W.weapon_dps(item)
        except Exception:                                   # noqa: BLE001 (the card must still draw)
            d = None
        if d is None:
            return
        text = W.line(d)
        last = getattr(self, '_last_dps', None)
        if last and last[0] == item.base and abs(d.total - last[1]) >= 0.05:
            text += f'  ({d.total - last[1]:+.1f})'
        self._last_dps = (item.base, d.total)
        self._line(body, text, '#e8d9a8', (FONT[0], 10, 'bold'), pady=(4, 0))

    def _sep(self, parent, col):
        tk.Frame(parent, bg=col, height=1).pack(fill='x', padx=20, pady=5)

    def set(self, item, b=None, targets=None, note='', sides=None):
        """targets: mod texts (English) that meet a wanted option, marked ✔. sides: mod text -> 'prefix'/'suffix'
        for copies without affix headers (the coach works the side out)."""
        for w in self.tip.winfo_children():
            w.destroy()
        if item is None:
            self.pic.configure(image='', text='아이템\n없음', fg=DIM, font=(FONT[0], 10))
            self.slot.configure(highlightbackground='#3a4352')
            box = tk.Frame(self.tip, bg=BG, padx=16, pady=12)
            box.pack(fill='both', expand=True)
            self._line(box, note or '게임에서 아이템에 마우스를 올리고 F10을 누르거나,\n복사(Ctrl+Alt+C)해서 붙여넣으세요.', DIM)
            return
        name_col, band, frame = RARITY.get(item.rarity, RARITY['Normal'])
        img = self.icons.item_big(item.base, (self.PIC_W, self.PIC_H)) if item.base else None
        self.pic.configure(image=img or '', text='' if img else datastore.ko_name(item.base), fg=name_col)
        self.pic.image = img
        self.slot.configure(highlightbackground=frame)
        self.tip.configure(bg=frame)
        head = tk.Frame(self.tip, bg=band, pady=6)
        head.pack(fill='x')
        ko_base = datastore.ko_name(item.base) if item.base else '?'
        if item.rarity in ('Rare', 'Unique') and item.name and item.name != item.base:
            for t in (datastore.ko_name(item.name), ko_base):
                tk.Label(head, text=t, bg=band, fg=name_col, font=(FONT[0], 13, 'bold')).pack(fill='x')
        else:
            tk.Label(head, text=ko_base, bg=band, fg=name_col, font=(FONT[0], 13, 'bold')).pack(fill='x')
        body = tk.Frame(self.tip, bg=BG, padx=12, pady=6)
        body.pack(fill='x')
        self.body = body
        sub = RARITY_KO.get(item.rarity, item.rarity or '')
        lv = f'아이템 레벨: {item.item_level}' if item.item_level else '아이템 레벨: ?'
        self._line(body, f'{sub} · {lv}', DIM, (FONT[0], 9))
        self._dps_line(body, item)
        from ..craft import moddb
        imp = [m for m in item.mods if m.kind in ('implicit', 'enchant', 'rune')]
        lines = [moddb.ko_line(m.text) for m in imp]
        if b is not None and b.implicit and (not lines or any(not HANGUL.search(x) for x in lines)):
            lines = [x for x in moddb.ko_implicit(b).split(' / ') if x]
        if lines:
            self._sep(body, frame)
            for t in lines:
                self._line(body, t, IMPLICIT_COL)
        exp = [m for m in item.mods if m.kind not in ('implicit', 'enchant', 'rune')]
        self._sep(body, frame)
        want = targets or set()
        sides = sides or {}

        def side(m):
            return m.affix or sides.get(m.text)
        pre = [m for m in exp if side(m) == 'prefix']
        suf = [m for m in exp if side(m) == 'suffix']
        other = [m for m in exp if side(m) not in ('prefix', 'suffix')]
        limit = {'Magic': 1, 'Rare': 3}.get(item.rarity, 0)
        for label, group in (('접두', pre), ('접미', suf), ('', other)):
            for m in group:
                tag = []
                if label:
                    tag.append(f'{label} 속성')
                if m.tier:
                    tag.append(f'티어 {m.tier}')
                if m.kind in ('desecrated', 'fractured', 'crafted'):
                    tag.append(m.label() if hasattr(m, 'label') else m.kind)
                if tag:
                    tk.Label(body, text='{ ' + ' · '.join(tag) + ' }', bg=BG, fg=DIM, font=(FONT[0], 8)).pack(fill='x')
                ok = m.text in want
                self._line(body, ('✔ ' if ok else '') + moddb.ko_line(m.text), '#7fe0a0' if ok else MOD_COL)
            if label and limit and (item.advanced or sides):
                free = limit - len(group)
                if free > 0:
                    self._line(body, f'( 빈 {label} 칸 {free}개 )', '#4f5868', (FONT[0], 9))
        if not exp:
            self._line(body, '(옵션 없음)' if item.rarity == 'Normal' else '(옵션을 읽지 못했어요)', DIM)
        flags = {'Corrupted': '타락', 'Sanctified': '신성화', 'Mirrored': '복제됨', 'Unidentified': '미확인'}
        shown = [ko for en, ko in flags.items() if en in getattr(item, 'flags', set())]
        if shown:
            self._sep(body, frame)
            self._line(body, ' · '.join(shown), '#e06060', (FONT[0], 10, 'bold'))
        if note:
            self._line(body, note, DIM, (FONT[0], 9), pady=(4, 0))
