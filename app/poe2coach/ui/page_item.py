"""아이템 평가 탭: 복사한 아이템(한글/영어) -> 옵션 한글 표시, 장착 칸, PoB2 비교, 시세 링크."""
from __future__ import annotations

import tkinter as tk
import webbrowser
from tkinter import ttk, messagebox

from .. import evaluate, gear_store
from ..build import pob_code
from .common import px, COLORS, FONT_B, TextBox, button, run_bg, fmt, FlowFrame
from .game_icons import Icons
from .paperdoll import Paperdoll, JewelStrip
from .result_cards import ResultCards
from .item_view import ItemView


_DOLL_SLOTS = {'Weapon 1', 'Weapon 2', 'Helmet', 'Amulet', 'Ring 1', 'Ring 2', 'Body Armour', 'Gloves', 'Belt',
               'Boots', 'Flask 1', 'Flask 2', 'Charm 1', 'Charm 2', 'Charm 3'}


def _window_file():
    from .. import paths
    return paths.user_dir() / 'item_window.json'


def _load_window() -> dict:
    import json
    try:
        d = json.loads(_window_file().read_text(encoding='utf-8'))
        return {k: v for k, v in d.items() if k in _DOLL_SLOTS and isinstance(v, str) and v}
    except (OSError, ValueError, AttributeError):
        return {}


def _save_window(d):
    import json
    try:
        f = _window_file()
        f.parent.mkdir(parents=True, exist_ok=True)
        f.write_text(json.dumps(d, ensure_ascii=False), encoding='utf-8')
    except OSError:
        pass


def _recent_file():
    from .. import paths
    return paths.user_dir() / 'item_recent.json'


RECENT_MAX = 8


def _load_recent() -> list:
    import json
    try:
        d = json.loads(_recent_file().read_text(encoding='utf-8'))
        return [t for t in d if isinstance(t, str) and t][:RECENT_MAX]
    except (OSError, ValueError, TypeError):
        return []


def _save_recent(lst):
    import json
    try:
        f = _recent_file()
        f.parent.mkdir(parents=True, exist_ok=True)
        f.write_text(json.dumps(lst[:RECENT_MAX], ensure_ascii=False), encoding='utf-8')
    except OSError:
        pass


def tidy_window(window: dict, recent: list):
    """Up to 2.2.2 every evaluated item went into the item window (home 2026-12-24: a found item looked equipped).
    The window now holds registered gear only: anything else moves to the recent list. Returns (window, recent,
    moved count). Registered gear itself was never touched by that (only 등록 모드 or a yes on a button saves it)."""
    try:
        mine = gear_store.all_texts()
    except Exception:                                       # noqa: BLE001
        mine = set()
    keep = {k: v for k, v in window.items() if v in mine}
    moved = [v for k, v in window.items() if v not in mine]
    rec = list(recent)
    for t in moved:
        if t not in rec:
            rec.append(t)
    return keep, rec[:RECENT_MAX], len(moved)



def slot_ko(slot: str) -> str:
    """Korean slot name, jewels included ('Jewel 12345' = tree socket, 'Jewel ?1' = no socket yet)."""
    m = gear_store.JEWEL.match(slot or '')
    if m:
        return '쥬얼 (트리 소켓)'
    if gear_store.JEWEL_LOOSE.match(slot or ''):
        return '쥬얼 (소켓 없음)'
    return pob_code.SLOT_KO.get(slot, slot)

class _Text:
    def __init__(self, text):
        self.text = text


class _DollItem:
    """What the equipment picture needs: PoB-like text (English base, so the art is found for Korean copies)."""

    def __init__(self, item):
        rarity = (item.rarity or 'Normal').upper()
        head = [f'Rarity: {rarity}']
        if item.name and item.name != item.base:
            head.append(item.name)
        head.append(item.base or '?')
        self.text = '\n'.join(head + [m.text for m in item.mods])
        from ..items import sockets
        self.sockets = sockets.socketed(item)          # what is in each socket (rune name / '' / None)


class ItemPage(ttk.Frame):
    title = '아이템 평가'
    icon = 'item'

    def __init__(self, parent, state):
        super().__init__(parent, padding=10)
        self.state = state
        self.ev = None
        # layout (user ask 2026-12-19): "내 아이템 창" = the game's equipment window on the left; every item read
        # (F7) or pasted (one paste button = read the clipboard at once) goes into its slot, the picked slot is
        # drawn like the game's tooltip on the right, evaluation / comparison below
        top = ttk.Frame(self)                                   # plain row: the paste button hides while empty
        top.pack(fill='x')
        self.paste_btn = button(top, '📋 붙여넣기 (복사한 아이템 바로 넣기)', self.paste)
        self.paste_btn.pack(side='left', padx=(0, 12))
        self.top = top
        # one way in (user 01-02 "쉽게 하게 해줘"): this button starts registering, a big card says what to do
        self.reg_btn = tk.Button(top, text='＋ 내 장비 등록', command=self.start_register, bg=COLORS['gold'],
                                 fg='#141923', activebackground='#f0c869', disabledforeground='#141923', relief='flat',
                                 font=FONT_B, padx=12, pady=3, cursor='hand2')
        self.reg_btn.pack(side='left')
        self.gear_btn = button(top, '내 장비 ▸', self.toggle_gear)
        self.gear_btn.pack(side='left', padx=6)
        self.inp = TextBox(self, height=4, readonly=False)      # not shown: holds the text being looked at
        self.icons = Icons(self)
        # two columns that grow with the window (user 2026-12-19): equipment window left (cells scale with the
        # window, 340-720 px), tooltip + actions + result cards right, filling the rest
        mid = ttk.Frame(self)
        mid.pack(fill='both', expand=True, pady=(6, 0))
        left = ttk.Frame(mid)
        left.pack(side='left', anchor='n')
        self.doll_lab = ttk.Label(left, text='', foreground=COLORS['dim'])
        self.doll_lab.pack(anchor='w')
        self.doll = Paperdoll(left, on_pick=self._picked, on_remove=self._emptied, remove_text='{slot} 내 장비에서 빼기',
                              hover_tip=False, width=380, height=380)
        self.doll.pack(anchor='w', pady=(2, 0))
        self.jewels = JewelStrip(left, on_remove=self._jewel_removed)
        self.jewels.pack(anchor='w', fill='x', pady=(4, 0))
        self.window = _load_window()                            # slot -> copied text (registered gear only)
        self.recent = _load_recent()                            # evaluated items, newest first (never in a slot)
        self._from_window = None
        self._from_recent = False
        self._tidy()
        # evaluated-only items: their own strip under the equipment picture, never in a slot (home 2026-12-24)
        self.recent_box = tk.Frame(left, bg=COLORS['bg'])
        self.recent_box.pack(anchor='w', fill='x', pady=(8, 0))
        self._fill_doll()
        self._fill_recent()
        rc = ttk.Frame(mid)
        rc.pack(side='left', fill='both', expand=True, padx=(16, 0))
        self.rc = rc
        self.bind('<Configure>', self._resize, add='+')
        self.iview = ItemView(rc, self.icons)
        # one empty state (review 0e581fd): no big "아이템 없음" box, no second hint; one card with the action
        self.start = tk.Frame(rc, bg=COLORS['panel'], padx=28, pady=26, highlightthickness=1,
                              highlightbackground=COLORS['line'])
        tk.Label(self.start, text='평가할 아이템이 없어요', bg=COLORS['panel'], fg=COLORS['fg'],
                 font=(FONT_B[0], FONT_B[1] + 5, 'bold'), anchor='w').pack(fill='x')
        tk.Label(self.start, text='게임에서는 아이템에 마우스를 올리고 F7', bg=COLORS['panel'], fg=COLORS['dim'],
                 font=(FONT_B[0], FONT_B[1] + 1), anchor='w').pack(fill='x', pady=(4, 16))
        tk.Button(self.start, text='복사한 아이템 붙여넣기', command=self.paste, bg=COLORS['gold'], fg='#141923',
                  activebackground='#f0c869', relief='flat', font=FONT_B, padx=16, pady=6,
                  cursor='hand2').pack(anchor='w')
        self.start_msg = tk.Label(self.start, text='', bg=COLORS['panel'], fg=COLORS['warn'], anchor='w', justify='left',
                                  wraplength=px(420))
        self.start_msg.pack(fill='x', pady=(8, 0))
        # registering: one big card with the only thing to do, and the way out (applies to the build)
        self.reg_card = tk.Frame(rc, bg=COLORS['panel'], padx=28, pady=22, highlightthickness=2,
                                 highlightbackground=COLORS['gold'])
        tk.Label(self.reg_card, text='내 장비 등록 중', bg=COLORS['panel'], fg=COLORS['gold'],
                 font=(FONT_B[0], FONT_B[1] + 5, 'bold'), anchor='w').pack(fill='x')
        tk.Label(self.reg_card, text='게임에서 장비창(I)을 열고\n부위마다 마우스를 올리고 F7', bg=COLORS['panel'],
                 fg=COLORS['fg'], font=(FONT_B[0], FONT_B[1] + 4, 'bold'), anchor='w', justify='left'
                 ).pack(fill='x', pady=(8, 4))
        self.reg_count = tk.Label(self.reg_card, text='', bg=COLORS['panel'], fg=COLORS['dim'], anchor='w',
                                  justify='left', font=(FONT_B[0], FONT_B[1] + 1))
        self.reg_count.pack(fill='x', pady=(0, 14))
        rb = tk.Frame(self.reg_card, bg=COLORS['panel'])
        rb.pack(anchor='w')
        tk.Button(rb, text='✓ 다 했어요 · 빌드에 넣기', command=self.finish_register, bg=COLORS['gold'], fg='#141923',
                  activebackground='#f0c869', relief='flat', font=FONT_B, padx=16, pady=6,
                  cursor='hand2').pack(side='left')
        tk.Button(rb, text='그만', command=self.stop_register, bg=COLORS['panel'], fg=COLORS['dim'], relief='flat',
                  font=FONT_B, padx=12, pady=6, cursor='hand2').pack(side='left', padx=8)
        # what to do with the item: shown once an item has been read (UI review: result first, input tools later)
        row2 = FlowFrame(rc)
        self.after_row = row2
        self.row_anchor = ttk.Frame(rc, height=1)
        self.row_anchor.pack(fill='x')
        ttk.Label(row2, text='이 아이템으로:').pack(side='left')
        ttk.Label(row2, text='비교할 칸').pack(side='left', padx=(8, 2))
        self.slot = tk.StringVar()
        self.slot_box = ttk.Combobox(row2, textvariable=self.slot, width=22, state='readonly')
        self.slot_box.pack(side='left')
        button(row2, '제작 코치로', self.to_craft).pack(side='left')
        button(row2, '비슷한 매물 (거래소)', self.trade).pack(side='left', padx=6)
        button(row2, '시세 탭에서 가격 정리', lambda: state.app.show('시세', self.ev and self.ev.item)).pack(side='left')
        gr = ttk.LabelFrame(rc, text='내 장비', padding=6)
        self.gear_box = gr
        r1, r2 = ttk.Frame(gr), ttk.Frame(gr)           # two short rows: nothing cut off at 1280x800 (home 1.8.9)
        r1.pack(fill='x')
        r2.pack(fill='x', pady=(4, 0))
        self.registering = tk.BooleanVar(value=False)
        button(r1, '내 장비를 빌드에 적용', self.apply_gear).pack(side='left')
        button(r2, '내 장비 비우기', self.clear_gear).pack(side='left', padx=6)
        self.use_gear = tk.BooleanVar(value=state.settings.use_my_gear)
        ttk.Checkbutton(r2, text='내 장비 쓰기', variable=self.use_gear, command=self._use_gear_toggled).pack(side='left')
        self.gear_var = tk.StringVar(value='')
        ttk.Label(gr, textvariable=self.gear_var, foreground='#9a978f', wraplength=px(560),
                  justify='left').pack(fill='x', pady=(4, 0))
        self.round = set()
        self.out = ResultCards(rc)                             # cards, not one long text box (user 2026-12-19)
        self.out.pack(fill='both', expand=True, pady=6)
        self.out.clear()
        self._show_start(True)
        self.after(300, self._gear_summary)

    def toggle_gear(self, show=None):
        show = (not self.gear_box.winfo_manager()) if show is None else show
        if show and not self.gear_box.winfo_manager():
            self.gear_box.pack(fill='x', pady=(4, 0), before=self.out)
        elif not show and self.gear_box.winfo_manager():
            self.gear_box.pack_forget()
        self.gear_btn.configure(text='내 장비 ' + ('▾' if show else '▸'))

    def paste(self):
        """One press: read what was copied and put it in the inventory (no text box step)."""
        try:
            clip = self.clipboard_get()
        except tk.TclError:
            clip = ''
        if not any(k in clip for k in ('Item Class', '아이템 종류', 'Rarity', '아이템 희귀도')):
            msg = ('클립보드에 아이템이 없어요. 게임에서 아이템에 마우스를 올리고 Ctrl+C(옵션 등급까지는 Ctrl+Alt+C)로 '
                   '복사한 뒤 다시 눌러요.')
            if self.ev is None:
                self.start_msg.configure(text=msg)
            else:
                self.state.status(msg)
            return
        self.inp.set(clip)
        self.run()

    def receive(self, text):
        """F7 (and other pages) hand an item's text here: read it like a paste. Gone since 1.1.2 by mistake, so F7
        copied and priced the item but the tab stayed empty and no card came up (home 2026-12-22)."""
        self.ev = None
        self.inp.set(text)
        self.run()

    def _show_start(self, on):
        """Empty: the start card instead of the tooltip, and no paste button on top (it is in the card)."""
        if on:
            self.iview.pack_forget()
            if not self.registering.get():
                self.start.pack(fill='x', before=self.row_anchor)
            self.paste_btn.pack_forget()
        else:
            self.start.pack_forget()
            if not self.iview.winfo_manager():
                self.iview.pack(fill='x', before=self.row_anchor)
            if not self.paste_btn.winfo_manager():
                self.paste_btn.pack(side='left', padx=(0, 12), before=self.reg_btn)

    def _resize(self, e):
        if e.widget is not self:
            return
        size = int(max(340, min(720, e.height - 90, e.width * 0.42)))
        if abs(size - int(self.doll.cget('width'))) > 4:
            self.doll.configure(width=size, height=size)

    def reload_gear(self):
        """The item window / my gear came from the other PC: read them again."""
        self.window = _load_window()
        self._tidy()
        self._fill_doll()
        self._fill_recent()

    def _tidy(self):
        keep, rec, moved = tidy_window(self.window, self.recent)
        if moved:
            self.window, self.recent = keep, rec
            _save_window(self.window)
            _save_recent(self.recent)

    def _remember(self, text):
        self.recent = [text] + [t for t in self.recent if t != text]
        self.recent = self.recent[:RECENT_MAX]
        _save_recent(self.recent)
        self._fill_recent()

    def _fill_recent(self):
        box = getattr(self, 'recent_box', None)
        if box is None:
            return
        for w in box.winfo_children():
            w.destroy()
        if not self.recent:
            return
        head = tk.Frame(box, bg=COLORS['bg'])
        head.pack(fill='x')
        tk.Label(head, text='최근 평가 · 장착 안 됨', bg=COLORS['bg'], fg=COLORS['dim'],
                 font=(FONT_B[0], FONT_B[1] - 1)).pack(side='left')
        tk.Button(head, text='비우기', command=self.clear_recent, bg=COLORS['bg'], fg=COLORS['dim'], relief='flat',
                  bd=0, cursor='hand2', font=(FONT_B[0], FONT_B[1] - 2),
                  activebackground=COLORS['bg']).pack(side='right')
        from .paperdoll import RARITY_COL
        row = FlowFrame(box)
        row.pack(fill='x', pady=(2, 0))
        for text in self.recent:
            try:
                it = evaluate.read(text).item
            except Exception:                               # noqa: BLE001
                continue
            name = it.name or it.base or '?'
            if len(name) > 14:
                name = name[:13] + '…'
            col = RARITY_COL.get((it.rarity or 'Normal').upper(), RARITY_COL['NORMAL'])
            tk.Button(row, text=name, command=lambda t=text: self._open_recent(t), bg=COLORS['panel'], fg=col,
                      activebackground=COLORS['line'], activeforeground=col, relief='flat', bd=0, padx=8, pady=3,
                      cursor='hand2', highlightthickness=1, highlightbackground=COLORS['line'],
                      font=(FONT_B[0], FONT_B[1] - 1)).pack(side='left', padx=(0, 4), pady=2)

    def _open_recent(self, text):
        self._from_recent = True
        self.inp.set(text)
        self.run()

    def clear_recent(self):
        self.recent = []
        _save_recent(self.recent)
        self._fill_recent()

    def _doll_texts(self, g=None) -> dict:
        """What the picture shows: this character's registered gear (gear_store), the same gear "빌드에 적용" uses.
        It used to draw item_window.json, so 14 registered slots showed as empty when that file was empty (user 01-02)."""
        if g is None:
            try:
                g = gear_store.load()
            except Exception:                               # noqa: BLE001
                g = {}
        return {slot: v.get('text') for slot, v in g.items()
                if slot in _DOLL_SLOTS and isinstance(v, dict) and v.get('text')}

    def _fill_doll(self):
        try:
            g = gear_store.load()
        except Exception:                                   # noqa: BLE001
            g = {}
        items = {}
        for slot, text in self._doll_texts(g).items():
            try:
                it = evaluate.read(text).item
            except Exception:                               # noqa: BLE001 (a bad saved copy just stays empty)
                continue
            items[slot] = _DollItem(it)
        self.doll.owner = {slot: True for slot in items}
        self.doll.set(items)
        if hasattr(self, 'doll_lab'):
            self.doll_lab.configure(text=f'내 장비 {len(items)}칸 · 칸 누르면 보기' if items
                                    else '등록한 장비가 없어요 · 위 "＋ 내 장비 등록"')
        self._fill_jewels(g)
        self._reg_count()

    def _fill_jewels(self, g=None):
        from ..items import reader
        if g is None:
            try:
                g = gear_store.load()
            except Exception:                               # noqa: BLE001
                g = {}
        taken = set(getattr(self.state.build, 'nodes', []) or []) if self.state.build is not None else set()
        rows = []
        for slot, v in g.items():
            if not gear_store.is_jewel_slot(slot):
                continue
            try:
                text = reader.english_for_pob(reader.read(v['text']))
            except Exception:                               # noqa: BLE001
                continue
            m = gear_store.JEWEL.match(slot)
            rows.append((slot, _Text(text), bool(m and m.group(1) in taken)))
        if hasattr(self, 'jewels'):
            self.jewels.set(rows)

    def _jewel_removed(self, slot):
        gear_store.remove(slot)
        self._gear_summary()
        self._fill_jewels()

    def _picked(self, slot):
        """A slot clicked in the item window: show and evaluate what is in it (not stored again)."""
        text = self._doll_texts().get(slot) or self.window.get(slot)
        if not text:
            return
        self._from_window = slot
        self.inp.set(text)
        self.run()

    def _emptied(self, slot):
        """Right-click "빼기": the slot leaves my registered gear, after a yes (it is what the build uses)."""
        if not slot:
            return
        if slot in self._doll_texts():
            if not messagebox.askyesno('내 장비', f'{slot_ko(slot)}을(를) 내 장비에서 뺄까요?', parent=self):
                return
            gear_store.remove(slot)
            self._gear_summary()
        if slot in self.window:
            del self.window[slot]
            _save_window(self.window)
        self._fill_doll()

    def clear_window(self):
        if self.window and messagebox.askyesno('내 아이템 창', '아이템 창의 아이템을 모두 뺄까요?', parent=self):
            self.window = {}
            _save_window(self.window)
            self._fill_doll()

    def _store(self, text, ev):
        """Put a read item into its slot (rings / flasks / charms fill the next free one). Returns the slot."""
        slots = [s for s in ev.slots if s in _DOLL_SLOTS]
        if not slots:
            return None
        mine = self._doll_texts()
        for s in slots:
            if mine.get(s) == text or self.window.get(s) == text:
                return s                                # the same item copied again: its own slot
        # rings / flasks / charms: a slot not filled in THIS round first, empty ones before taken ones, so with
        # Ring 1 and 2 already registered, new C then D go to Ring 1 then Ring 2 (review dbe5903: D overwrote C)
        this_round = getattr(self, 'round', set())
        fresh = [s for s in slots if s not in this_round]
        free = [s for s in fresh if s not in mine and s not in self.window]
        slot = (free or fresh or slots)[0]
        self.window[slot] = text
        _save_window(self.window)
        self._fill_doll()
        return slot

    # ------------------------------------------------------------ my equipped gear
    def _reg_toggled(self):
        self.round = set()
        self._gear_summary()
        on = bool(self.registering.get())
        if on:
            self.start.pack_forget()
            self.reg_card.pack(fill='x', before=self.row_anchor)
            self.reg_btn.configure(text='등록 중…', state='disabled')
        else:
            self.reg_card.pack_forget()
            self.reg_btn.configure(text='＋ 내 장비 등록', state='normal')
            if self.ev is None:
                self._show_start(True)
        self._reg_count()

    def _reg_count(self):
        lab = getattr(self, 'reg_count', None)
        if lab is None:
            return
        n_all = len(self._doll_texts())
        new = len([s for s in self.round if s in _DOLL_SLOTS])
        lab.configure(text=(f'이번에 {new}칸 등록 · 내 장비 모두 {n_all}칸' if new else f'지금 내 장비 {n_all}칸')
                      + '\n반지·플라스크·부적은 하나씩 차례로 들어가요.')

    def start_register(self):
        self.registering.set(True)
        self._reg_toggled()
        self.state.status('등록 중: 게임에서 장비 부위마다 마우스를 올리고 F7')

    def stop_register(self):
        self.registering.set(False)
        self._reg_toggled()

    def finish_register(self):
        """Done: registering off, and the gear goes into the build (the old 4th step, now part of finishing)."""
        self.stop_register()
        if gear_store.load():
            self.apply_gear()

    def jewel_sockets(self):
        """(socket node ids the build has taken, in tree order; {node id: name of the build's jewel there})."""
        b = self.state.build
        if b is None:
            return [], {}
        names = {}
        for nid, ei in (getattr(b, 'jewels', None) or {}).items():
            from .paperdoll import item_name
            lines = [ln.strip() for ln in (ei.text or '').splitlines() if ln.strip() and not ln.startswith('Rarity')]
            names[str(nid)] = lines[0] if lines else ''
        socks = []
        try:
            t = self.state.get_tree()
            socks = [n for n in b.nodes if n in t.nodes and t.nodes[n].socket]
        except Exception:                                   # noqa: BLE001 (no tree data: the build's own jewels only)
            socks = []
        for nid in names:
            if nid not in socks:
                socks.append(nid)
        socks.sort(key=lambda n: (n not in names, int(n) if n.isdigit() else 0))   # the build's jewel spots first
        return socks, names

    def _gear_summary(self):
        g = gear_store.load()
        try:
            from .. import my_gems
            n_gems = len(my_gems.load())
        except Exception:                                   # noqa: BLE001
            n_gems = 0
        tail = f' · 내 젬 {n_gems}개' if n_gems else ''
        if not g:
            self.gear_var.set('등록된 장비 없음' + tail)
            return
        names = [slot_ko(s) for s in g]
        self.gear_var.set(f'등록된 장비 {len(g)}칸: ' + ', '.join(names) + tail)

    def register(self, text, slot=None):
        """Save the copied item as the one I wear in its slot (the item-window slot it went to, if given).
        Returns (slot, count) or None."""
        if getattr(self.ev, 'jewel', False):
            sockets, names = self.jewel_sockets()
            slot = gear_store.jewel_slot(sockets, text, self.round, names)
        elif slot not in (self.ev.slots or []):
            slot = gear_store.pick_slot(self.ev.slots, self.round)
        if not slot:
            return None
        self.round.add(slot)
        it = self.ev.item
        g = gear_store.put(slot, text, it.name or it.base or '')
        self._gear_summary()
        self._fill_doll()
        b = self.out.card('saved', '내 장비 등록', COLORS['good'])
        self.out.line(b, f'내 장비로 저장: {slot_ko(slot)} ← {it.name or it.base}', 'good')
        if gear_store.JEWEL_LOOSE.match(slot):
            self.out.line(b, '빌드 트리에 빈 쥬얼 소켓이 없어서 소켓 없이 저장했어요 (계산엔 아직 안 들어가요). '
                             '트리에 쥬얼 소켓을 찍은 빌드를 불러오면 다시 등록해 주세요.', 'warn')
        self.last_registered = (slot, len(g))
        self._reg_count()
        return self.last_registered

    def register_window(self):
        """Everything in the item window becomes my gear, after a yes (the window can hold items I don't wear)."""
        if not self.window:
            messagebox.showinfo('내 장비', '아이템 창이 비어 있어요. 게임에서 부위마다 F7을 눌러 주세요.', parent=self)
            return
        rows = []
        for slot, text in self.window.items():
            try:
                it = evaluate.read(text).item
                rows.append((slot, text, it.name or it.base or ''))
            except Exception:                               # noqa: BLE001
                continue
        lines = '\n'.join(f'· {pob_code.SLOT_KO.get(s, s)}: {n}' for s, _t, n in rows)
        if not rows or not messagebox.askyesno(
                '내 장비', f'아이템 창의 {len(rows)}칸을 지금 끼고 있는 내 장비로 저장할까요?\n'
                '(안 끼는 템이 섞여 있으면 "아니요" 누르고 그 칸을 오른쪽 클릭으로 비운 뒤 다시)\n\n' + lines,
                parent=self):
            return
        for slot, text, name in rows:
            gear_store.put(slot, text, name)
        self._gear_summary()
        self._fill_doll()
        self.state.status(f'내 장비 {len(rows)}칸 저장. "내 장비를 빌드에 적용"을 누르면 계산에 들어가요.')
        if messagebox.askyesno('내 장비', f'{len(rows)}칸 저장했어요. 바로 빌드에 적용할까요?', parent=self):
            self.apply_gear()

    def apply_gear(self):
        g = gear_store.load()
        if not g:
            if self.window:
                if messagebox.askyesno('내 장비', '등록된 장비가 없어요. 아이템 창에 있는 템을 내 장비로 저장할까요?',
                                       parent=self):
                    self.register_window()
                return
            messagebox.showinfo('내 장비', '등록된 장비가 없어요. "등록 모드"를 켜고 게임에서 부위마다 F7을 눌러 주세요.',
                                parent=self)
            return
        if not self.state.build_xml:
            messagebox.showinfo('내 장비', '빌드 탭에서 빌드를 먼저 불러와 주세요.', parent=self)
            return
        self.state.settings.use_my_gear = True
        self.state.settings.save()
        # re-apply the current stage so my gear goes in (set_build adds it from now on, every launch and stage)
        self.use_gear.set(True)
        page = self.state.app.pages.get('빌드') if self.state.app else None
        _x, put, bad = gear_store.apply(self.state.build_xml)
        if page is not None and (page.game_builds or page.stage_rows):
            page.pick_stage()
        else:
            self.state.set_build(self.state.build_xml, pob_code.summary(self.state.build_xml))
        bad = [pob_code.SLOT_KO.get(b, b) for b in bad]
        if page is not None:
            page.show_summary()
            page.calc(quiet=True)
        msg = (f'내 장비 {len(put)}칸을 빌드에 넣었어요. PoB2 계산도 다시 하고 있어요.\n'
               '앞으로 앱을 켤 때나 단계를 바꿀 때도 내 장비로 자동 계산해요 ("내 장비 쓰기" 끄면 가이드 장비로).')
        if bad:
            msg += '\n읽지 못한 칸: ' + ', '.join(bad)
        part = gear_store.partial(put)
        if part:
            msg += ('\n번역 못 한 옵션이 있는 칸: ' + ', '.join(f'{slot_ko(k)} {n}줄' for k, n in part.items())
                    + '\n그 줄은 계산에서 빠져서, DPS·생존 같은 숫자는 참고값이에요 (장비 카드의 주황 줄).')
        messagebox.showinfo('내 장비', msg, parent=self)

    def _use_gear_toggled(self):
        self.state.settings.use_my_gear = bool(self.use_gear.get())
        self.state.settings.save()
        page = self.state.app.pages.get('빌드') if self.state.app else None
        if page is not None:
            if page.game_builds or page.stage_rows:
                page.pick_stage()
            elif page.base_xml:
                page.load(quiet=True, save=False)
            page.calc(quiet=True)

    def clear_gear(self):
        if messagebox.askyesno('내 장비', '등록한 장비를 모두 지울까요?', parent=self):
            gear_store.clear()
            self.round = set()
            self._gear_summary()
            self._fill_doll()

    def run(self):
        text = self.inp.get()
        if not text:
            return
        try:
            self.ev = evaluate.read(text)
        except Exception as exc:
            messagebox.showwarning('아이템', f'아이템을 읽지 못했어요: {exc}', parent=self)
            return
        ev = self.ev
        from_window = self._from_window
        from_recent = self._from_recent
        self._from_window, self._from_recent = None, False
        registering = self.registering.get() and not from_window and not from_recent and bool(ev.slots or ev.jewel)
        # only an item registered as mine goes into a slot; evaluating alone never fills one (home 2026-12-24)
        slot_in = from_window or (self._store(text, ev) if registering and ev.slots else None)
        if not from_window and not registering:
            self._remember(text)
        self.last_gem = None
        if self.registering.get() and not from_window and not from_recent and ev.item.rarity == 'Gem':
            self._register_gem(text)                 # my own gems, apart from the build's (2.7.7)
        if registering:
            # a NEW copy (F7 or paste) while registering = the item I wear there. Clicking a slot of the item window
            # only shows it. This call went missing in 1.1.2, so nothing was ever saved (home 1.8.9).
            self.register(text, slot_in)
        if slot_in:
            self.doll.sel = slot_in
            self.doll.draw()
        try:
            from ..craft import moddb
            b = moddb.base(ev.item.base) if ev.item.base else None
        except Exception:                                   # noqa: BLE001
            b = None
        self.iview.set(ev.item, b)
        self._show_start(False)
        if not self.after_row.winfo_manager():
            self.after_row.pack(fill='x', pady=4, after=self.row_anchor)
        slots = ev.slots
        names = [pob_code.SLOT_KO.get(s, s) for s in slots]       # Korean only (home 1.8.9: '[Wea' was cut off)
        self._slot_keys = list(slots)
        self.slot_box['values'] = [n if names.count(n) == 1 else f'{n} {names[:i + 1].count(n)}'
                                   for i, n in enumerate(names)]
        if slots:
            self.slot_box.current(slots.index(slot_in) if slot_in in slots else 0)
        else:
            self.slot.set('')
        self._show_cards(ev, slot_in)

    def _register_gem(self, text):
        from .. import my_gems
        try:
            info = my_gems.put(text)
        except my_gems.NotAGem as exc:
            self.last_gem = {'error': str(exc)}
            self.state.status(f'젬 등록 못 함: {exc}')
            return
        self.last_gem = info
        self._gear_summary()
        lv = f'레벨 {info["level"]}' if info['level'] is not None else '레벨 확인 필요'
        q = f' · 품질 {info["quality"]}%' if info['quality'] else ''
        self.state.status(f'내 젬 저장: {info["name"]} ({lv}{q}) · 내 빌드 탭 "목표 vs 내 것"에서 비교')

    def _show_cards(self, ev, slot_in):
        o = self.out
        o.clear()
        lg = getattr(self, 'last_gem', None)
        if lg:
            b = o.card('saved', '내 젬 등록', COLORS['good'] if 'error' not in lg else COLORS['warn'])
            if 'error' in lg:
                o.line(b, f'젬으로 저장하지 못했어요: {lg["error"]}', 'warn')
            else:
                lv = f'레벨 {lg["level"]}' if lg['level'] is not None else '레벨 확인 필요 (복사본에 레벨 줄이 없어요)'
                o.line(b, f'내 젬으로 저장: {lg["name"]} · {lv}' + (f' · 품질 {lg["quality"]}%' if lg['quality'] else ''),
                       'good')
                o.line(b, '빌드의 젬과 따로 보관해요. 내 빌드 탭 "목표 vs 내 것"에서 빌드 젬과 비교해요.', 'dim')
        it = ev.item
        verdict_style = (ev.value or {}).get('style') or 'gold'
        accent = {'good': COLORS['good'], 'bad': COLORS['bad'], 'warn': COLORS['warn']}.get(verdict_style, COLORS['gold'])
        b = o.card('verdict', '결론', accent)
        o.line(b, ev.verdict, 'bold', big=True)
        if ev.craft_note:                  # the sale verdict is the 판매 line of the card below (no repeat)
            o.line(b, ev.craft_note, 'dim')
        if getattr(ev, 'jewel', False):
            o.line(b, '쥬얼: "내 장비 등록"을 켜고 복사하면 빌드 트리의 쥬얼 소켓에 넣어 계산해요 (아래 💎 줄).', 'dim')
        elif not ev.slots:
            o.line(b, '장비 칸에 끼는 아이템이 아니에요 (평가만 해요).', 'dim')
        self._uses_card(ev, None, bool(ev.slots))
        if it.flags:
            o.line(b, '상태: ' + ', '.join(sorted(it.flags)), 'warn')
        c = o.card('compare', '지금 장비와 비교 (PoB2)', '#5a6478')
        if self.state.build_xml:
            o.line(c, '비교할 칸을 확인하고 눌러요.', 'dim')
            button(o.buttons(c), '장착 비교 (PoB2)', self.compare).pack(side='left')
        else:
            o.line(c, '빌드 탭에서 빌드를 불러오면 DPS·생존력 변화를 막대로 보여줘요.', 'dim')
        if ev.value:
            from ..market import value_mods
            v = o.card('value', '이 부위에서 값나가는 옵션 · 시세 아님 · 상위 1 = 최고 단계', COLORS['blue'])
            for text, style in value_mods.short_rows(ev.value, limit=8):
                o.line(v, text, style)
        if ev.unknown:
            u = o.card('unread', f'읽지 못한 줄 {len(ev.unknown)}개 · 계산에서 빠짐', COLORS['warn'])
            for x in ev.unknown[:12]:
                o.line(u, x, 'dim')

    def _slot_key(self):
        i = self.slot_box.current()
        keys = getattr(self, '_slot_keys', [])
        return keys[i] if 0 <= i < len(keys) else ''

    def compare(self, quiet=False):
        """quiet = started by a game hotkey: no message boxes, and the in-game card always gets an answer."""
        def stop(msg):
            if quiet:
                if self.state.app and hasattr(self.state.app, 'card_compare'):
                    self.state.app.card_compare(None)
            else:
                messagebox.showinfo('비교', msg, parent=self)
        if not self.ev:
            self.run()
        if not self.ev:
            return stop('아이템을 읽지 못했어요.')
        if not self.state.build_xml:
            return stop('먼저 빌드 탭에서 빌드를 불러오세요.')
        slot = self._slot_key()
        if not slot:
            return stop('이 아이템을 낄 칸을 알 수 없어요.')
        try:
            eng = self.state.engine()
        except Exception as exc:
            if quiet:
                self._compare_fail(str(exc))
                return
            raise
        item, xml = self.ev.item, self.state.build_xml
        req = object()
        self._compare_req = req

        def current():
            # review 10d9919: a slow answer for item A must not land on item B's card, or after a build/slot change
            return (getattr(self, '_compare_req', None) is req and self.ev is not None and self.ev.item is item
                    and self.state.build_xml is xml and self._slot_key() == slot)

        def finish(fn, arg, word):
            if current():                       # a stale answer leaves the newer request's "비교 중" alone too
                self.state.status(word)
                fn(arg)

        self.state.status('PoB2로 비교 중...')
        g = gear_store.load() if getattr(getattr(self.state, 'settings', None), 'use_my_gear', False) else {}
        mine_reg = g.get(slot) or None

        def work():
            r = evaluate.compare(eng, xml, item, slot)
            # "my gear" only when the item the build actually holds in that slot IS the registered one (review
            # 551a463): registered but not applied / failed to apply / removed -> the build's item, said so
            return dict(r, mine=evaluate.holds_registered(r, mine_reg), registered=bool(mine_reg))
        run_bg(self, work, lambda res: finish(self._compared, res, '완료'),
               lambda m: finish(self._compare_fail, m, '오류'))

    def _compare_fail(self, msg):
        if self.state.app and hasattr(self.state.app, 'card_compare'):
            self.state.app.card_compare(None)
        c = self.out.card('compare', '지금 장비와 비교 (PoB2)', COLORS['bad'])
        self.out.line(c, 'PoB2 비교 실패: ' + msg, 'bad')

    def _uses_card(self, ev, swap, slot_in=None):
        """장착 / 제작 / 판매 each on its own line (issue #1); 장착 fills in after the PoB2 compare."""
        if slot_in is None:
            slot_in = bool(ev.slots)
        o = self.out
        has_build = bool(self.state.build_xml)
        uses = evaluate.three_uses(ev, swap, has_build=has_build, slot_ok=bool(slot_in))
        d = evaluate.decide(uses, swap, has_build=has_build, slot_ok=bool(slot_in))
        accent = {'good': COLORS['good'], 'warn': COLORS['warn'], 'gold': COLORS['gold']}.get(d['style'], '#5a6478')
        u = o.card('uses', '낄지 · 팔지 · 버릴지', accent)
        o.line(u, f'{d["icon"]} {d["label"]}: {d["text"]}', d['style'] if d['style'] != 'dim' else 'bold', big=True)
        for label, text, style in uses:
            o.line(u, f'{label}: {text}', style)

    def _compared(self, res):
        o = self.out
        unread = len(self.ev.unknown) if self.ev else 0
        v = evaluate.swap_verdict(res, unread)
        if self.ev:
            self._uses_card(self.ev, v)
        verdict, style = v['text'], v['style']
        accent = {'good': COLORS['good'], 'bad': COLORS['bad'], 'warn': COLORS['warn']}.get(style, '#5a6478')
        who = '지금 장비' if res.get('mine', True) else ('빌드에 들어 있는 장비' if res.get('registered') else '참고 빌드 장비')
        c = o.card('compare', f'{who}와 비교 (PoB2) · {res["slot_ko"]} · {who}: {res["current_name"]}', accent)
        if verdict:
            o.line(c, verdict, style if style != 'dim' else 'bold', big=True)
        src = self.state.input_summary()
        if src:
            o.line(c, src, 'blue')
        if unread:
            o.line(c, f'※ 못 읽은 줄 {unread}개가 계산에서 빠져서 아래 %는 참고값이에요.', 'warn')
        for r in res['rows']:
            d = r['diff'] or 0
            if r['key'].endswith('Resist') and d == 0:
                continue
            o.bar(c, r['name'], fmt(r['before']), fmt(r['after']), r['pct'])
        req = res.get('requirement') or {}
        if req.get('requirement'):
            names = {'Level': '레벨', 'Str': '힘', 'Dex': '민첩', 'Int': '지능'}
            o.line(c, f'※ 착용 조건 부족: {names.get(req["requirement"], req["requirement"])} {fmt(req.get("required"))} 필요 '
                      f'(지금 {fmt(req.get("available"))}). 계산은 조건을 채웠다고 보고 했어요.', 'warn')
        if res.get('old_tree'):
            o.line(c, f'※ 빌드가 예전 트리({res["old_tree"].replace("_", ".")})라 1.0 게임과 숫자가 조금 다를 수 있어요.', 'dim')
        for w in res.get('slot_warnings') or []:
            o.line(c, '※ 지금 장비의 계산 엔진이 모르는 옵션: ' + str(w), 'warn')
        for w in res.get('baseline_warnings') or []:
            o.line(c, '※ 다른 칸 장비의 계산 엔진이 모르는 옵션: ' + str(w), 'warn')
        if self.state.app and hasattr(self.state.app, 'card_compare'):
            self.state.app.card_compare(res)

    def to_craft(self):
        if self.inp.get():
            self.state.app.show('제작 코치', self.inp.get())

    def trade(self):
        if not self.ev:
            self.run()
        if self.ev and self.ev.item.base:
            s = self.state.settings
            webbrowser.open(evaluate.trade_link(self.ev.item, s.league, korean=s.korean_trade))
