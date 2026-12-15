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
        ttk.Entry(r, textvariable=self.league, width=22).pack(side='left', padx=4)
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
        self.rate_var = tk.StringVar(value='')
        ttk.Label(nin, textvariable=self.rate_var).pack(side='left', padx=8)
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

    def save(self):
        self.state.settings.league = self.league.get().strip() or 'Standard'
        self.state.settings.korean_trade = bool(self.kr.get())
        self.state.settings.save()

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
