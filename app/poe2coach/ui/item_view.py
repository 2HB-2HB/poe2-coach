"""Game-like item window: a large item picture beside a tooltip drawn like the game's (rarity-coloured name band,
item level, implicit lines, then each prefix / suffix with its tier, empty slots shown as such).

ItemView.set(item, base_def, targets=None) takes a read Item (items.model.Item) — the real copied item or the
simulator's virtual one — so crafting in the simulator and reading a game item look the same.
"""
from __future__ import annotations

import re
import tkinter as tk

from .. import datastore
from .common import px, COLORS, FONT

BG = '#0b0d11'
RARITY = {   # name colour, header band, frame line
    'Normal': ('#d6d6d6', '#2a2a2c', '#5a5a5e'),
    'Magic': ('#8f9bff', '#1c2240', '#4a57a8'),
    'Rare': ('#f2d65c', '#3a3114', '#8c7430'),
    'Unique': ('#d08a43', '#3d2612', '#94602e'),
}
RARITY_KO = {'Normal': '일반', 'Magic': '마법', 'Rare': '희귀', 'Unique': '고유'}
MOD_COL = '#9aa8ff'           # explicit mods: blue like the game
RUNE_COL = '#9fd4ff'          # socketed rune lines (light blue like the game)
IMPLICIT_COL = '#c7d2ff'
DIM = '#7d8594'
HANGUL = re.compile('[가-힣]')



LORD_KO = {'Amanamu': '아마나무', 'Kurgal': '쿠르갈', 'Ulaman': '울라만'}
TAG_KO = {'attack': '공격', 'physical': '물리', 'damage': '피해', 'elemental': '원소', 'fire': '화염', 'cold': '냉기',
          'lightning': '번개', 'chaos': '카오스', 'speed': '속도', 'critical': '치명타', 'life': '생명력', 'mana': '마나',
          'defences': '방어', 'armour': '방어도', 'evasion': '회피', 'energy_shield': '에너지 보호막',
          'resistance': '저항', 'caster': '주문', 'minion': '소환수', 'attribute': '능력치', 'gem': '젬',
          'ailment': '상태 이상', 'curse': '저주', 'aura': '오라'}


def tags_ko(tags) -> str:
    """'피해, 물리, 공격' from a mod's tags (only the plain ones; compound tags like physical_damage are skipped)."""
    out = []
    for t in tags or ():
        ko = TAG_KO.get(t)
        if ko and ko not in out:
            out.append(ko)
    return ', '.join(out)


NUM = re.compile(r'-?\d+(?:\.\d+)?')
RANGE = re.compile(r'\((-?[\d.]+)-(-?[\d.]+)\)')


def with_ranges(ko_text, en_rolled, d, idx=0) -> str:
    """'물리 피해 174% 증가' -> '물리 피해 174(170-179)% 증가': each rolled number gets its range from the mod
    definition (game-copy style). Anything that does not line up is left as it was."""
    lines = getattr(d, 'lines', None) or ()
    tmpl = lines[idx] if idx < len(lines) else ''
    if not tmpl or '(' not in tmpl:
        return ko_text
    parts = []
    for m in re.finditer(r'\((-?[\d.]+)-(-?[\d.]+)\)|-?\d+(?:\.\d+)?', tmpl):
        parts.append((m.group(1), m.group(2)) if m.group(1) is not None else None)
    nums = NUM.findall(en_rolled)
    if len(nums) != len(parts):
        return ko_text
    out, start = ko_text, 0
    for val, rng in zip(nums, parts):
        if rng is None:
            continue
        lo, hi = rng
        if lo == hi:
            continue
        j = out.find(val, start)
        while j >= 0 and ((j > 0 and (out[j - 1].isdigit() or out[j - 1] == '.')) or
                          (j + len(val) < len(out) and (out[j + len(val)].isdigit() or out[j + len(val)] == '.'))):
            j = out.find(val, j + 1)
        if j < 0:
            return ko_text
        ins = f'({lo}-{hi})'
        out = out[:j + len(val)] + ins + out[j + len(val):]
        start = j + len(val) + len(ins)
    return out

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
        self.pic = tk.Canvas(self.slot, bg='#141922', highlightthickness=0, width=self.PIC_W, height=self.PIC_H)
        self.pic.place(relx=0.5, rely=0.5, anchor='center')
        self.tip = tk.Frame(self, bg='#3a4352', padx=1, pady=1)
        self.tip.pack(side='left', anchor='n', padx=(12, 0), fill='x', expand=True)
        self.body = None
        self.set(None)

    # ------------------------------------------------------------------ drawing
    def _line(self, parent, text, fg, font=None, pady=0, explain=False):
        lab = tk.Label(parent, text=text, bg=BG, fg=fg, font=font or (FONT[0], 10), justify='center',
                       wraplength=px(420))
        lab.pack(fill='x', pady=pady)
        if explain:                                 # game keyword lines: underline + hover card (game text)
            from .keyword_tip import KeywordTip, attach
            if getattr(self, '_kw', None) is None:
                self._kw = KeywordTip(self)
            attach(lab, text.lstrip('✔ '), self._kw)

    def _weapon_top(self, body, item):
        """Weapons: damage per hit, crit chance and attacks per second at the top, like the game tooltip."""
        from ..craft import weapon_dps as W
        try:
            d = W.weapon_dps(item)
        except Exception:                                   # noqa: BLE001 (the card must still draw)
            d = None
        if d is None:
            return None
        def n(x):
            return f'{x:.0f}' if float(x).is_integer() else f'{x:.1f}'
        for ko, lo, hi in d.hits:
            self._line(body, f'{ko} 피해: {n(lo)}-{n(hi)}', '#d8dbe2', (FONT[0], 10))
        if d.crit is not None:
            self._line(body, f'치명타 확률: {d.crit:.2f}%', '#d8dbe2', (FONT[0], 10))
        self._line(body, f'초당 공격 횟수: {d.aps:.2f}', '#d8dbe2', (FONT[0], 10))
        return d

    def _dps_line(self, body, item, d):
        """DPS at the bottom, plus the change since the last item of the same base was shown (so each orb in
        practice shows what it did). Copies use the game's own numbers."""
        bits = [f'물리 DPS {d.phys:.1f}']
        if d.ele:
            bits.append(f'원소 DPS {d.ele:.1f}')
        if d.chaos:
            bits.append(f'카오스 DPS {d.chaos:.1f}')
        text = ' · '.join(bits) + f' · 총 DPS {d.total:.1f}' + ('' if d.from_game else ' (계산값)')
        last = getattr(self, '_last_dps', None)
        if last and last[0] == item.base and abs(d.total - last[1]) >= 0.05:
            text += f'  ({d.total - last[1]:+.1f})'
        self._last_dps = (item.base, d.total)
        self._line(body, text, '#e8d9a8', (FONT[0], 10, 'bold'), pady=(4, 0))

    def _picture(self, img, text, fg, socks=()):
        """The big item picture with its sockets (empty rings / the socketed runes) on top, like the game."""
        c = self.pic
        c.delete('all')
        cx, cy = self.PIC_W / 2, self.PIC_H / 2
        if img is not None:
            c.create_image(cx, cy, image=img)
        elif text:
            c.create_text(cx, cy, text=text, fill=fg, font=(FONT[0], 10), width=self.PIC_W - 10, justify='center')
        self.pic_image = img
        if socks:
            from .paperdoll import draw_sockets
            draw_sockets(c, self.icons, cx, cy, list(socks), 30, vertical=len(socks) > 1 and self.PIC_H > self.PIC_W)

    def _sep(self, parent, col):
        tk.Frame(parent, bg=col, height=1).pack(fill='x', padx=20, pady=5)

    def set(self, item, b=None, targets=None, note='', sides=None, defs=None):
        """targets: mod texts (English) that meet a wanted option, marked ✔. sides: mod text -> 'prefix'/'suffix'
        for copies without affix headers (the coach works the side out)."""
        if getattr(self, '_kw', None) is not None:
            self._kw.hide()
        for w in self.tip.winfo_children():
            w.destroy()
        if item is None:
            self._picture(None, '아이템\n없음', DIM)
            self.slot.configure(highlightbackground='#3a4352')
            box = tk.Frame(self.tip, bg=BG, padx=16, pady=12)
            box.pack(fill='both', expand=True)
            self._line(box, note or '게임에서 아이템에 마우스를 올리고 F10을 누르거나,\n복사(Ctrl+Alt+C)해서 붙여넣으세요.', DIM)
            return
        name_col, band, frame = RARITY.get(item.rarity, RARITY['Normal'])
        img = self.icons.item_big(item.base, (self.PIC_W, self.PIC_H)) if item.base else None
        from ..items import sockets
        self._picture(img, '' if img else datastore.ko_name(item.base), name_col, sockets.socket_info(item)['slots'])
        self.slot.configure(highlightbackground=frame)
        self.tip.configure(bg=frame)
        head = tk.Frame(self.tip, bg=band, pady=6)
        head.pack(fill='x')
        ko_base = datastore.ko_name(item.base) if item.base else '?'
        if item.rarity in ('Rare', 'Unique') and item.name and item.name != item.base:
            first = '연습 아이템' if item.name == 'Simulated Item' else datastore.ko_name(item.name)
            for t in (first, ko_base):
                tk.Label(head, text=t, bg=band, fg=name_col, font=(FONT[0], 13, 'bold')).pack(fill='x')
        else:
            tk.Label(head, text=ko_base, bg=band, fg=name_col, font=(FONT[0], 13, 'bold')).pack(fill='x')
        body = tk.Frame(self.tip, bg=BG, padx=12, pady=6)
        body.pack(fill='x')
        self.body = body
        sub = RARITY_KO.get(item.rarity, item.rarity or '')
        lv = f'아이템 레벨: {item.item_level}' if item.item_level else '아이템 레벨: ?'
        self._line(body, f'{sub} · {lv}', DIM, (FONT[0], 9))
        dps = self._weapon_top(body, item)
        from ..craft import moddb
        imp = [m for m in item.mods if m.kind in ('implicit', 'enchant')]
        lines = [moddb.ko_line(m.text) for m in imp]
        if b is not None and b.implicit and (not lines or any(not HANGUL.search(x) for x in lines)):
            lines = [x for x in moddb.ko_implicit(b).split(' / ') if x]
        # sockets + what the socketed runes give, apart from the base's own lines (home 1.7.3: a rune's cold
        # resistance looked like a fixed mod and the socket was not shown at all)
        info = sockets.socket_info(item)              # one count for the picture and this text (review 2026-12-23)
        runes = [moddb.ko_line(m.text) or m.text for m in item.mods if m.kind == 'rune']
        if info['count'] or runes:
            self._sep(body, frame)
            n, full = info['count'], info['filled']
            self._line(body, f'홈 {n}개  ' + '◆' * full + '◇' * max(0, n - full)
                       + (f'  · {full}개 박힘' if full else '  · 비어 있음')
                       + ('  · 룬 확인 필요' if info['uncertain'] else ''), RUNE_COL, (FONT[0], 9))
            names = [datastore.ko_name(x) for x in info['slots'] if x]
            if names:
                self._line(body, '박힌 것: ' + ', '.join(names), RUNE_COL, (FONT[0], 9))
            for t in runes:
                self._line(body, '룬: ' + t, RUNE_COL)
        if lines:
            self._sep(body, frame)
            for t in lines:
                self._line(body, t, IMPLICIT_COL, explain=True)
        exp = [m for m in item.mods if m.kind not in ('implicit', 'enchant', 'rune')]
        self._sep(body, frame)
        want = targets or set()
        sides = sides or {}

        def side(m):
            return m.affix or sides.get(m.text)
        # a hybrid mod's 2nd line has no side of its own: draw it under its first line (same affix name + tier)
        cont = {}
        for i, m in enumerate(exp):
            if side(m) is None and m.affix_name:
                head = next((x for x in reversed(exp[:i]) if x.affix_name == m.affix_name and x.tier == m.tier
                             and side(x)), None)
                if head is not None:
                    cont.setdefault(id(head), []).append(m)
        later = {id(m) for ms in cont.values() for m in ms}
        exp_main = [m for m in exp if id(m) not in later]
        pre = [m for m in exp if side(m) == 'prefix']
        suf = [m for m in exp if side(m) == 'suffix']
        other = [m for m in exp_main if side(m) not in ('prefix', 'suffix')]
        limit = {'Magic': 1, 'Rare': 3}.get(item.rarity, 0)
        for label, group in (('접두', pre), ('접미', suf), ('', other)):
            for m in group:
                d = (defs or {}).get(m.text)
                head = f'{label}' if label else ''
                own = m.affix_name if m.affix_name and not m.affix_name.isascii() else ''   # the game's Korean
                if d is not None:                       # affix name, like the game's advanced copy
                    lord = LORD_KO.get(d.affix) if d.group.startswith('훼손:') else None
                    nm = lord + ' (군주 전용)' if lord else (own or moddb.affix_name_ko(d))
                    if nm:
                        head += f' "{nm}"'
                elif own:
                    head += f' "{own}"'
                if m.tier:
                    head += f' (티어 {m.tier})'
                if m.kind in ('desecrated', 'fractured', 'crafted'):
                    head += ' · ' + {'desecrated': '훼손', 'fractured': '분열', 'crafted': '제작'}[m.kind]
                tags = tags_ko(d.tags) if d is not None else ''
                if head.strip() or tags:
                    tk.Label(body, text=head.strip() + (f' — {tags}' if tags else ''), bg=BG, fg=DIM,
                             font=(FONT[0], 8)).pack(fill='x', pady=(3, 0))
                ok = m.text in want
                text = moddb.ko_line(m.text)
                if d is not None:
                    text = with_ranges(text, m.text, d)
                self._line(body, ('✔ ' if ok else '') + text, '#7fe0a0' if ok else MOD_COL, explain=True)
                for k, extra in enumerate(cont.get(id(m), []), start=1):
                    t2 = moddb.ko_line(extra.text)
                    if d is not None:
                        t2 = with_ranges(t2, extra.text, d, k)
                    self._line(body, t2, '#7fe0a0' if ok else MOD_COL, explain=True)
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
        if dps is not None:
            self._sep(body, frame)
            self._dps_line(body, item, dps)
        if note:
            self._line(body, note, DIM, (FONT[0], 9), pady=(4, 0))
