"""젬 탭 (게임처럼): 스킬 젬마다 아래에 보조 젬 칸이 있고, 칸을 눌러 끼우고 빼면 PoB2가 바로 다시 계산해요.

왼쪽 = 빌드의 스킬 젬과 보조 칸 (게임 스킬 창처럼), 오른쪽 = 고른 칸에 끼울 수 있는 보조 젬 (PoB2 규칙으로
이 스킬에 붙는 것만), 아래 = 바꾸기 전과 후의 DPS·EHP. "빌드에 적용"을 누르기 전에는 원래 빌드가 그대로예요.
"""
from __future__ import annotations

import tkinter as tk
from tkinter import ttk, messagebox

from .. import datastore
from ..build import pob_code, gem_fit
from .common import TextBox, button, run_bg, fmt, signed_pct, FONT, FONT_B, COLORS

GEM_COL = {'str': ('#b8453a', '#e07a6e'), 'dex': ('#3f9a4a', '#77cf7f'), 'int': ('#3d6fc4', '#7ea6ec'),
           '': ('#8a8f99', '#c4c8cf')}
ROW_H = 92


def ko(name: str) -> str:
    return datastore.ko_name(name) or name


def both(name: str) -> str:
    k = ko(name)
    return k if k == name else f'{k} ({name})'


class GemPage(ttk.Frame):
    title = '젬'
    icon = 'gem'

    def __init__(self, parent, state):
        super().__init__(parent, padding=10)
        self.state = state
        self.work = None            # edited copy of the build xml (None = not changed)
        self.sel = (None, None)     # (group number, socket number 1..5 among supports) of the chosen socket
        self.cands = []
        self._calc_id = 0
        ttk.Label(self, text='게임 스킬 창처럼: 스킬 젬 아래 보조 젬 칸을 눌러 고르고, 오른쪽에서 두 번 클릭하면 끼워요. '
                             '끼우거나 빼면 PoB2로 바로 다시 계산해요. "빌드에 적용"을 누르기 전에는 원래 빌드 그대로예요.',
                  wraplength=1000, foreground=COLORS['dim']).pack(anchor='w')
        body = ttk.Panedwindow(self, orient='horizontal')
        body.pack(fill='both', expand=True, pady=6)

        left = ttk.Frame(body)
        body.add(left, weight=3)
        top = ttk.Frame(left)
        top.pack(fill='x')
        ttk.Label(top, text='스킬 젬과 보조 칸', font=FONT_B).pack(side='left')
        self.edited_lbl = ttk.Label(top, text='', foreground=COLORS['gold'])
        self.edited_lbl.pack(side='left', padx=8)
        button(top, '원래대로', self.reset).pack(side='right')
        button(top, '빌드에 적용', self.apply).pack(side='right', padx=4)
        cv_box = ttk.Frame(left)
        cv_box.pack(fill='both', expand=True)
        self.cv = tk.Canvas(cv_box, bg=COLORS['bg'], highlightthickness=0)
        sb = ttk.Scrollbar(cv_box, orient='vertical', command=self.cv.yview)
        self.cv.configure(yscrollcommand=sb.set)
        self.cv.pack(side='left', fill='both', expand=True)
        sb.pack(side='left', fill='y')
        self.cv.bind('<Button-1>', self._click)
        self.cv.bind('<Motion>', self._hover)
        self.cv.bind('<MouseWheel>', lambda e: self.cv.yview_scroll(-1 if e.delta > 0 else 1, 'units'))
        self.cv.bind('<Button-4>', lambda e: self.cv.yview_scroll(-1, 'units'))
        self.cv.bind('<Button-5>', lambda e: self.cv.yview_scroll(1, 'units'))
        self.cv.bind('<Configure>', lambda _e: self.draw())
        self.hits = {}              # canvas item -> (group, socket or 0 for the skill gem)
        self.hint = ttk.Label(left, text='', foreground=COLORS['dim'], wraplength=560, justify='left')
        self.hint.pack(anchor='w', fill='x', pady=(4, 0))

        right = ttk.Frame(body)
        body.add(right, weight=2)
        self.sel_lbl = ttk.Label(right, text='왼쪽에서 보조 젬 칸을 고르세요.', font=FONT_B, wraplength=420)
        self.sel_lbl.pack(anchor='w')
        sr = ttk.Frame(right)
        sr.pack(fill='x', pady=2)
        self.remove_btn = button(sr, '이 칸 비우기', self.remove)
        self.remove_btn.pack(side='left')
        ttk.Label(sr, text='젬 레벨').pack(side='left', padx=(10, 2))
        self.level = tk.IntVar(value=20)
        ttk.Spinbox(sr, from_=1, to=21, width=4, textvariable=self.level).pack(side='left')
        qr = ttk.Frame(right)
        qr.pack(fill='x', pady=2)
        ttk.Label(qr, text='검색:').pack(side='left')
        self.q = tk.StringVar()
        self.q.trace_add('write', lambda *_: self.fill_cands())
        ttk.Entry(qr, textvariable=self.q, width=22).pack(side='left', padx=4)
        self.fit_only = tk.BooleanVar(value=True)
        ttk.Checkbutton(qr, text='이 스킬에 붙는 것만', variable=self.fit_only, command=self.fill_cands).pack(side='left')
        self.lb = tk.Listbox(right, selectmode='extended', height=12)
        self.lb.pack(fill='both', expand=True)
        self.lb.bind('<Double-1>', lambda _e: self.insert())
        rr = ttk.Frame(right)
        rr.pack(fill='x', pady=2)
        button(rr, '이 칸에 끼우기', self.insert).pack(side='left')
        button(rr, '고른 후보 순위 (PoB2)', self.rank).pack(side='left', padx=4)
        self.out = TextBox(right, height=10)
        self.out.pack(fill='both', expand=True, pady=(4, 0))
        self.out.line('보조 젬 칸을 누르고, 후보를 두 번 클릭하면 끼워져요.', 'gold')
        state.on_build(self.refresh)
        self.refresh()

    # ------------------------------------------------------------------ data
    def xml(self):
        return self.work or self.state.build_xml

    def groups(self):
        x = self.xml()
        if not x:
            return []
        try:
            return pob_code.summary(x).groups
        except Exception:
            return []

    def _group(self, gi):
        return next((g for g in self.groups() if g.index == gi), None)

    @staticmethod
    def _parts(g):
        """(active gem or None, [support gems in order])"""
        act = next((x for x in g.gems if not x.support), None)
        return act, [x for x in g.gems if x.support]

    def used_elsewhere(self, name, gi):
        """POE2: each support gem can be socketed once. Group numbers that already use this support."""
        return [g.index for g in self.groups() if g.index != gi and any(x.support and x.name == name for x in g.gems)]

    # ------------------------------------------------------------------ board
    def refresh(self):
        self.work = None
        self.sel = (None, None)
        b = self.state.build
        if b and b.groups:
            self.sel = (b.main_group, 1)
        self.edited_lbl.configure(text='')
        self.draw()
        self.fill_cands()
        self.show_sel()

    def draw(self):
        c = self.cv
        c.delete('all')
        self.hits = {}
        groups = [g for g in self.groups() if any(not x.support for x in g.gems)]
        if not groups:
            c.create_text(20, 30, anchor='w', text='빌드를 불러오면 스킬 젬이 여기 나와요.', fill=COLORS['dim'], font=FONT)
            c.configure(scrollregion=(0, 0, 400, 100))
            return
        main = getattr(self.state.build, 'main_group', None)
        y = 10
        width = max(420, c.winfo_width())
        for g in groups:
            act, sups = self._parts(g)
            data = gem_fit.gem_data(act.gem_id, act.name) if act else None
            dark, light = GEM_COL[gem_fit.colour(data)]
            chosen_row = self.sel[0] == g.index
            c.create_rectangle(6, y, width - 8, y + ROW_H - 8, fill=COLORS['panel'],
                               outline=COLORS['gold'] if chosen_row else COLORS['line'], width=2 if chosen_row else 1)
            # skill gem: a hexagon like the game's gem
            cx, cy, r = 42, y + 30, 20
            pts = [cx - r, cy, cx - r / 2, cy - r * 0.87, cx + r / 2, cy - r * 0.87, cx + r, cy, cx + r / 2,
                   cy + r * 0.87, cx - r / 2, cy + r * 0.87]
            it = c.create_polygon(pts, fill=dark, outline=light, width=2)
            self.hits[it] = (g.index, 0)
            name = both(act.name) if act else g.title
            off = '' if act is None or act.enabled else '  (꺼짐)'
            c.create_text(72, y + 20, anchor='w', text=name + off, fill=COLORS['fg'], font=FONT_B)
            lv = f'레벨 {act.level}' + (f' · 품질 {act.quality}' if act and act.quality else '') if act else ''
            c.create_text(72, y + 38, anchor='w', text=lv + ('   ★ 주 스킬' if g.index == main else ''),
                          fill=COLORS['dim'], font=FONT)
            # support sockets under it
            sx = 72
            for si in range(1, gem_fit.MAX_SUPPORTS + 1):
                x0, y0 = sx + (si - 1) * 36, y + 52
                sup = sups[si - 1] if si <= len(sups) else None
                picked = self.sel == (g.index, si)
                if sup is not None:
                    sd = gem_fit.gem_data(sup.gem_id, sup.name)
                    d2, l2 = GEM_COL[gem_fit.colour(sd)]
                    fill, line = (d2, l2) if sup.enabled else ('#3a3f48', l2)
                else:
                    fill, line = COLORS['input'], '#4a5568'
                it = c.create_oval(x0, y0, x0 + 26, y0 + 26, fill=fill, outline=COLORS['gold'] if picked else line,
                                   width=3 if picked else 2)
                self.hits[it] = (g.index, si)
                if sup is None:
                    t = c.create_text(x0 + 13, y0 + 13, text='+', fill='#6b7689', font=FONT_B)
                    self.hits[t] = (g.index, si)
                if si > 1:
                    c.create_line(x0 - 10, y0 + 13, x0, y0 + 13, fill='#4a5568', width=2)
            if sups:
                names = ', '.join(ko(s.name) for s in sups)
                c.create_text(sx + gem_fit.MAX_SUPPORTS * 36 + 6, y + 65, anchor='w', text=names, fill=COLORS['dim'],
                              font=(FONT[0], 9), width=max(80, width - (sx + gem_fit.MAX_SUPPORTS * 36 + 20)))
            y += ROW_H
        c.configure(scrollregion=(0, 0, width, y + 10))

    def _item_at(self, e):
        x, y = self.cv.canvasx(e.x), self.cv.canvasy(e.y)
        for it in reversed(self.cv.find_overlapping(x - 2, y - 2, x + 2, y + 2)):
            if it in self.hits:
                return self.hits[it]
        return None

    def _click(self, e):
        hit = self._item_at(e)
        if not hit:
            return
        gi, si = hit
        g = self._group(gi)
        if g is None:
            return
        _act, sups = self._parts(g)
        if si == 0:
            si = min(len(sups) + 1, gem_fit.MAX_SUPPORTS)      # skill gem: pick its first empty socket
        elif si > len(sups) + 1:
            si = len(sups) + 1                                  # empty sockets fill from the left
        self.sel = (gi, si)
        self.draw()
        self.fill_cands()
        self.show_sel()

    def _hover(self, e):
        hit = self._item_at(e)
        if not hit:
            self.hint.configure(text='')
            return
        gi, si = hit
        g = self._group(gi)
        if g is None:
            return
        act, sups = self._parts(g)
        if si == 0:
            self.hint.configure(text=f'{both(act.name) if act else g.title}: 누르면 빈 보조 칸을 골라요.')
        elif si <= len(sups):
            self.hint.configure(text=f'보조 {si}: {both(sups[si - 1].name)} · 레벨 {sups[si - 1].level} (누르면 바꾸기/빼기)')
        else:
            self.hint.configure(text='빈 칸: 누르고 오른쪽 후보를 두 번 클릭하면 끼워요. 칸 수는 보석공의 오브로 늘려요 (최대 5).')

    # ------------------------------------------------------------------ right side
    def show_sel(self):
        gi, si = self.sel
        g = self._group(gi) if gi else None
        if g is None:
            self.sel_lbl.configure(text='왼쪽에서 보조 젬 칸을 고르세요.')
            return
        act, sups = self._parts(g)
        cur = sups[si - 1] if si and si <= len(sups) else None
        skill = ko(act.name) if act else g.title
        if cur:
            self.sel_lbl.configure(text=f'{skill} · 보조 {si}: {ko(cur.name)} → 바꿀 젬을 두 번 클릭')
        else:
            self.sel_lbl.configure(text=f'{skill} · 보조 {si} (빈 칸) → 끼울 젬을 두 번 클릭')
        self.remove_btn.state(['!disabled'] if cur else ['disabled'])

    def fill_cands(self):
        self.lb.delete(0, 'end')
        self.cands = []
        gi, si = self.sel
        g = self._group(gi) if gi else None
        q = self.q.get().strip().casefold()
        act, sups = self._parts(g) if g else (None, [])
        act_eff = gem_fit.effect_id(gem_fit.gem_data(act.gem_id, act.name)) if act else ''
        others = [gem_fit.effect_id(gem_fit.gem_data(s.gem_id, s.name)) for i, s in enumerate(sups, 1) if i != si]
        if act_eff and self.fit_only.get():
            pool = gem_fit.supports_for(act_eff, others)
        else:
            seen, pool = set(), []
            for x in gem_fit._gems():
                if x.get('support') and x['name'] not in seen:
                    seen.add(x['name'])
                    pool.append(x)
        here = {s.name for s in sups}
        rows = []
        for x in pool:
            k = ko(x['name'])
            if q and q not in k.casefold() and q not in x['name'].casefold():
                continue
            note = ''
            if x['name'] in here:
                note = '  · 이 스킬에 이미 있음'
            elif g is not None and self.used_elsewhere(x['name'], g.index):
                note = '  · 다른 스킬에 씀 (보조 젬은 한 번만)'
            rows.append((k, x, note))
        rows.sort(key=lambda r: r[0])
        for k, x, note in rows:
            self.cands.append(x)
            self.lb.insert('end', (k if k == x['name'] else f'{k} ({x["name"]})') + note)
            if note:
                self.lb.itemconfigure('end', foreground=COLORS['dim'])

    def _level_for(self, gem):
        try:
            lv = int(self.level.get())
        except (tk.TclError, ValueError):
            lv = 20
        return max(1, min(lv, int(gem.get('maxLevel') or 20)))

    def _gem_pos(self, g, si):
        """1-based position of support #si inside the group's Gem list (None = add at the end)."""
        n = 0
        for x in g.gems:
            if x.support:
                n += 1
                if n == si:
                    return x.index
        return None

    def insert(self):
        gi, si = self.sel
        g = self._group(gi) if gi else None
        sel = self.lb.curselection()
        if g is None or not sel or not self.xml():
            return
        gem = self.cands[sel[0]]
        _act, sups = self._parts(g)
        if gem['name'] in {s.name for i, s in enumerate(sups, 1) if i != si}:
            self.out.clear()
            self.out.line('같은 보조 젬은 한 스킬에 한 번만 끼울 수 있어요.', 'warn')
            return
        if si > len(sups) and len(sups) >= gem_fit.MAX_SUPPORTS:
            self.out.clear()
            self.out.line(f'보조 칸은 최대 {gem_fit.MAX_SUPPORTS}개예요. 다른 칸을 비우고 끼우세요.', 'warn')
            return
        pos = self._gem_pos(g, si) if si <= len(sups) else None
        try:
            self.work = pob_code.with_gem(self.xml(), g.index, pos, gem, self._level_for(gem))
        except Exception as exc:
            messagebox.showwarning('젬', str(exc), parent=self)
            return
        self.sel = (gi, min(si if pos else len(sups) + 1, gem_fit.MAX_SUPPORTS))
        self._changed()

    def remove(self):
        gi, si = self.sel
        g = self._group(gi) if gi else None
        if g is None:
            return
        pos = self._gem_pos(g, si)
        if pos is None:
            return
        self.work = pob_code.remove_gem(self.xml(), g.index, pos)
        self._changed()

    def _changed(self):
        self.edited_lbl.configure(text='● 바꾼 상태 (아직 빌드에 적용 안 함)')
        self.draw()
        self.fill_cands()
        self.show_sel()
        self.calc()

    def reset(self):
        self.work = None
        self.edited_lbl.configure(text='')
        self.draw()
        self.fill_cands()
        self.show_sel()
        self.out.clear()
        self.out.line('원래 빌드로 되돌렸어요.', 'dim')

    def apply(self):
        if not self.work:
            self.out.clear()
            self.out.line('바꾼 게 없어요.', 'dim')
            return
        xml = self.work
        try:
            summary = pob_code.summary(xml)
        except Exception as exc:
            messagebox.showwarning('젬', str(exc), parent=self)
            return
        self.state.set_build(xml, summary, gear=False)    # refresh() runs through on_build and clears self.work
        self.out.clear()
        self.out.line('바꾼 젬을 지금 빌드에 적용했어요. 빌드 탭에서 다시 불러오면 원래 빌드로 돌아가요.', 'good')

    # ------------------------------------------------------------------ PoB2
    def calc(self):
        base, work = self.state.build_xml, self.work
        if not base or not work:
            return
        self._calc_id += 1
        my = self._calc_id
        eng = self.state.engine()
        self.out.clear()
        self.out.line('PoB2로 계산 중...', 'dim')

        def done(res):
            if my != self._calc_id:
                return                                    # a newer change is being calculated
            self._show_pair(res)
        run_bg(self, lambda: eng.evaluate([base, work]), done, state=self.state, busy='젬 바꾼 결과 계산 중...')

    def _show_pair(self, res):
        o = self.out
        o.clear()
        a, b = res[0], res[1]
        if a.get('error') or b.get('error'):
            o.line('계산하지 못했어요: ' + (a.get('message') or b.get('message') or ''), 'bad')
            return
        sa, sb = a['stats'], b['stats']
        d = (sb.get('CombinedDPS', 0) / sa['CombinedDPS'] - 1) * 100 if sa.get('CombinedDPS') else None
        e = (sb.get('TotalEHP', 0) / sa['TotalEHP'] - 1) * 100 if sa.get('TotalEHP') else None
        tag = 'good' if d and d > 0.5 else ('bad' if d is not None and d < -0.5 else 'gold')
        o.line(f'DPS {fmt(sa.get("CombinedDPS"))} → {fmt(sb.get("CombinedDPS"))}'
               + (f' ({signed_pct(d)})' if d is not None else ''), 'big', tag)
        o.line(f'EHP {fmt(sa.get("TotalEHP"))} → {fmt(sb.get("TotalEHP"))}' + (f' ({signed_pct(e)})' if e is not None else ''))
        if d is not None and abs(d) < 0.05:
            o.line('DPS가 그대로예요: 이 스킬의 DPS에 영향이 없는 보조이거나, 주 스킬이 아닌 그룹이에요.', 'dim')
        o.line('정신력·마나가 모자라면 게임에서는 못 쓸 수 있어요.', 'dim')

    def rank(self):
        """Every selected candidate in the chosen socket, ranked by PoB2 DPS (like the old compare tab)."""
        gi, si = self.sel
        g = self._group(gi) if gi else None
        picks = [self.cands[i] for i in self.lb.curselection()][:40]
        if g is None or not picks or not self.xml():
            messagebox.showinfo('젬', '보조 칸을 고르고, 오른쪽 후보를 여러 개 (Ctrl/Shift) 골라 주세요.', parent=self)
            return
        _act, sups = self._parts(g)
        pos = self._gem_pos(g, si) if si <= len(sups) else None
        xml = self.xml()
        try:
            variants = [pob_code.with_gem(xml, g.index, pos, gem, self._level_for(gem)) for gem in picks]
        except Exception as exc:
            messagebox.showwarning('젬', str(exc), parent=self)
            return
        eng = self.state.engine()
        run_bg(self, lambda: eng.evaluate([xml] + variants), lambda res: self._show_rank(picks, res),
               state=self.state, busy=f'PoB2로 {len(picks)}개 비교 중...')

    def _show_rank(self, picks, res):
        o = self.out
        o.clear()
        base = res[0]
        if base.get('error'):
            o.line('지금 구성을 계산하지 못했어요: ' + base.get('message', ''), 'bad')
            return
        b = base['stats']
        o.line(f'지금: DPS {fmt(b.get("CombinedDPS"))} · EHP {fmt(b.get("TotalEHP"))}', 'bold')
        rows = []
        for gem, r in zip(picks, res[1:]):
            if r.get('error'):
                rows.append((-1e9, gem, None))
                continue
            s = r['stats']
            d = (s.get('CombinedDPS', 0) / b['CombinedDPS'] - 1) * 100 if b.get('CombinedDPS') else 0
            rows.append((d, gem, s))
        rows.sort(key=lambda x: -x[0])
        for d, gem, s in rows:
            if s is None:
                o.line(f'  {ko(gem["name"])}: 계산 실패', 'dim')
                continue
            tag = 'good' if d > 0.5 else ('bad' if d < -0.5 else 'dim')
            o.line(f'  {ko(gem["name"])}: DPS {fmt(s.get("CombinedDPS"))} ({signed_pct(d)})', tag)
        o.line('두 번 클릭하면 그 젬을 이 칸에 끼워요.', 'dim')
