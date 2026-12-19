"""아이템 평가 탭: 복사한 아이템(한글/영어) -> 옵션 한글 표시, 장착 칸, PoB2 비교, 시세 링크."""
from __future__ import annotations

import tkinter as tk
import webbrowser
from tkinter import ttk, messagebox

from .. import evaluate, gear_store
from ..build import pob_code
from .common import COLORS, TextBox, button, run_bg, fmt, signed_pct, FlowFrame
from .game_icons import Icons
from .paperdoll import Paperdoll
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


class _DollItem:
    """What the equipment picture needs: PoB-like text (English base, so the art is found for Korean copies)."""

    def __init__(self, item):
        rarity = (item.rarity or 'Normal').upper()
        head = [f'Rarity: {rarity}']
        if item.name and item.name != item.base:
            head.append(item.name)
        head.append(item.base or '?')
        self.text = '\n'.join(head + [m.text for m in item.mods])


class ItemPage(ttk.Frame):
    title = '아이템 평가'
    icon = 'compare'

    def __init__(self, parent, state):
        super().__init__(parent, padding=10)
        self.state = state
        self.ev = None
        # layout (user ask 2026-12-19): "내 아이템 창" = the game's equipment window on the left; every item read
        # (F7) or pasted (one paste button = read the clipboard at once) goes into its slot, the picked slot is
        # drawn like the game's tooltip on the right, evaluation / comparison below
        top = FlowFrame(self)
        top.pack(fill='x')
        button(top, '📋 붙여넣기 (복사한 아이템 바로 넣기)', self.paste).pack(side='left')
        ttk.Label(top, text='게임에서는 아이템에 마우스를 올리고 F7', foreground=COLORS['dim']).pack(side='left', padx=8)
        self.gear_btn = button(top, '내 장비 등록 ▸', self.toggle_gear)
        self.gear_btn.pack(side='left', padx=(12, 0))
        button(top, '아이템 창 비우기', self.clear_window).pack(side='left', padx=4)
        self.inp = TextBox(self, height=4, readonly=False)      # not shown: holds the text being looked at
        self.icons = Icons(self)
        mid = ttk.Frame(self)
        mid.pack(fill='x', pady=(6, 0))
        left = ttk.Frame(mid)
        left.pack(side='left', anchor='n')
        ttk.Label(left, text='내 아이템 창 · 칸을 누르면 보기, 오른쪽 클릭 = 칸 비우기', foreground=COLORS['dim']).pack(anchor='w')
        self.doll = Paperdoll(left, on_pick=self._picked, on_remove=self._emptied, remove_text='{slot} 칸 비우기',
                              hover_tip=False, width=380, height=380)
        self.doll.pack(anchor='w', pady=(2, 0))
        self.window = _load_window()                            # slot -> copied text
        self._from_window = None
        self._fill_doll()
        self.iview = ItemView(mid, self.icons)
        self.iview.pack(side='left', anchor='n', padx=(14, 0), fill='x', expand=True)
        self.iview.set(None, note='게임에서 아이템에 마우스를 올리고 F7,\n또는 복사한 뒤 "붙여넣기". 읽은 아이템은 왼쪽 부위 칸에 들어가요.')
        # what to do with the item: shown once an item has been read (UI review: result first, input tools later)
        row2 = FlowFrame(self)
        self.after_row = row2
        self.row_anchor = ttk.Frame(self, height=1)
        self.row_anchor.pack(fill='x')
        ttk.Label(row2, text='이 아이템으로:').pack(side='left')
        ttk.Label(row2, text='비교할 칸').pack(side='left', padx=(8, 2))
        self.slot = tk.StringVar()
        self.slot_box = ttk.Combobox(row2, textvariable=self.slot, width=24, state='readonly')
        self.slot_box.pack(side='left')
        button(row2, '장착 비교 (PoB2)', self.compare).pack(side='left', padx=6)
        button(row2, '제작 코치로', self.to_craft).pack(side='left')
        button(row2, '비슷한 매물 (거래소)', self.trade).pack(side='left', padx=6)
        button(row2, '시세 탭에서 가격 정리', lambda: state.app.show('시세', self.ev and self.ev.item)).pack(side='left')
        gr = ttk.LabelFrame(self, text='내 장비 등록 (게임 장비창에서 부위마다 마우스 올리고 F7)', padding=6)
        self.gear_box = gr
        self.registering = tk.BooleanVar(value=False)
        ttk.Checkbutton(gr, text='등록 모드 켜기 (복사하는 아이템을 내 장비로 저장)', variable=self.registering,
                        command=self._reg_toggled).pack(side='left')
        button(gr, '내 장비를 빌드에 적용', self.apply_gear).pack(side='left', padx=6)
        button(gr, '내 장비 비우기', self.clear_gear).pack(side='left')
        self.use_gear = tk.BooleanVar(value=state.settings.use_my_gear)
        ttk.Checkbutton(gr, text='내 장비 쓰기', variable=self.use_gear, command=self._use_gear_toggled).pack(side='left',
                                                                                                         padx=6)
        self.gear_var = tk.StringVar(value='')
        ttk.Label(gr, textvariable=self.gear_var, foreground='#9a978f', wraplength=700).pack(side='left', padx=8)
        self.round = set()
        self.out = TextBox(self, height=18)
        self.out.pack(fill='both', expand=True, pady=6)
        self.out.line('다음 할 일: 게임에서 아이템에 마우스를 올리고 F7, 또는 복사한 뒤 "📋 붙여넣기"', 'gold')
        self.after(300, self._gear_summary)

    def toggle_gear(self, show=None):
        show = (not self.gear_box.winfo_manager()) if show is None else show
        if show and not self.gear_box.winfo_manager():
            self.gear_box.pack(fill='x', pady=(4, 0), before=self.out)
        elif not show and self.gear_box.winfo_manager():
            self.gear_box.pack_forget()
        self.gear_btn.configure(text='내 장비 등록 ' + ('▾' if show else '▸'))

    def paste(self):
        """One press: read what was copied and put it in the inventory (no text box step)."""
        try:
            clip = self.clipboard_get()
        except tk.TclError:
            clip = ''
        if not any(k in clip for k in ('Item Class', '아이템 종류', 'Rarity', '아이템 희귀도')):
            self.out.clear()
            self.out.line('클립보드에 아이템이 없어요. 게임에서 아이템에 마우스를 올리고 Ctrl+C(옵션 등급까지는 Ctrl+Alt+C)로 '
                          '복사한 뒤 다시 눌러요.', 'warn')
            return
        self.inp.set(clip)
        self.run()

    def _fill_doll(self):
        items = {}
        for slot, text in self.window.items():
            try:
                it = evaluate.read(text).item
            except Exception:                               # noqa: BLE001 (a bad saved copy just stays empty)
                continue
            items[slot] = _DollItem(it)
        self.doll.set(items)

    def _picked(self, slot):
        """A slot clicked in the item window: show and evaluate what is in it (not stored again)."""
        text = self.window.get(slot)
        if not text:
            return
        self._from_window = slot
        self.inp.set(text)
        self.run()

    def _emptied(self, slot):
        if slot and slot in self.window:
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
        for s in slots:
            if self.window.get(s) == text:
                return s
        free = [s for s in slots if s not in self.window]
        slot = free[0] if free else slots[0]
        self.window[slot] = text
        _save_window(self.window)
        self._fill_doll()
        return slot

    # ------------------------------------------------------------ my equipped gear
    def _reg_toggled(self):
        self.round = set()
        self._gear_summary()

    def _gear_summary(self):
        g = gear_store.load()
        if not g:
            self.gear_var.set('등록된 장비 없음')
            return
        names = [f'{pob_code.SLOT_KO.get(s, s)}' for s in g]
        self.gear_var.set(f'등록된 장비 {len(g)}칸: ' + ', '.join(names))

    def register(self, text):
        """Save the copied item as the one I wear in its slot. Returns (slot, count) or None."""
        slot = gear_store.pick_slot(self.ev.slots, self.round)
        if not slot:
            return None
        self.round.add(slot)
        it = self.ev.item
        g = gear_store.put(slot, text, it.name or it.base or '')
        self._gear_summary()
        self.out.line()
        self.out.line(f'내 장비로 저장: {pob_code.SLOT_KO.get(slot, slot)} ← {it.name or it.base}', 'good')
        self.last_registered = (slot, len(g))
        return self.last_registered

    def apply_gear(self):
        g = gear_store.load()
        if not g:
            messagebox.showinfo('내 장비', '등록된 장비가 없어요. "등록 모드"를 켜고 게임에서 부위마다 복사해 주세요.', parent=self)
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
        slot_in = self._from_window or self._store(text, ev)
        self._from_window = None
        if slot_in:
            self.doll.sel = slot_in
            self.doll.draw()
        try:
            from ..craft import moddb
            b = moddb.base(ev.item.base) if ev.item.base else None
        except Exception:                                   # noqa: BLE001
            b = None
        self.iview.set(ev.item, b)
        if not self.after_row.winfo_manager():
            self.after_row.pack(fill='x', pady=4, after=self.row_anchor)
        slots = ev.slots
        self.slot_box['values'] = [f'{pob_code.SLOT_KO.get(s, s)} [{s}]' for s in slots]
        if slots:
            self.slot_box.current(slots.index(slot_in) if slot_in in slots else 0)
        else:
            self.slot.set('')
        o = self.out
        o.clear()
        it = ev.item
        rar = {'Normal': '일반', 'Magic': '마법', 'Rare': '희귀', 'Unique': '고유'}.get(it.rarity, it.rarity or '?')
        o.line(f'[{rar}] {it.name or ""} {evaluate.datastore.ko_name(it.base) if it.base else ""}', 'big', 'gold')
        o.line(ev.base_note, 'dim')
        if not slot_in:
            o.line('장비 칸에 끼는 아이템이 아니라서 아이템 창에는 안 들어가요 (평가만 해요).', 'dim')
        if it.flags:
            o.line('상태: ' + ', '.join(sorted(it.flags)), 'warn')
        # the mods themselves are in the game-like window above (no second list here)
        if ev.unknown:
            o.line()
            o.line(f'읽지 못한 줄 {len(ev.unknown)}개 (미확인, 계산에서 빠짐):', 'warn')
            for u in ev.unknown[:12]:
                o.line('  ' + u, 'dim')
        o.line()
        o.line('한줄 평가: ' + ev.verdict, 'bold')
        if ev.craft_note:
            o.line('제작 관점: ' + ev.craft_note)
        if ev.value:
            from ..market import value_mods
            o.line()
            o.line('이 부위에서 값나가는 옵션 (시세 아님 · 상위 1 = 그 옵션의 최고 단계):', 'bold')
            o.line('  ' + ev.value['verdict'], ev.value['style'])
            for text, style in value_mods.short_rows(ev.value, limit=8):
                o.line('  ' + text, style)
        if not self.state.build_xml:
            o.line('빌드 탭에서 빌드를 불러오면 지금 장비와 DPS/생존력을 비교할 수 있어요.', 'dim')

    def _slot_key(self):
        v = self.slot.get()
        return v[v.rfind('[') + 1:-1] if '[' in v else ''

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
        run_bg(self, lambda: evaluate.compare(eng, xml, item, slot), self._compared,
               lambda m: self._compare_fail(m), state=self.state, busy='PoB2로 비교 중...')

    def _compare_fail(self, msg):
        if self.state.app and hasattr(self.state.app, 'card_compare'):
            self.state.app.card_compare(None)
        self.out.line()
        self.out.line('PoB2 비교 실패: ' + msg, 'bad')

    def _compared(self, res):
        o = self.out
        o.line()
        o.line(f'PoB2 비교 · {res["slot_ko"]} (지금: {res["current_name"]})', 'big', 'gold')
        src = self.state.input_summary()
        if src:
            o.line('  ' + src, 'blue')
        unread = len(self.ev.unknown) if self.ev else 0
        if unread:
            o.line(f'  ※ 이 아이템에 못 읽은 줄 {unread}개가 있어요 (계산에서 빠짐). DPS에 영향을 주는 옵션일 수 있어서 '
                   '아래 %는 확정이 아니라 참고값이에요.', 'warn')
        for r in res['rows']:
            d = r['diff'] or 0
            tag = 'good' if d > 0 else ('bad' if d < 0 else 'dim')
            if r['key'].endswith('Resist') and d == 0:
                continue
            o.line(f'  {r["name"]}: {fmt(r["before"])} → {fmt(r["after"])}  {signed_pct(r["pct"])}', tag)
        req = res.get('requirement') or {}
        if req.get('requirement'):
            names = {'Level': '레벨', 'Str': '힘', 'Dex': '민첩', 'Int': '지능'}
            o.line(f'  ※ 착용 조건 부족: {names.get(req["requirement"], req["requirement"])} {fmt(req.get("required"))} 필요 '
                   f'(지금 {fmt(req.get("available"))}). 계산은 조건을 채웠다고 보고 했어요.', 'warn')
        if res.get('old_tree'):
            o.line(f'  ※ 빌드가 예전 트리({res["old_tree"].replace("_", ".")})라 1.0 게임과 숫자가 조금 다를 수 있어요.', 'dim')
        for w in res.get('baseline_warnings') or []:
            o.line('  ※ ' + str(w), 'warn')
        dps = next((r for r in res['rows'] if r['key'] == 'CombinedDPS'), None)
        ehp = next((r for r in res['rows'] if r['key'] == 'TotalEHP'), None)
        if dps and ehp and unread:
            o.line('  → 못 읽은 줄이 있어서 교체 추천은 보류해요. 아이템을 Ctrl+Alt+C로 다시 복사해 보세요.', 'warn')
        elif dps and ehp:
            a, b = dps['pct'] or 0, ehp['pct'] or 0
            if a > 1 and b > -3:
                o.line('  → 교체 추천: 화력이 오르고 생존력은 거의 그대로예요.', 'good')
            elif a < -1 and b < 1:
                o.line('  → 지금 장비가 더 좋아요.', 'bad')
            else:
                o.line('  → 장단점이 있어요. 저항/생존력을 같이 보고 고르세요.', 'warn')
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
