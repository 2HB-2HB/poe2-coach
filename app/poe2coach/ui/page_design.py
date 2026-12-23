"""빌드 설계 탭: 지금 빌드(내 캐릭터나 참고 빌드)를 목표(T15 파밍)와 버튼 기준(일반 1 · 정예 2 · 보스 4)으로 검사하고,
장비를 예산 안에서 살지/만들지 보여줘요. 딜·생존은 PoB2 계산, 가격은 poe.ninja(고유)와 거래소 호가(희귀, 버튼)."""
from __future__ import annotations

import tkinter as tk
import webbrowser
from tkinter import ttk, messagebox

from .. import design as D
from .common import px, TextBox, button, run_bg, FONT_B

KIND_KO = {'button': '버튼', 'always': '항상 켜짐', 'off': '안 씀'}


class DesignPage(ttk.Frame):
    title = '빌드 설계'
    icon = 'design'

    def __init__(self, parent, state):
        super().__init__(parent, padding=10)
        self.state = state
        self.rules = D.load_rules()
        self.plan = []
        self.rows = []
        ttk.Label(self, text='지금 불러온 빌드를 파밍 목표와 "버튼 기준"으로 검사해요: 일반 몹은 주 스킬 하나(1버튼)로, '
                             '정예는 최대 2버튼, 보스는 최대 4버튼 안에 잡히는지. 장비는 예산 안에서 살지 만들지 같이 봐요.',
                  wraplength=px(1000)).pack(anchor='w')
        top = ttk.Frame(self)
        top.pack(fill='x', pady=6)
        self.vars = {}

        def field(parent, label, key, width=6, value=None):
            ttk.Label(parent, text=label).pack(side='left')
            v = tk.StringVar(value='' if value is None else f'{value:g}' if isinstance(value, float) else str(value))
            ttk.Entry(parent, textvariable=v, width=width).pack(side='left', padx=(2, 10))
            self.vars[key] = v
        r = self.rules
        field(top, '목표 티어 T', 'tier', 4, r.tier)
        field(top, '예산(div)', 'budget_div', 6, r.budget_div)
        field(top, '일반: 몇 방 이하', 'normal_hits', 4, r.normal_hits)
        field(top, '정예: 초 이하', 'rare_seconds', 4, r.rare_seconds)
        field(top, '보스: 초 이하', 'boss_seconds', 4, r.boss_seconds)
        mon = ttk.Frame(self)
        mon.pack(fill='x')
        field(mon, '몬스터 생명력 배수 · 마법', 'magic_mult', 5, r.magic_mult)
        field(mon, '정예', 'rare_mult', 5, r.rare_mult)
        field(mon, '보스', 'boss_mult', 5, r.boss_mult)
        field(mon, '경로석 "몬스터 생명력 증가" %', 'more_life_pct', 5, r.more_life_pct)
        self.src_var = tk.StringVar(value=('배수 출처: ' + r.source) if r.source else
                                    '배수는 아직 확인 안 됨: 비워 두면 정예·보스 판정은 "보류"로 나와요 (일반 몹은 배수 1)')
        ttk.Label(self, textvariable=self.src_var, foreground='#8a8a8a').pack(anchor='w')
        mid = ttk.Frame(self)
        mid.pack(fill='both', expand=True, pady=4)
        left = ttk.Frame(mid)
        left.pack(side='left', fill='y')
        ttk.Label(left, text='스킬 묶음 → 버튼 (두 번 클릭 = 바꾸기)', font=FONT_B).pack(anchor='w')
        self.glb = tk.Listbox(left, width=44, height=10)
        self.glb.pack(fill='x')
        self.glb.bind('<Double-1>', lambda _e: self.cycle_group())
        button(left, '스킬 묶음 다시 읽기', self.load_groups).pack(fill='x', pady=2)
        button(left, '버튼 기준 검사 (PoB2)', self.run_checks).pack(fill='x', pady=2)
        button(left, '장비 예산 보기 (poe.ninja)', self.run_budget).pack(fill='x', pady=2)
        ttk.Label(left, text='장비 (두 번 클릭 = 거래소에서 비슷한 매물)', font=FONT_B).pack(anchor='w', pady=(8, 0))
        self.slb = tk.Listbox(left, width=44, height=12)
        self.slb.pack(fill='x')
        self.slb.bind('<Double-1>', lambda _e: self.open_trade())
        self.out = TextBox(mid, height=28)
        self.out.pack(side='left', fill='both', expand=True, padx=(8, 0))
        self.out.line('다음 할 일: 목표(맵 티어·버튼 규칙)를 넣고 → 빌드 검사', 'gold')
        self.after(500, self.load_groups)
        state.on_build(self.load_groups)

    # ------------------------------------------------------------------ inputs
    def _rules(self):
        r = D.Rules(source=self.rules.source)
        # an estimated multiplier stays 'estimated' unless the player typed a different number
        r.estimated = tuple(k for k in self.rules.estimated
                            if self.vars.get(k) is not None and self.vars[k].get().strip() == f'{getattr(self.rules, k):g}')
        for k, v in self.vars.items():
            txt = v.get().strip()
            if not txt:
                if k in ('magic_mult', 'rare_mult', 'boss_mult'):
                    setattr(r, k, None)
                continue
            try:
                val = float(txt)
            except ValueError:
                raise ValueError(f'"{txt}"는 숫자가 아니에요.')
            setattr(r, k, int(val) if k == 'tier' else val)
        return r

    def load_groups(self):
        b = self.state.build
        self.glb.delete(0, 'end')
        if not b:
            self.plan = []
            self.glb.insert('end', '빌드 탭에서 빌드를 먼저 불러와 주세요.')
            return
        self.plan = D.default_buttons(b)
        self._show_groups()

    def _show_groups(self):
        self.glb.delete(0, 'end')
        for _i, title, kind, order in self.plan:
            tag = f'버튼 {order}' if kind == 'button' else KIND_KO[kind]
            self.glb.insert('end', f'[{tag}] {title}')

    def cycle_group(self):
        """button n -> always on -> off -> last button."""
        sel = self.glb.curselection()
        if not sel or not self.plan:
            return
        i = sel[0]
        gi, title, kind, order = self.plan[i]
        if kind == 'button':
            self.plan[i] = (gi, title, 'always', 0)
        elif kind == 'always':
            self.plan[i] = (gi, title, 'off', 0)
        else:
            used = [o for _g, _t, k, o in self.plan if k == 'button']
            self.plan[i] = (gi, title, 'button', (max(used) + 1) if used else 1)
        # keep button numbers 1..n in their order
        buttons = sorted((o, j) for j, (_g, _t, k, o) in enumerate(self.plan) if k == 'button')
        for n, (_o, j) in enumerate(buttons, 1):
            g = self.plan[j]
            self.plan[j] = (g[0], g[1], 'button', n)
        self._show_groups()
        self.glb.selection_set(i)

    # ------------------------------------------------------------------ checks
    def run_checks(self):
        if not self.state.build_xml or not self.plan:
            messagebox.showinfo('빌드 설계', '빌드 탭에서 빌드를 먼저 불러와 주세요.', parent=self)
            return
        try:
            rules = self._rules()
        except ValueError as exc:
            messagebox.showwarning('빌드 설계', str(exc), parent=self)
            return
        o = self.out
        if self.state.engine_ok is False:
            o.clear()
            o.line('계산 엔진 미연결: PoB2가 없어서 딜을 계산할 수 없어요. 판정은 아래 "필요한 딜"만 보여줄게요.', 'warn')
            self._show(rules, {})
            return
        from ..build import pob_code
        xml = self.state.build_xml
        sets = {n: D.groups_for(self.plan, n) for n in (1, 2, 4)}
        xmls = [pob_code.with_groups(xml, sets[n]) for n in (1, 2, 4)]
        eng = self.state.engine()

        def done(res):
            res = list(res) + [None] * (3 - len(res))
            stats = {n: (r.get('stats') or {}) for n, r in zip((1, 2, 4), res) if r and not r.get('error')}
            errors = {n: str((r or {}).get('error') or '결과 없음')[:80] for n, r in zip((1, 2, 4), res)
                      if not r or r.get('error')}
            o.clear()
            self._show(rules, stats, errors)

        run_bg(self, lambda: eng.evaluate(xmls), done, state=self.state, busy='PoB2로 버튼 1·2·4개 딜 계산 중...')

    def _show(self, rules, stats, errors=None):
        o = self.out
        lvl = D.area_level(rules.tier)
        o.line(f'목표: T{rules.tier} (지역 레벨 {lvl}) · 일반 몬스터 기준 생명력 {D.monster_life(lvl):,} '
               f'(PoB2 몬스터 표, 경로석 생명력 +{rules.more_life_pct:g}%)', 'big', 'gold')
        for c in D.checks(rules, stats, errors):
            mark = {True: ('통과', 'good'), False: ('부족', 'bad'), None: ('보류', 'warn')}[c.ok]
            if c.assumed and c.ok is not None:
                mark = ('가정상 ' + mark[0], 'warn')
            o.write(f'  [{mark[0]}] ', mark[1])
            o.line(f'{c.label}: {c.value} · 기준 {c.need}')
            if c.note:
                o.line(f'        {c.note}', 'dim')
        o.line()
        for n in (1, 2, 4):
            names = [t for gi, t, k, order in self.plan if gi in D.groups_for(self.plan, n) and k == 'button']
            o.line(f'  버튼 {n}개까지: ' + (', '.join(names) or '-'), 'dim')
        o.line('  광역(무리 한 번에 쓸기)은 아직 계산에 없어요: 한 방 피해가 몬스터 생명력보다 큰지만 봐요.', 'dim')
        o.line('  징표·장전/탄 바꾸기·기폭처럼 직접 누르는 건 버튼으로 세 주세요 (스킬 묶음 두 번 클릭).', 'dim')
        o.line('  ' + self.state.input_summary() if hasattr(self.state, 'input_summary') else '', 'dim')

    # ------------------------------------------------------------------ budget
    def run_budget(self):
        b = self.state.build
        if not b:
            messagebox.showinfo('빌드 설계', '빌드 탭에서 빌드를 먼저 불러와 주세요.', parent=self)
            return
        try:
            rules = self._rules()
        except ValueError as exc:
            messagebox.showwarning('빌드 설계', str(exc), parent=self)
            return
        league = self.state.settings.league
        rows = D.gear_rows(b)

        def work():
            from ..market import prices
            D.price_rows(rows, league)
            try:
                rates = prices.currency_rates(league)
                div = rates.get('Divine Orb')
            except Exception:
                div = None
            return rows, div

        def done(res):
            self.rows, div = res
            self.slb.delete(0, 'end')
            for r in self.rows:
                price = f'{r.price_chaos:,.0f}c' if r.price_chaos is not None else '?'
                self.slb.insert('end', f'{r.slot}: {r.name} ({r.rarity}) {price}')
            o = self.out
            o.clear()
            _total, left, line = D.budget_line(self.rows, div, rules.budget_div)
            o.line(line, 'big', 'gold' if left is None or left >= 0 else 'bad')
            for r in self.rows:
                o.write(f'  {r.slot}: ', 'bold')
                o.line(f'{r.name} · {r.price_note}')
                if r.rarity in ('Rare', 'Magic') and r.recipes:
                    o.line('     만들기: ' + ' | '.join(f'{t} ({c})' for _i, t, c in r.recipes[:2]), 'dim')
            o.line()
            o.line('희귀 장비 호가는 거래소를 봐야 해요: 왼쪽 목록에서 두 번 클릭하면 비슷한 매물 검색이 열려요.', 'dim')
            o.line('만들기 비용은 제작법의 예상 비용(12/16 시세)이에요. 제작 코치 탭에서 단계별로 볼 수 있어요.', 'dim')

        run_bg(self, work, done, state=self.state, busy='poe.ninja에서 장비 시세 확인 중...')

    def open_trade(self):
        sel = self.slb.curselection()
        if not sel or sel[0] >= len(self.rows):
            return
        r = self.rows[sel[0]]
        from ..market import prices
        try:
            webbrowser.open(prices.trade_url(r.item, self.state.settings.league,
                                             korean=bool(getattr(self.state.settings, 'korean_trade', False))))
        except Exception as exc:
            messagebox.showwarning('거래소', f'검색을 만들지 못했어요: {exc}', parent=self)
