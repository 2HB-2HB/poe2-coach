"""시세 탭: 공식 거래소 검색 링크, exile.kr 바로가기, poe.ninja 공개 시세(버튼 누를 때만), 직접 본 가격 정리."""
from __future__ import annotations

import tkinter as tk
import webbrowser
from tkinter import ttk, messagebox

from .. import evaluate
from ..market import prices
from .market_board import MarketBoard
from .common import px, COLORS, TextBox, button, run_bg, fmt, FONT_B


class MarketPage(ttk.Frame):
    title = '시세'
    icon = 'market'

    def __init__(self, parent, state):
        super().__init__(parent, padding=(10, 6, 10, 10))
        self.state = state
        # user 2026-12-21: market table first (categories, search, trends); my item / map log on the 2nd tab
        nb = ttk.Notebook(self, style='Sub.TNotebook')
        nb.pack(fill='both', expand=True)
        self.board = MarketBoard(nb, state)
        tools = ttk.Frame(nb, padding=(4, 8, 4, 4))
        nb.add(self.board, text='시세표')
        nb.add(tools, text='내 아이템 시세 · 맵 수익')
        self.tabs = nb
        self.tools_tab = tools
        self.item = None
        self.rates = {}
        # order (review 47ca6e2): item price first; league / links / map log are small or folded below it
        head = ttk.Frame(tools)
        head.pack(fill='x')
        self.league_lab = ttk.Label(head, text='', foreground=COLORS['dim'])
        self.league_lab.pack(side='left')
        self._fold_link(head, '리그·외부 링크 설정', '_set_box')

        # ---- 1. the item (main card)
        card = tk.Frame(tools, bg=COLORS['panel'], padx=18, pady=14, highlightthickness=1,
                        highlightbackground=COLORS['line'])
        card.pack(fill='x', pady=(8, 0))
        tk.Label(card, text='아이템 시세', bg=COLORS['panel'], fg=COLORS['fg'],
                 font=(FONT_B[0], FONT_B[1] + 3, 'bold'), anchor='w').pack(fill='x')
        tk.Label(card, text='게임에서는 아이템에 마우스를 올리고 F7 (아이템 평가 탭에서 넘어와도 여기로 와요)',
                 bg=COLORS['panel'], fg=COLORS['dim'], anchor='w').pack(fill='x', pady=(2, 10))
        row = tk.Frame(card, bg=COLORS['panel'])
        row.pack(fill='x')
        tk.Button(row, text='복사한 아이템 불러오기', command=self.grab, bg=COLORS['gold'], fg='#141923',
                  activebackground='#f0c869', relief='flat', font=FONT_B, padx=14, pady=5,
                  cursor='hand2').pack(side='left')
        self.trade_btn = button(row, '공식 거래소에서 비슷한 매물 보기 (브라우저)', self.trade)
        self.item_lab = tk.Label(card, text='', bg=COLORS['panel'], fg=COLORS['gold'], font=FONT_B, anchor='w',
                                 justify='left', wraplength=px(900))
        self.item_lab.pack(fill='x', pady=(10, 0))
        self.item_opts = tk.Label(card, text='', bg=COLORS['panel'], fg=COLORS['dim'], anchor='w', justify='left',
                                  wraplength=px(900))
        self.item_opts.pack(fill='x')
        # 옵션 눌러 거르기 + 검색 프로필: which mods the "similar listings" search keeps, and how strict the numbers are
        self.pick_box = tk.Frame(card, bg=COLORS['panel'])
        prof = tk.Frame(self.pick_box, bg=COLORS['panel'])
        prof.pack(fill='x', pady=(6, 2))
        tk.Label(prof, text='검색 기준:', bg=COLORS['panel'], fg=COLORS['fg']).pack(side='left')
        self.profile = tk.StringVar(value=getattr(state.settings, 'trade_profile', 'normal') or 'normal')
        for key, (_k, label) in prices.PROFILES.items():
            ttk.Radiobutton(prof, text=label, value=key, variable=self.profile,
                            command=self._profile_changed).pack(side='left', padx=(8, 0))
        self.pick_rows = tk.Frame(self.pick_box, bg=COLORS['panel'])
        self.pick_rows.pack(fill='x')
        self.picks = []
        self._fold_link(card, '직접 입력 (아이템 글·본 가격 여러 개)', '_manual_box', bg=COLORS['panel'])
        it = ttk.Frame(card)
        self._manual_box = it
        ttk.Label(it, text='아이템 글을 붙여 넣으세요:').pack(anchor='w')
        self.inp = TextBox(it, height=4, readonly=False)
        self.inp.pack(fill='x')
        ttk.Label(it, text='거래소에서 본 가격을 한 줄에 하나씩 적으면 (예: 12 ex, 1.5 div) 중간값을 계산해요:',
                  font=FONT_B).pack(anchor='w', pady=(6, 0))
        self.quotes = TextBox(it, height=4, readonly=False)
        self.quotes.pack(fill='x')
        rr = ttk.Frame(it)
        rr.pack(fill='x', pady=4)
        button(rr, '가격 정리 (직접 본 가격의 중간값)', self.summarize).pack(side='left')
        button(rr, '이 고유 아이템 공개 시세', self.unique).pack(side='left', padx=6)

        # ---- 2. map profit: one summary line, the controls folded
        mp_head = ttk.Frame(tools)
        mp_head.pack(fill='x', pady=(10, 0))
        self._fold_link(mp_head, '맵 수익 기록', '_map_box')
        self.run_var = tk.StringVar(value='')
        ttk.Label(mp_head, textvariable=self.run_var, foreground='#e8b64c', wraplength=px(900)).pack(side='left', padx=10)
        mp = ttk.Frame(tools, padding=(12, 4, 0, 0))
        self._map_box = mp
        mr = ttk.Frame(mp)
        mr.pack(fill='x')
        ttk.Label(mr, text='경로석 티어').pack(side='left')
        self.tier = tk.IntVar(value=1)
        ttk.Spinbox(mr, from_=1, to=16, width=4, textvariable=self.tier).pack(side='left', padx=4)
        ttk.Label(mr, text='들어간 비용(디바인)').pack(side='left')
        self.cost = tk.DoubleVar(value=0)
        ttk.Entry(mr, textvariable=self.cost, width=6).pack(side='left', padx=4)
        button(mr, '▶ 맵 시작', self.map_start).pack(side='left', padx=4)
        mr = ttk.Frame(mp)
        mr.pack(fill='x', pady=(4, 0))
        self.failed = tk.BooleanVar(value=False)
        ttk.Checkbutton(mr, text='실패', variable=self.failed).pack(side='left')
        ttk.Label(mr, text='회수 경로석').pack(side='left', padx=(8, 0))
        self.back = tk.IntVar(value=0)
        ttk.Spinbox(mr, from_=0, to=9, width=3, textvariable=self.back).pack(side='left', padx=4)
        self.jackpot = tk.BooleanVar(value=False)
        ttk.Checkbutton(mr, text='대박(평균에서 빼기)', variable=self.jackpot).pack(side='left')
        button(mr, '■ 맵 끝', self.map_end).pack(side='left', padx=4)
        self.loot_var = tk.StringVar(value='')
        ttk.Label(mp, text='맵 진행 중에 F7로 확인한 아이템만 이번 판 획득으로 쳐요 (확인 안 한 드롭은 안 들어가요).',
                  foreground='#9a978f').pack(anchor='w', pady=(4, 0))
        ttk.Label(mp, textvariable=self.loot_var, foreground='#9a978f').pack(anchor='w')

        # ---- 3. league, links, rates (folded)
        sb = ttk.Frame(tools, padding=(12, 4, 0, 0))
        self._set_box = sb
        r = ttk.Frame(sb)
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
        ex = ttk.Frame(sb)
        ex.pack(fill='x', pady=(6, 0))
        ttk.Label(ex, text='exile.kr (브라우저에서 열기):').pack(side='left')
        for label, url in prices.EXILE_KR.items():
            button(ex, label, lambda u=url: webbrowser.open(u)).pack(side='left', padx=3)
        nin = ttk.Frame(sb)
        nin.pack(fill='x', pady=(6, 0))
        ttk.Label(nin, text='공개 시세 (poe.ninja, 누를 때만 인터넷):').pack(side='left')
        button(nin, '화폐 환율', self.load_rates).pack(side='left', padx=3)
        button(nin, '고르기 기준표 (의식 징조·원정 룬)', self.pick_guide).pack(side='left', padx=3)
        self.rate_var = tk.StringVar(value='')
        ttk.Label(nin, textvariable=self.rate_var).pack(side='left', padx=8)

        self.out = TextBox(tools, height=8)                 # shown once something is written in it (no empty box)
        self._league_text()
        self.bind('<Map>', lambda _e: self._league_text(), add='+')
        self.after(500, self.refresh_runs)

    def _fold_link(self, parent, text, attr, bg=None):
        var = tk.StringVar(value=text + ' ▸')
        kw = {'bg': bg} if bg else {}
        lab = (tk.Label(parent, textvariable=var, fg=COLORS['blue'], cursor='hand2', **kw) if bg else
               ttk.Label(parent, textvariable=var, foreground=COLORS['blue'], cursor='hand2'))
        if bg:
            lab.pack(anchor='w', pady=(8, 0))
        else:
            lab.pack(side='left', padx=(12, 0) if parent.winfo_children()[0] is not lab else 0)

        def flip(_e=None):
            box = getattr(self, attr)
            if box.winfo_manager():
                box.pack_forget()
                var.set(text + ' ▸')
            else:
                if attr == '_manual_box':
                    box.pack(fill='x', pady=(6, 0))
                else:
                    box.pack(fill='x', after=parent)
                var.set(text + ' ▾')
        lab.bind('<Button-1>', flip)

    def _show_out(self):
        if not self.out.winfo_manager():
            self.out.pack(fill='both', expand=True, pady=(10, 0))

    def _league_text(self):
        s = self.state.settings
        self.league_lab.configure(text=f'리그: {s.league}' + (' (자동)' if s.league_auto else '') +
                                  (' · 카카오 한글 거래소' if s.korean_trade else ''))

    def grab(self):
        """One press: read the copied item and show it here (no text box step)."""
        try:
            clip = self.clipboard_get()
        except tk.TclError:
            clip = ''
        if not any(k in clip for k in ('Item Class', '아이템 종류', 'Rarity', '아이템 희귀도')):
            self.item_lab.configure(text='클립보드에 아이템이 없어요. 게임에서 아이템에 마우스를 올리고 Ctrl+C로 복사한 뒤 '
                                         '다시 눌러요.', fg=COLORS['warn'])
            return
        self.inp.set(clip)
        self._show_item(self._item())

    def _show_item(self, it):
        if not it or not it.base:
            self.item_lab.configure(text='아이템을 읽지 못했어요.', fg=COLORS['warn'])
            self.item_opts.configure(text='')
            self.trade_btn.pack_forget()
            return
        from .. import datastore
        name = ' '.join(x for x in (datastore.ko_name(it.name) if it.name and it.name != it.base else '',
                                    datastore.ko_name(it.base)) if x)
        self.item_lab.configure(text=name, fg=COLORS['gold'])
        self._fill_picks(it)
        if not self.trade_btn.winfo_manager():
            self.trade_btn.pack(side='left', padx=10)

    def _keep(self):
        return prices.PROFILES.get(self.profile.get(), prices.PROFILES['normal'])[0]

    def _profile_changed(self):
        self.state.settings.trade_profile = self.profile.get()
        self.state.settings.save()
        if self.item is not None and self.item.base:
            self._fill_picks(self.item)

    def _fill_picks(self, it):
        """One check box per searchable mod (the first 6 on, like before). Unticking a mod drops it from the
        "similar listings" search, so a too-narrow search can be widened here instead of on the trade site."""
        for w in self.pick_rows.winfo_children():
            w.destroy()
        rows = prices.filter_rows(it, self._keep())
        old = {t: v.get() for t, v, _f in self.picks}
        self.picks = []
        n_on = 0
        for text, f in rows:
            fixed = str(f.get('id', '')).startswith('implicit.')    # the base's own line, not a rolled mod
            on = old.get(text, (not fixed) and n_on < 6)
            n_on += bool(on) and not fixed
            var = tk.BooleanVar(value=on)
            label = ('[고정] ' if fixed else '') + (evaluate.moddb.ko_line(text) or text)
            # ✔ / ☐ like the craft list (the theme's box drew ☒ for "on", which read as "left out": home 1.7.3)
            lb = tk.Label(self.pick_rows, anchor='w', cursor='hand2', bg=COLORS['panel'], font=FONT_B[:1] + (FONT_B[1],))

            def paint(lb=lb, var=var, label=label, fixed=fixed):
                lb.configure(text=('✔ ' if var.get() else '☐ ') + label,
                             fg=COLORS['gold'] if var.get() else COLORS['dim'] if fixed else COLORS['fg'])

            def flip(_e=None, var=var, paint=paint):
                var.set(not var.get())
                paint()
                self._picks_changed()
            lb.bind('<Button-1>', flip)
            paint()
            lb.pack(anchor='w', fill='x')
            self.picks.append((text, var, f))
        if rows and not self.pick_box.winfo_manager():
            self.pick_box.pack(fill='x', after=self.item_opts)
        elif not rows and self.pick_box.winfo_manager():
            self.pick_box.pack_forget()
        self._picks_changed()

    def _chosen_filters(self):
        return [f for _t, v, f in self.picks if v.get()]

    def _picks_changed(self):
        n = len(self._chosen_filters())
        label = prices.PROFILES.get(self.profile.get(), prices.PROFILES['normal'])[1]
        self.item_opts.configure(text=f'비교에 쓸 조건: 베이스 + 옵션 {n}개 · {label}'
                                 + (' · 옵션을 눌러 빼거나 넣을 수 있어요' if self.picks else ''))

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
        loot_store.end_map(self.failed.get(), self.back.get(), self.jackpot.get(), confirmed=True)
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
            txt = (f'지금 맵: {cur["tier"]}티어{" (로그 추정)" if cur.get("source") == "log" else ""} · {mins:.0f}분째'
                   + (f' · 사망 {cur["deaths"]}' if cur.get('deaths') else '')
                   + f' · 이번 판 획득 {fmt(loot_store.map_value(d, cur))} · ')
        if sm.get('maps'):
            ph = sm.get('per_hour')
            txt += (f'최근 {sm["maps"]}판: 평균 {sm["minutes"] / max(1, sm["maps"]):.0f}분 · '
                    f'순이익 {fmt(sm["profit"])}' + (f' · 시간당 {fmt(ph)}' if ph is not None else '') +
                    f' · 회수 경로석 {sm["back"]}개' + (f' · 사망 {sm["deaths"]}회' if sm.get('deaths') else '') + (f' · 시세 없는 획득 {sm["unpriced"]}개(합계에서 빠짐)' if sm['unpriced'] else '')
                    + (f' · 리그·단위가 달라 빠진 값 {sm["mismatched"]}개' if sm.get('mismatched') else ''))
            if sm.get('other_maps'):
                txt += f' · 다른 리그/예전 기록 {sm["other_maps"]}판은 따로 둠'
            txt += ' (시세 단위 = poe.ninja 기준)'
        elif not cur:
            txt = '기록 없음 (펼쳐서 맵 시작)'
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
        self._league_text()
        refresh = getattr(self.state, 'refresh_header', None)
        if refresh:
            refresh()
        self.board.league_changed()
        self.state.status(f'리그 저장: {chosen}' + (' (자동)' if self.state.settings.league_auto else ''))

    def receive(self, item):
        if item is None:
            return
        self.item = item
        self.inp.set(item.raw)
        self._show_item(item)
        self.tabs.select(self.tools_tab)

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
        self._show_out()
        it = self._item()
        if not it or not it.base:
            messagebox.showinfo('시세', '아이템을 먼저 붙여 넣으세요.', parent=self)
            return
        self.save()
        if it is not self.item or not self.picks:
            self._fill_picks(it)
        filters = self._chosen_filters()
        webbrowser.open(prices.trade_url(it, self.state.settings.league, korean=self.state.settings.korean_trade,
                                         keep=self._keep(), filters=filters))
        label = prices.PROFILES.get(self.profile.get(), prices.PROFILES['normal'])[1]
        self.out.clear()
        self.out.line(f'검색 조건: 베이스 + 옵션 {len(filters)}개 · {label}. 너무 적게 나오면 옵션 체크를 하나씩 빼 보세요.')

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
        self._show_out()
        """The generic order for ritual omens and expedition runes (used when no price shows), in the output box."""
        from ..market import reward_pick
        d = reward_pick.pick_tiers()
        o = self.out
        o.clear()
        o.line('의식 호의 화면: 징조 고르기 (시세가 없을 때 범용 순서)', 'bold')
        names = {v: k for k, v in reward_pick._ko_bases().items()}
        for om in d.get('omens') or []:
            t = om['tier']
            from .. import datastore
            ko = names.get(om['en']) or datastore.ko_name(om['en'])
            o.line(f'  {t[:1]}  {ko or om["en"]} · {t[2:]}',
                   {'S': 'good', 'A': 'gold'}.get(t[:1], 'dim' if t[:1] == 'D' else None))
        for tip in d.get('ritual_tips') or []:
            o.line('  · ' + tip, 'dim')
        o.line()
        o.line('원정 유적 룬', 'bold')
        from .. import datastore
        for r in d.get('runes') or []:
            o.line(f'  {r["tier"]}  {datastore.ko_name(r["en"]) or r["en"]}' + (f' · {r["note"]}' if r.get('note') else ''),
                   'good' if r['tier'] == 'S' else ('bad' if r['tier'] == '피하기' else None))
        for tip in d.get('rune_tips') or []:
            o.line('  · ' + tip, 'dim')
        o.line()
        o.line(d.get('about', ''), 'dim')
        o.line('게임에서 의식 화면을 열고 F6을 누르면 화면의 징조를 poe.ninja 시세로 비교하고, 시세가 없으면 이 순서로 보여줘요.',
               'dim')

    def unique(self):
        self._show_out()
        it = self._item()
        if not it or it.rarity != 'Unique':
            messagebox.showinfo('시세', '고유 아이템을 붙여 넣으세요.', parent=self)
            return
        run_bg(self, lambda: prices.unique_price(self.state.settings.league, it),
               lambda r: self.out.line(f'{r["name"]}: {fmt(r["value"])} (매물 {r.get("listings") or "?"}개, '
                                       f'{r["source"]} {r["checked"]})', 'gold'), state=self.state)

    def summarize(self):
        self._show_out()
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
