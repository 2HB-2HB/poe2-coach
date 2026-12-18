"""젬 비교 탭: 보조 젬을 바꾸거나 추가했을 때 PoB2 DPS/생존력 변화를 한 번에 비교."""
from __future__ import annotations

import tkinter as tk
from tkinter import ttk, messagebox

from .. import datastore
from ..build import pob_code
from .common import TextBox, button, run_bg, fmt, signed_pct, FONT_B


def _gems():
    return [g for g in datastore.pob_items()['gems'] if g.get('gameId')]


class GemPage(ttk.Frame):
    title = '젬 비교'
    icon = 'gem'

    def __init__(self, parent, state):
        super().__init__(parent, padding=10)
        self.state = state
        ttk.Label(self, text='스킬 그룹을 고르고, 바꿀 젬(또는 "새로 추가")과 후보 보조 젬들을 고르면 PoB2로 한꺼번에 계산해요.',
                  wraplength=900).pack(anchor='w')
        r = ttk.Frame(self)
        r.pack(fill='x', pady=4)
        ttk.Label(r, text='스킬 그룹:').pack(side='left')
        self.group = ttk.Combobox(r, width=40, state='readonly')
        self.group.pack(side='left', padx=4)
        self.group.bind('<<ComboboxSelected>>', lambda _e: self.fill_slots())
        ttk.Label(r, text='바꿀 자리:').pack(side='left', padx=(12, 2))
        self.slot = ttk.Combobox(r, width=30, state='readonly')
        self.slot.pack(side='left')
        r2 = ttk.Frame(self)
        r2.pack(fill='x')
        ttk.Label(r2, text='후보 검색:').pack(side='left')
        self.q = tk.StringVar()
        self.q.trace_add('write', lambda *_: self.fill_list())
        ttk.Entry(r2, textvariable=self.q, width=24).pack(side='left', padx=4)
        self.support_only = tk.BooleanVar(value=True)
        ttk.Checkbutton(r2, text='보조 젬만', variable=self.support_only, command=self.fill_list).pack(side='left')
        ttk.Label(r2, text='젬 레벨').pack(side='left', padx=(12, 2))
        self.level = tk.IntVar(value=20)
        ttk.Spinbox(r2, from_=1, to=21, width=4, textvariable=self.level).pack(side='left')
        body = ttk.Frame(self)
        body.pack(fill='both', expand=True, pady=6)
        lf = ttk.Frame(body)
        lf.pack(side='left', fill='y')
        ttk.Label(lf, text='후보 (여러 개 선택: Ctrl/Shift)', font=FONT_B).pack(anchor='w')
        self.lb = tk.Listbox(lf, selectmode='extended', width=38, height=22)
        self.lb.pack(fill='y', expand=True)
        button(lf, '선택한 후보 비교하기', self.compare).pack(fill='x', pady=4)
        self.out = TextBox(body, height=24)
        self.out.pack(side='left', fill='both', expand=True, padx=(8, 0))
        self.out.line('다음 할 일: 왼쪽에서 후보 젬을 고르고 → "선택한 후보 비교하기"', 'gold')
        self.all = _gems()
        self.shown = []
        state.on_build(self.refresh)
        self.refresh()

    def refresh(self):
        b = self.state.build
        if not b:
            self.group['values'] = []
            return
        self.group['values'] = [f'{g.index}. {datastore.ko_name(g.title)}' + (' ★' if g.index == b.main_group else '')
                                for g in b.groups]
        idx = next((i for i, g in enumerate(b.groups) if g.index == b.main_group), 0)
        if b.groups:
            self.group.current(idx)
        self.fill_slots()
        self.fill_list()

    def _group(self):
        b = self.state.build
        i = self.group.current()
        return b.groups[i] if b and 0 <= i < len(b.groups) else None

    def fill_slots(self):
        g = self._group()
        if not g:
            return
        self.slot['values'] = ['새로 추가'] + [f'{x.index}. {datastore.ko_name(x.name)}' for x in g.gems]
        self.slot.current(0)

    def fill_list(self):
        q = self.q.get().strip().casefold()
        self.lb.delete(0, 'end')
        self.shown = []
        seen = set()
        for gem in self.all:
            if self.support_only.get() and not gem.get('support'):
                continue
            ko = datastore.ko_name(gem['name'])
            if q and q not in ko.casefold() and q not in gem['name'].casefold():
                continue
            if gem['name'] in seen:
                continue
            seen.add(gem['name'])
            self.shown.append(gem)
            self.lb.insert('end', f'{ko}' + (f' ({gem["name"]})' if ko != gem['name'] else ''))

    def compare(self):
        g = self._group()
        picks = [self.shown[i] for i in self.lb.curselection()][:40]
        if not g or not picks or not self.state.build_xml:
            messagebox.showinfo('젬 비교', '빌드를 불러오고, 그룹과 후보를 골라 주세요.', parent=self)
            return
        si = self.slot.current()
        index = None if si <= 0 else si
        xml = self.state.build_xml
        try:
            variants = [pob_code.with_gem(xml, g.index, index, gem, min(int(self.level.get()), int(gem.get('maxLevel') or 20)))
                        for gem in picks]
        except Exception as exc:
            messagebox.showwarning('젬 비교', str(exc), parent=self)
            return
        eng = self.state.engine()
        run_bg(self, lambda: eng.evaluate([xml] + variants), lambda res: self.show(picks, res), state=self.state,
               busy=f'PoB2로 {len(picks)}개 비교 중...')

    def show(self, picks, res):
        o = self.out
        o.clear()
        base = res[0]
        if base.get('error'):
            o.line('지금 빌드를 계산하지 못했어요: ' + base.get('message', ''), 'bad')
            return
        b = base['stats']
        o.line(f'지금: DPS {fmt(b.get("CombinedDPS"))} · EHP {fmt(b.get("TotalEHP"))}', 'big', 'gold')
        rows = []
        for gem, r in zip(picks, res[1:]):
            if r.get('error'):
                rows.append((None, gem, r.get('message', '계산 실패')))
                continue
            s = r['stats']
            d = (s.get('CombinedDPS', 0) / b['CombinedDPS'] - 1) * 100 if b.get('CombinedDPS') else None
            e = (s.get('TotalEHP', 0) / b['TotalEHP'] - 1) * 100 if b.get('TotalEHP') else None
            rows.append((d, gem, (s, e)))
        rows.sort(key=lambda x: -(x[0] if x[0] is not None else -1e9))
        o.line()
        for d, gem, info in rows:
            name = datastore.ko_name(gem['name'])
            if d is None:
                o.line(f'  {name}: {info}', 'dim')
                continue
            s, e = info
            tag = 'good' if d > 0.5 else ('bad' if d < -0.5 else 'dim')
            o.line(f'  {name}: DPS {fmt(s.get("CombinedDPS"))} ({signed_pct(d)})  EHP {signed_pct(e)}', tag)
        o.line()
        o.line('정신력(Spirit)이나 마나가 모자라면 게임에서는 못 쓸 수 있어요. 젬 레벨은 위 값(젬 최대 레벨 이하)으로 계산했어요.', 'dim')
