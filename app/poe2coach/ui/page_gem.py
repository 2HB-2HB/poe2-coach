"""젬 탭 (게임처럼): 스킬 젬마다 아래에 보조 젬 칸이 있고, 칸을 눌러 끼우고 빼면 PoB2가 바로 다시 계산해요.

왼쪽 = 빌드의 스킬 젬과 보조 칸 (게임 스킬 창처럼), 오른쪽 = 고른 칸에 끼울 수 있는 보조 젬 (PoB2 규칙으로
이 스킬에 붙는 것만), 아래 = 바꾸기 전과 후의 DPS·EHP. "빌드에 적용"을 누르기 전에는 원래 빌드가 그대로예요.
"""
from __future__ import annotations

import tkinter as tk
from tkinter import ttk, messagebox

from .. import datastore
from ..build import pob_code, gem_fit
from .common import px, TextBox, button, run_bg, fmt, signed_pct, FONT_B, COLORS

from .gem_board import SkillBoard, ko, both, parts
from .game_icons import Icons
from .gem_tip import GemTip




_usage = None


def _bare(name: str) -> str:
    return name[:-8] if name.endswith(' Support') else name


def support_usage(skill: str) -> dict:
    """Support name -> % of poe.ninja characters (lvl 85+, current league) using this skill that link it."""
    global _usage
    if _usage is None:
        try:
            _usage = datastore.load('support_usage.json').get('skills', {})
        except Exception:                                   # noqa: BLE001 - optional data
            _usage = {}
    s = _usage.get(skill) or _usage.get(_bare(skill)) or {}
    return {x['en']: x['usage_pct'] for x in s.get('supports', [])}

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
        self.gain = {}               # gem name -> DPS change % in the chosen socket (PoB2), for gain_key only
        self.gain_key = None
        ttk.Label(self, text='게임 스킬 창처럼: 스킬 칸 아무 데나 누르면 그 스킬, 보조 젬 칸을 누르면 그 칸을 골라요. 오른쪽 후보를 두 번 '
                             '클릭하면 끼우고, 끼운 보조 젬을 마우스 오른쪽 버튼으로 누르면 빠져요. '
                             '끼우거나 빼면 PoB2로 바로 다시 계산해요. "빌드에 적용"을 누르기 전에는 원래 빌드 그대로예요.',
                  wraplength=px(1000), foreground=COLORS['dim']).pack(anchor='w')
        body = ttk.Panedwindow(self, orient='horizontal')
        body.pack(fill='both', expand=True, pady=6)

        left = ttk.Frame(body)
        body.add(left, weight=3)
        top = ttk.Frame(left)
        top.pack(fill='x')
        ttk.Label(top, text='스킬 젬과 보조 칸', font=FONT_B).pack(side='left')
        self.edited_lbl = ttk.Label(top, text='', foreground=COLORS['gold'])
        self.edited_lbl.pack(side='left', padx=8)
        self.board = SkillBoard(left, on_click=self._pick, on_hover=self._hover, on_right=self._right_remove)
        self.board.pack(fill='both', expand=True)
        bb = ttk.Frame(left)                         # shown only while there is an unapplied change (UI review)
        self.apply_bar = bb
        button(bb, '빌드에 적용', self.apply).pack(side='left')
        button(bb, '원래대로', self.reset).pack(side='left', padx=4)
        self.hint = ttk.Label(left, text='', foreground=COLORS['dim'], wraplength=px(560), justify='left')
        self.hint.pack(anchor='w', fill='x', pady=(4, 0))

        right = ttk.Frame(body)
        body.add(right, weight=2)
        self.sel_lbl = ttk.Label(right, text='왼쪽에서 보조 젬 칸을 고르세요.', font=FONT_B, wraplength=px(420))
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
        lf = ttk.Frame(right)
        lf.pack(fill='both', expand=True)
        self.lb = ttk.Treeview(lf, show='tree', selectmode='extended', height=12, style='Gem.Treeview')
        ttk.Style(self).configure('Gem.Treeview', rowheight=px(30))
        lsb = ttk.Scrollbar(lf, orient='vertical', command=self.lb.yview)
        self.lb.configure(yscrollcommand=lsb.set)
        self.lb.pack(side='left', fill='both', expand=True)
        lsb.pack(side='left', fill='y')
        self.lb.tag_configure('dim', foreground=COLORS['dim'])
        self.lb.tag_configure('good', foreground=COLORS['good'])
        self.lb.tag_configure('bad', foreground=COLORS['bad'])
        self.lb.tag_configure('pop', foreground=COLORS['gold'])
        self.lb.bind('<Double-1>', lambda _e: self.insert())
        self.lb_tip = GemTip(self.lb)
        self.lb.bind('<Motion>', self._cand_tip)
        self.lb.bind('<Leave>', lambda _e: self.lb_tip.hide())
        self.icons = Icons(self)
        self.blank = tk.PhotoImage(master=self, width=26, height=26)      # keeps names lined up without art
        rr = ttk.Frame(right)
        rr.pack(fill='x', pady=2)
        button(rr, '이 칸에 끼우기', self.insert).pack(side='left')
        button(rr, '후보 DPS 계산 (최대 120개, PoB2)', lambda: self.rank(every=True)).pack(side='left', padx=4)
        button(rr, '고른 후보만', self.rank).pack(side='left')
        self.out = TextBox(right, height=10)
        self.out.pack(fill='both', expand=True, pady=(4, 0))
        self.out.line('보조 젬 칸을 누르고, 후보를 두 번 클릭하면 끼워져요.', 'gold')
        self.out.line('★ 인기 % = poe.ninja(지금 리그, 85레벨 이상)에서 이 스킬과 같이 낀 비율이에요. 인기 순서는 '
                      'DPS가 오른다는 뜻이 아니에요. DPS 변화는 "후보 DPS 계산"을 누르면 "(PoB2 계산)"으로 따로 나와요.', 'dim')
        self.out.line('회색 줄(맨 아래) = 이 스킬에 이미 있거나, 같은 종류가 있거나, 붙는지 확인 못 한 젬이에요 (줄 끝에 이유).',
                      'dim')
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
        return parts(g)

    def used_elsewhere(self, name, gi):
        """Group numbers (other than gi) that already use this support. Normal supports may repeat across skills
        in 1.0; only lineage gems are flagged, as unconfirmed."""
        return [g.index for g in self.groups() if g.index != gi and any(x.support and x.name == name for x in g.gems)]

    # ------------------------------------------------------------------ board
    def _new_request(self) -> int:
        """Every calculation, undo, apply and build change gets a new number; a late answer from an older one
        is dropped, so the result box only shows the last thing asked for."""
        self._calc_id += 1
        return self._calc_id

    def refresh(self):
        self._new_request()
        self.work = None
        self.sel = (None, None)
        b = self.state.build
        if b and b.groups:
            self.sel = (b.main_group, 1)
        self._edited(False)
        self.draw()
        self.fill_cands()
        self.show_sel()

    def draw(self):
        self.board.set(self.groups(), getattr(self.state.build, 'main_group', None), self.sel)

    def _pick(self, gi, si):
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

    def _hover(self, hit):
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
            self.hint.configure(text=f'보조 {si}: {both(sups[si - 1].name)} · 레벨 {sups[si - 1].level} (누르면 바꾸기 · 오른쪽 클릭이면 빼기)')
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
        self.lb.delete(*self.lb.get_children())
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
            elif self.clash_note(x, others):
                note = self.clash_note(x, others)
            elif g is not None and gem_fit.is_lineage(gem_fit.effect_id(x)) and self.used_elsewhere(x['name'], g.index):
                note = '  · 혈통 젬: 다른 스킬에도 있음 (여러 스킬에 써도 되는지 확인 못함)'
            elif act_eff and gem_fit.can_support(gem_fit.effect_id(x), act_eff, others) is None:
                note = '  · 붙는지 확인 못함 (규칙 정보 없음)'
            rows.append((k, x, note))
        gains = self.gain if self.gain_key == self._gain_key() else {}
        usage = support_usage(act.name) if act is not None else {}
        # rows that can't go in as they are (already there, same kind, fit unknown) go to the bottom (review 12/19)
        if gains:                                            # calculated: best DPS first, then the rest by name
            rows.sort(key=lambda r: (bool(r[2]), -gains[r[1]['name']] if r[1]['name'] in gains else 1e9, r[0]))
        else:                                                # most-used with this skill first (poe.ninja), then by name
            rows.sort(key=lambda r: (bool(r[2]), -usage.get(_bare(r[1]['name']), -1), r[0]))
        for k, x, note in rows:
            d = gains.get(x['name'])
            if d is not None:
                note = ('   · 변화 없음' if abs(d) < 0.05 else
                        f'   {"▲" if d > 0 else "▼"} DPS {signed_pct(d)} (PoB2 계산)') + note
            warn = bool(note) and d is None                  # a caution note (clash, unverified fit): grey
            u = usage.get(_bare(x['name']))
            if u is not None and u >= 5:
                note = f'   ★ 인기 {u:.0f}%' + note
            self.cands.append(x)
            pic = self.icons.gem(x['name'], 26, round_=True) or self.blank
            unsure = '확인 못함' in note                    # numbers alone must not read as "fits for sure"
            if d is not None and unsure:
                note += ' (수치는 끼웠다고 가정한 계산)'
            tag = ('dim',) if unsure else ('pop',) if d is None and u is not None and u >= 20 and '  · ' not in note \
                else ('good',) if d is not None and d > 0.5 else ('dim',) if warn else \
                ('bad',) if d is not None and d < -0.5 else ()
            self.lb.insert('', 'end', iid=str(len(self.cands) - 1), image=pic or '', tags=tag,
                           text=' ' + (k if k == x['name'] else f'{k} ({x["name"]})') + note)

    @staticmethod
    def clash_note(gem, others) -> str:
        why = gem_fit.same_skill_clash(gem_fit.effect_id(gem), others)
        if why == 'same':
            return '  · 이 스킬에 이미 있음'
        if why == 'family':
            return '  · 같은 종류 보조 젬이 이 스킬에 있음 (종류마다 하나만)'
        return ''

    def _others(self, g, si) -> list:
        _act, sups = self._parts(g)
        return [gem_fit.effect_id(gem_fit.gem_data(s.gem_id, s.name)) for i, s in enumerate(sups, 1) if i != si]

    def _cand_tip(self, e):
        row = self.lb.identify_row(e.y)
        if not row or not row.isdigit() or int(row) >= len(self.cands):
            self.lb_tip.hide()
            return
        self.lb_tip.show(self.cands[int(row)]['name'], e.x_root, e.y_root)

    def picked(self) -> list:
        return sorted(int(i) for i in self.lb.selection())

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
        sel = self.picked()
        if g is None or not sel or not self.xml():
            return
        gem = self.cands[sel[0]]
        _act, sups = self._parts(g)
        clash = gem_fit.same_skill_clash(gem_fit.effect_id(gem), self._others(g, si))
        if gem['name'] in {s.name for i, s in enumerate(sups, 1) if i != si} or clash:
            self.out.clear()
            self.out.line('같은 보조 젬이나 같은 종류(예: 빠른 공격 I·II)는 한 스킬에 하나만 끼울 수 있어요. '
                          '다른 스킬에는 같은 젬을 또 써도 돼요.', 'warn')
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

    def _right_remove(self, gi, si):
        g = self._group(gi)
        if g is None:
            return
        _act, sups = self._parts(g)
        if si > len(sups):
            return                                           # empty socket: nothing to take out
        self.sel = (gi, si)
        self.remove()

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
        self._edited(True)
        self.draw()
        self.fill_cands()
        self.show_sel()
        self.calc()

    def _edited(self, on):
        self.edited_lbl.configure(text='● 바꾼 상태 (아직 빌드에 적용 안 함)' if on else '')
        if on and not self.apply_bar.winfo_manager():
            self.apply_bar.pack(fill='x', pady=(4, 0), before=self.hint)
        elif not on and self.apply_bar.winfo_manager():
            self.apply_bar.pack_forget()

    def reset(self):
        self._new_request()
        self.work = None
        self._edited(False)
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
        self._new_request()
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
        my = self._new_request()
        eng = self.state.engine()
        self.out.clear()
        self.out.line('PoB2로 계산 중...', 'dim')

        def current():
            return my == self._calc_id and self.work is work and self.state.build_xml is base

        def done(res):
            if current():                                 # else a newer change / undo / build replaced it
                self._show_pair(res)

        def fail(msg):
            if current():
                self.out.clear()
                self.out.line('PoB2 계산을 못 했어요: ' + msg, 'bad')
        run_bg(self, lambda: eng.evaluate([base, work]), done, fail, state=self.state, busy='젬 바꾼 결과 계산 중...')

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

    def _basis(self) -> str:
        """What the DPS numbers are measured on (review: say which skill / socket the result is for)."""
        gi, si = self.sel
        g = self._group(gi) if gi else None
        if g is None:
            return ''
        act, _sups = self._parts(g)
        name = ko(act.name) if act is not None else f'{gi}번 그룹'
        main = getattr(self.state.build, 'main_group', None)
        txt = f'기준: {name}의 {si}번 보조 칸에 넣었을 때, PoB2 주 스킬 DPS로 비교'
        if main is not None and main != gi:
            txt += ' · 이 스킬은 주 스킬이 아니라서 대부분 변화 없음으로 나와요'
        return txt

    def _gain_key(self):
        xml = self.xml() or b''
        try:
            lv = self.level.get()
        except tk.TclError:
            lv = ''
        return (self.sel, str(lv), len(xml), hash(xml))   # candidate level too: a level change voids old numbers

    def rank(self, every=False):
        """Candidates in the chosen socket ranked by PoB2 DPS; every=True: all listed candidates (each line then
        shows its DPS change). Several calculations at once, so it can take a while."""
        gi, si = self.sel
        g = self._group(gi) if gi else None
        cap = 120 if every else 40
        picks = list(self.cands) if every else [self.cands[i] for i in self.picked()]
        if g is None or not picks or not self.xml():
            messagebox.showinfo('젬', '보조 칸을 고르고, 오른쪽 후보를 여러 개 (Ctrl/Shift) 골라 주세요.', parent=self)
            return
        here = {s.name for s in self._parts(g)[1]}
        _act, sups = self._parts(g)
        others = self._others(g, si)
        listed = len(picks)
        picks = [x for x in picks if x['name'] not in here
                 and not gem_fit.same_skill_clash(gem_fit.effect_id(x), others)]   # filter first, then cap
        skipped = listed - len(picks)
        left_out = max(0, len(picks) - cap)
        picks = picks[:cap]
        self.rank_note = (f'목록 {listed}개 중 {len(picks)}개 비교'
                          + (f' · 이미 있거나 같은 종류라 제외 {skipped}개' if skipped else '')
                          + (f' · 최대 {cap}개까지라 계산 안 함 {left_out}개' if left_out else ''))
        if not picks:
            self.out.clear()
            self.out.line('고른 후보가 모두 이 스킬의 다른 보조 젬과 같은 종류예요.', 'warn')
            return
        pos = self._gem_pos(g, si) if si <= len(sups) else None
        xml = self.xml()
        try:
            variants = [pob_code.with_gem(xml, g.index, pos, gem, self._level_for(gem)) for gem in picks]
        except Exception as exc:
            messagebox.showwarning('젬', str(exc), parent=self)
            return
        eng = self.state.engine()
        my, key = self._new_request(), self._gain_key()      # socket, level and build fixed at the start
        act_eff = gem_fit.effect_id(gem_fit.gem_data(_act.gem_id, _act.name)) if _act else ''
        unsure = {x['name'] for x in picks
                  if act_eff and gem_fit.can_support(gem_fit.effect_id(x), act_eff, others) is None}
        self.out.clear()
        self.out.line(f'PoB2로 후보 {len(picks)}개 비교 중...', 'dim')

        def current():
            return my == self._calc_id and self._gain_key() == key

        def done(res):
            if current():
                self._show_rank(picks, res, key, unsure)

        def fail(msg):
            if current():
                self.out.clear()
                self.out.line('PoB2 계산을 못 했어요: ' + msg, 'bad')
        run_bg(self, lambda: eng.evaluate([xml] + variants), done, fail,
               state=self.state, busy=f'PoB2로 {len(picks)}개 비교 중...')

    def _show_rank(self, picks, res, key=None, unsure=frozenset()):
        o = self.out
        o.clear()
        base = res[0]
        if base.get('error'):
            o.line('지금 구성을 계산하지 못했어요: ' + base.get('message', ''), 'bad')
            return
        b = base['stats']
        o.line(f'지금: DPS {fmt(b.get("CombinedDPS"))} · EHP {fmt(b.get("TotalEHP"))}', 'bold')
        o.line(self._basis(), 'dim')
        o.line(getattr(self, 'rank_note', ''), 'dim')
        key = key or self._gain_key()
        if self.gain_key != key:
            self.gain = {}
        self.gain_key = key                                 # numbers are stored under the level they were run at
        rows = []
        for gem, r in zip(picks, res[1:]):
            if r.get('error'):
                rows.append((-1e9, gem, None))
                continue
            s = r['stats']
            d = (s.get('CombinedDPS', 0) / b['CombinedDPS'] - 1) * 100 if b.get('CombinedDPS') else 0
            rows.append((d, gem, s))
            self.gain[gem['name']] = d
        rows.sort(key=lambda x: -x[0])
        self.fill_cands()                                  # the list now shows each candidate's DPS change
        for d, gem, s in rows:
            if s is None:
                o.line(f'  {ko(gem["name"])}: 계산 실패', 'dim')
                continue
            maybe = gem['name'] in unsure                   # fit not confirmed: never a green verdict
            tag = 'dim' if maybe else 'good' if d > 0.5 else ('bad' if d < -0.5 else 'dim')
            change = '이 계산 기준에서 변화 없음' if abs(d) < 0.05 else signed_pct(d)
            o.line(f'  {ko(gem["name"])}: DPS {fmt(s.get("CombinedDPS"))} ({change})'
                   + (' · 붙는지 확인 못함 (끼웠다고 가정)' if maybe else ''), tag)
        o.line('두 번 클릭하면 그 젬을 이 칸에 끼워요.', 'dim')
