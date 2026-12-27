"""Base picker for the crafting simulator: three rows of buttons, item group -> kind -> base type, with item icons and
the picked one lit (idea from the user's Craft of Exile screenshot; our own layout, Korean names)."""
import tkinter as tk

from .. import datastore
from ..craft import moddb
from .common import COLORS, FONT, FlowFrame

GROUPS = [
    ('한손 무기', ('One Hand Mace', 'One Hand Sword', 'One Hand Axe', 'Claw', 'Dagger', 'Spear', 'Flail', 'Wand',
                'Sceptre')),
    ('양손 무기', ('Bow', 'Crossbow', 'Staff', 'Warstaff', 'Two Hand Mace', 'Two Hand Sword', 'Two Hand Axe', 'Talisman',
                'Trap')),
    ('보조 장비', ('Quiver', 'Shield', 'Focus')),
    ('갑옷', ('Body Armour',)),
    ('투구', ('Helmet',)),
    ('장갑', ('Gloves',)),
    ('장화', ('Boots',)),
    ('목걸이', ('Amulet',)),                        # own buttons: "장신구" hid them (user 2026-12-28)
    ('반지', ('Ring',)),
    ('허리띠', ('Belt',)),
]
KIND_KO = {
    'One Hand Mace': '한손 철퇴', 'One Hand Sword': '한손 검', 'One Hand Axe': '한손 도끼', 'Claw': '클로', 'Dagger': '단검',
    'Spear': '창', 'Flail': '도리깨', 'Wand': '마법봉', 'Sceptre': '셉터', 'Bow': '활', 'Crossbow': '쇠뇌',
    'Staff': '지팡이', 'Warstaff': '육척봉', 'Two Hand Mace': '양손 철퇴', 'Two Hand Sword': '양손 검',
    'Two Hand Axe': '양손 도끼', 'Talisman': '부적', 'Trap': '덫', 'Quiver': '화살통', 'Shield': '방패',
    'Focus': '집중구', 'Amulet': '목걸이', 'Ring': '반지', 'Belt': '허리띠',
}
DEF_KO = {'Armour': '방어도', 'Evasion': '회피', 'Energy Shield': '에너지 보호막'}


def kind_of(b):
    """Second-row key of a base: weapon/jewellery kind, or the defence mix for armour pieces."""
    if b.type == 'Staff' and b.sub_type == 'Warstaff':
        return 'Warstaff'
    if b.type in ('Body Armour', 'Helmet', 'Gloves', 'Boots'):
        return b.sub_type or '기타'
    return b.type


def kind_ko(kind):
    if kind in KIND_KO:
        return KIND_KO[kind]
    if '/' in kind or kind in DEF_KO:
        return '+'.join(DEF_KO.get(x, x) for x in kind.split('/'))
    return kind


def group_of(b):
    k = 'Warstaff' if (b.type == 'Staff' and b.sub_type == 'Warstaff') else b.type
    for g, kinds in GROUPS:
        if k in kinds:
            return g
    return None


class BasePicker(tk.Frame):
    """on_pick(base_name) is called when a base button is clicked. search(text) shows matches in the third row."""
    ON_BG, OFF_BG = '#4b5263', COLORS['panel']

    def __init__(self, parent, icons, bases, on_pick):
        super().__init__(parent, bg=COLORS['bg'])
        self.icons, self.on_pick = icons, on_pick
        self.tree = {}                                   # group -> kind -> [base names] (best first)
        for n in bases:
            b = moddb.base(n)
            g = group_of(b) if b else None
            if g:
                self.tree.setdefault(g, {}).setdefault(kind_of(b), []).append(n)
        self.group = self.kind = self.base = None
        self.query = ''
        self.rows = []
        for title in ('아이템 그룹', '종류', '기본 유형'):
            tk.Label(self, text=title, bg=COLORS['bg'], fg=COLORS['dim'], font=(FONT[0], FONT[1] - 1),
                     anchor='w').pack(fill='x', pady=(3, 0))
            row = FlowFrame(self, gap=3)
            row.pack(fill='x')
            self.rows.append(row)
        self._pics = []
        self._draw()

    # ---- drawing
    def _chip(self, row, text, on, cmd, base=None):
        pic = self.icons.item(f'Rarity: Normal\n{base}', (20, 20)) if base else None
        if pic is not None:
            self._pics.append(pic)
        lb = tk.Label(row, text=text, image=pic or '', compound='left', padx=7, pady=3, font=FONT, cursor='hand2',
                      bg=self.ON_BG if on else self.OFF_BG, fg=COLORS['gold'] if on else COLORS['fg'],
                      highlightthickness=1, highlightbackground=COLORS['gold'] if on else COLORS['line'])
        lb.pack(side='left')
        lb.bind('<Button-1>', lambda _e: cmd())
        return lb

    def _clear(self, row):
        for w in row.winfo_children():
            w.destroy()

    def _draw(self):
        self._pics = []
        g_row, k_row, b_row = self.rows
        for r in self.rows:
            self._clear(r)
        for g, _kinds in GROUPS:
            if g not in self.tree:
                continue
            first = next(iter(self.tree[g].values()))[0]
            self._chip(g_row, g, g == self.group, lambda g=g: self.pick_group(g), first)
        if self.query:
            names = self._search(self.query)
            tk.Label(k_row, text=f'검색 "{self.query}": {len(names)}개', bg=COLORS['bg'], fg=COLORS['dim'],
                     font=FONT).pack(side='left')
        else:
            kinds = self.tree.get(self.group, {})
            for k, names in kinds.items():
                self._chip(k_row, kind_ko(k), k == self.kind, lambda k=k: self.pick_kind(k), names[0])
            names = kinds.get(self.kind, [])
        for n in names[:80]:
            self._chip(b_row, datastore.ko_name(n) or n, n == self.base, lambda n=n: self.pick_base(n))
        if not names:
            tk.Label(b_row, text='위에서 그룹과 종류를 고르세요' if not self.query else '찾은 베이스가 없어요',
                     bg=COLORS['bg'], fg=COLORS['dim'], font=FONT).pack(side='left')
        for r in self.rows:
            r._flow_width = None
            r.after_idle(lambda r=r: r._reflow(force=True))

    def _search(self, q):
        q = q.casefold()
        out = []
        for kinds in self.tree.values():
            for names in kinds.values():
                for n in names:
                    if q in n.casefold() or q in (datastore.ko_name(n) or '').casefold():
                        out.append(n)
        return out

    # ---- picking
    def pick_group(self, g):
        self.group, self.query = g, ''
        kinds = self.tree.get(g, {})
        self.kind = next(iter(kinds), None)
        self._first_base()

    def pick_kind(self, k):
        self.kind = k
        self._first_base()

    def _first_base(self):
        """The preview always shows what the buttons say (user 2026-12-28: 장갑 lit, amulet pictured): the first
        base of the picked group/kind is picked too."""
        names = self.tree.get(self.group, {}).get(self.kind, [])
        if names:
            self.pick_base(names[0])
        else:
            self._draw()

    def pick_base(self, n):
        b = moddb.base(n)
        if b and not self.query:
            self.group, self.kind = group_of(b), kind_of(b)
        self.base = n
        self._draw()
        self.on_pick(n)

    def select(self, n):
        """Light a base without calling back (e.g. the virtual item's base)."""
        b = moddb.base(n)
        if b:
            self.group, self.kind, self.base, self.query = group_of(b), kind_of(b), n, ''
            self._draw()

    def search(self, text):
        self.query = text.strip()
        self._draw()
