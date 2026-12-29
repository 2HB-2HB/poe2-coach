"""제작 코치 탭 (가장 중요한 화면).

흐름: 아이템 붙여넣기 -> 원하는 옵션(목표) 고르기 -> "지금 할 일" 확인 -> 게임에서 그대로 하기 ->
결과 아이템을 다시 복사해 붙여넣기 -> 다음 할 일. 목표는 베이스별로 기억해요.
"""
from __future__ import annotations

import json
import re
import time
import tkinter as tk
from tkinter import ttk, messagebox

from .. import paths
from ..craft import coach, moddb, recipes as R
from ..items import reader
from ..datastore import ko_name as _ko_name
from .common import px, TextBox, button, FONT, FONT_BIG, FONT_B, COLORS, FlowFrame
from .game_icons import Icons

PRESETS = [('생명력+저항', ('life', 'res')), ('이동 속도', ('move',)), ('물리 무기', ('phys', 'aspd')),
           ('투사체', ('proj',)), ('치명타', ('crit',)), ('에너지 보호막', ('es',)), ('주문', ('spell',))]
VERDICT_TAG = {'완성': 'good', '진행': 'gold', '중단': 'bad', '베이스 교체': 'bad', '확인 필요': 'warn', '구매 검토': 'warn', '희귀 재화 필요': 'warn', '목표 고르기': 'gold'}


def _targets_file(kind='real'):
    """Wanted mods per base. Practice (sim) targets live in their own file so practising never changes the
    targets of the real item (review 59c0ac0)."""
    return paths.user_dir() / ('craft_targets_sim.json' if kind == 'sim' else 'craft_targets.json')


def _load_saved(kind='real'):
    try:
        return json.loads(_targets_file(kind).read_text(encoding='utf-8'))
    except (OSError, ValueError):
        return {}


def item_facts(state):
    """What the recipe step checks need to know about the item (R.mark_warn); None = no item read."""
    if state is None or getattr(state, 'base', None) is None:
        return None
    return {'base_type': state.base.type, 'ilvl': int(state.ilvl or 0),
            'fractured': any(s.fractured for s in state.slots)}


def datastore_ko(name):
    return _ko_name(name) or name or '?'


# recorded routes: states the copy can't place on one step (recipes.route_now), said instead of a ▶ step
ROUTE_STATE = {
    'unsure': '현재 단계 미확인: 복사본으로는 어느 단계인지 몰라요 (예: 카오스로 한 줄을 굴리는 중인지, 끝내고 다시 '
              '채우는 중인지). 맞는 단계를 직접 보고 하세요.',
    'fracture_miss': '분열이 원하는 줄에 안 붙었어요: 이 제작법대로는 계속할 수 없어요. 지금 상태로 쓰거나, 팔거나, '
                     '목표를 바꾸거나, 새 베이스로 가요.',
    'mark_fractured': '이 아이템엔 분열된 옵션이 있어서 제련의 징표를 못 써요 (poe2db: 분열 옵션이 있는 아이템엔 징표 불가). '
                      '이 제작법의 징표 단계는 할 수 없어요: 징표 없이 갈 수 있는 다른 제작법을 고르거나, 지금 상태로 쓰거나, 팔거나, '
                      '새 베이스로 가요. 이 제작법으로 이미 재련을 끝낸 아이템이면 그 단계는 지나간 거예요.',
    'reveal': '공개 안 된 훼손 옵션이 있어요: 제작법 다음 단계는 영혼의 우물에서 공개하고 다시 복사한 뒤에 정해요.',
    'unknown_side': '접두인지 접미인지 모르는 옵션이 있어요: 제작법 단계를 정할 수 없어요. 고급 복사(Ctrl+Alt+C)로 다시 '
                    '읽어 주세요.',
    'no_core': '분열로 잠글 핵심 옵션이 아직 없어요 (훼손 옵션은 분열 안 돼요): 신성·분열의 오브를 쓰지 말고, 핵심 옵션을 '
               '먼저 얻거나 다른 베이스로 가요.',
    'breach_need_prefix': '균열의 에센스가 지울 접두가 없어요 (분열된 접두 말고 버릴 접두 필요): 먼저 접두를 하나 채워 '
                          '지울 재료를 만들어요.',
    'breach_stuck': '균열의 에센스가 지울 접두가 없고 접두 칸도 남지 않았어요: 이 상태로는 이 단계를 할 수 없어요. 쓰거나, '
                    '팔거나, 새 베이스로 가요.',
    'breach_risk': '균열의 에센스가 지울 접두 후보에 지켜야 할 줄(원하는 옵션·훼손·미공개·코치가 못 알아본 줄)도 있어요: 버릴 접두만 지운다는 '
                   '보장이 없어요 (확률 미확인). 감수할지 직접 정하거나, 버릴 접두만 남게 만든 뒤 하세요.',
    'breach_protect': '남은 접두가 모두 지켜야 할 줄(원하는 옵션, 또는 코치가 못 알아본 줄)이라 균열의 에센스를 쓰면 하나를 '
                      '잃어요: 지킬지 직접 정하세요 (코치는 권하지 않아요). 못 알아본 줄은 고급 복사로 다시 읽어 보세요.',
    'crafted_full': '제작 칸에 다른 제작 옵션이 있어서 균열의 에센스를 쓸 수 없어요 (제작 옵션은 1개, 아스트리드의 '
                    '창의성 룬이면 2개). 이 제작법대로는 계속할 수 없어요.',
}

class CraftPage(ttk.Frame):
    title = '제작 코치'
    icon = 'craft'

    def __init__(self, parent, state):
        super().__init__(parent, padding=10)
        self.state = state
        self.item = None
        self.item_kind = 'real'   # 'real' (game copy / F10) or 'sim' (practice item); targets are kept apart
        self.last_kind = None     # which kind of item last_plan / last_short were made for
        self.last_error = None    # why the newest copy could not be coached (F10 card shows this, not old advice)
        self.rows = []            # possible_targets rows shown in the tree
        self.chosen = {}          # (group, side) -> min_tier or None
        self.optional = set()     # (group, side) ticked as 선택 목표 (nice to have; never risk must-have lines for it)
        self.history = []

        # ---- top: title + real item / simulation switch (review 2744018); switching never wipes either side
        mb = ttk.Frame(self)
        mb.pack(fill='x', pady=(0, 8))
        ttk.Label(mb, text='제작 코치', font=(FONT_B[0], FONT_B[1] + 3, 'bold')).pack(side='left')
        self.mode = 'real'
        self.mode_btns = {}
        for key, text in (('real', '실제 아이템'), ('sim', '시뮬레이션')):
            b = tk.Label(mb, text=text, padx=14, pady=4, cursor='hand2', font=FONT_B)
            b.pack(side='left', padx=(16 if key == 'real' else 0, 0))
            b.bind('<Button-1>', lambda _e, k=key: self.set_mode(k))
            self.mode_btns[key] = b
        self.real_text = ''                      # the last real item read (kept while practising)
        # ---- work bench: the item as the game shows it (big picture + tooltip) beside "what to do now"
        bench = ttk.Frame(self)
        bench.pack(fill='x')
        self.bench = bench
        bl = ttk.Frame(bench)
        bl.pack(side='left', fill='y', anchor='n')
        self.bench_left = bl
        self.bench_head = ttk.Label(bl, text='① 만들 아이템 (다음 결과는 F10 또는 복사 후 붙여넣기)', font=FONT_B)
        self.bench_head.pack(anchor='w')
        self.icons = Icons(self)
        from .item_view import ItemView
        self.iview = ItemView(bl, self.icons)
        self.inp = TextBox(bl, height=2, readonly=False)        # only while there is no item
        self.inp.pack(fill='x', pady=3)
        self.card_item = self.iview                              # old name (tests)
        r = FlowFrame(bl)
        r.pack(fill='x', before=self.inp)
        self.top_row = r
        self.iview.pack(anchor='w', pady=(4, 4), after=r)
        button(r, '클립보드에서 붙여넣기', self.paste).pack(side='left')
        button(r, '아이템 읽기', self.read_item).pack(side='left', padx=4)
        self.other_btn = button(r, '다른 아이템', self._new_input)
        self.other_btn.pack(side='left', padx=4)
        button(r, '거래소에서 비슷한 매물', self.buy_similar).pack(side='left', padx=4)
        bf = tk.Frame(r, bg=COLORS['bg'])          # 제작 vs 구매: the asking price the player saw (per base)
        tk.Label(bf, text='매물 값', bg=COLORS['bg'], fg=COLORS['dim'], font=FONT).pack(side='left')
        self.buy_price = tk.StringVar()
        self.buy_entry = ttk.Entry(bf, textvariable=self.buy_price, width=6)
        self.buy_entry.pack(side='left', padx=2)
        tk.Label(bf, text='div', bg=COLORS['bg'], fg=COLORS['dim'], font=FONT).pack(side='left')
        self.buy_entry.bind('<Return>', lambda _e: self._buy_changed())
        self.buy_entry.bind('<FocusOut>', lambda _e: self._buy_changed())
        bf.pack(side='left', padx=4)
        button(r, '🧪 이 아이템으로 연습', self.practice_this).pack(side='left', padx=4)
        self.owned_btn = button(r, '가진 징조·재료 ▾', self.edit_owned)    # not shown (user: not needed); kept
        self.owned_panel = None                                                  # for old settings / tests
        self._owned_job = None
        self.owned_hits = {}
        self.owned_label = ttk.Label(r, text='', foreground=COLORS['dim'])
        self._owned_text()
        br = ttk.Frame(bench)
        br.pack(side='left', fill='both', expand=True, padx=(16, 0), anchor='n')
        self.bench_right = br

        mid = ttk.Panedwindow(self, orient='horizontal')
        self.mid = mid
        self._pack_mid()
        self.tabs = ttk.Notebook(mid, takefocus=0)            # no dotted focus ring on the tab (user screenshot)
        left = ttk.Frame(self.tabs, padding=(0, 4, 0, 0))
        self.sim_tab = ttk.Frame(self.tabs, padding=(0, 4, 0, 0))
        self.tabs.add(left, text=' ② 원하는 옵션 ')
        self.tabs.add(self.sim_tab, text=' 시뮬레이션 (연습) ')
        self.tabs.bind('<<NotebookTabChanged>>', lambda _e: self._tab_changed())
        right = ttk.Frame(mid)
        mid.add(self.tabs, weight=3)
        mid.add(right, weight=2)
        mid.bind('<Configure>', self._first_sash, add='+')

        hint = ttk.Label(left, text='옵션을 한 번 클릭하면 ☑ 체크/해제돼요. 체크한 옵션을 기준으로 코치가 안내해요.',
                  foreground=COLORS['dim'], wraplength=px(520))
        hint.pack(anchor='w', fill='x')
        hint.bind('<Configure>', lambda e: hint.configure(wraplength=max(200, e.width - 8)))
        self.opt_hint = hint
        pr = FlowFrame(left)                               # wraps on a narrow window (buttons were cut)
        pr.pack(fill='x', pady=2)
        ttk.Label(pr, text='빠른 선택:').pack(side='left')
        for label, kinds in PRESETS:
            button(pr, label, lambda k=kinds: self.preset(k), style='Chip.TButton', width=0).pack(side='left', padx=1)
        fr = FlowFrame(left)
        fr.pack(fill='x')
        ttk.Label(fr, text='검색:').pack(side='left')
        self.filter = tk.StringVar()
        self.filter.trace_add('write', lambda *_: self.fill_targets())
        ttk.Entry(fr, textvariable=self.filter, width=14).pack(side='left', padx=4)
        ttk.Label(fr, text='고른 옵션 최소 등급:').pack(side='left', padx=(6, 2))
        self.tier = tk.StringVar(value='아무거나')
        tb = ttk.Combobox(fr, textvariable=self.tier, width=8, state='readonly',
                          values=['아무거나'] + [f'{i}등급' for i in range(1, 9)])
        tb.pack(side='left')
        tb.bind('<<ComboboxSelected>>', lambda _e: self.set_tier())
        button(fr, '모두 해제', self.clear_targets).pack(side='left', padx=(6, 0))
        button(fr, '꼭 / 선택 바꾸기', self.toggle_optional).pack(side='left', padx=(6, 0))
        cols = ('pick', 'side', 'text', 'tier')
        self.tv = ttk.Treeview(left, columns=cols, show='headings', height=7, selectmode='browse')
        for c, t, w in (('pick', '선택', 40), ('side', '자리', 42), ('text', '옵션 (이 레벨 최고 등급)', 200),
                        ('tier', '등급', 84)):
            self.tv.heading(c, text=t, anchor='w' if c == 'text' else 'center')
            self.tv.column(c, width=w, minwidth=w if c != 'text' else 160, stretch=(c == 'text'),
                           anchor='w' if c == 'text' else 'center')
        self.tv.tag_configure('on', foreground=COLORS['gold'])
        self.tv.tag_configure('have', foreground=COLORS['good'])
        self.tv.pack(fill='both', expand=True)
        self.tv.bind('<Button-1>', self._click_target)
        self.tv.bind('<Button-3>', self._right_click_target)
        self.tv.bind('<Double-1>', lambda _e: 'break')    # a double click counts once (first press already toggled)
        bb = ttk.Frame(left)
        bb.pack(fill='x', pady=(4, 0))
        ttk.Label(bb, text='제작 수준:').pack(side='left')
        self.budget_pick = ttk.Combobox(bb, width=20, state='readonly',
                                        values=[R.BUDGET_KO[b] for b in R.BUDGETS])
        cur = getattr(self.state.settings, 'craft_budget', 'auto')
        self.budget_pick.current(R.BUDGETS.index(cur) if cur in R.BUDGETS else 0)
        self.budget_pick.pack(side='left', padx=2)
        self.budget_pick.bind('<<ComboboxSelected>>', lambda _e: self._budget_changed())
        self.budget_note = ttk.Label(bb, text='', foreground=COLORS['dim'])
        self.budget_note.pack(side='left', padx=4)
        rr = ttk.Frame(left)
        rr.pack(fill='x', pady=(4, 0))
        ttk.Label(rr, text='제작법:').pack(side='left')
        self.recipe_pick = ttk.Combobox(rr, width=34, state='readonly')
        self.recipe_pick.pack(side='left', padx=2)
        self.recipe_pick.bind('<<ComboboxSelected>>', lambda _e: (setattr(self, '_recipe_user', True),
                                                                   self._recipe_changed()))
        ttk.Label(rr, text='예산:').pack(side='left', padx=(6, 2))
        self.recipe_tier = ttk.Combobox(rr, width=24, state='readonly')
        self.recipe_tier.pack(side='left')
        self.recipe_tier.bind('<<ComboboxSelected>>', lambda _e: (setattr(self, '_tier_user', True),
                                                                  self.item and self.advise()))
        self.recipe_list = []
        self._fill_recipes(None)
        button(left, '③ 지금 할 일 보기', self.advise).pack(fill='x', pady=4)

        hdr = ttk.Frame(right)
        hdr.pack(fill='x')
        ttk.Label(hdr, text='코치 자세히', font=FONT_B).pack(side='left')
        self.view = tk.StringVar(value='step')
        for val, txt in (('all', '전체 보기'), ('step', '단계별 보기')):
            ttk.Radiobutton(hdr, text=txt, value=val, variable=self.view, takefocus=0,
                            command=lambda: self.item and self.advise()).pack(side='right', padx=(6, 0))
        self.bar = tk.Canvas(self.bench_right, height=34, bg=COLORS['bg'], highlightthickness=0)
        self.bar.pack(fill='x', pady=(4, 2))
        self.bar.bind('<Configure>', lambda _e: self._draw_bar())
        self.stage_no = 0
        self.chips = FlowFrame(self.bench_right)
        self.chips.pack(fill='x')
        self.card = tk.Frame(self.bench_right, bg=COLORS['panel'], highlightthickness=2, highlightbackground=COLORS['gold'],
                             padx=10, pady=8)
        self.card.pack(fill='x', pady=4)
        self.c_now = tk.Label(self.card, bg=COLORS['panel'], fg=COLORS['gold'], font=FONT_BIG, anchor='w',
                              justify='left', text='먼저 만들 아이템을 가져와요')
        self.c_now.pack(fill='x')
        # empty state (review 1c5af3c): one clear way in before anything else
        self.c_get = tk.Frame(self.card, bg=COLORS['panel'])
        button(self.c_get, '📋 복사한 아이템 가져오기', self.grab_clip).pack(side='left')
        tk.Label(self.c_get, bg=COLORS['panel'], fg=COLORS['dim'], font=FONT,
                 text='  게임 안에서는 아이템에 마우스를 올리고 F10 한 번이면 돼요').pack(side='left')
        self.c_get.pack(fill='x', pady=(6, 0))
        self.c_lines = []
        for col in (COLORS['fg'], COLORS['blue'], COLORS['good'], COLORS['bad']):
            lb = tk.Label(self.card, bg=COLORS['panel'], fg=col, font=FONT, anchor='w', justify='left')
            self.c_lines.append(lb)
        self.c_more = tk.Label(self.card, bg=COLORS['panel'], fg=COLORS['blue'], font=FONT, anchor='w',
                               cursor='hand2', text='')
        self.c_more.bind('<Button-1>', lambda _e: self._toggle_card_more())
        self.card_more = False                 # 되면/안 되면 folded: the card grew and squeezed the option list
        self.c_result = tk.Label(self.card, bg=COLORS['panel'], fg=COLORS['bad'], font=FONT_B, anchor='w',
                                 justify='left')
        self.c_result.pack(fill='x', before=self.c_now)
        self.c_result.pack_forget()
        cb = tk.Frame(self.card, bg=COLORS['panel'])
        self.c_cb = cb                         # shown only once there is a step to do (review: no result button before that)
        self.c_real_btn = button(cb, '✔ 했어요 → 결과 붙여넣기 (다음 단계)', self.next_step)
        self.c_real_btn.pack(side='top', anchor='w')
        self.c_sim_btn = tk.Button(cb, text='', command=self._sim_use_now, bg=COLORS['gold'], fg='#141923',
                                   activebackground='#f0c869', relief='flat', font=FONT_B, padx=12, pady=3,
                                   cursor='hand2')
        self.c_alts = tk.Frame(cb, bg=COLORS['panel'])   # other ways (💎 omen + orb etc.) as their own buttons
        self.c_restart = button(cb, '↺ 새 베이스로 다시 시작', self._sim_restart)
        self.c_hint = tk.Label(cb, bg=COLORS['panel'], fg=COLORS['dim'], font=FONT, anchor='w',
                               text='게임에서 결과 아이템을 Ctrl+Alt+C로 복사한 뒤 누르세요 (F10이면 자동)', justify='left')
        self.c_hint.pack(side='top', anchor='w', pady=(4, 0))
        self.chips_all = False
        self.card.bind('<Configure>', lambda e: [lb.configure(wraplength=max(200, e.width - 30))
                                                for lb in [self.c_now, self.c_hint] + self.c_lines])
        # 단계별 계획 (user 2026-12-19): the recipe's steps + the odds of each missing mod, under the card
        self.plan_box = TextBox(self.bench_right, height=8)
        self.plan_box.pack(fill='both', expand=True, pady=(2, 0))
        self._short = None
        self.bind('<Configure>', self._fit_height, add='+')
        self.open_secs = {'아이템 상태'}
        self.out = TextBox(right, height=18)
        self.out.pack(fill='both', expand=True)
        self._empty_help()
        self.fill_targets()
        self._build_start()
        self._empty_mode(True)
        self._paint_mode()

    # ------------------------------------------------------------ before an item (review 0e581fd)
    def _build_start(self):
        """One start card where the item will be: title, one line, ONE accent button, practice link; pasting by
        hand stays as a small second link. Steps, option table and coach text wait until an item is read."""
        st = tk.Frame(self.bench, bg=COLORS['panel'], padx=20, pady=16, highlightthickness=1,
                      highlightbackground=COLORS['line'])
        self.start = st
        tk.Label(st, text='제작할 아이템 선택', bg=COLORS['panel'], fg=COLORS['fg'],
                 font=(FONT_B[0], FONT_B[1] + 3, 'bold'), anchor='w').pack(fill='x')
        tk.Label(st, text='게임에서 장비에 마우스를 올리고 F10을 누르세요.', bg=COLORS['panel'], fg=COLORS['dim'],
                 anchor='w').pack(fill='x', pady=(2, 12))
        row = tk.Frame(st, bg=COLORS['panel'])
        row.pack(fill='x')
        tk.Button(row, text='복사한 아이템 불러오기', command=self.grab_clip, bg=COLORS['gold'], fg='#141923',
                  activebackground='#f0c869', relief='flat', font=FONT_B, padx=14, pady=5,
                  cursor='hand2').pack(side='left')
        for text, cmd in (('아이템 없이 연습', self._practice), ('직접 붙여넣기', self._manual)):
            lk = tk.Label(row, text=text, bg=COLORS['panel'], fg=COLORS['blue'], cursor='hand2', font=FONT)
            lk.pack(side='left', padx=(16, 0))
            lk.bind('<Button-1>', lambda _e, c=cmd: c())
        self.start_msg = tk.Label(st, text='', bg=COLORS['panel'], fg=COLORS['warn'], anchor='w', justify='left',
                                  wraplength=px(520))
        self.start_msg.pack(fill='x', pady=(10, 0))
        self.start_inp = TextBox(st, height=4, readonly=False)
        self.start_read = button(st, '아이템 읽기', lambda: self._read_from(self.start_inp.get()))

    def _empty_mode(self, on):
        if on:
            self.bench_left.pack_forget()
            self.bench_right.pack_forget()
            self.mid.pack_forget()
            self.start.pack(side='left', anchor='n', fill='x', expand=True)
            self.start_msg.configure(text='')
        else:
            self.start.pack_forget()
            if not self.bench_left.winfo_manager():
                self.bench_left.pack(side='left', fill='y', anchor='n')
                self.bench_right.pack(side='left', fill='both', expand=True, padx=(16, 0), anchor='n')
            if not self.mid.winfo_manager():
                self._pack_mid()

    def _pack_mid(self):
        """The option list + plan pane is packed BEFORE the work bench (at the bottom), so it gets its rows first
        and a tall item tooltip is what gets cut, not the list (home 1.7.3 at 1280x800 on Windows: 0 rows showed)."""
        self.mid.pack(side='bottom', fill='both', expand=True, pady=6, before=self.bench)

    def _fit_height(self, e):
        """A short window (1280x800, the default) left the option list 2 rows high under the work bench: there the
        step plan gets 3 lines (it scrolls) and the click hint goes, so about 6 more option rows show."""
        if e.widget is not self:
            return
        short = e.height < px(760)
        if short == self._short:
            return
        self._short = short
        try:
            self.plan_box.text.configure(height=3 if short else 8)
            if short:
                self.opt_hint.pack_forget()
            elif not self.opt_hint.winfo_manager():
                self.opt_hint.pack(anchor='w', fill='x', before=self.opt_hint.master.winfo_children()[1])
        except tk.TclError:
            pass

    def _first_sash(self, e):
        """Give the option list ~58% of the width once (it was squeezed to ~30%, columns cut); the user can drag."""
        if getattr(self, '_sash_done', False) or e.width < 400:
            return
        self._sash_done = True
        try:
            self.mid.sashpos(0, int(e.width * 0.58))
        except tk.TclError:
            pass

    def _practice(self):
        self.set_mode('sim')

    def _paint_mode(self):
        for k, b in self.mode_btns.items():
            on = k == self.mode
            b.configure(bg=COLORS['gold'] if on else COLORS['panel'], fg='#141923' if on else COLORS['fg'])

    def set_mode(self, mode):
        """real: the start card or the real item read last. sim: the practice panel; the start card and its
        help are hidden, the bench shows the picked base / virtual item."""
        self.mode = mode
        self._paint_mode()
        if mode == 'sim':
            self.start.pack_forget()
            if not self.bench_left.winfo_manager():
                self.bench_left.pack(side='left', fill='y', anchor='n')
                self.bench_right.pack(side='left', fill='both', expand=True, padx=(16, 0), anchor='n')
            if not self.mid.winfo_manager():
                self._pack_mid()
            self.top_row.pack_forget()
            self.inp.pack_forget()
            self.bench_head.configure(text='연습 아이템 (게임 아이템 아님)')
            w = self.open_sim()
            if w.item is not None:
                w.push()
            else:
                # before a virtual item: only the base preview; the real-item card and its help stay hidden
                self.item = None
                self.bench_right.pack_forget()
                self.out.clear()
                self.out.line('연습 모드', 'bold', 'gold')
                self.out.line('1. 아래에서 베이스와 아이템 레벨을 고르면 위에 미리보기가 나와요.')
                self.out.line('2. "가상 아이템 만들기"를 누르면 오브·에센스를 쓸 수 있어요.')
                self.out.line('3. 원하는 옵션은 "② 원하는 옵션 고르기" 탭에서 골라요. 코치가 연습 아이템을 따라가요.')
                w.preview()
            return
        self.bench_head.configure(text='① 만들 아이템 (다음 결과는 F10 또는 복사 후 붙여넣기)')
        if not self.top_row.winfo_manager():
            self.top_row.pack(fill='x', before=self.iview if self.iview.winfo_manager() else None)
        self.tabs.select(0)
        if self.real_text:
            self.inp.set(self.real_text)
            self.read_item(auto_advise=True)
        else:
            self.item = None
            self.iview.set(None)
            self._empty_mode(True)

    def preview_base(self, base, lvl):
        """Sim: show the picked base (picture, name, implicit) before a virtual item exists; nothing is stored."""
        from ..craft import sim as S
        try:
            it = reader.read(S.to_text(S.SimItem(base, lvl)))
        except Exception:                                   # noqa: BLE001
            return
        b = moddb.base(it.base) if it.base else None
        self.iview.set(it, b, note='미리보기 (가상 아이템 만들기 전)')

    def _manual(self):
        if self.start_inp.winfo_manager():
            self.start_inp.pack_forget()
            self.start_read.pack_forget()
            return
        self.start_inp.pack(fill='x', pady=(8, 4))
        self.start_read.pack(anchor='w')
        self.start_inp.text.focus_set()

    def _read_from(self, text):
        if not text.strip():
            self.start_msg.configure(text='붙여 넣은 글이 없어요.')
            return
        self.inp.set(text)
        self.read_item(auto_advise=True)

    def _empty_help(self):
        o = self.out
        o.clear()
        o.line('시작하는 순서', 'bold', 'gold')
        o.line('1. 아이템 가져오기: 게임에서 마우스 올리고 F10 (또는 Ctrl+Alt+C 복사 → 위 버튼)')
        o.line('2. 아래 "② 원하는 옵션" 목록에서 원하는 옵션을 클릭해 체크하기')
        o.line('3. 위 카드의 "지금 할 것"대로 재료를 쓰고, 결과를 다시 가져오기')
        o.line('아이템 없이 연습하려면 왼쪽 위 "🧪 시뮬레이션" 탭을 눌러요.', 'dim')

    def grab_clip(self):
        try:
            clip = self.clipboard_get()
        except tk.TclError:
            clip = ''
        if not any(k in clip for k in ('Item Class', '아이템 종류', 'Rarity', '아이템 희귀도')):
            if self.item is None:
                self.start_msg.configure(text='클립보드에 아이템이 없어요. 게임에서 장비에 마우스를 올리고 Ctrl+Alt+C로 '
                                              '복사한 뒤 다시 눌러요 (게임 안에서는 F10).')
                return
            self.c_now.configure(text='클립보드에 아이템이 없어요. 게임에서 아이템에 마우스를 올리고 Ctrl+Alt+C로 '
                                      '복사한 뒤 다시 눌러요 (게임 안에서는 F10).', fg=COLORS['warn'])
            return
        self.inp.set(clip)
        self.read_item(auto_advise=True)

    # ------------------------------------------------------------ input
    def paste(self):
        try:
            self.inp.set(self.clipboard_get())
        except tk.TclError:
            pass

    RARITY_COL = {'Unique': '#c8803c', 'Rare': '#e3c75a', 'Magic': '#7ea6ec', 'Normal': '#c8ccd2'}

    def _show_item_card(self, item, b):
        """The read item in the work bench, drawn like the game's item window (big picture + tooltip)."""
        want, sides, defs = set(), {}, {}
        try:
            st = coach.analyze(item, self.targets())
            bad = {id(x) for x in st.unwanted()}
            for x in st.slots:
                if x.side:
                    sides[x.text] = x.side
                if getattr(x, 'mod', None) is not None:
                    defs[x.text] = x.mod
                if st.targets and id(x) not in bad:
                    want.add(x.text)
        except Exception:                                   # noqa: BLE001 (drawing must not fail on odd items)
            pass
        note = '🧪 시뮬레이션 가상 아이템 (게임 아이템 아님)' if getattr(self, '_sim_note', False) else ''
        self.iview.set(item, b, want, note=note, sides=sides, defs=defs)
        self.inp.pack_forget()

    def _new_input(self):
        self.item = None
        self.real_text = ''
        self.rows = []
        self.fill_targets()
        self.iview.set(None)
        self.inp.set('')
        self._empty_help()
        self._empty_mode(True)

    def receive(self, text):
        if not getattr(self, '_sim_note', False) and self.mode == 'sim':
            # a real copy (F10 / paste) while practising: back to the real item; the practice item and its undo
            # stay in the simulator for later (review 59c0ac0)
            self.set_mode('real')               # puts the last real item (or the start card) back first
        self.inp.set(text)
        self.read_item(auto_advise=True)

    def next_step(self):
        try:
            clip = self.clipboard_get()
        except tk.TclError:
            clip = ''
        if 'Item Class' not in clip and '아이템 종류' not in clip and 'Rarity' not in clip and '아이템 희귀도' not in clip:
            self.c_hint.configure(text='클립보드에 아이템이 없어요. 게임에서 결과 아이템을 Ctrl+Alt+C로 복사하고 다시 누르세요.',
                                  fg=COLORS['warn'])
            return
        self.c_hint.configure(text='결과를 읽었어요. 아래가 다음 단계예요.', fg=COLORS['good'])
        self.inp.set(clip)
        self.read_item(auto_advise=True)

    def read_item(self, auto_advise=False):
        text = self.inp.get()
        if not text:
            return
        try:
            item = reader.read(text)
        except Exception as exc:
            # a failed read never replaces the item already on the bench (review 0e581fd)
            self.last_error = f'아이템을 읽지 못했어요: {exc}'
            if self.item is None:
                self.start_msg.configure(text=f'아이템을 읽지 못했어요: {exc}. 게임에서 다시 복사해 보세요.')
            else:
                messagebox.showwarning('제작 코치', f'아이템을 읽지 못했어요: {exc}', parent=self)
            return
        kind = 'sim' if getattr(self, '_sim_note', False) else 'real'
        b = moddb.base(item.base) if item.base else None
        if not b:
            # unsupported base: no new advice, and the last good item + its targets stay as they were (review 59c0ac0)
            self.last_error = f'베이스 "{item.base or "?"}"는 제작 데이터에 없어요'
            o = self.out
            o.clear()
            o.line(f'베이스 "{item.base or "?"}"를 제작 데이터에서 찾지 못했어요.', 'bad')
            o.line('이 아이템은 코치가 안내할 수 없어요. 다른 아이템을 복사해서 다시 가져와 주세요.')
            if self.item is not None:
                o.line('위 작업대와 목표는 이전 아이템 그대로예요 (새로 읽은 아이템 아님).', 'dim')
                self.iview.set(self.item, moddb.base(self.item.base), note='이전 아이템 (방금 읽은 것은 미지원 베이스)')
                self.inp.pack_forget()
            else:
                self.start_msg.configure(text=f'베이스 "{item.base or "?"}"는 제작 데이터에 없어요. 다른 아이템을 복사해 보세요.')
            return
        self.last_error = None
        self._empty_mode(False)
        if not self.bench_right.winfo_manager():
            self.bench_right.pack(side='left', fill='both', expand=True, padx=(16, 0), anchor='n')
        if kind == 'real':
            self.real_text = text
        same = self.item is not None and self.item.base == item.base and self.item_kind == kind
        self.item = item
        self.item_kind = kind
        self.rows = coach.possible_targets(b.name, item.item_level)
        if same:
            self._fill_recipes(b, keep=True)                     # item level may differ: ★ again, pick kept
            if self.buy_div() is not None and self.valid_buy() is None:
                self._drop_buy()                                 # other level / corrupted / a day old (review 2b33660)
        else:
            self._fill_recipes(b)
            saved = _load_saved(kind).get(b.name)
            if saved is None and kind == 'sim':
                saved = _load_saved('real').get(b.name, {})      # a copy to start from; saves go to the sim file
            rows = (saved or {}).get('targets', [])
            self.chosen = {(r[0], r[1]): r[2] for r in rows}
            self.optional = {(r[0], r[1]) for r in rows if len(r) > 3 and r[3] == 'optional'}
            sv = saved or {}
            # review b3e5c92: an asking price belongs to one set of targets, item level and day; anything else
            # starts empty instead of comparing with an old number
            fresh = sv.get('buy_for') == self._buy_sig() and time.time() - float(sv.get('buy_at') or 0) < 86400
            self.buy_price.set(str(sv.get('buy_div') or '') if fresh else '')
            self._buy_meta = (self._buy_sig(), float(sv.get('buy_at') or 0), sv.get('buy_div')) if fresh else None
            self._buy_seen = self.buy_div()
        self.fill_targets()
        self._show_item_card(item, b)
        if auto_advise or not self.chosen:
            self.advise()                                # also refreshes the card ("목표 고르기" when none)
        else:
            self.show_item()

    # ------------------------------------------------------------ built-in recipes
    def _fill_recipes(self, base, keep=False):
        old = self._recipe() if keep else None
        old_tier = self.recipe_tier.current() if keep else -1
        self._recipe_base = base.type if base else ''
        ilvl = int(getattr(getattr(self, 'item', None), 'item_level', 0) or 0)
        fit = R.for_base(base.type, base.sub_type, base.name, ilvl) if base else []
        rest = [r for r in R.all_recipes() if r not in fit]
        self.recipe_list = fit + rest
        names = [f'★ {r["slot_kr"]}: {r["archetype"]}' for r in fit] + [f'{r["slot_kr"]}: {r["archetype"]}' for r in rest]
        self.recipe_pick['values'] = ['(안 씀)'] + names
        if keep:
            # same base again (another copy, maybe another item level): stars follow the new item, the pick stays
            self.recipe_pick.current(self.recipe_list.index(old) + 1 if old in self.recipe_list else 0)
            if old is not None and old_tier >= 0:
                return
        else:
            self.recipe_pick.current(1 if fit else 0)
        self._recipe_changed(run=False)

    def _recipe(self):
        i = self.recipe_pick.current()
        return self.recipe_list[i - 1] if i >= 1 and i - 1 < len(self.recipe_list) else None

    def _recipe_changed(self, run=True):
        r = self._recipe()
        tiers = [t['tier'] for t in r['tiers']] if r else []
        self.recipe_tier['values'] = [R.tier_label(r, t) for t in tiers]
        self._tier_user = False
        if tiers:
            self.recipe_tier.current(tiers.index(R.pick_tier(r, self._budget())))
        else:
            self.recipe_tier.set('')
        self._budget_label()
        if run and self.item:
            self.advise()

    def _budget(self) -> str:
        s = self.state.settings
        return R.budget_of(getattr(s, 'craft_budget', 'auto'), getattr(s, 'char_level', 0))

    def _budget_label(self):
        s = self.state.settings
        if getattr(s, 'craft_budget', 'auto') != 'auto':
            self.budget_note.configure(text='')
            return
        lv = getattr(s, 'char_level', 0)
        b = R.BUDGET_KO[self._budget()].split(' ')[0]
        self.budget_note.configure(text=f'지금: {b} (레벨 {lv})' if lv else f'지금: {b} (레벨 모름)')

    def _budget_changed(self):
        i = self.budget_pick.current()
        self.state.settings.craft_budget = R.BUDGETS[i] if 0 <= i < len(R.BUDGETS) else 'auto'
        self.state.settings.save()
        self._recipe_changed()

    def _show_recipe(self, state, steps=True):
        r = self._recipe()
        if not r:
            return
        tier = self._tier()
        o = self.out
        o.line(f'📖 제작법: {r["slot_kr"]} · {r["archetype"]}', 'bold', 'gold')
        when = R.price_date(r, tier) or '12/15'
        o.line(f'예산 {R.tier_label(r, tier)} ({R.tier_cost(r, tier)}, {when} 시세 기준) · 신뢰도 {r.get("confidence", "")}', 'dim')
        if R.recorded(r):
            o.line('  확률·기대 횟수: 미확인 (공개된 값 없음)', 'dim')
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
        it = getattr(self, 'item', None)
        why = R.blocked_why(r, getattr(it, 'base', '') or '', int(getattr(it, 'item_level', 0) or 0)) if it else ''
        if why:
            o.line('  ! 이 아이템엔 안 맞는 제작법이에요: ' + why, 'warn')
        lv = int(getattr(it, 'item_level', 0) or 0) if it else 0
        for text, need, ok in (R.target_levels(r, lv) if lv else []):
            o.line(f'  {"✓" if ok else "✕"} {text}: 옵션 레벨 {need}' + ('' if ok else f' > 아이템 레벨 {lv} (안 나와요)'),
                   'good' if ok else 'bad')
        now = getattr(self, 'recipe_now', -1)
        why = ROUTE_STATE.get((getattr(getattr(self, 'last_plan', None), 'recipe_route', None) or {}).get('check'))
        if why:
            o.line('  ' + why, 'warn')
        facts = item_facts(getattr(getattr(self, 'last_plan', None), 'state', None))
        for sv in (R.steps_view(r, tier, None, getattr(self, '_recipe_base', ''), None, facts) if steps else []):
            sv.now = sv.index - 1 == now
            mark = '▶' if sv.now else f'{sv.index}.'
            o.line(f'  {mark} {sv.text}' + ('   ← 지금' if sv.now else ''), 'gold' if sv.now else ())
            extra = []
            if sv.uses:
                extra.append('사용: ' + ', '.join(sv.uses))
            if sv.omens:
                extra.append('징조: ' + ', '.join(sv.omens))
            if sv.cond:
                extra.append('조건: ' + sv.cond)
            if extra:
                o.line('      ' + ' · '.join(extra), 'blue')
            if sv.on_success:
                o.line('      되면: ' + sv.on_success, 'good')
            if sv.on_fail:
                o.line('      실패하면: ' + sv.on_fail, 'bad')
            if sv.stop_or_buy:
                o.line('      멈춤/구매: ' + sv.stop_or_buy, 'warn')
            if sv.losses:
                o.line('      잃을 수 있는 것: ' + sv.losses, 'dim')
            if sv.warn:
                o.line('      ⚠ ' + sv.warn, 'warn')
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
        if r.get('stop_rule'):
            o.line('  멈출 때: ' + r['stop_rule'], 'warn')
        for a in r.get('alternatives', []) or []:
            o.line(f'  다른 길 · {a["when"]}: ' + ' → '.join(a['route']), 'dim')
        for ev in r.get('evidence', []) or []:
            o.line(f'  실제 제작 기록: {ev["title"]} ({ev.get("date") or "날짜 모름"}) {ev["url"]}', 'dim')

    # ------------------------------------------------------------ what the player owns
    def _owned_text(self):
        owned = self.state.settings.craft_owned
        self.owned_label.configure(text='가진 것: 안 알려줌 (다 살 수 있다고 보고 추천)' if owned is None
                                   else f'가진 것 {len(owned)}개 체크됨')

    def _owned_groups(self):
        r = coach.rules()
        cur = r['currencies']
        return [
            ('오브', [(k, v['ko'], v.get('en')) for k, v in cur.items()]),
            ('징조', [(k, v['ko'], v.get('en')) for k, v in r['omens'].items() if v.get('obtainable') is not False]),
            ('구하기 어려운 징조 (체크했을 때만 추천)',
             [(k, v['ko'], v.get('en')) for k, v in r['omens'].items() if v.get('obtainable') is False]),
            ('훼손 뼈', [('bone_' + k, f'{g["ko"]} 뼈', f'{k.capitalize()} Rib') for k, g in r['bones']['grades'].items()]),
            ('제련의 징표', [(f'forgemark_{i}', f'{g["ko"]} 제련의 징표', None)
                         for i, g in enumerate(r['forgemark']['grades'])]),
        ]

    def edit_owned(self):
        """Fold open / shut the "가진 징조·재료" check grid (inside the page, no pop-up window)."""
        if self.owned_panel is not None:
            self.owned_panel.destroy()
            self.owned_panel = None
            self.owned_btn.configure(text='가진 징조·재료 ▾')
            return
        self.owned_btn.configure(text='가진 징조·재료 ▴')
        pan = tk.Frame(self, bg=COLORS['panel'], highlightthickness=1, highlightbackground=COLORS['line'])
        pan.pack(fill='x', pady=(6, 0), **({'before': self.mid} if self.mid.winfo_manager() else {}))
        self.owned_panel = pan
        head = tk.Frame(pan, bg=COLORS['panel'])
        head.pack(fill='x', padx=8, pady=(6, 2))
        button(head, '접기', self.edit_owned).pack(side='right')
        button(head, '안 알려주기 (다 살 수 있다고 보기)', self._owned_unknown).pack(side='right', padx=6)
        button(head, '모두 끄기', self._owned_clear).pack(side='right')
        tk.Label(head, bg=COLORS['panel'], fg=COLORS['fg'], font=FONT, anchor='w', justify='left',
                 text='가진 걸 눌러서 켜 두면 가진 걸로 되는 방법을 먼저 추천하고, 없는 건 "사야 해요"로 표시해요. '
                      '누르면 바로 저장돼요.').pack(side='left', fill='x', expand=True)
        head.bind('<Configure>', lambda e: head.winfo_children()[-1].configure(wraplength=max(200, e.width - 540)))
        cv = tk.Canvas(pan, bg=COLORS['panel'], highlightthickness=0, height=230)
        sb = ttk.Scrollbar(pan, orient='vertical', command=cv.yview)
        cv.configure(yscrollcommand=sb.set)
        sb.pack(side='right', fill='y')
        cv.pack(fill='x', padx=(8, 0), pady=(0, 6))
        cv.bind('<Configure>', lambda _e: self._draw_owned())
        cv.bind('<Button-1>', self._owned_click)
        cv.bind('<MouseWheel>', lambda e: cv.yview_scroll(-1 if e.delta > 0 else 1, 'units'))
        cv.bind('<Button-4>', lambda _e: cv.yview_scroll(-1, 'units'))
        cv.bind('<Button-5>', lambda _e: cv.yview_scroll(1, 'units'))
        self.owned_cv = cv
        self._draw_owned()

    TILE_W, TILE_H = 168, 38

    def _draw_owned(self):
        cv = self.owned_cv
        cv.delete('all')
        self.owned_hits = {}
        width = max(cv.winfo_width(), self.TILE_W + 10)
        cols = max(1, (width - 4) // (self.TILE_W + 6))
        have = set(self.state.settings.craft_owned or [])
        y = 4
        for title, items in self._owned_groups():
            if not items:
                continue
            on = sum(1 for k, _l, _e in items if k in have)
            cv.create_text(2, y, anchor='nw', fill=COLORS['gold'], font=FONT_B, text=f'{title}  ({on}/{len(items)})')
            y += 22
            for i, (k, label, en) in enumerate(items):
                x0 = 2 + (i % cols) * (self.TILE_W + 6)
                y0 = y + (i // cols) * (self.TILE_H + 6)
                checked = k in have
                rect = cv.create_rectangle(x0, y0, x0 + self.TILE_W, y0 + self.TILE_H,
                                           fill='#2a2a1c' if checked else COLORS['bg'],
                                           outline=COLORS['gold'] if checked else COLORS['line'], width=2 if checked else 1)
                img = self.icons.currency(en, 30, dim=not checked) if en else None
                if img is not None:
                    cv.create_image(x0 + 4 + 15, y0 + self.TILE_H / 2, image=img)
                else:
                    cv.create_text(x0 + 19, y0 + self.TILE_H / 2, text='◆', font=(FONT[0], 12),
                                   fill=COLORS['gold'] if checked else COLORS['dim'])
                cv.create_text(x0 + 40, y0 + self.TILE_H / 2, anchor='w', width=self.TILE_W - 62, text=label,
                               fill=COLORS['fg'] if checked else COLORS['dim'], font=(FONT[0], 9))
                cv.create_text(x0 + self.TILE_W - 10, y0 + self.TILE_H / 2, text='✔' if checked else '',
                               fill=COLORS['good'], font=FONT_B)
                self.owned_hits[rect] = k
            y += ((len(items) + cols - 1) // cols) * (self.TILE_H + 6) + 6
        if self.state.settings.craft_owned is None:
            cv.create_text(2, y, anchor='nw', fill=COLORS['dim'], font=FONT,
                           text='지금은 "안 알려줌": 코치가 뭐든 살 수 있다고 보고 추천해요. 하나라도 켜면 가진 것 기준으로 바뀌어요.')
            y += 22
        cv.configure(scrollregion=(0, 0, width, y), height=min(y, 230))

    def _owned_click(self, e):
        cv = self.owned_cv
        x, y = cv.canvasx(e.x), cv.canvasy(e.y)
        for rect, k in self.owned_hits.items():
            x0, y0, x1, y1 = cv.coords(rect)
            if x0 <= x <= x1 and y0 <= y <= y1:
                have = set(self.state.settings.craft_owned or [])
                have.symmetric_difference_update({k})
                self._owned_set(sorted(have))
                return

    def _owned_set(self, value):
        self.state.settings.craft_owned = value
        self.state.settings.save()
        self._owned_text()
        if self.owned_panel is not None:
            self._draw_owned()
        if self._owned_job:
            self.after_cancel(self._owned_job)
        self._owned_job = self.after(500, lambda: self.item and self.advise())

    def _owned_clear(self):
        self._owned_set([])

    def _owned_unknown(self):
        self._owned_set(None)

    # ------------------------------------------------------------ targets
    def fill_targets(self):
        top = self.tv.yview()[0]                       # a click near the bottom must not jump the list to the top
        self.tv.delete(*self.tv.get_children())
        f = self.filter.get().strip().casefold()
        have = set()
        if self.item and self.item.base:
            st = coach.analyze(self.item, [])
            have = {(s.mod.group, s.side) for s in st.slots if s.mod}
        if getattr(self, '_sorted_for', None) is not self.rows:
            # checked rows first, but only when a new item's list comes in: a click never moves rows, so a second
            # click on the same spot unchecks the same option
            self._sorted_rows = sorted(self.rows, key=lambda r: ((r['group'], r['side']) not in self.chosen,
                                                                 r['best_tier'] is None, r['text'].startswith('[훼손'),
                                                                 r['side'], r['text']))
            self._sorted_for = self.rows
            top = 0.0
        for r in self._sorted_rows:
            key = (r['group'], r['side'])
            if f and f not in r['text'].casefold() and f not in r['group'].casefold():
                continue
            on = key in self.chosen
            tier = ('최고 가능' if r['best_tier'] == 1 else f'{r["best_tier"]}등급까지') \
                if r['best_tier'] else '레벨 부족'
            if on and self.chosen[key]:
                tier = f'{self.chosen[key]}등급 이상'
            if on:
                tier = ('선택 · ' if key in self.optional else '꼭 · ') + tier
            side = '접두' if r['side'] == 'prefix' else '접미'
            tags = ('on',) if on else (('have',) if key in have else ())
            self.tv.insert('', 'end', iid=f'{r["group"]}|{r["side"]}',
                           values=('☑' if on else ('☐ 있음' if key in have else '☐'), side, r['text'], tier), tags=tags)
        if not self.rows:
            self.tv.insert('', 'end', iid='__empty__', values=('', '', '아이템을 가져오면 여기에 붙을 수 있는 옵션이 나와요', ''))
        if top:
            self.tv.yview_moveto(top)

    def _click_target(self, e):
        """One click on a row = check / uncheck it (user: checkbox instead of double click). Headings ignored."""
        if self.tv.identify_region(e.x, e.y) not in ('cell', 'tree'):
            return
        row = self.tv.identify_row(e.y)
        if not row or '|' not in row:
            return
        self.tv.focus(row)
        self.tv.selection_set(row)
        self.toggle()
        return 'break'

    def toggle(self, _e=None):
        sel = self.tv.focus()
        if not sel or '|' not in sel:
            return
        g, s = sel.split('|')
        if (g, s) in self.chosen:
            del self.chosen[(g, s)]
            self.optional.discard((g, s))
        else:
            t = self.tier.get()
            self.chosen[(g, s)] = int(t[0]) if t[0].isdigit() else None
        self.save_targets()
        self.fill_targets()
        self.tv.focus(sel) if self.tv.exists(sel) else None
        # the coach follows the ticks right away (home 1.7.3: ticking left "원하는 옵션을 먼저 골라 주세요" until F10)
        if self.item is not None and self.chosen:
            if getattr(self, '_advise_job', None):
                self.after_cancel(self._advise_job)
            self._advise_job = self.after(400, self._advise_soon)

    def _right_click_target(self, e):
        row = self.tv.identify_row(e.y)
        if row and '|' in row:
            self.tv.focus(row)
            self.tv.selection_set(row)
            self.toggle_optional()
        return 'break'

    def toggle_optional(self):
        """꼭 필요한 목표 <-> 선택 목표 (user's ring 2026-12-28: 쿠르갈 = must, 희귀도 = nice to have)."""
        sel = self.tv.focus()
        if not sel or '|' not in sel:
            return
        key = tuple(sel.split('|'))
        if key not in self.chosen:
            return
        if key in self.optional:
            self.optional.discard(key)
        else:
            self.optional.add(key)
        self.save_targets()
        self.fill_targets()
        if self.tv.exists(sel):
            self.tv.focus(sel)
        if self.item is not None and self.chosen:
            self.advise()

    def _advise_soon(self):
        self._advise_job = None
        if self.item is not None and self.chosen:
            self.advise()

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
        self.optional = set()
        self.save_targets()
        self.fill_targets()

    def save_targets(self):
        if not self.item or not self.item.base:
            return
        kind = self.item_kind
        data = _load_saved(kind)
        data[self.item.base] = {'targets': [[g, s, t] + (['optional'] if (g, s) in self.optional else [])
                                            for (g, s), t in self.chosen.items()]}
        if self.buy_div() is not None and self.valid_buy() is None:
            self._drop_buy()                         # targets changed: the old asking price was for other lines
        if self.valid_buy() is not None:          # saved with the time it was typed (not refreshed by saving)
            data[self.item.base].update(buy_div=self.buy_div(), buy_for=self._buy_sig(), buy_at=self._buy_meta[1])
        try:
            _targets_file(kind).write_text(json.dumps(data, ensure_ascii=False), encoding='utf-8')
        except OSError:
            pass

    def buy_div(self):
        """The asking price typed in 매물 값 (divine), None when empty or not a number."""
        try:
            v = float((self.buy_price.get() or '').replace(',', '.').strip())
        except ValueError:
            return None
        return v if v > 0 else None

    def _buy_sig(self):
        """What a typed asking price was for: league, item level, corrupted or not, and the chosen targets with
        꼭/선택 (review 9fc1ae9: another league's or another target set's price is not this one)."""
        lv = int(getattr(self.item, 'item_level', 0) or 0) if self.item else 0
        flags = sorted(getattr(self.item, 'flags', ()) or ()) if self.item else []
        return [str(getattr(self.state.settings, 'league', '') or ''), lv, '+'.join(flags)] + \
            sorted(f'{g}|{s}|{t}|{"opt" if (g, s) in self.optional else "must"}' for (g, s), t in self.chosen.items())

    def buy_gap(self):
        """Must targets a trade search for what is on screen now can't include (desecrated / no stat id). Worked out
        from the targets themselves every time, not from the last search: a price restored after a restart or typed
        without searching has the same gap (review 9e3e310). [] = every must line is in the search."""
        if not self.item or not self.chosen:
            return []
        b = moddb.base(self.item.base)
        if not b:
            return []
        from ..market import prices
        try:
            _q, missing = prices.target_search(b.name, self.targets(), getattr(self.state.settings, 'korean_trade', False))
        except Exception:
            return ['검색 조건 확인 실패']               # unknown = not checked, never compared
        return list(missing)

    def valid_buy(self):
        """The asking price, only while it still belongs to what is on screen: same league, item level, flags and
        꼭/선택 targets as when it was typed, and less than a day old. Checked every time it is compared
        (review 2b33660), not only when the item is read."""
        v = self.buy_div()
        meta = getattr(self, '_buy_meta', None)
        if v is None or not meta or meta[2] != v or meta[0] != self._buy_sig() or time.time() - meta[1] >= 86400:
            return None
        return v

    def _drop_buy(self):
        self.buy_price.set('')
        self._buy_seen = None
        self._buy_meta = None
        self.state.status('매물 값을 비웠어요: 적은 뒤에 아이템·목표·리그가 바뀌었거나 하루가 지났어요. 거래소에서 다시 보고 적어 주세요.')

    def _buy_changed(self):
        if getattr(self, '_buy_seen', None) == self.buy_div():
            return
        self._buy_seen = self.buy_div()
        self._buy_meta = (self._buy_sig(), time.time(), self.buy_div()) if self.buy_div() is not None else None
        self.save_targets()
        if self.item and self.chosen:
            self.advise()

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
        url, missing = prices.target_link(b.name, self.targets(), s.league, korean=s.korean_trade)
        webbrowser.open(url)
        if missing:
            self.state.status(f'거래소 검색을 열었어요. 꼭 목표 중 {", ".join(missing)}은(는) 검색 조건에 못 넣었어요: '
                              '매물에 그 줄이 있는지 직접 확인하세요. 선택 목표는 검색에서 뺐어요.')
        else:
            self.state.status('거래소에 꼭 목표가 붙은 같은 베이스 매물을 열었어요 (선택 목표는 뺌 · 호가 = 파는 사람이 부른 값).')

    def targets(self):
        label = {(r['group'], r['side']): r['text'] for r in self.rows}
        return [coach.Target(g, s, t, label.get((g, s), g), (g, s) in self.optional) for (g, s), t in self.chosen.items()]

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

    STAGES = ('베이스', '마법', '희귀', '채우기', '훼손', '마무리')

    def advise(self):
        if not self.item:
            self.read_item()
            if not self.item:
                return
        r = self._recipe()
        if r and r['tiers'] and not getattr(self, '_tier_user', False):
            # the level may have changed since (F6 / game log): follow the budget again unless picked by hand
            tiers = [t['tier'] for t in r['tiers']]
            self.recipe_tier.current(tiers.index(R.pick_tier(r, self._budget())))
            self._budget_label()
        if self._recipe() is None and self.chosen and not getattr(self, '_recipe_user', False):
            # a real recipe, not loose currency spam (user 2026-12-19): pick the built-in one matching the targets
            fit = [x for x in self.recipe_list if x in R.for_base(*(lambda b: (b.type, b.sub_type, b.name))(
                moddb.base(self.item.base)), int(self.item.item_level or 0))] if moddb.base(self.item.base) else []
            pick = R.best_for_targets(fit, [t.label for t in self.targets()])
            if pick is not None:
                self.recipe_pick.current(self.recipe_list.index(pick) + 1)
                self._recipe_changed(run=False)
        lg = getattr(self.state.settings, 'league', None)       # craft costs: the league the 시세 tab fetched for it
        from ..market import prices as _prices
        coach.set_price_league(lg, _prices.known_league(lg))
        state = coach.analyze(self.item, self.targets(), None)   # owned list dropped: common first, rare apart (💎)
        plan = coach.plan(state)
        r = self._recipe()
        tier = self._tier()
        # a recipe that can't work on this exact base / item level stays readable, but never steers the advice
        self.recipe_blocked = R.blocked_why(r, self.item.base or '', int(self.item.item_level or 0)) if r else ''
        self.recipe_now = coach.follow_recipe(plan, None if self.recipe_blocked else r, tier)
        if self.recipe_blocked:
            plan.recipe_route = {'blocked': self.recipe_blocked}
        self.last_plan = plan
        self.last_short = a = coach.short(plan)
        self._route_card(plan, a, None if self.recipe_blocked else r, self._budget())
        self.last_kind = self.item_kind
        # same advice again and again on the practice item (e.g. 소멸 loop) -> say a fresh base may be cheaper
        key = (self.item_kind, a.get('now'))
        self._repeat = (self._repeat[0], self._repeat[1] + 1) if getattr(self, '_repeat', (None, 0))[0] == key \
            else (key, 1)
        self.stage_no = self._stage_of(plan)
        self._draw_bar()
        self._fill_chips(plan)
        self._fill_card(plan, a)
        self._draw_plan()
        self._show_item_card(self.item, state.base)               # ✔ on the mods that meet a wanted option
        o = self.out
        o.clear()
        if self.view.get() == 'all':
            self._all_steps(plan, state, r, tier)
        self._sections(plan, state, a)
        self.state.status(f'제작 코치: {plan.verdict}')
        sim_win = getattr(self, '_sim', None)
        if sim_win is not None and sim_win.win.winfo_exists():
            sim_win.show()

    @staticmethod
    def _route_card(plan, a, r, budget='normal'):
        """Real routes drive the card: a failed '체크' says reset (no loose currency spam), a matched step shows
        its number, its stop point and its fixed warnings (Vaal, roll runes). Above the low budget the 💎 fix
        (omen + orb, whittling...) is offered first: good gear isn't always "cheapest = new base"."""
        rt = plan.recipe_route
        if R.recorded(r) and rt and not a.get('done') and rt.get('check') in ('fracture_miss', 'crafted_full'):
            a.update(now='이 제작법은 여기서 끝: 쓰거나, 팔거나, 목표를 바꾸거나, 새 베이스', why=ROUTE_STATE[rt['check']],
                     uses=[], odds='', ok='', fail='', rare='', reset=True)
            return
        if R.recorded(r) and rt and not a.get('done') and rt.get('check') in (
                'no_core', 'breach_need_prefix', 'breach_protect', 'breach_risk', 'breach_stuck'):
            short = {'no_core': '분열 전에 핵심 옵션부터', 'breach_need_prefix': '균열의 에센스 전에 접두 하나 채우기',
                     'breach_protect': '균열의 에센스: 지킬 접두를 먼저 정하기',
                     'breach_risk': '균열의 에센스: 지킬 접두가 지워질 수 있음 (직접 결정)',
                     'breach_stuck': '균열의 에센스를 쓸 수 없는 상태'}[rt['check']]
            a.update(now=short, why=ROUTE_STATE[rt['check']], uses=[], odds='', ok='', fail='', rare='')
            return
        if rt and rt.get('check') == 'mark_fractured' and not a.get('done'):
            n = rt.get('mark_step', -1) + 1
            a.update(now=f'제련의 징표 못 씀: 분열된 옵션이 있어요 (제작법 {n}단계)', why=ROUTE_STATE['mark_fractured'],
                     uses=[], odds='', ok='', fail='', rare='')
            return
        if rt and rt.get('mark_ahead') and not a.get('done'):
            ma = rt['mark_ahead']
            a['fail'] = (a['fail'] + ' / ' if a.get('fail') else '') + f"⚠ 제작법 {ma['step'] + 1}단계: {ma['text']}"
        if rt and rt.get('check') == 'reveal':
            return                                        # the coach's own "reveal first" card stays as it is
        if R.recorded(r) and rt and not a.get('done') and rt.get('check') == 'unknown_side':
            a.update(now='고급 복사로 다시 읽기', why=ROUTE_STATE['unknown_side'], uses=[], odds='', ok='', fail='', rare='')
            return
        if R.recorded(r) and rt and not a.get('done') and rt.get('check') == 'unsure':
            a['why'] = ROUTE_STATE['unsure'] + ('\n' + a['why'] if a.get('why') else '')
            return
        if not R.is_real(r) or not rt or rt.get('now', -1) < 0 or a.get('done'):
            return
        step, n = rt['step'], rt['now'] + 1
        fix = next((x for x in a.get('alts') or [] if x.get('rare')), None) if budget != 'low' else None
        fix_line = (f"\n💎 좋은 템이면 고쳐서 이어가기: {fix['title']} ({fix['rare']}, 참고 가격)" if fix else '')
        if rt.get('check') is False:
            a.update(now='체크 실패: 💎 희귀 재화로 고치거나, 새 베이스로 다시 시작' if fix
                     else '체크 실패: 새 베이스로 다시 시작',
                     why=f'제작법 {n}단계 "{step["do"]}" → 아니에요 (내가 고른 옵션 기준, 추정).' + fix_line,
                     uses=[], odds='', ok='', fail=step.get('on_fail', ''), rare='', reset=True)
            return
        if rt.get('check') == 'stop':
            stop = step.get('stop_or_buy') or '쓸 만하면 여기서 멈추고 사용하세요.'
            a.update(now='여기서 멈춤: 쓰거나, 💎 희귀 재화로 더 올리거나, 새 베이스' if fix
                     else '여기서 멈춤: 쓰거나, 새 베이스로 다시 시작',
                     why=f'칸이 다 찼어요. 이 제작법은 소멸로 지우고 다시 굴리지 않아요. {stop}' + fix_line,
                     uses=[], odds='', ok='', fail=step.get('on_fail') or '원하는 옵션이 부족하면 새 베이스가 더 싸요.',
                     rare='', reset=True)
            return
        if not rt.get('matched'):
            if R.recorded(r):
                # recorded route: its next move (e.g. stop at 4 lines and fracture) is the answer even when the coach
                # has no option for it - never a loose exalt / bone the route doesn't do here (review a439ce9)
                t = step['do']
                t = t.split(':')[0] if ':' in t[:40] else (t[:40] + '…' if len(t) > 40 else t)
                a.update(now=f'제작법 {n}단계: ' + t, why=step['do'] + '\n(코치 계산엔 없는 단계라 확률·결과는 미확인이에요)' + fix_line,
                         uses=[], odds='', ok=step.get('on_success', ''), fail=step.get('on_fail', ''), rare='')
            return
        head = f'제작법 {n}단계: {step["do"]}'
        if rt.get('check'):
            head = f'체크 통과 → {head}'
        warn = R.step_warn(step, rt.get('free'), item_facts(plan.state))
        a['why'] = head + ('\n⚠ ' + warn if warn else '') + ('\n' + a['why'] if a.get('why') else '')
        extra = [x for x in (step.get('on_success'), ('멈춤: ' + step['stop_or_buy']) if step.get('stop_or_buy')
                             else '') if x]
        if extra:
            a['ok'] = ' / '.join(extra + ([a['ok']] if a.get('ok') else []))
        if step.get('on_fail'):
            a['fail'] = step['on_fail']
        if step.get('possible_losses'):
            a['fail'] = (a['fail'] + ' / ' if a.get('fail') else '') + '잃을 수 있는 것: ' + step['possible_losses']

    def _tier(self):
        r = self._recipe()
        if not r:
            return ''
        tier_ko = self.recipe_tier.get()
        return next((t['tier'] for t in r['tiers'] if R.tier_label(r, t['tier']) == tier_ko), None) \
            or (r['tiers'][0]['tier'] if r['tiers'] else '')

    # ---- top: stage bar, wanted-mod chips, the one "do this now" card
    def _stage_of(self, plan):
        st = plan.state
        if plan.verdict == '완성':
            return 6
        if st.rarity == 'Normal':
            return 1
        if st.rarity == 'Magic':
            return 2
        if st.rarity != 'Rare':
            return 0
        free = st.free('prefix') + st.free('suffix')
        if (getattr(plan, 'recipe_route', None) or {}).get('check') == 'stop':
            return 4                # full and not done: the route stops at filling (same as the card and the plan)
        if free == 0 and not st.desecrated:
            return 4
        if free <= 1 or st.desecrated:
            return 5
        return 3 if len(st.slots) <= 4 else 4

    def _draw_bar(self):
        c = self.bar
        c.delete('all')
        w = max(300, c.winfo_width())
        n = len(self.STAGES)
        step = w / n
        for i, name in enumerate(self.STAGES, 1):
            x0, x1 = (i - 1) * step + 2, i * step - 2
            now, done = i == self.stage_no, i < self.stage_no
            fill = COLORS['gold'] if now else (COLORS['button_hi'] if done else COLORS['panel'])
            fg = '#1a1405' if now else (COLORS['fg'] if done else COLORS['dim'])
            c.create_rectangle(x0, 4, x1, 30, fill=fill, outline=COLORS['line'])
            label = f'{i} {name}' if step >= 64 else (name if now else str(i))
            c.create_text((x0 + x1) / 2, 17, text=('✔' if done and step >= 80 else '') + label, fill=fg,
                          font=(FONT[0], 9, 'bold') if now else (FONT[0], 9))

    @staticmethod
    def _chip_text(label):
        t = re.sub(r'\(?[+-]?[\d.]+-[\d.]+\)?', '', label or '')
        t = re.sub(r'[~()]', '', t)
        t = re.sub(r'\s+', ' ', t).strip() or label
        return t if len(t) <= 20 else t[:19] + '…'

    def _fill_chips(self, plan):
        for w in self.chips.winfo_children():
            w.destroy()
        st = plan.state
        if not st.targets:
            return
        missing = {id(t) for t in st.missing()}
        ttk.Label(self.chips, text=f'목표 {len(st.targets) - len(missing)}/{len(st.targets)}:').pack(side='left')
        # met ones first; only 3 chips unless opened (6 chips took 3 lines and squeezed the option list)
        order = sorted(st.targets, key=lambda t: id(t) in missing)
        shown = order if self.chips_all else order[:3]
        for t in shown:
            ok = id(t) not in missing
            tk.Label(self.chips, text=('✔ ' if ok else '✖ ') + self._chip_text(t.label or t.group),
                     bg='#1f3a29' if ok else COLORS['input'], fg=COLORS['good'] if ok else COLORS['dim'],
                     font=FONT, padx=6, pady=1).pack(side='left', padx=2, pady=1)
        for row in getattr(plan, 'level_caps', None) or []:      # base level warning: before any orb is spent
            tk.Label(self.chips, text='▽ ' + coach.level_cap_text(row, st.ilvl), bg=COLORS['input'],
                     fg=COLORS['bad'] if row['state'] != 'capped' else COLORS['warn'], font=FONT, padx=6,
                     pady=1).pack(side='left', padx=2, pady=1)
        if len(order) > 3:
            more = tk.Label(self.chips, text='접기' if self.chips_all else f'+{len(order) - 3}개 더', bg=COLORS['bg'],
                            fg=COLORS['blue'], font=FONT, cursor='hand2', padx=4)
            more.pack(side='left')
            more.bind('<Button-1>', lambda _e: self._toggle_chips(plan))
        self.chips._reflow(force=True)

    def _toggle_chips(self, plan):
        self.chips_all = not self.chips_all
        self._fill_chips(plan)

    def _fill_card(self, plan, a):
        self.c_get.pack_forget()
        for lb in self.c_lines:
            lb.pack_forget()
        self.c_more.pack_forget()
        self.c_cb.pack_forget()
        self._card_args = (plan, a)
        tag = VERDICT_TAG.get(plan.verdict, 'gold')
        col = {'good': COLORS['good'], 'bad': COLORS['bad'], 'warn': COLORS['warn']}.get(tag, COLORS['gold'])
        if a['done']:
            col = COLORS['good']
        uses = a['uses']
        now = a['now']
        if uses and not a['done']:
            now = ('다음 할 것: ' if self._sim_failed() else '지금 할 것: ') + now
        res = getattr(self, 'last_result', None) if self.item_kind == 'sim' else None
        if res:
            if res['lost']:
                msg, fg = f'✖ 방금 {res["what"]}: 원하는 옵션을 잃었어요 (손해)', COLORS['bad']
            elif res['gained']:
                msg, fg = f'✔ 방금 {res["what"]}: 원하는 옵션이 붙었어요', COLORS['good']
            else:
                msg, fg = f'✖ 방금 {res["what"]}: 실패, 붙은 건 목표 옵션이 아니에요', COLORS['bad']
            self.c_result.configure(text=msg, fg=fg)
            self.c_result.pack(fill='x', before=self.c_now)
        else:
            self.c_result.pack_forget()
        self.c_now.configure(text=now, fg=col)
        self.card.configure(highlightbackground=col)
        why, why_more = a['why'], ''
        cut = why.find('. ')
        if cut > 0 and len(why) > 90:            # first sentence on the card, the rest folds with 되면/안 되면
            why, why_more = why[:cut + 1], why[cut + 2:]
        lines = [why, ('준비물: ' + ', '.join(uses)) if uses else '',
                 '\n'.join(x for x in (why_more, ('되면 → ' + a['ok']) if a['ok'] else '') if x),
                 '\n'.join(x for x in (('안 되면 → ' + a['fail']) if a['fail'] else '', a.get('rare', '')) if x)]
        if a['odds']:
            lines[0] = (lines[0] + '\n' if lines[0] else '') + '기대: ' + a['odds']
        for i, (lb, text) in enumerate(zip(self.c_lines, lines)):
            if text and (i < 2 or self.card_more):
                lb.configure(text=text)
                lb.pack(fill='x', anchor='w')
            if i == 1 and (lines[2] or lines[3]):
                self.c_more.configure(text='▾ 되면 / 안 되면 접기' if self.card_more else '▸ 되면 / 안 되면 보기')
                self.c_more.pack(fill='x', anchor='w')
        stuck = not a['done'] and not uses
        if (not a['done'] and plan.options and plan.verdict != '희귀 재화 필요') or (self.item_kind == 'sim' and stuck):
            self.c_cb.pack(fill='x', pady=(6, 0))
        if self.item_kind == 'sim':
            # practice: use it on the virtual item right here, not the game copy flow (user screenshot)
            self.c_real_btn.pack_forget()
            if stuck:
                self.c_sim_btn.pack_forget()
            elif not self.c_sim_btn.winfo_manager():
                self.c_sim_btn.pack(side='top', anchor='w', before=self.c_hint)
            names = [u for u in uses if u != '영혼의 우물']
            self.c_sim_btn.configure(text=('써 보기: ' + ' + '.join(names)) if names else '연습 아이템에 써 보기',
                                     wraplength=max(240, self.card.winfo_width() - 40), justify='left')
            self._fill_alts(a.get('alts') or [], skip=names)
            hint = '가상 아이템에만 써요. 게임 아이템은 안 바뀌어요.'
            rep = getattr(self, '_repeat', (None, 0))[1]
            if stuck:
                if not self.c_restart.winfo_manager():
                    self.c_restart.pack(side='top', anchor='w', pady=(4, 0), before=self.c_hint)
                hint = (a['fail'] if a.get('reset') and a.get('fail') else
                        '이 아이템은 일반 재화로는 여기까지예요. 새 베이스로 다시 시작하는 게 정석이에요.')
            elif self._sim_failed() or rep >= 3:
                if not self.c_restart.winfo_manager():
                    self.c_restart.pack(side='top', anchor='w', pady=(4, 0), before=self.c_hint)
                if rep >= 3:
                    hint = (f'같은 걸 {rep}번째 추천 중이에요. 이렇게 계속 굴리면 비싸요: 새 베이스로 다시 시작하는 게 '
                            '더 쌀 수 있어요.')
                else:
                    hint = ('이어가려면 위 버튼, 이 아이템을 버리고 처음부터 하려면 "새 베이스로 다시 시작". '
                            + (a.get('fail') or ''))
            else:
                self.c_restart.pack_forget()
            self.c_hint.configure(text=hint, fg=COLORS['warn'] if (stuck or self._sim_failed() or rep >= 3)
                                  else COLORS['dim'])
        else:
            self.c_sim_btn.pack_forget()
            self.c_alts.pack_forget()
            self.c_restart.pack_forget()
            if not self.c_real_btn.winfo_manager():
                self.c_real_btn.pack(side='top', anchor='w', before=self.c_hint)
            self.c_hint.configure(text='게임에서 결과 아이템을 Ctrl+Alt+C로 복사한 뒤 누르세요 (F10이면 자동)',
                                  fg=COLORS['dim'])

    def _toggle_card_more(self):
        self.card_more = not self.card_more
        if getattr(self, '_card_args', None):
            self._fill_card(*self._card_args)

    def _draw_plan(self):
        """단계별 계획표: the recipe's steps (done ✔ / now ▶ / later ○) and, for every wanted mod still missing, the
        chance one exalted orb of each grade adds it (by weight) and how many it takes on average."""
        page = self
        o = self.plan_box
        o.clear()
        if not page.chosen or not page.item:
            o.line('단계별 계획', 'bold', 'gold')
            o.line('"② 원하는 옵션"에서 옵션을 체크하면 여기에 제작법 단계와 확률이 나와요.', 'dim')
            return
        r = page._recipe()
        plan = getattr(page, 'last_plan', None)
        a = getattr(page, 'last_short', None) or {}
        if r:
            tier = page._tier()
            extra = ', '.join(x for x in (R.tier_label(r, tier), R.tier_cost(r, tier)) if x)   # no "(x, )"
            o.line(f'단계별 계획 · 제작법: {r["slot_kr"]} {r["archetype"]}' + (f' ({extra})' if extra else ''),
                   'bold', 'gold')
            now = getattr(page, 'recipe_now', -1)
            rt = plan.recipe_route if plan is not None else {}
            if rt.get('blocked'):
                o.line('이 아이템엔 안 맞는 제작법이라 보기만 해요 (지금 할 것에 안 씀): ' + rt['blocked'], 'warn')
            elif ROUTE_STATE.get(rt.get('check')):
                o.line(ROUTE_STATE[rt['check']], 'warn')
            failed = rt.get('check') is False
            stop = rt.get('check') == 'stop'
            st = plan.state if plan is not None else None
            met = len(st.met()) if st is not None else 0
            socks = len(str((st.item.properties or {}).get('Sockets') or '').split()) if st is not None else 0
            t_steps = next((x for x in r['tiers'] if x['tier'] == tier), {}).get('steps', [])
            facts = item_facts(st)
            for sv in R.steps_view(r, tier, None, getattr(page, '_recipe_base', ''), rt.get('free'), facts):
                i = sv.index - 1
                # an item picked up / bought did not go through the earlier steps: no ✔ for them, and a check
                # it does not meet says so (home 1.7.3: "생명력 또는 공속" ✔ on gloves without either)
                if 0 <= now and i < now:
                    mark, tag = '·', 'dim'
                    if sv.check and i < len(t_steps) and met < R.check_need(t_steps[i]):
                        mark, tag = '✖', 'dim'
                elif i == now:
                    mark, tag = ('■', 'warn') if stop else ('▶', 'gold')
                else:
                    mark, tag = '○', ''
                if i == now and failed:
                    mark, tag = '✖', 'bad'
                tail = ('   ← 여기서 멈춤 (더 박지 말고 쓰거나 새 베이스로)' if stop else '   ← 지금') if i == now else ''
                if socks and any('아티피서' in u or 'Artificer' in u for u in sv.uses) and '소켓' in sv.text:
                    tail += f'   (이미 홈 {socks}개)'
                o.line(f'{mark} {sv.index}. {sv.text}' + tail, tag)
                if i != now:
                    for kind, text in (R.mark_warn(t_steps[i], facts) if i < len(t_steps) else []):
                        o.line(f'     {"⛔" if kind == "block" else "⚠"} {text}', 'bad' if kind == 'block' else 'warn')
                    continue
                if sv.on_success and not failed:
                    o.line(f'     되면: {sv.on_success}', 'good')
                if sv.on_fail:
                    o.line(f'     안 되면: {sv.on_fail}', 'bad' if failed else 'dim')
                if sv.stop_or_buy:
                    o.line(f'     멈춤/구매: {sv.stop_or_buy}', 'warn')
                if sv.losses:
                    o.line(f'     잃을 수 있는 것: {sv.losses}', 'dim')
                if sv.warn:
                    o.line(f'     ⚠ {sv.warn}', 'warn')
            if now < 0 and a.get('now'):
                o.line(f'▶ 지금 (코치): {a["now"]}', 'gold')
        else:
            o.line('단계별 계획', 'bold', 'gold')
            if a.get('now'):
                o.line(f'▶ 지금: {a["now"]}', 'gold')
        rows = coach.route_table(plan.state) if plan is not None else []
        if rows:
            o.line()
            o.line('남은 원하는 옵션: 엑잘티드 한 번에 붙을 확률 (쪽 징조 켰을 때)', 'bold')
            names = {'exalt': '엑잘', 'greater_exalt': '상위', 'perfect_exalt': '완벽'}
            for row in rows:
                t, p = row['target'], row['p']
                best = row['best']
                side = '접두' if t.side == 'prefix' else '접미'
                if row['why'] == 'group':
                    o.line(f'· [{side}] {t.label}: 같은 종류 옵션이 이미 있어서 엑잘로는 안 붙어요 (그 줄을 바꿔야 해요)', 'bad')
                    continue
                if row['why'] == 'desecrated':
                    o.line(f'· [{side}] {t.label}: 훼손으로만 얻는 옵션 · 엑잘 확률 해당 없음', 'warn')
                    continue
                if row['why'] == 'level':
                    o.line(f'· [{side}] {t.label}: 이 아이템 레벨에선 안 붙어요', 'bad')
                    continue
                o.line(f'· [{side}] {t.label}' + (f'  ({side} 칸이 꽉 차서 지금 바로는 못 써요: 먼저 한 줄 비우기)'
                                                 if row['full'] else ''), 'warn' if row['full'] else '')
                parts = [f'{names[k]} 못 씀 (아이템 레벨 낮음)' if k in row.get('unusable', ()) else
                         f'{names[k]} {v * 100:.1f}%' if v is not None else f'{names[k]} 확률 미검증'
                         for k, v in p.items()]
                tail = f'  → {names[best]} 평균 {1 / p[best]:.0f}개' if best else '  (순위 없음: 가중치 확인 부족)'
                o.line('    ' + ' · '.join(parts) + tail, 'good' if best and p[best] >= 0.1 else '')
            shown = [c for x in rows for k, c in x['covers'].items() if x['p'].get(k)]
            gap = 1 - min(shown) if shown else 0
            o.line('확률은 poe2db 커뮤니티 가중치로 계산한 추정이에요 (공식값 아님'
                   + (f', 가중치 없는 후보 {gap * 100:.0f}%는 평균값' if gap > 0.005 else '')
                   + '). 가중치 확인이 80% 미만인 등급은 숫자를 안 보여줘요. 각 줄은 앞 단계가 성공했다고 보고, '
                   '평균 개수에는 실패한 줄을 지우는 비용·재시도 준비 비용이 빠져 있어요.', 'dim')

    def _sim_failed(self):
        res = getattr(self, 'last_result', None)
        return bool(self.item_kind == 'sim' and res and (res['lost'] or not res['gained']))

    def _sim_restart(self):
        """Fresh white base of the same type in practice (the old one stays in 되돌리기)."""
        w = getattr(self, '_sim', None)
        if w is None or w.item is None:
            return
        old = w._snapshot()
        self.last_result = None
        self._repeat = (None, 0)
        w.new_item(w.item.base)
        w.undo = [old]

    def _fill_alts(self, alts, skip=()):
        """Practice card: the other ways as buttons ("다른 방법 써 보기"), 💎 = rare currency (on the virtual item)."""
        for w in self.c_alts.winfo_children():
            w.destroy()
        alts = [x for x in alts if [u for u in x['uses'] if u != '영혼의 우물'] != list(skip)]
        w = getattr(self, '_sim', None)
        if w is not None and hasattr(w, 'map_uses'):        # only ways the practice bench can really do
            alts = [x for x in alts if w.map_uses(x['uses']) is not None]
        if not alts:
            self.c_alts.pack_forget()
            return
        tk.Label(self.c_alts, text='다른 방법도 써 보기:', bg=COLORS['panel'], fg=COLORS['dim'], font=FONT,
                 anchor='w').pack(side='top', anchor='w')
        for x in alts:
            names = [u for u in x['uses'] if u != '영혼의 우물']
            text = ('💎 ' if x['rare'] else '') + '써 보기: ' + ' + '.join(names)
            button(self.c_alts, text, lambda u=x['uses']: self._sim_use(u)).pack(side='top', anchor='w', pady=1)
        if not self.c_alts.winfo_manager():
            self.c_alts.pack(side='top', anchor='w', pady=(4, 0), before=self.c_hint)

    def _sim_use(self, uses):
        w = getattr(self, '_sim', None)
        if w is None or w.item is None:
            self.c_hint.configure(text='먼저 시뮬레이션 탭에서 가상 아이템을 만들어 주세요.', fg=COLORS['warn'])
            return
        if not w.follow_uses(uses):
            self.c_hint.configure(text=w.coach.cget('text') or '이 재료는 시뮬레이션에서 못 써요.', fg=COLORS['warn'])

    def _sim_use_now(self):
        """The card's practice button: the simulator uses what the coach says on the virtual item."""
        w = getattr(self, '_sim', None)
        if w is None or w.item is None:
            self.c_hint.configure(text='먼저 시뮬레이션 탭에서 가상 아이템을 만들어 주세요.', fg=COLORS['warn'])
            return
        if not w.follow_coach():
            self.c_hint.configure(text=w.coach.cget('text') or '이 재료는 시뮬레이션에서 못 써요.', fg=COLORS['warn'])

    # ---- below: everything else, folded (click a heading to open)
    def _section(self, title, writer, count=None):
        o = self.out
        t = o.text
        key = 'sec_' + str(abs(hash(title)) % 10 ** 8)
        opened = title in self.open_secs
        head = ('▾ ' if opened else '▸ ') + title + (f' ({count})' if count else '')
        t.configure(state='normal')
        hstart = t.index('end-1c')
        t.insert('end', head + '\n', ('bold', 'hdr', key + '_h'))
        t.configure(state='disabled')
        start = t.index('end-1c')
        writer()
        o.line()
        end = t.index('end-1c')
        t.tag_add(key, start, end)
        t.tag_configure(key, elide=not opened)
        t.tag_bind(key + '_h', '<Button-1>', lambda _e, k=key, ti=title, hs=hstart: self._toggle(k, ti, hs))
        t.tag_bind(key + '_h', '<Enter>', lambda _e: t.configure(cursor='hand2'))
        t.tag_bind(key + '_h', '<Leave>', lambda _e: t.configure(cursor=''))

    def _toggle(self, key, title, hstart):
        t = self.out.text
        opened = title not in self.open_secs
        (self.open_secs.add if opened else self.open_secs.discard)(title)
        t.tag_configure(key, elide=not opened)
        t.configure(state='normal')
        t.delete(hstart, f'{hstart}+1c')
        t.insert(hstart, '▾' if opened else '▸', ('bold', 'hdr', key + '_h'))
        t.configure(state='disabled')

    def _all_steps(self, plan, state, r, tier):
        """전체 보기: every step at once (the chosen recipe, else the general route), done ✔ / now ▶ / later ○."""
        o = self.out
        if r:
            o.line(f'📖 {r["slot_kr"]} · {r["archetype"]}', 'bold', 'gold')
            o.line(f'예산 {R.tier_label(r, tier)} ({R.tier_cost(r, tier)}'
                   + (f', {R.price_date(r, tier)} 시세' if R.price_date(r, tier) else '')
                   + f') · 신뢰도 {r.get("confidence", "")}', 'dim')
            now = getattr(self, 'recipe_now', -1)
            facts = item_facts(state)
            t_steps = next((x for x in r['tiers'] if x['tier'] == tier), {}).get('steps', [])
            for sv in R.steps_view(r, tier, None, getattr(self, '_recipe_base', ''), None, facts):
                i = sv.index - 1
                if now >= 0 and i < now:
                    o.line(f'  ✔ {sv.text}', 'dim')
                elif i == now:
                    o.line(f'  ▶ {sv.text}   ← 지금', 'gold')
                else:
                    o.line(f'  ○ {sv.text}')
                bits = []
                if sv.uses:
                    bits.append('사용: ' + ', '.join(sv.uses))
                if sv.omens:
                    bits.append('징조: ' + ', '.join(sv.omens))
                if sv.cond:
                    bits.append('조건: ' + sv.cond)
                if bits:
                    o.line('      ' + ' · '.join(bits), 'blue' if i == now else 'dim')
                if sv.on_fail and i == now:
                    o.line('      실패하면: ' + sv.on_fail, 'bad')
                if not (now >= 0 and i < now):          # a forgemark / bloodvial this item can't take (still ahead)
                    for kind, text in (R.mark_warn(t_steps[i], facts) if i < len(t_steps) else []):
                        o.line(f'      {"⛔" if kind == "block" else "⚠"} {text}', 'bad' if kind == 'block' else 'warn')
            check = (plan.recipe_route or {}).get('check')
            if now < 0 and ROUTE_STATE.get(check):
                o.line('  ' + ROUTE_STATE[check], 'warn')
            elif now < 0 and plan.options:
                o.line('  (코치 추천은 이 제작법 밖의 방법이에요: 위 카드대로 하세요)', 'warn')
            if r.get('finish'):
                o.line('  ○ 마무리: ' + ' → '.join(f['do'] for f in r['finish']))
        elif plan.route:
            o.line(f'전체 흐름 ({plan.stage} 기준)', 'bold', 'gold')
            for text, mark in plan.route:
                o.line(('  ▶ ' if mark == 'now' else '  ✔ ' if mark == 'done' else '  ○ ') + text
                       + ('   ← 지금' if mark == 'now' else ''), 'gold' if mark == 'now' else ('dim' if mark == 'done' else ()))
        o.line()

    def _sections(self, plan, state, a):
        o = self.out
        self._section('아이템 상태', lambda: self.show_item(state, clear=False))
        for p in state.problems[:2]:
            o.line('! ' + p, 'warn')
        if self.buy_div() is not None and self.valid_buy() is None:
            self._drop_buy()                    # never compare with a price typed for another state
        buy = self.valid_buy()
        gap = self.buy_gap()
        if buy is not None and gap:            # the search could not check every must line: show, never compare
            o.line(f'  매물 값 {buy:g} div: 거래소 검색에 꼭 목표 {", ".join(gap)}을(를) 못 넣어서 비교하지 않아요 '
                   '(그 줄이 붙은 매물인지 직접 확인)', 'warn')
            buy = None
        stop = coach.stop_check(plan, buy)
        if stop:
            bars = coach.cost_bars(plan, buy)

            def w_stop():
                for label, bar, val, style in bars:      # 제작 vs 구매 at a glance, numbers below
                    o.write(f'  {label:<6}', 'bold')
                    o.write(bar + ' ', style)
                    o.line(val, 'dim')
                if bars:
                    o.line('  재료값: ' + coach.craft_vs_buy(plan, buy)['note'], 'dim')
                for name, text, style in stop:
                    o.write(f'  {name}: ', 'bold')
                    o.line(text, style)
            self._section('여기서 멈출까? (끼기 · 계속 · 사기)', w_stop)
        rest = plan.options if plan.verdict == '희귀 재화 필요' else plan.options[1:]   # best itself is rare then
        common = [x for x in rest if not x.rare]
        rare = [x for x in rest if x.rare]
        if common:
            def w_other():
                for opt in common[:6]:
                    o.write(f'  · {opt.title}', ())
                    o.write(f'  — {opt.odds_text}', 'dim')
                    if opt.p_loss:
                        o.write(f', 잃을 위험 {opt.p_loss * 100:.0f}%', 'dim')
                    o.line()
                best = plan.best
                if best and best.note:
                    o.line('참고: ' + best.note, 'dim')
                if best and not best.verified:
                    o.line('※ 추천 방법에 게임에서 확인 안 된 규칙이 섞여 있어요.', 'warn')
            self._section('다른 방법', w_other, len(common))
        if rare:
            def w_rare():
                o.line('구하기 어렵거나 비싼 재화예요. 기본 추천에서는 뺐고, 가지고 있으면 이렇게 해 볼 수 있어요.', 'dim')
                for opt in rare[:6]:
                    o.write(f'  💎 {opt.title}', 'gold')
                    o.write(f'  — {opt.odds_text}', 'dim')
                    o.line(f'  ({opt.rare})', 'dim')
                    if opt.how:
                        o.line(f'      {opt.how}', 'dim')
            self._section('💎 희귀 재화가 있으면', w_rare, len(rare))
        if self._recipe() and self.view.get() != 'all':
            self._section('제작법 자세히 (출처·베이스·목표)', lambda: self._show_recipe(state))
        elif self._recipe():
            self._section('제작법 출처·베이스·목표', lambda: self._show_recipe(state, steps=False))
        if plan.finish:
            self._section('마무리 순서', lambda: [o.line(f'  {i}. {t}') for i, t in enumerate(plan.finish, 1)])
        if plan.recovery:
            self._section('망했을 때 (지금 아이템에 맞는 것)', lambda: [o.line('  · ' + t, 'dim') for t in plan.recovery])

        def w_rules():
            for x in plan.stop_rules:
                o.line('  · ' + x, 'dim')
            for t in plan.tips:
                o.line('  · ' + t, 'dim')
        self._section('멈춰야 할 때 · 제작 팁', w_rules)

        def w_odds():
            from ..craft import moddb as _m
            o.line('"기대" 확률은 이번에 오브 한 개를 썼을 때 원하는 속성이 하나라도 붙을 확률이에요.', 'dim')
            if self.item and _m.has_real_weights(self.item.base):
                o.line('poe2db.tw에 실린 옵션별 출현 가중치로 계산한 추정값이에요 (GGG 공식 수치가 아니라 커뮤니티 데이터). '
                       '훼손 후보는 가중치가 공개 안 돼서 일반 속성 + 군주 전용 속성이 같은 확률로 나온다고 가정해요.', 'dim')
            else:
                o.line('이 베이스는 가중치 데이터가 없어서 "붙을 수 있는 옵션 수"로 낸 대략값이에요 (같은 확률로 가정).', 'dim')
        self._section('확률은 어떻게 계산했나', w_odds)

    def practice_this(self):
        """Copy the real item (as read from the game copy) into the simulator, targets included, so a plan can be
        tried without spending currency (user's ring 2026-12-28: same result from F7 copy and the simulator)."""
        from ..craft import sim as S
        text = self.inp.get() if self.item is not None else ''
        if not text:
            messagebox.showinfo('제작 코치', '먼저 게임 아이템을 복사해서 읽어 주세요.', parent=self)
            return
        try:
            it = S.from_copy(text)
        except S.SimError as exc:
            messagebox.showinfo('제작 코치', str(exc), parent=self)
            return
        rows = [[g, s, t] + (['optional'] if (g, s) in self.optional else []) for (g, s), t in self.chosen.items()]
        data = _load_saved('sim')
        data[it.base] = {'targets': rows}
        try:
            _targets_file('sim').write_text(json.dumps(data, ensure_ascii=False), encoding='utf-8')
        except OSError:
            pass
        self.set_mode('sim')
        self.open_sim().load(it)

    def open_sim(self):
        """Practice tab (same screen): pick a base and item level, use currency on a virtual item; the work bench
        above shows it like the game's item window and the coach follows along."""
        self.tabs.select(self.sim_tab)
        return self._ensure_sim()

    def _ensure_sim(self):
        from .craft_sim import SimWindow
        sim_win = getattr(self, '_sim', None)
        if sim_win is None or not sim_win.win.winfo_exists():
            self._sim = SimWindow(self, parent=self.sim_tab)
        return self._sim

    def _tab_changed(self):
        if self.tabs.select() == str(self.sim_tab):
            self._ensure_sim()
            if self.mode != 'sim':
                self.set_mode('sim')
