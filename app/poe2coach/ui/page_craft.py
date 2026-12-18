"""제작 코치 탭 (가장 중요한 화면).

흐름: 아이템 붙여넣기 -> 원하는 옵션(목표) 고르기 -> "지금 할 일" 확인 -> 게임에서 그대로 하기 ->
결과 아이템을 다시 복사해 붙여넣기 -> 다음 할 일. 목표는 베이스별로 기억해요.
"""
from __future__ import annotations

import json
import tkinter as tk
from tkinter import ttk, messagebox

from .. import paths
from ..craft import coach, moddb, recipes as R
from ..items import reader
from .common import TextBox, button, FONT_BIG, FONT_B, COLORS, FlowFrame

PRESETS = [('생명력+저항', ('life', 'res')), ('이동 속도', ('move',)), ('물리 무기', ('phys', 'aspd')),
           ('투사체', ('proj',)), ('치명타', ('crit',)), ('에너지 보호막', ('es',)), ('주문', ('spell',))]
VERDICT_TAG = {'완성': 'good', '진행': 'gold', '중단': 'bad', '베이스 교체': 'bad', '확인 필요': 'warn', '구매 검토': 'warn'}


def _targets_file():
    return paths.user_dir() / 'craft_targets.json'


def _load_saved():
    try:
        return json.loads(_targets_file().read_text(encoding='utf-8'))
    except (OSError, ValueError):
        return {}


class CraftPage(ttk.Frame):
    title = '제작 코치'
    icon = 'craft'

    def __init__(self, parent, state):
        super().__init__(parent, padding=10)
        self.state = state
        self.item = None
        self.rows = []            # possible_targets rows shown in the tree
        self.chosen = {}          # (group, side) -> min_tier or None
        self.history = []

        top = ttk.Frame(self)
        top.pack(fill='x')
        ttk.Label(top, text='① 만들 아이템을 게임에서 Ctrl+Alt+C로 복사해 붙여 넣으세요 (게임에서 아이템에 마우스 올리고 F10이면 자동).',
                  font=FONT_B).pack(anchor='w')
        self.inp = TextBox(top, height=5, readonly=False)
        self.inp.pack(fill='x', pady=3)
        r = FlowFrame(top)
        r.pack(fill='x')
        button(r, '클립보드에서 붙여넣기', self.paste).pack(side='left')
        button(r, '아이템 읽기', self.read_item).pack(side='left', padx=6)
        button(r, '오브 쓴 결과 붙여넣기 → 다음 할 일', self.next_step).pack(side='left')
        button(r, '🧪 시뮬레이션 (가상으로 만들어 보기)', self.open_sim).pack(side='left', padx=6)
        button(r, '가진 징조·재료 체크', self.edit_owned).pack(side='right')
        button(r, '거래소에서 비슷한 매물 보기', self.buy_similar).pack(side='right', padx=6)
        self.owned_label = ttk.Label(r, text='', foreground=COLORS['dim'])
        self.owned_label.pack(side='right', padx=6)
        self._owned_text()

        mid = ttk.Panedwindow(self, orient='horizontal')
        mid.pack(fill='both', expand=True, pady=6)
        left = ttk.Frame(mid)
        right = ttk.Frame(mid)
        mid.add(left, weight=2)
        mid.add(right, weight=3)

        ttk.Label(left, text='② 원하는 옵션 고르기 (두 번 클릭 = 선택/해제)', font=FONT_B).pack(anchor='w')
        pr = ttk.Frame(left)
        pr.pack(fill='x', pady=2)
        ttk.Label(pr, text='빠른 선택:').pack(side='left')
        for label, kinds in PRESETS:
            button(pr, label, lambda k=kinds: self.preset(k)).pack(side='left', padx=1)
        fr = ttk.Frame(left)
        fr.pack(fill='x')
        ttk.Label(fr, text='검색:').pack(side='left')
        self.filter = tk.StringVar()
        self.filter.trace_add('write', lambda *_: self.fill_targets())
        ttk.Entry(fr, textvariable=self.filter, width=18).pack(side='left', padx=4)
        ttk.Label(fr, text='고른 옵션 최소 등급:').pack(side='left', padx=(10, 2))
        self.tier = tk.StringVar(value='아무거나')
        tb = ttk.Combobox(fr, textvariable=self.tier, width=8, state='readonly',
                          values=['아무거나'] + [f'{i}등급' for i in range(1, 9)])
        tb.pack(side='left')
        tb.bind('<<ComboboxSelected>>', lambda _e: self.set_tier())
        button(fr, '모두 해제', self.clear_targets).pack(side='right')
        cols = ('pick', 'side', 'text', 'tier')
        self.tv = ttk.Treeview(left, columns=cols, show='headings', height=16, selectmode='browse')
        for c, t, w in (('pick', '선택', 46), ('side', '자리', 48), ('text', '옵션 (이 아이템 레벨에서 최고 등급)', 330),
                        ('tier', '등급', 110)):
            self.tv.heading(c, text=t)
            self.tv.column(c, width=w, stretch=(c == 'text'))
        self.tv.tag_configure('on', foreground=COLORS['gold'])
        self.tv.tag_configure('have', foreground=COLORS['good'])
        self.tv.pack(fill='both', expand=True)
        self.tv.bind('<Double-1>', self.toggle)
        rr = ttk.Frame(left)
        rr.pack(fill='x', pady=(4, 0))
        ttk.Label(rr, text='제작법:').pack(side='left')
        self.recipe_pick = ttk.Combobox(rr, width=34, state='readonly')
        self.recipe_pick.pack(side='left', padx=2)
        self.recipe_pick.bind('<<ComboboxSelected>>', lambda _e: self._recipe_changed())
        ttk.Label(rr, text='예산:').pack(side='left', padx=(6, 2))
        self.recipe_tier = ttk.Combobox(rr, width=7, state='readonly')
        self.recipe_tier.pack(side='left')
        self.recipe_tier.bind('<<ComboboxSelected>>', lambda _e: self.item and self.advise())
        self.recipe_list = []
        self._fill_recipes(None)
        button(left, '③ 지금 할 일 보기', self.advise).pack(fill='x', pady=4)

        hdr = ttk.Frame(right)
        hdr.pack(fill='x')
        ttk.Label(hdr, text='코치', font=FONT_B).pack(side='left')
        self.details = tk.BooleanVar(value=False)
        ttk.Checkbutton(hdr, text='자세히 보기 (다른 방법·제작법·전체 흐름)', variable=self.details,
                        command=lambda: self.item and self.advise()).pack(side='right')
        self.out = TextBox(right, height=30)
        self.out.pack(fill='both', expand=True)

    # ------------------------------------------------------------ input
    def paste(self):
        try:
            self.inp.set(self.clipboard_get())
        except tk.TclError:
            pass

    def receive(self, text):
        self.inp.set(text)
        self.read_item(auto_advise=True)

    def next_step(self):
        self.paste()
        self.read_item(auto_advise=True)

    def read_item(self, auto_advise=False):
        text = self.inp.get()
        if not text:
            return
        try:
            item = reader.read(text)
        except Exception as exc:
            messagebox.showwarning('제작 코치', f'아이템을 읽지 못했어요: {exc}', parent=self)
            return
        same_base = self.item is not None and self.item.base == item.base
        self.item = item
        b = moddb.base(item.base) if item.base else None
        if not b:
            self.rows = []
            self.fill_targets()
            self.out.clear()
            self.out.line(f'베이스 "{item.base or "?"}"를 제작 데이터에서 찾지 못했어요.', 'bad')
            return
        self.rows = coach.possible_targets(b.name, item.item_level)
        if not same_base:
            self._fill_recipes(b)
            saved = _load_saved().get(b.name, {})
            self.chosen = {(g, s): t for g, s, t in saved.get('targets', [])}
        self.fill_targets()
        if auto_advise and self.chosen:
            self.advise()
        else:
            self.show_item()
            if not self.chosen:
                self.out.line()
                self.out.line('왼쪽에서 원하는 옵션을 골라 주세요. 빠른 선택 버튼을 눌러도 돼요.', 'warn')

    # ------------------------------------------------------------ built-in recipes
    def _fill_recipes(self, base):
        self._recipe_base = base.type if base else ''
        fit = R.for_base(base.type, base.sub_type) if base else []
        rest = [r for r in R.all_recipes() if r not in fit]
        self.recipe_list = fit + rest
        names = [f'★ {r["slot_kr"]}: {r["archetype"]}' for r in fit] + [f'{r["slot_kr"]}: {r["archetype"]}' for r in rest]
        self.recipe_pick['values'] = ['(안 씀)'] + names
        self.recipe_pick.current(1 if fit else 0)
        self._recipe_changed(run=False)

    def _recipe(self):
        i = self.recipe_pick.current()
        return self.recipe_list[i - 1] if i >= 1 and i - 1 < len(self.recipe_list) else None

    def _recipe_changed(self, run=True):
        r = self._recipe()
        tiers = [t['tier'] for t in r['tiers']] if r else []
        self.recipe_tier['values'] = [R.TIER_KO.get(t, t) for t in tiers]
        if tiers:
            self.recipe_tier.current(tiers.index('mid') if 'mid' in tiers else 0)
        else:
            self.recipe_tier.set('')
        if run and self.item:
            self.advise()

    def _show_recipe(self, state):
        r = self._recipe()
        if not r:
            return
        tier_ko = self.recipe_tier.get()
        tier = next((k for k, v in R.TIER_KO.items() if v == tier_ko), None) or (r['tiers'][0]['tier'] if r['tiers'] else '')
        o = self.out
        o.line()
        o.line(f'📖 제작법: {r["slot_kr"]} · {r["archetype"]}', 'big', 'gold')
        o.line(f'예산 {R.TIER_KO.get(tier, tier)} ({R.tier_cost(r, tier)}, 12/15 시세 기준) · 신뢰도 {r.get("confidence", "")}', 'dim')
        b = r.get('base', {})
        if b:
            o.line(f'베이스: {", ".join(b.get("examples", []))} · 아이템 레벨 최소 {b.get("ilvl_min")} / 이상 {b.get("ilvl_ideal")}')
            if b.get('why'):
                o.line('  ' + b['why'], 'dim')
            if state and b.get('ilvl_min') and state.ilvl and state.ilvl < b['ilvl_min']:
                o.line(f'  ! 지금 아이템 레벨 {state.ilvl}은 이 제작법 최소({b["ilvl_min"]})보다 낮아요.', 'warn')
        t = r.get('targets', {})
        if t.get('must'):
            o.line('꼭 필요: ' + ' / '.join(t['must']), 'good')
        if t.get('nice'):
            o.line('있으면 좋음: ' + ' / '.join(t['nice']), 'dim')
        for w in r.get('warnings', []) or []:
            o.line('  ! ' + w, 'warn')
        for sv in R.steps_view(r, tier, state, getattr(self, '_recipe_base', '')):
            mark = '▶' if sv.now else f'{sv.index}.'
            o.line(f'  {mark} {sv.text}' + ('   ← 지금 여기(추정)' if sv.now else ''), 'gold' if sv.now else ())
            extra = []
            if sv.uses:
                extra.append('사용: ' + ', '.join(sv.uses))
            if sv.omens:
                extra.append('징조: ' + ', '.join(sv.omens))
            if sv.cond:
                extra.append('조건: ' + sv.cond)
            if extra:
                o.line('      ' + ' · '.join(extra), 'blue')
            if sv.on_fail:
                o.line('      실패하면: ' + sv.on_fail, 'bad')
            if sv.source:
                o.line('      출처: ' + sv.source, 'dim')
        if r.get('finish'):
            o.line('  마무리: ' + ' → '.join(f['do'] for f in r['finish']), 'dim')
        tip = R.sell_tip(self._recipe_base) if getattr(self, '_recipe_base', '') else None
        if tip:
            o.line(f'  팔 거라면 보는 옵션: {tip[0]}', 'dim')
            o.line(f'      출처: {tip[1]}', 'dim')
        if r.get('buy_instead_if'):
            o.line('  사는 게 나을 때: ' + r['buy_instead_if'], 'warn')

    # ------------------------------------------------------------ what the player owns
    def _owned_text(self):
        owned = self.state.settings.craft_owned
        self.owned_label.configure(text='가진 것: 안 알려줌 (다 살 수 있다고 보고 추천)' if owned is None
                                   else f'가진 것 {len(owned)}개 체크됨')

    def edit_owned(self):
        r = coach.rules()
        groups = [
            ('구하기 어려운 징조 (가지고 있을 때만 추천해요)',
             [(k, v['ko'] + (f'  ({v["note"]})' if v.get('note') else '')) for k, v in r['omens'].items()
              if v.get('obtainable') is False]),
            ('징조', [(k, v['ko']) for k, v in r['omens'].items() if v.get('obtainable') is not False]),
            ('오브', [(k, v['ko']) for k, v in r['currencies'].items()]),
            ('훼손 뼈', [('bone_' + k, f'{g["ko"]} 뼈') for k, g in r['bones']['grades'].items()]),
            ('제련의 징표', [(f'forgemark_{i}', f'{g["ko"]} 제련의 징표') for i, g in enumerate(r['forgemark']['grades'])]),
        ]
        win = tk.Toplevel(self)
        win.title('가진 징조·재료')
        win.transient(self.winfo_toplevel())
        ttk.Label(win, padding=8, wraplength=640,
                  text='가지고 있는 걸 체크하면, 코치가 가진 걸로 되는 방법을 먼저 추천하고 없는 건 "사야 해요"로 표시해요. '
                       '구하기 어려운 징조(지금 패치에서 새로 안 나오는 것)는 체크했을 때만 추천해요.').pack(anchor='w')
        cur = set(self.state.settings.craft_owned or [])
        canvas = tk.Canvas(win, height=420, width=660, bg=COLORS['bg'], highlightthickness=0)
        sb = ttk.Scrollbar(win, orient='vertical', command=canvas.yview)
        inner = ttk.Frame(canvas)
        inner.bind('<Configure>', lambda _e: canvas.configure(scrollregion=canvas.bbox('all')))
        canvas.create_window((0, 0), window=inner, anchor='nw')
        canvas.configure(yscrollcommand=sb.set)
        canvas.pack(side='left', fill='both', expand=True, padx=(8, 0))
        sb.pack(side='left', fill='y')
        vars_ = {}
        for title, items in groups:
            ttk.Label(inner, text=title, font=FONT_B).pack(anchor='w', pady=(8, 2))
            box = ttk.Frame(inner)
            box.pack(fill='x')
            for i, (k, label) in enumerate(items):
                v = tk.BooleanVar(value=k in cur)
                ttk.Checkbutton(box, text=label, variable=v).grid(row=i // 2, column=i % 2, sticky='w', padx=4)
                vars_[k] = v
        side = ttk.Frame(win, padding=8)
        side.pack(side='left', fill='y')

        def save():
            self.state.settings.craft_owned = sorted(k for k, v in vars_.items() if v.get())
            self.state.settings.save()
            self._owned_text()
            win.destroy()
            if self.item:
                self.advise()

        def reset():
            self.state.settings.craft_owned = None
            self.state.settings.save()
            self._owned_text()
            win.destroy()
            if self.item:
                self.advise()
        button(side, '저장', save).pack(fill='x')
        button(side, '안 알려주기\n(다 살 수 있다고 보기)', reset).pack(fill='x', pady=6)
        button(side, '닫기', win.destroy).pack(fill='x')

    # ------------------------------------------------------------ targets
    def fill_targets(self):
        self.tv.delete(*self.tv.get_children())
        f = self.filter.get().strip().casefold()
        have = set()
        if self.item and self.item.base:
            st = coach.analyze(self.item, [])
            have = {(s.mod.group, s.side) for s in st.slots if s.mod}
        rows = sorted(self.rows, key=lambda r: ((r['group'], r['side']) not in self.chosen, r['best_tier'] is None,
                                                r['text'].startswith('[훼손'), r['side'], r['text']))
        for r in rows:
            key = (r['group'], r['side'])
            if f and f not in r['text'].casefold() and f not in r['group'].casefold():
                continue
            on = key in self.chosen
            tier = f'최고 {r["best_tier"]}등급' if r['best_tier'] else f'불가 (레벨 부족)'
            if on and self.chosen[key]:
                tier = f'{self.chosen[key]}등급 이상'
            side = '접두' if r['side'] == 'prefix' else '접미'
            tags = ('on',) if on else (('have',) if key in have else ())
            self.tv.insert('', 'end', iid=f'{r["group"]}|{r["side"]}',
                           values=('✔' if on else ('있음' if key in have else ''), side, r['text'], tier), tags=tags)

    def toggle(self, _e=None):
        sel = self.tv.focus()
        if not sel:
            return
        g, s = sel.split('|')
        if (g, s) in self.chosen:
            del self.chosen[(g, s)]
        else:
            t = self.tier.get()
            self.chosen[(g, s)] = int(t[0]) if t[0].isdigit() else None
        self.save_targets()
        self.fill_targets()
        self.tv.focus(sel) if self.tv.exists(sel) else None

    def set_tier(self):
        sel = self.tv.focus()
        if sel:
            g, s = sel.split('|')
            if (g, s) in self.chosen:
                t = self.tier.get()
                self.chosen[(g, s)] = int(t[0]) if t[0].isdigit() else None
                self.save_targets()
                self.fill_targets()

    def preset(self, kinds):
        if not self.item or not self.item.base:
            messagebox.showinfo('제작 코치', '먼저 아이템을 읽어 주세요.', parent=self)
            return
        found = coach.preset_targets(self.item.base, kinds)
        if not found:
            messagebox.showinfo('제작 코치', '이 베이스에는 그 종류의 옵션이 붙지 않아요.', parent=self)
            return
        for t in found:
            self.chosen.setdefault((t.group, t.side), None)
        self.save_targets()
        self.fill_targets()

    def clear_targets(self):
        self.chosen = {}
        self.save_targets()
        self.fill_targets()

    def save_targets(self):
        if not self.item or not self.item.base:
            return
        data = _load_saved()
        data[self.item.base] = {'targets': [[g, s, t] for (g, s), t in self.chosen.items()]}
        try:
            _targets_file().write_text(json.dumps(data, ensure_ascii=False), encoding='utf-8')
        except OSError:
            pass

    def buy_similar(self):
        """Open the official trade site for finished items of this base with the chosen mods (prices = asking)."""
        import webbrowser
        from ..market import prices
        if not self.item or not self.chosen:
            messagebox.showinfo('제작 코치', '아이템을 읽고 원하는 옵션을 먼저 골라 주세요.', parent=self)
            return
        b = moddb.base(self.item.base)
        if not b:
            return
        s = self.state.settings
        webbrowser.open(prices.target_url(b.name, self.targets(), s.league, korean=s.korean_trade))
        self.state.status('거래소에 원하는 옵션이 붙은 같은 베이스 매물을 열었어요 (호가 = 파는 사람이 부른 값).')

    def targets(self):
        label = {(r['group'], r['side']): r['text'] for r in self.rows}
        return [coach.Target(g, s, t, label.get((g, s), g)) for (g, s), t in self.chosen.items()]

    # ------------------------------------------------------------ advice
    def show_item(self, state=None, clear=True):
        o = self.out
        if clear:
            o.clear()
        it = self.item
        if not it:
            return
        state = state or coach.analyze(it, self.targets())
        rar = {'Normal': '일반', 'Magic': '마법', 'Rare': '희귀'}.get(it.rarity, it.rarity)
        o.line(f'[{rar}] {moddb.datastore.ko_name(it.base)} · 아이템 레벨 {it.item_level or "?"}', 'bold', 'gold')
        if state.base and it.rarity in ('Magic', 'Rare'):
            lp, ls = state.limits
            o.line(f'접두 {state.used("prefix")}/{lp} · 접미 {state.used("suffix")}/{ls}', 'dim')
        if state.inferred_sides and state.slots:
            o.line('※ 일반 복사라 접두/접미를 추정했어요. Ctrl+Alt+C로 복사하면 정확해요.', 'warn')
        for s in state.slots:
            want = any(t.met_by(state.base.name, s.mod) for t in state.targets) if state.base else False
            side = {'prefix': '접두', 'suffix': '접미'}.get(s.side, '?')
            tier = moddb.tier_of(state.base.name, s.mod) if (state.base and s.mod) else None
            o.write('  ✔ ' if want else '  · ', 'good' if want else 'dim')
            o.write(f'[{side}] {moddb.ko_line(s.text)}')
            if tier:
                o.write(f'  ({tier}등급)', 'blue')
            if s.fractured:
                o.write('  분열(고정)', 'warn')
            if s.unrevealed:
                o.write('  훼손(공개 전)', 'warn')
            elif s.desecrated:
                o.write('  훼손', 'warn')
            o.line()
        return state

    def advise(self):
        if not self.item:
            self.read_item()
            if not self.item:
                return
        state = coach.analyze(self.item, self.targets(), self.state.settings.craft_owned)
        plan = coach.plan(state)
        self.last_plan = plan
        self.last_short = coach.short(plan)
        o = self.out
        o.clear()
        self._answer(plan, self.last_short)
        o.line()
        self.show_item(state, clear=False)
        if self.details.get():
            self._details(plan, state)
        else:
            o.line()
            o.line('(다른 방법, 제작법 단계, 전체 흐름, 복구표는 위 "자세히 보기"를 켜면 나와요)', 'dim')
        self.state.status(f'제작 코치: {plan.verdict}')
        sim_win = getattr(self, '_sim', None)
        if sim_win is not None and sim_win.win.winfo_exists():
            sim_win.show()

    def open_sim(self):
        """Practice window: pick a base and item level, use currency on a virtual item, the coach follows along."""
        from .craft_sim import SimWindow
        sim_win = getattr(self, '_sim', None)
        if sim_win is not None and sim_win.win.winfo_exists():
            sim_win.win.deiconify()
            sim_win.win.lift()
            return sim_win
        self._sim = SimWindow(self)
        return self._sim

    def _answer(self, plan, a):
        """Short, direct answer centred on the chosen mods."""
        o = self.out
        tag = VERDICT_TAG.get(plan.verdict, 'gold')
        o.line(('지금: ' if a['uses'] else '') + a['now'], 'big', 'good' if a['done'] else tag)
        if a['uses']:
            o.line('준비물: ' + ', '.join(a['uses']), 'blue')
        if a['why']:
            o.line(a['why'])
        if a['odds']:
            o.line(a['odds'], 'bold')
        if a['ok']:
            o.line('되면 → ' + a['ok'], 'good')
        if a['fail']:
            o.line('안 되면 → ' + a['fail'], 'bad')
        st = plan.state
        if st.targets:
            got = len(st.targets) - len(a['left'])
            o.line(f'원하는 속성 {len(st.targets)}개 중 {got}개 붙음' + (': 남은 것 ' + ', '.join(a['left']) if a['left'] else ''),
                   'dim')
        for p in st.problems[:2]:
            o.line('! ' + p, 'warn')
        stop = coach.stop_check(plan)
        if stop:
            o.line()
            o.line('여기서 멈출까?', 'bold')
            for name, text, style in stop:
                o.write(f'  {name}: ', 'bold')
                o.line(text, style)

    def _details(self, plan, state):
        o = self.out
        if len(plan.options) > 1:
            o.line()
            o.line('다른 방법', 'bold')
            for opt in plan.options[1:7]:
                o.write(f'  · {opt.title}', ())
                o.write(f'  — {opt.odds_text}', 'dim')
                if opt.p_loss:
                    o.write(f', 잃을 위험 {opt.p_loss * 100:.0f}%', 'dim')
                o.line()
        best = plan.best
        if best and best.note:
            o.line('참고: ' + best.note, 'dim')
        if best and not best.verified:
            o.line('※ 이 방법은 아직 게임에서 확인 안 된 규칙이 섞여 있어요.', 'warn')
        self._show_recipe(state)
        if plan.finish:
            o.line()
            o.line('마무리 순서', 'bold')
            for i, t in enumerate(plan.finish, 1):
                o.line(f'  {i}. {t}')
        if plan.recovery:
            o.line()
            o.line('망했을 때 (지금 아이템에 맞는 것)', 'bold')
            for t in plan.recovery:
                o.line('  · ' + t, 'dim')
        if plan.route:
            o.line()
            o.line(f'전체 흐름 ({plan.stage} 기준, 아이템 레벨로 판단)', 'bold')
            for text, mark in plan.route:
                if mark == 'now':
                    o.line('  ▶ ' + text + '  ← 지금 여기', 'gold')
                elif mark == 'done':
                    o.line('  ✔ ' + text, 'dim')
                else:
                    o.line('  · ' + text)
        o.line()
        o.line('멈춰야 할 때', 'bold')
        for x in plan.stop_rules:
            o.line('  · ' + x, 'dim')
        if plan.tips:
            o.line()
            o.line('제작 팁', 'bold')
            for t in plan.tips:
                o.line('  · ' + t, 'dim')
        o.line()
        from ..craft import moddb as _m
        if self.item and _m.has_real_weights(self.item.base):
            o.line('확률: poe2db.tw에 실린 옵션별 출현 가중치로 계산한 추정값이에요 (GGG 공식 수치가 아니라 커뮤니티 데이터). 훼손 후보는 가중치가 공개 안 돼서 '
                   '일반 속성 + 군주 전용 속성(1.0 데이터)이 같은 확률로 나온다고 가정해요.', 'dim')
        else:
            o.line('확률: 이 베이스는 가중치 데이터가 없어서 "붙을 수 있는 옵션 수"로 낸 대략값이에요 (같은 확률로 가정). '
                   '훼손은 후보 3개 중 고른다고 봐요.', 'dim')
