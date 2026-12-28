"""제작 시뮬레이션 창: 게임 아이템 없이 베이스와 아이템 레벨을 골라 가상으로 오브·에센스를 써 보는 연습장.

쓸 때마다 결과를 제작 코치 화면에 그대로 넘겨서 (게임에서 복사한 것처럼) 코치의 "지금 할 일"이 바로 바뀌어요.
옵션은 코치와 같은 후보·가중치(poe2db 값, 없으면 "추정")로 굴려요. 게임은 전혀 읽지 않아요.
"""
from __future__ import annotations

import random
import re
import tkinter as tk
from tkinter import ttk

from .. import datastore
from ..craft import coach, moddb, sim
from .common import px, TextBox, button, FONT, FONT_B, COLORS, FlowFrame

RARITY_KO = {'Normal': '일반', 'Magic': '마법', 'Rare': '희귀'}
RARITY_TAG = {'Normal': 'dim', 'Magic': 'blue', 'Rare': 'gold'}


def omen_ko(key: str) -> str:
    from ..craft import coach
    try:
        return coach._omen(key)['ko']
    except Exception:
        return key


def base_label(name: str) -> str:
    b = moddb.base(name)
    ko = datastore.ko_name(name)
    head = ko or name                                   # Korean only (English stays searchable)
    if not b:
        return head
    imp = implicit_ko(b)
    return f'{head}  (레벨 {b.level})' + (f'  ·  기본: {imp}' if imp else '')


def implicit_ko(b) -> str:
    """The base's own (implicit) line in Korean, e.g. quivers' attack crit chance."""
    if not b or not b.implicit:
        return ''
    return moddb.ko_implicit(b)


class SimWindow:
    """One window per craft page. `page` is the CraftPage (receive(text), last_short)."""

    def __init__(self, page, rng=None, parent=None):
        self.page = page
        self.rng = rng or random.Random()
        self.item = None
        self.undo = []
        self.essences = []
        self.all_bases = sim.bases_for_sim()
        self._labels = {}

        if parent is not None:                    # inside the craft page (the work bench shows the item)
            self.win = win = ttk.Frame(parent)
            win.pack(fill='both', expand=True)
            self.embedded = True
        else:
            self.win = win = tk.Toplevel(page)
            win.title('🧪 제작 시뮬레이션')
            win.configure(bg=COLORS['bg'])
            win.geometry('560x680')
            win.transient(page.winfo_toplevel())
            self.embedded = False
        from .game_icons import Icons
        self.icons = Icons(win)
        if self.embedded:
            # the tab scrolls: the base picker + currencies are taller than a short window (user screenshot)
            from .common import fit_scroll, scroll_wheel
            cv = tk.Canvas(win, highlightthickness=0, bg=COLORS['bg'])
            sb = ttk.Scrollbar(win, orient='vertical', command=cv.yview)
            cv.configure(yscrollcommand=sb.set)
            sb.pack(side='right', fill='y')
            cv.pack(side='left', fill='both', expand=True)
            f = ttk.Frame(cv, padding=4)
            wid = cv.create_window(0, 0, window=f, anchor='nw')
            f.bind('<Configure>', lambda _e: fit_scroll(cv))
            cv.bind('<Configure>', lambda e: (cv.itemconfigure(wid, width=e.width), fit_scroll(cv)))
            over = {'on': False}
            win.bind('<Enter>', lambda _e: over.update(on=True))
            win.bind('<Leave>', lambda _e: over.update(on=False))
            for ev in ('<MouseWheel>', '<Button-4>', '<Button-5>'):
                win.bind_all(ev, lambda e: over['on'] and scroll_wheel(cv, e), add='+')
            self.scroll_cv = cv
        else:
            f = ttk.Frame(win, padding=8)
            f.pack(fill='both', expand=True)

        ph = ttk.Frame(f)
        ph.pack(fill='x')
        ttk.Label(ph, text='① 베이스와 아이템 레벨 고르기', font=FONT_B).pack(side='left')
        self.pick_fold = tk.Label(ph, text='', bg=COLORS['bg'], fg=COLORS['blue'], font=FONT, cursor='hand2')
        self.pick_fold.pack(side='left', padx=10)
        self.pick_fold.bind('<Button-1>', lambda _e: self._fold_picker(not self.pick_box.winfo_manager()))
        self.pick_box = pb = ttk.Frame(f)
        pb.pack(fill='x')
        sr = ttk.Frame(pb)
        sr.pack(fill='x', pady=2)
        ttk.Label(sr, text='검색:').pack(side='left')
        self.q = tk.StringVar()
        self.q.trace_add('write', lambda *_: self.fill_bases())
        ttk.Entry(sr, textvariable=self.q, width=22).pack(side='left', padx=4)
        ttk.Label(sr, text='아이템 레벨:').pack(side='left', padx=(8, 2))
        self.ilvl = tk.IntVar(value=82)
        ttk.Spinbox(sr, from_=1, to=86, textvariable=self.ilvl, width=4).pack(side='left')
        from .base_picker import BasePicker
        self._picked = None
        self.picker = BasePicker(pb, self.icons, self.all_bases, self._picker_pick)
        self.picker.pack(fill='x')
        lb_box = ttk.Frame(f)                     # old list, kept unpacked (the 3-row picker replaced it)
        self.lb = tk.Listbox(lb_box, height=6, bg=COLORS['input'], fg=COLORS['fg'], selectbackground=COLORS['button_hi'],
                             highlightthickness=0, relief='flat', activestyle='none', exportselection=False)
        sb = ttk.Scrollbar(lb_box, orient='vertical', command=self.lb.yview)
        self.lb.configure(yscrollcommand=sb.set)
        self.lb.pack(side='left', fill='x', expand=True)
        self.lb.bind('<Double-1>', lambda _e: self.new_item())
        self.lb.bind('<<ListboxSelect>>', lambda _e: self.preview())
        button(pb, '가상 아이템 만들기 (흰 아이템)', self.new_item).pack(fill='x', pady=4)

        ttk.Label(f, text='② 오브·에센스 쓰기', font=FONT_B).pack(anchor='w', pady=(6, 0))
        cr = FlowFrame(f)
        cr.pack(fill='x', pady=2)
        self.cur_buttons = []
        for key in sim.ORDER + sim.EXTRA:
            b = button(cr, sim.currency_ko(key), lambda k=key: self.act(k))
            try:
                en = coach.rules()['currencies'].get(key, {}).get('en')
            except Exception:                         # noqa: BLE001
                en = None
            img = self.icons.currency(en, 22) if en else None
            if img is not None:
                b.configure(image=img, compound='left')
            b.pack(side='left', padx=1)
            self.cur_buttons.append(b)
        er = ttk.Frame(f)
        er.pack(fill='x', pady=2)
        ttk.Label(er, text='에센스:').pack(side='left')
        self.ess = ttk.Combobox(er, width=40, state='readonly')
        self.ess.pack(side='left', padx=4)
        button(er, '사용', lambda: self.act('essence')).pack(side='left')
        orow = FlowFrame(f)
        orow.pack(fill='x', pady=2)
        ttk.Label(orow, text='징조 켜기:').pack(side='left')
        self.omen_vars = {}
        for k in sim.OMENS:
            v = tk.BooleanVar(value=False)
            try:
                en = coach._omen(k).get('en')
            except KeyError:
                en = None
            img = self.icons.currency(en, 22) if en else None
            ttk.Checkbutton(orow, text=omen_ko(k), variable=v, image=img or '', compound='left').pack(side='left', padx=1)
            self.omen_vars[k] = v
        ur = ttk.Frame(f)
        ur.pack(fill='x', pady=2)
        self.follow = button(ur, '▶ 코치 추천대로 쓰기', self.follow_coach)
        self.follow.pack(side='left')
        button(ur, '↶ 되돌리기', self.back).pack(side='left', padx=4)
        button(ur, '처음부터', self.new_item).pack(side='left')

        self.coach = ttk.Label(f, text='', foreground=COLORS['gold'], wraplength=px(520), justify='left')
        self.coach.pack(anchor='w', fill='x', pady=(6, 2))
        ttk.Label(f, text='쓴 것 · 기록' if self.embedded else '③ 지금 아이템', font=FONT_B).pack(anchor='w', pady=(4, 0))
        self.box = TextBox(f, height=8 if self.embedded else 14)
        self.box.pack(fill='both', expand=True)
        ttk.Label(f, text='연습용이에요. 옵션 확률은 코치와 같은 값(poe2db, 없으면 추정)으로 굴려요. '
                          '훼손·분열·제련의 징표는 아직 시뮬레이션하지 않아요. 원하는 옵션은 제작 코치 화면 왼쪽에서 고르세요.',
                  foreground=COLORS['dim'], wraplength=px(520), justify='left').pack(anchor='w', pady=(4, 0))
        self.fill_bases()
        self.show()

    # ------------------------------------------------------------ bases
    def _fold_picker(self, show):
        """After a virtual item is made the picker folds so the orbs are in view; '베이스 바꾸기' opens it."""
        if show:
            self.pick_box.pack(fill='x', after=self.pick_fold.master)
            self.pick_fold.configure(text='▾ 접기' if self.item is not None else '')
        else:
            self.pick_box.pack_forget()
            self.pick_fold.configure(text='▸ 베이스 바꾸기')

    def _picker_pick(self, name):
        self._picked = name
        self.preview()

    def fill_bases(self):
        q = self.q.get().strip().casefold()
        if getattr(self, 'picker', None) is not None:
            self.picker.search(self.q.get())
        names = []
        for n in self.all_bases:
            if q:
                ko = datastore.ko_name(n) or ''
                b = moddb.base(n)
                if q not in n.casefold() and q not in ko.casefold() and q not in (b.type.casefold() if b else ''):
                    continue
            names.append(n)
            if len(names) >= 300:
                break
        self.shown_bases = names
        self.lb.delete(0, 'end')
        for n in names:
            self.lb.insert('end', base_label(n))
        if names:
            self.lb.selection_set(0)

    def preview(self):
        """Picking a base shows it on the work bench at once (picture, name, implicit), before any item exists."""
        if self.item is not None:
            return
        base = self.picked_base()
        if base and hasattr(self.page, 'preview_base'):
            try:
                lvl = max(1, min(86, int(self.ilvl.get())))
            except (tk.TclError, ValueError):
                lvl = 82
            self.page.preview_base(base, lvl)

    def picked_base(self):
        if self._picked:
            return self._picked
        sel = self.lb.curselection()
        if sel:
            return self.shown_bases[sel[0]]
        if self.item:
            return self.item.base
        return None

    def new_item(self, base=None):
        base = base or self.picked_base()
        if not base:
            self.coach.configure(text='먼저 위 목록에서 베이스를 골라 주세요.', foreground=COLORS['warn'])
            return
        try:
            lvl = max(1, min(86, int(self.ilvl.get())))
        except (tk.TclError, ValueError):
            lvl = 82
        self.item = sim.SimItem(base, lvl)
        self.undo = []
        self.page.last_result = None
        self._picked = base
        if self.picker.base != base:
            self.picker.select(base)
        self._fold_picker(False)
        b = moddb.base(base)
        self.essences = sorted(moddb.essences_for(b), key=lambda em: (em[0].get('level') or 0)) if b else []
        self.ess['values'] = [f'{sim.essence_ko(e)} → {moddb.ko_mod_text(m)}' for e, m in self.essences]
        if self.essences:
            self.ess.current(0)
        else:
            self.ess.set('')
        self.push()

    def load(self, item):
        """Start practising on a copy of a real item (sim.from_copy)."""
        self.item = item
        self.undo = []
        self.page.last_result = None
        self._picked = item.base
        try:
            self.ilvl.set(str(item.ilvl))
        except (tk.TclError, AttributeError):
            pass
        if self.picker.base != item.base:
            self.picker.select(item.base)
        self._fold_picker(False)
        b = moddb.base(item.base)
        self.essences = sorted(moddb.essences_for(b), key=lambda em: (em[0].get('level') or 0)) if b else []
        self.ess['values'] = [f'{sim.essence_ko(e)} → {moddb.ko_mod_text(m)}' for e, m in self.essences]
        if self.essences:
            self.ess.current(0)
        else:
            self.ess.set('')
        self.push()

    # ------------------------------------------------------------ actions
    def _snapshot(self):
        it = self.item
        return sim.SimItem(it.base, it.ilvl, it.rarity, list(it.mods), list(it.log), dict(it.used), it.crafted_cap)

    def act(self, what, essence=None, omens=None):
        if not self.item:
            self.coach.configure(text='먼저 "가상 아이템 만들기"를 눌러 주세요.', foreground=COLORS['warn'])
            return False
        if what == 'essence' and essence is None:
            i = self.ess.current()
            essence = self.essences[i] if 0 <= i < len(self.essences) else None
        if omens is None:
            omens = [k for k, v in self.omen_vars.items() if v.get()]
        before = self._snapshot()
        want = set(getattr(self.page, 'chosen', {}) or {})
        had = {(r.mod.group, r.side) for r in self.item.mods} & want
        try:
            line = sim.use(self.item, what, self.rng, essence, omens, want=tuple(want))
        except sim.SimError as exc:
            self.item = before
            self.coach.configure(text='못 써요: ' + str(exc), foreground=COLORS['bad'])
            return False
        for k in omens:                       # an omen is spent by the currency it changes
            if sim.OMENS.get(k, ('',))[0] == sim.family(what) and k in self.omen_vars:
                self.omen_vars[k].set(False)
        self.undo.append(before)
        now = {(r.mod.group, r.side) for r in self.item.mods} & want
        # what this use did, for the card: a new wanted mod = 성공, a wanted one lost = 손해, else 목표 아님
        self.page.last_result = {'line': line, 'gained': len(now - had), 'lost': len(had - now),
                                 'what': sim.currency_ko(what) if what != 'essence' else '에센스'} if want else None
        self.push()
        return True

    def back(self):
        if self.undo:
            self.item = self.undo.pop()
            self.push()

    def follow_coach(self):
        """Use what the coach suggests now, when it is one currency or essence the simulator knows."""
        # only advice made for this practice item; never the real item's advice (review 59c0ac0)
        a = (getattr(self.page, 'last_short', None) if getattr(self.page, 'last_kind', None) == 'sim' else None) or {}
        return self.follow_uses(a.get('uses') or [])

    def follow_uses(self, uses):
        """Use one coach way (its currency / essence / bone with its omens switched on) on the practice item."""
        uses = list(uses or [])
        if not self.item or not uses:
            self.coach.configure(text='코치 추천이 없어요. 제작 코치 화면에서 원하는 옵션을 먼저 골라 주세요.',
                                 foreground=COLORS['warn'])
            return False
        steps = self.map_uses(uses)
        if steps is None:
            self.coach.configure(text='이 추천(' + ', '.join(uses) + ')은 시뮬레이션에 없는 재료가 섞여 있어서 '
                                 '직접 골라 써 주세요.', foreground=COLORS['warn'])
            return False
        for args, omens in steps:              # e.g. 좌측 소멸 + 소멸, then 좌측 찬미 + 엑잘티드: one after the other
            if not self.act(*args, omens=omens):
                return False
        return True

    def map_uses(self, uses):
        """Coach names -> [(act args, omen keys), ...] in order (an omen goes with the next orb after it),
        or None when something isn't in the practice bench."""
        cur = {sim.currency_ko(k): k for k in tuple(sim.ORDER) + sim.EXTRA + tuple(sim.tiered_keys())}
        for u in uses:                            # abyssal bones: '보존된 턱뼈' -> bone_preserved
            for grade, ko in sim.BONE_KO.items():
                if u.startswith(ko + ' ') and u.endswith(('뼈', '두개골')):
                    cur[u] = 'bone_' + grade
        uses = [u for u in uses if u != '영혼의 우물']   # the reveal is part of the practice bone step
        fm = [u for u in uses if '제련의 징표' in u]
        if fm:                                    # '상위 제련의 징표(금빛 골드) × 2' + '바릭 재련' -> forgemark_1:2
            if len(fm) != 1 or any(u not in fm and u != '바릭 재련' for u in uses):
                return None
            grades = [g['ko'] for g in (coach.rules().get('forgemark') or {}).get('grades') or []]
            gi = next((i for i, g in enumerate(grades) if fm[0].startswith(g + ' ')), None)
            n = re.search(r'×\s*(\d+)', fm[0])
            return [((f'forgemark_{gi}:{n.group(1) if n else 1}',), [])] if gi is not None else None
        if not uses:
            return None
        ess = {sim.essence_ko(e): (e, m) for e, m in self.essences}
        oms = {omen_ko(k): k for k in sim.OMENS}
        steps, pending = [], []
        for u in uses:
            if u in oms:
                pending.append(oms[u])
            elif u in cur:
                steps.append(((cur[u],), pending))
                pending = []
            elif u in ess:
                steps.append((('essence', ess[u]), pending))
                pending = []
            else:
                return None
        return steps if steps and not pending else None

    # ------------------------------------------------------------ display
    def push(self):
        """Hand the item to the crafting coach (like a game copy) and redraw."""
        if self.item:
            try:
                self.page._sim_note = True        # the work bench marks it as a practice item
                try:
                    self.page.receive(sim.to_text(self.item))
                finally:
                    self.page._sim_note = False
            except Exception as exc:          # the coach must never break the practice window
                self.coach.configure(text=f'코치가 읽지 못했어요: {exc}', foreground=COLORS['bad'])
                self.show()
                return
        self.show()

    def show(self):
        o = self.box
        o.clear()
        it = self.item
        for b in self.cur_buttons:                    # no currency before a virtual item exists (review 2744018)
            try:
                b.state(['!disabled'] if it else ['disabled'])
            except tk.TclError:
                pass
        if not it:
            o.line('베이스를 고르면 위에 미리보기가 나와요. "가상 아이템 만들기"를 누르면 오브·에센스를 쓸 수 있어요.', 'dim')
            self.coach.configure(text='')
            return
        b = moddb.base(it.base)
        if self.embedded:                         # the item itself is drawn in the work bench above
            o.line(f'{RARITY_KO.get(it.rarity, it.rarity)} · 접두 {it.count("prefix")}/{sim.LIMIT.get(it.rarity, 0)} · '
                   f'접미 {it.count("suffix")}/{sim.LIMIT.get(it.rarity, 0)} (위 작업대에 게임처럼 보여요)',
                   RARITY_TAG.get(it.rarity, ''))
            if it.used:
                def name_(k):
                    return omen_ko(k[5:]) if k.startswith('omen:') else '에센스' if k == 'essence' else sim.currency_ko(k)
                o.line('쓴 것: ' + ', '.join(f'{name_(k)} {n}개' for k, n in it.used.items()), 'dim')
            for line in reversed(it.log[-8:]):
                o.line('· ' + line, 'dim')
            self._coach_line()
            return
        head = datastore.ko_name(it.base) or it.base
        o.line(f'{head} · {it.base}  ({b.type if b else "?"}, 요구 레벨 {b.level if b else "?"})', 'bold')
        if implicit_ko(b):
            o.line('기본 옵션: ' + implicit_ko(b), 'blue')
        o.line(f'{RARITY_KO.get(it.rarity, it.rarity)} · 아이템 레벨 {it.ilvl} · 접두 {it.count("prefix")}/'
               f'{sim.LIMIT.get(it.rarity, 0)} · 접미 {it.count("suffix")}/{sim.LIMIT.get(it.rarity, 0)}',
               RARITY_TAG.get(it.rarity, ''))
        o.line()
        rows = sim.ko_mods(it)
        if not rows:
            o.line('(옵션 없음)', 'dim')
        for side, text, tier, total in rows:
            o.write(f'{side}  ', 'dim')
            o.write(text)
            if tier and total:
                o.write(f'   상위 {tier}/{total}', 'good' if tier <= 2 else 'dim')
            o.line()
        if it.used:
            o.line()
            def name(k):
                return omen_ko(k[5:]) if k.startswith('omen:') else '에센스' if k == 'essence' else sim.currency_ko(k)
            o.line('쓴 것: ' + ', '.join(f'{name(k)} {n}개' for k, n in it.used.items()), 'dim')
        if it.log:
            o.line()
            o.line('기록', 'bold')
            for line in reversed(it.log[-12:]):
                o.line('· ' + line, 'dim')
        self._coach_line()

    def _coach_line(self):
        a = getattr(self.page, 'last_short', None) if getattr(self.page, 'last_kind', None) == 'sim' else None
        if a and getattr(self.page, 'item', None) is not None and self.page.chosen:
            txt = '코치: ' + (('지금 ' if a.get('uses') else '') + a.get('now', ''))
            if a.get('uses'):
                txt += '  (준비물: ' + ', '.join(a['uses']) + ')'
            self.coach.configure(text=txt, foreground=COLORS['good'] if a.get('done') else COLORS['gold'])
        else:
            self.coach.configure(text='코치: 제작 코치 화면 왼쪽에서 원하는 옵션을 고르면 여기에 다음 할 일이 떠요.',
                                 foreground=COLORS['dim'])
