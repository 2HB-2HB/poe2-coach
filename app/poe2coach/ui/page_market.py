"""시세 탭: 공식 거래소 검색 링크, exile.kr 바로가기, poe.ninja 공개 시세(버튼 누를 때만), 직접 본 가격 정리."""
from __future__ import annotations

import tkinter as tk
import webbrowser
from tkinter import ttk, messagebox

from .. import evaluate
from ..market import prices
from .common import TextBox, button, run_bg, fmt, FONT_B


class MarketPage(ttk.Frame):
    title = '시세'
    icon = 'market'

    def __init__(self, parent, state):
        super().__init__(parent, padding=10)
        self.state = state
        self.item = None
        self.rates = {}
        r = ttk.Frame(self)
        r.pack(fill='x')
        ttk.Label(r, text='리그:').pack(side='left')
        self.league = tk.StringVar(value=state.settings.league)
        self.league_box = ttk.Combobox(r, textvariable=self.league, width=26, values=[state.settings.league],
                                       postcommand=self._fill_leagues)
        self.league_box.pack(side='left', padx=4)
        self.league_auto = tk.BooleanVar(value=state.settings.league_auto)
        ttk.Checkbutton(r, text='자동 (지금 시즌 리그)', variable=self.league_auto).pack(side='left', padx=(0, 8))
        self.kr = tk.BooleanVar(value=state.settings.korean_trade)
        ttk.Checkbutton(r, text='카카오 한글 거래소로 열기', variable=self.kr).pack(side='left')
        button(r, '저장', self.save).pack(side='left', padx=4)
        ex = ttk.LabelFrame(self, text='exile.kr (브라우저로 열기)', padding=6)
        ex.pack(fill='x', pady=6)
        for label, url in prices.EXILE_KR.items():
            button(ex, label, lambda u=url: webbrowser.open(u)).pack(side='left', padx=3)
        nin = ttk.LabelFrame(self, text='공개 시세 (poe.ninja, 누를 때만 인터넷 사용)', padding=6)
        nin.pack(fill='x')
        button(nin, '화폐 환율 불러오기', self.load_rates).pack(side='left')
        button(nin, '이 고유 아이템 시세', self.unique).pack(side='left', padx=6)
        button(nin, '고르기 기준표 (의식 징조·원정 룬)', self.pick_guide).pack(side='left')
        self.rate_var = tk.StringVar(value='')
        ttk.Label(nin, textvariable=self.rate_var).pack(side='left', padx=8)
        mp = ttk.LabelFrame(self, text='맵 기록 · 획득 기록 (F7로 확인한 아이템이 자동으로 쌓여요)', padding=6)
        mp.pack(fill='x', pady=(6, 0))
        mr = ttk.Frame(mp)
        mr.pack(fill='x')
        ttk.Label(mr, text='경로석 티어').pack(side='left')
        self.tier = tk.IntVar(value=1)
        ttk.Spinbox(mr, from_=1, to=16, width=4, textvariable=self.tier).pack(side='left', padx=4)
        ttk.Label(mr, text='들어간 비용(디바인)').pack(side='left')
        self.cost = tk.DoubleVar(value=0)
        ttk.Entry(mr, textvariable=self.cost, width=6).pack(side='left', padx=4)
        button(mr, '▶ 맵 시작', self.map_start).pack(side='left', padx=4)
        mr = ttk.Frame(mp)                      # end of map on its own row (buttons were cut, review 2026-12-19)
        mr.pack(fill='x', pady=(4, 0))
        self.failed = tk.BooleanVar(value=False)
        ttk.Checkbutton(mr, text='실패', variable=self.failed).pack(side='left')
        ttk.Label(mr, text='회수 경로석').pack(side='left', padx=(8, 0))
        self.back = tk.IntVar(value=0)
        ttk.Spinbox(mr, from_=0, to=9, width=3, textvariable=self.back).pack(side='left', padx=4)
        self.jackpot = tk.BooleanVar(value=False)
        ttk.Checkbutton(mr, text='대박(평균에서 빼기)', variable=self.jackpot).pack(side='left')
        button(mr, '■ 맵 끝', self.map_end).pack(side='left', padx=4)
        self.run_var = tk.StringVar(value='')
        ttk.Label(mp, textvariable=self.run_var, foreground='#e8b64c').pack(anchor='w', pady=(4, 0))
        self.loot_var = tk.StringVar(value='')
        ttk.Label(mp, textvariable=self.loot_var, foreground='#9a978f').pack(anchor='w')
        it = ttk.LabelFrame(self, text='아이템 시세 확인', padding=6)
        it.pack(fill='both', expand=True, pady=6)
        ttk.Label(it, text='아이템 평가 탭에서 넘어오거나, 여기 붙여 넣으세요:').pack(anchor='w')
        self.inp = TextBox(it, height=5, readonly=False)
        self.inp.pack(fill='x')
        rr = ttk.Frame(it)
        rr.pack(fill='x', pady=4)
        button(rr, '공식 거래소에서 비슷한 매물 검색', self.trade).pack(side='left')
        ttk.Label(it, text='거래소에서 본 가격을 한 줄에 하나씩 적으면 (예: 12 ex, 1.5 div) 중간값을 계산해요:',
                  font=FONT_B).pack(anchor='w', pady=(6, 0))
        self.quotes = TextBox(it, height=5, readonly=False)
        self.quotes.pack(fill='x')
        button(it, '가격 정리', self.summarize).pack(anchor='w', pady=4)
        self.out = TextBox(it, height=8)
        self.out.pack(fill='both', expand=True)
        self.after(500, self.refresh_runs)

    def map_start(self):
        from .. import loot_store
        try:
            cost = float(self.cost.get() or 0)
        except (tk.TclError, ValueError):
            cost = 0.0
        loot_store.start_map(self.tier.get(), cost, league=self.state.settings.league, unit='divine')
        self.failed.set(False)
        self.jackpot.set(False)
        self.back.set(0)
        self.refresh_runs()

    def map_end(self):
        from .. import loot_store
        loot_store.end_map(self.failed.get(), self.back.get(), self.jackpot.get())
        self.refresh_runs()

    def refresh_runs(self):
        from .. import loot_store
        import time as _t
        d = loot_store.load()
        cur = loot_store.current_map(d)
        sm = loot_store.summary(league=self.state.settings.league)
        txt = ''
        if cur:
            mins = (_t.time() - cur['start']) / 60
            txt = f'지금 맵: {cur["tier"]}티어 · {mins:.0f}분째 · 이번 판 획득 {fmt(loot_store.map_value(d, cur))} · '
        if sm.get('maps'):
            ph = sm.get('per_hour')
            txt += (f'최근 {sm["maps"]}판: 평균 {sm["minutes"] / max(1, sm["maps"]):.0f}분 · '
                    f'순이익 {fmt(sm["profit"])}' + (f' · 시간당 {fmt(ph)}' if ph is not None else '') +
                    f' · 회수 경로석 {sm["back"]}개' + (f' · 시세 없는 획득 {sm["unpriced"]}개(합계에서 빠짐)' if sm['unpriced'] else '')
                    + (f' · 리그·단위가 달라 빠진 값 {sm["mismatched"]}개' if sm.get('mismatched') else ''))
            if sm.get('other_maps'):
                txt += f' · 다른 리그/예전 기록 {sm["other_maps"]}판은 따로 둠'
            txt += ' (시세 단위 = poe.ninja 기준)'
        elif not cur:
            txt = '맵 시작 → 맵에서 F7로 아이템 확인 → 맵 끝을 누르면 판당·시간당 수익이 쌓여요.'
        self.run_var.set(txt)
        last = d['loot'][-5:]
        self.loot_var.set('최근 획득: ' + ' · '.join(
            f'{e["name"]}' + (f' {fmt(e["value"])}' if e.get('value') is not None else ' (시세 없음)') for e in reversed(last))
            if last else '')

    def _fill_leagues(self):
        """The list when the box opens (internet: poe.ninja's league list, nothing from the game)."""
        try:
            names = prices.league_list()
        except prices.MarketError:
            return
        if names:
            self.league_box.configure(values=names)

    def save(self):
        chosen = self.league.get().strip() or 'Standard'
        if self.league_auto.get() and chosen != self.state.settings.league:
            self.league_auto.set(False)            # picked a league by hand: stop following the season
        self.state.settings.league = chosen
        self.state.settings.league_auto = bool(self.league_auto.get())
        self.state.settings.korean_trade = bool(self.kr.get())
        self.state.settings.save()
        refresh = getattr(self.state, 'refresh_header', None)
        if refresh:
            refresh()
        self.state.status(f'리그 저장: {chosen}' + (' (자동)' if self.state.settings.league_auto else ''))

    def receive(self, item):
        if item is None:
            return
        self.item = item
        self.inp.set(item.raw)

    def _item(self):
        text = self.inp.get()
        if not text:
            return None
        try:
            self.item = evaluate.reader.read(text)
        except Exception:
            self.item = None
        return self.item

    def trade(self):
        it = self._item()
        if not it or not it.base:
            messagebox.showinfo('시세', '아이템을 먼저 붙여 넣으세요.', parent=self)
            return
        self.save()
        filters = prices.stat_filters(it)
        webbrowser.open(prices.trade_url(it, self.state.settings.league, korean=self.state.settings.korean_trade))
        self.out.clear()
        self.out.line(f'검색 조건: 베이스 + 옵션 {len(filters)}개 (수치는 90% 이상). 너무 적게 나오면 거래소에서 조건을 하나씩 끄세요.')

    def load_rates(self):
        self.save()

        def done(r):
            self.rates = r
            div = r.get('Divine Orb')
            ex = r.get('Exalted Orb')
            txt = f'디바인 {fmt(div)}' + (f' · 엑잘 {fmt(ex)}' if ex else '') + ' (poe.ninja 기준 단위)'
            self.rate_var.set(txt)
        run_bg(self, lambda: prices.currency_rates(self.state.settings.league), done, state=self.state,
               busy='환율 불러오는 중...')

    def pick_guide(self):
        """The generic order for ritual omens and expedition runes (used when no price shows), in the output box."""
        from ..market import reward_pick
        d = reward_pick.pick_tiers()
        o = self.out
        o.clear()
        o.line('의식 호의 화면: 징조 고르기 (시세가 없을 때 범용 순서)', 'bold')
        names = {v: k for k, v in reward_pick._ko_bases().items()}
        for om in d.get('omens') or []:
            t = om['tier']
            o.line(f'  {t[:1]}  {names.get(om["en"], om["en"])} ({om["en"]}) · {t[2:]}',
                   {'S': 'good', 'A': 'gold'}.get(t[:1], 'dim' if t[:1] == 'D' else None))
        for tip in d.get('ritual_tips') or []:
            o.line('  · ' + tip, 'dim')
        o.line()
        o.line('원정 유적 룬 (영어 이름 기준)', 'bold')
        for r in d.get('runes') or []:
            o.line(f'  {r["tier"]}  {r["en"]}' + (f' · {r["note"]}' if r.get('note') else ''),
                   'good' if r['tier'] == 'S' else ('bad' if r['tier'] == '피하기' else None))
        for tip in d.get('rune_tips') or []:
            o.line('  · ' + tip, 'dim')
        o.line()
        o.line(d.get('about', ''), 'dim')
        o.line('게임에서 의식 화면을 열고 F6을 누르면 화면의 징조를 poe.ninja 시세로 비교하고, 시세가 없으면 이 순서로 보여줘요.',
               'dim')

    def unique(self):
        it = self._item()
        if not it or it.rarity != 'Unique':
            messagebox.showinfo('시세', '고유 아이템을 붙여 넣으세요.', parent=self)
            return
        run_bg(self, lambda: prices.unique_price(self.state.settings.league, it),
               lambda r: self.out.line(f'{r["name"]}: {fmt(r["value"])} (매물 {r.get("listings") or "?"}개, '
                                       f'{r["source"]} {r["checked"]})', 'gold'), state=self.state)

    def summarize(self):
        div_in_ex = None
        if self.rates.get('Divine Orb') and self.rates.get('Exalted Orb'):
            div_in_ex = self.rates['Divine Orb'] / self.rates['Exalted Orb']
        try:
            q = prices.parse_quotes(self.quotes.get(), div_in_ex=div_in_ex)
        except ValueError as exc:
            messagebox.showinfo('가격 정리', str(exc), parent=self)
            return
        self.out.clear()
        self.out.line(f'중간값 {fmt(q.median_ex)} ex · 최저 {fmt(q.low_ex)} · 최고 {fmt(q.high_ex)} (가격 {q.count}개)',
                      'big', 'gold')
        if q.skipped:
            self.out.line(f'읽지 못한 줄 {q.skipped}개 (디바인 가격은 환율을 먼저 불러와야 계산돼요)', 'dim')
        self.out.line('팔 때는 중간값보다 조금 낮게, 살 때는 최저가 근처 매물부터 보세요. 시세는 빠르게 바뀌어요.', 'dim')
