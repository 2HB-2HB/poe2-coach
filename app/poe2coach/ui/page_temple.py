"""바알 사원(앗지리의 사원) 탭: 9x9 방 배치를 앱 안에서 찍어 넣고, 받은 방 카드 6장을 어디에 놓으면 좋은지
목표별로 추천해요. 게임 화면은 읽지 않아요(사원 콘솔 스크린샷을 받으면 화면 읽기를 붙일 자리만 있어요).

칸은 게임처럼 마름모로 그려요. 현관·앗지리 석실 위치는 아직 확인 전이라 오른쪽 클릭으로 옮길 수 있어요."""
from __future__ import annotations

import tkinter as tk
from tkinter import messagebox, ttk

from .. import temple as T
from ..paths import DATA
from .common import px, COLORS, FONT, FONT_B, FlowFrame, button, side_panel, fit_scroll

H = 26                    # half diagonal of one diamond cell (px) before the window is measured
ERASE = '__erase__'
ROMAN = {1: 'I', 2: 'II', 3: 'III', 4: 'IV'}
TIER_COL = {1: '#9aa3b2', 2: '#7fb8ff', 3: '#e8b64c', 4: '#ff8a5c'}
PATH_FILL, ROOM_FILL, EMPTY_FILL = '#5a4a30', '#25324a', '#171d28'


class TemplePage(ttk.Frame):
    title = '바알 사원'
    icon = 'temple'

    def __init__(self, parent, state):
        super().__init__(parent, padding=10)
        self.state = state
        saved = T.load()
        self.grid_ = saved['grid']
        self.history = []
        self.pick = 'Path'
        self.recs = []
        self.focus_rec = None
        self.hover = None
        self._icons = {}
        self.unsure = set(saved.get('unsure') or ())   # F6 saw something there but couldn't name it (확인 필요)

        ttk.Label(self, text='바알 사원(앗지리의 사원) 배치 도우미: 지금 사원 모습을 칸에 찍어 넣고, 받은 방 카드를 '
                             '오른쪽에 고르면 "이 카드 → 이 칸"을 추천해요. 규칙과 점수는 커뮤니티 규칙 기반 추정이고, '
                             '방 수치는 게임 데이터 기준이지만 게임에서 확인 전이에요.',
                  wraplength=px(1100)).pack(anchor='w')
        top = FlowFrame(self)
        top.pack(fill='x', pady=6)
        ttk.Label(top, text='목표').pack(side='left')
        self.goal_names = {v[0]: k for k, v in T.GOALS.items()}
        self.goal = tk.StringVar(value=T.GOALS[saved['goal']][0])
        cb = ttk.Combobox(top, textvariable=self.goal, values=list(self.goal_names), width=24, state='readonly')
        cb.pack(side='left', padx=4)
        cb.bind('<<ComboboxSelected>>', lambda _e: self.changed())
        ttk.Label(top, text='  최고 등급').pack(side='left')
        self.cap = tk.StringVar(value=str(self.grid_.max_tier))
        cap = ttk.Combobox(top, textvariable=self.cap, values=['3', '4'], width=3, state='readonly')
        cap.pack(side='left', padx=4)
        cap.bind('<<ComboboxSelected>>', lambda _e: self._set_cap())
        ttk.Label(top, text='(4등급은 사원 아틀라스 노드를 찍었을 때)', foreground=COLORS['dim']).pack(side='left')
        button(top, '되돌리기', self.undo).pack(side='left', padx=(16, 4))
        button(top, '전부 지우기', self.clear).pack(side='left')
        self.rules = tk.BooleanVar(value=True)
        ttk.Checkbutton(top, text='놓을 때 규칙 검사', variable=self.rules, command=self._rules_note
                        ).pack(side='left', padx=12)
        self.rules_off = ttk.Label(self, text='규칙 검사 꺼짐: 게임 모습을 그대로 옮겨 적는 중. 규칙에 안 맞는 칸도 놓여요 '
                                              '(추천은 계속 규칙대로 계산해요).', foreground=COLORS['bad'])
        self.idea = tk.StringVar()
        self.idea_lab = ttk.Label(self, textvariable=self.idea, foreground=COLORS['gold'])
        self.idea_lab.pack(anchor='w')

        body = ttk.Frame(self)
        body.pack(fill='both', expand=True)
        # ---- left: room palette
        left = ttk.Frame(body, width=px(236))
        left.pack(side='left', fill='y')
        left.pack_propagate(False)
        ttk.Label(left, text='놓을 방 (클릭 = 고르기, 마우스 올리면 설명)', font=FONT_B, wraplength=px(230)
                  ).pack(anchor='w')
        pal = tk.Frame(left, bg=COLORS['panel'])
        pal.pack(fill='both', expand=True, pady=4)
        pcv = tk.Canvas(pal, bg=COLORS['panel'], highlightthickness=0, width=px(216))
        psb = ttk.Scrollbar(pal, orient='vertical', command=pcv.yview)
        pcv.configure(yscrollcommand=psb.set)
        psb.pack(side='right', fill='y')
        pcv.pack(side='left', fill='both', expand=True)
        inner = tk.Frame(pcv, bg=COLORS['panel'])
        pcv.create_window(0, 0, window=inner, anchor='nw')
        inner.bind('<Configure>', lambda _e: fit_scroll(pcv))
        pcv.bind('<Configure>', lambda _e: fit_scroll(pcv))
        self.pal_rows = {}
        kinds = [('room', '방'), ('special', '특수'), ('restricted', '제한된 방 (건축가 처치 후)')]
        self._pal_row(inner, ERASE, '지우개 (칸 비우기)', None)
        self.card_tip = RoomCard(self)
        for kind, label in kinds:
            tk.Label(inner, text=label, bg=COLORS['panel'], fg=COLORS['dim'], font=FONT, anchor='w'
                     ).pack(fill='x', pady=(8, 2), padx=4)
            grid = tk.Frame(inner, bg=COLORS['panel'])
            grid.pack(fill='x', padx=2)
            i = 0
            for t in T.card_types():
                if T.types()[t]['kind'] == kind:
                    self._pal_tile(grid, t, i)
                    i += 1
            if kind == 'restricted':
                # 1.0.1 (atlas "Secrets of the Ancients"): one more restricted room per Terraforming Research Room
                tk.Label(inner, text='1.0.1: 아틀라스 "고대인의 비밀"을 찍으면 건축가에게서 얻은 Terraforming Research '
                                     '방 하나당 제한된 방을 하나 더 놓을 수 있어요 (다른 제한된 방에 써도 돼요).',
                         bg=COLORS['panel'], fg='#f0954a', font=FONT, anchor='w', justify='left',
                         wraplength=px(200)).pack(fill='x', pady=(4, 2), padx=4)
        # ---- right: cards + suggestions
        outer, side = side_panel(body, width=360, title='받은 방 카드')
        outer.pack(side='right', fill='y')
        # ---- centre: the grid
        mid = ttk.Frame(body)
        mid.pack(side='left', fill='both', expand=True, padx=8)
        self.h, self.ox = H, 20
        self.cv = tk.Canvas(mid, width=18 * H + 40, height=18 * H + 40, bg=COLORS['bg'], highlightthickness=0)
        self.cv.pack(fill='both', expand=True)
        self.cv.bind('<Configure>', self._resize)
        self.cv.bind('<Button-1>', self.click)
        self.cv.bind('<Button-3>', self.menu)
        self.cv.bind('<Motion>', self.motion)
        self.cv.bind('<Leave>', lambda _e: self._show_info(None))
        self.msg = tk.StringVar()
        ttk.Label(mid, textvariable=self.msg, foreground=COLORS['warn']).pack(anchor='w')
        self.info = tk.Text(mid, height=6, bg=COLORS['panel'], fg=COLORS['fg'], font=FONT, relief='flat',
                            wrap='word', state='disabled')
        self.info.pack(fill='x', pady=4)
        ttk.Label(mid, text='왼쪽 클릭 = 고른 방 놓기 · 오른쪽 클릭 = 지우기/등급 정하기/현관·석실 옮기기 · '
                            '초록 테두리 = 놓을 수 있는 칸 · 금색 번호 = 추천 순서',
                  foreground=COLORS['dim'], wraplength=px(600)).pack(anchor='w')
        ttk.Label(mid, text='게임에서 읽기: 사원 콘솔을 열고 F6 한 번 → 칸과 받은 카드를 그대로 가져와요. '
                            '주황 칸 = 뭔가 있는데 못 알아본 칸 (확인 필요, 직접 골라 줘).',
                  foreground=COLORS['dim'], wraplength=px(600)).pack(anchor='w', pady=(4, 0))
        # the hand: the cards really got (icon + name + ✕), and one picker to add the next one (max 6)
        self.hand = [c for c in saved['cards'] if c][:6]
        self.hand_box = ttk.Frame(side)
        self.hand_box.pack(fill='x')
        self.add_var = tk.StringVar(value='')
        self.add_names = {T.kr(t): t for t in T.card_types()}
        add = ttk.Frame(side)
        add.pack(fill='x', pady=(4, 0))
        ttk.Label(add, text='받은 카드 추가').pack(side='left')
        self.add_cb = ttk.Combobox(add, textvariable=self.add_var, values=list(self.add_names), width=20,
                                   state='readonly')
        self.add_cb.pack(side='left', padx=4)
        self.add_cb.bind('<<ComboboxSelected>>', lambda _e: self.add_card())
        button(side, '카드 비우기', self.clear_cards).pack(anchor='w', pady=4)
        ttk.Label(side, text='추천 (위가 좋아요, 추정)', font=FONT_B).pack(anchor='w', pady=(8, 2))
        self.rec_box = ttk.Frame(side)
        self.rec_box.pack(fill='x')
        self._mark_pick()
        self.changed()

    # ------------------------------------------------------------------ pictures
    def room_icon(self, t, sub=2):
        key = (t, sub)
        if key not in self._icons:
            name = T.types().get(t, {}).get('icon')
            img = None
            if name:
                try:
                    img = tk.PhotoImage(file=str(DATA / 'temple' / 'icons' / name))
                    if sub > 1:
                        img = img.subsample(sub)
                except tk.TclError:
                    img = None
            self._icons[key] = img
        return self._icons[key]

    def _pal_row(self, parent, t, text, img):
        lab = tk.Label(parent, text=' ' + text, image=img or '', compound='left', anchor='w', bg=COLORS['panel'],
                       fg=COLORS['fg'], font=FONT, padx=4, pady=1, cursor='hand2')
        lab.image = img
        lab.pack(fill='x')
        lab.bind('<Button-1>', lambda _e: self.set_pick(t))
        self.pal_rows[t] = lab

    def _pal_tile(self, grid, t, i):
        """One room as an icon tile (3 per row), short name under it; hover = room card."""
        img = self.room_icon(t, 1)
        name = T.kr(t).replace('테라포밍 연구: ', '테라포밍 ')
        # two per row with the whole name (three cut long names short)
        lab = tk.Label(grid, text=name, image=img or '', compound='top', wraplength=px(96),
                       width=98 if img else 12, height=96 if img else 4, bg=COLORS['panel'], fg=COLORS['fg'],
                       font=(FONT[0], 8), cursor='hand2', bd=1, relief='flat', highlightthickness=2,
                       highlightbackground=COLORS['panel'])
        lab.image = img
        lab.grid(row=i // 2, column=i % 2, padx=2, pady=2, sticky='n')
        lab.bind('<Button-1>', lambda _e: self.set_pick(t))
        lab.bind('<Enter>', lambda _e: self.card_tip.show(t, lab))
        lab.bind('<Leave>', lambda _e: self.card_tip.hide())
        self.pal_rows[t] = lab

    def set_pick(self, t):
        self.pick = t
        self._mark_pick()
        self.draw()

    def _mark_pick(self):
        for t, lab in self.pal_rows.items():
            on = t == self.pick
            lab.configure(bg=COLORS['button_hi'] if on else COLORS['panel'])
            if t != ERASE:
                lab.configure(highlightbackground=COLORS['gold'] if on else COLORS['panel'])

    # ------------------------------------------------------------------ geometry
    def _resize(self, e):
        h = max(16, min((e.width - 40) // 18, (e.height - 20) // 18, 40))
        ox = max(20, (e.width - 18 * h) // 2)
        if (h, ox) != (self.h, self.ox):
            self.h, self.ox = h, ox
            self.draw()

    def _cells(self):
        """All grid cells, plus the entrance and Atziri's chamber when they sit outside the grid."""
        out = [(r, c) for r in range(T.N) for c in range(T.N)]
        for fixed in (self.grid_.entrance, self.grid_.atziri):
            if fixed not in out:
                out.append(fixed)
        return out

    def centre(self, cell):
        r, c = cell
        return self.ox + self.h * 9 + (c - r) * self.h, 20 + self.h + (c + r) * self.h

    def cell_at(self, x, y):
        # invert the 45 degree turn: u = c - r, v = c + r
        u = (x - self.ox - self.h * 9) / self.h
        v = (y - 20 - self.h) / self.h
        c, r = round((u + v) / 2), round((v - u) / 2)
        if (0 <= r < T.N and 0 <= c < T.N) or (r, c) in (self.grid_.atziri, self.grid_.entrance):
            cx, cy = self.centre((r, c))
            if abs(x - cx) + abs(y - cy) <= self.h:
                return (r, c)
        return None

    # ------------------------------------------------------------------ drawing
    def draw(self):
        cv, g = self.cv, self.grid_
        cv.delete('all')
        ev = T.evaluate(g)
        legal = set()
        if self.pick and self.pick != ERASE:
            legal = {(r, c) for r in range(T.N) for c in range(T.N) if T.can_place(g, (r, c), self.pick)[0]}
        for cell in self._cells():
            x, y = self.centre(cell)
            t = g.type_at(cell)
            fill = EMPTY_FILL if t is None else (PATH_FILL if t in T.CONNECT else ROOM_FILL)
            if t in T.FIXED:
                fill = '#4a2a2a' if t == "Atziri's Chamber" else '#3a3a24'
            outline = COLORS['line']
            width = 1
            if cell in legal:
                outline, width = COLORS['good'], 2
            e = ev.get(cell)
            if e and e['powered'] is False:
                outline, width = COLORS['bad'], 2
            if cell in self.unsure and t is None:
                outline, width = '#f0954a', 2
            if cell == self.hover:
                outline, width = '#ffffff', 2
            pts = (x, y - self.h + 1, x + self.h - 1, y, x, y + self.h - 1, x - self.h + 1, y)
            cv.create_polygon(*pts, fill=fill, outline=outline, width=width)
            if t is None:
                if cell in self.unsure:
                    cv.create_text(x, y, text='?', fill='#f0954a', font=FONT_B)
                continue
            img = self.room_icon(t, 2 if self.h >= 24 else 3)
            if img:
                cv.create_image(x, y - 2, image=img)
            elif t == 'Path':
                cv.create_text(x, y, text='길', fill='#d8c8a0', font=FONT)
            elif t == 'Entrance':
                cv.create_text(x, y, text='현관', fill=COLORS['fg'], font=FONT_B)
            if e and t not in T.CONNECT:              # roman numerals at the lower right, like the game
                cv.create_text(x + self.h * 0.42, y + self.h * 0.42, text=ROMAN.get(e['tier'], str(e['tier'])),
                               fill=TIER_COL.get(e['tier'], COLORS['fg']), font=(FONT[0], 9, 'bold'))
            if t not in T.CONNECT and t not in T.FIXED and T.exposure(g, cell) >= 1.0:
                cv.create_text(x + self.h - 12, y, text='·', fill=COLORS['bad'], font=FONT_B)
        # generator range of the hovered generator
        if self.hover and g.type_at(self.hover) == 'Generator' and self.hover in ev:
            rng = T.gen_range(ev[self.hover]['tier'])
            for r in range(T.N):
                for c in range(T.N):
                    if abs(r - self.hover[0]) + abs(c - self.hover[1]) <= rng:
                        x, y = self.centre((r, c))
                        cv.create_oval(x - 3, y - 3, x + 3, y + 3, fill=COLORS['blue'], outline='')
        # suggestions: gold numbers
        for i, rec in enumerate(self.recs, 1):
            x, y = self.centre(rec['cell'])
            big = self.focus_rec == i - 1
            rad = 11 if big else 9
            cv.create_oval(x - rad, y - rad, x + rad, y + rad, fill=COLORS['gold'], outline='#fff' if big else '')
            cv.create_text(x, y, text=str(i), fill='#141923', font=(FONT[0], 9, 'bold'))

    # ------------------------------------------------------------------ actions
    def _remember(self):
        """One undo step: the board, the cards in hand and the 확인 필요 cells together."""
        self.history.append({'grid': self.grid_.to_dict(), 'hand': list(self.hand), 'unsure': set(self.unsure)})
        del self.history[:-50]

    def click(self, e):
        cell = self.cell_at(e.x, e.y)
        if cell is None:
            return
        g = self.grid_
        if self.pick == ERASE:
            if cell in g.cells or cell in self.unsure:
                self._remember()
                g.remove(cell)
                self.unsure.discard(cell)    # the player said what is there (nothing)
                self.changed()
            return
        if cell in (g.entrance, g.atziri):
            self.msg.set('현관·석실은 오른쪽 클릭 메뉴로 옮겨 줘')
            return
        if self.rules.get():
            g0 = g.copy()
            g0.remove(cell)                 # replacing a room: check the spot as if it were empty
            ok, why = T.can_place(g0, cell, self.pick)
            if not ok:
                self.msg.set(f'여기는 안 돼: {why} (게임 그대로 옮겨 적는 중이면 "놓을 때 규칙 검사"를 꺼 줘)')
                self._say_at(cell, why)
                return
        self._remember()
        g.place(cell, self.pick)
        self.unsure.discard(cell)            # only a placement that went through settles the cell
        self.msg.set('')
        self.changed()

    def _say_at(self, cell, text):
        """Short reason right beside the clicked cell (gone after a few seconds or the next redraw)."""
        cv = self.cv
        cv.delete('why')
        x, y = self.centre(cell)
        t = cv.create_text(x, y - self.h - 8, text=text, fill='#ffffff', font=FONT, tags=('why',))
        l, tp, r, b = cv.bbox(t)
        cv.create_rectangle(l - 6, tp - 3, r + 6, b + 3, fill='#5a2a2a', outline=COLORS['bad'], tags=('why',))
        cv.tag_raise(t)
        cv.after(3500, lambda: cv.delete('why'))

    def menu(self, e):
        cell = self.cell_at(e.x, e.y)
        if cell is None:
            return
        g = self.grid_
        m = tk.Menu(self, tearoff=0, bg=COLORS['panel'], fg=COLORS['fg'], activebackground=COLORS['button_hi'])
        if cell in g.cells:
            m.add_command(label='지우기', command=lambda: self._do(lambda: g.remove(cell)))
            sub = tk.Menu(m, tearoff=0, bg=COLORS['panel'], fg=COLORS['fg'], activebackground=COLORS['button_hi'])
            sub.add_command(label='자동 (이웃으로 계산)', command=lambda: self._set_tier(cell, None))
            for k in range(1, 5):
                sub.add_command(label=f'{ROMAN[k]} ({k}등급)', command=lambda k=k: self._set_tier(cell, k))
            m.add_cascade(label='등급 ▸', menu=sub)
        # board editing (where the entrance / Atziri are) kept apart from the room actions
        edit = []
        if cell == g.entrance and g.entrance != T.DEFAULT_ENTRANCE:
            edit.append(('현관을 게임 자리(왼쪽 아래 변 가운데 바깥)로',
                         lambda: self._do(lambda: setattr(g, 'entrance', T.DEFAULT_ENTRANCE))))
        if cell == g.atziri and g.atziri != T.DEFAULT_ATZIRI:
            edit.append(('앗지리 석실을 기본 자리(판 위쪽 바깥)로',
                         lambda: self._do(lambda: setattr(g, 'atziri', T.DEFAULT_ATZIRI))))
        if cell not in (g.entrance, g.atziri) and 0 <= cell[0] < T.N and 0 <= cell[1] < T.N:
            edit.append(('보드 편집: 현관을 여기로', lambda: self._do(lambda: g.move_fixed('entrance', cell))))
            edit.append(('보드 편집: 앗지리 석실을 여기로', lambda: self._do(lambda: g.move_fixed('atziri', cell))))
        if edit:
            if cell in g.cells:
                m.add_separator()
            for label, fn in edit:
                m.add_command(label=label, command=fn)
        rec = next((r for r in self.recs if r['cell'] == cell), None)
        if rec:
            m.add_separator()
            m.add_command(label=f'추천대로 {T.kr(rec["card"])} 놓기', command=lambda: self.place_rec(rec))
        try:
            m.tk_popup(e.x_root, e.y_root)
        finally:
            m.grab_release()

    def _do(self, fn):
        self._remember()
        fn()
        self.changed()

    def _set_tier(self, cell, k):
        self._do(lambda: self.grid_.cells[cell].update(tier=k))

    def _set_cap(self):
        self._do(lambda: setattr(self.grid_, 'max_tier', int(self.cap.get())))

    def undo(self):
        if self.history:
            step = self.history.pop()
            self.grid_ = T.Grid.from_dict(step['grid'])
            self.hand = list(step['hand'])
            self.unsure = set(step['unsure'])
            self.cap.set(str(self.grid_.max_tier))
            self.changed()

    def clear(self):
        if self.grid_.cells and not messagebox.askyesno('바알 사원', '배치한 방을 전부 지울까요? (되돌리기로 살릴 수 있어요)',
                                                        parent=self):
            return
        self._do(lambda: (self.grid_.cells.clear(), self.unsure.clear()))

    def _rules_note(self):
        if self.rules.get():
            self.rules_off.pack_forget()
        else:
            self.rules_off.pack(anchor='w', before=self.idea_lab)

    def add_card(self, name=None):
        t = self.add_names.get(name or self.add_var.get())
        self.add_var.set('')
        if t and len(self.hand) < 6:
            self.hand.append(t)
            self.changed()

    def drop_card(self, i):
        if 0 <= i < len(self.hand):
            del self.hand[i]
            self.changed()

    def _fill_hand(self):
        for w in self.hand_box.winfo_children():
            w.destroy()
        if not self.hand:
            ttk.Label(self.hand_box, text='아직 받은 카드가 없어. 아래에서 추가해 줘 (최대 6장).',
                      foreground=COLORS['dim']).pack(anchor='w')
        for i, t in enumerate(self.hand):
            row = tk.Frame(self.hand_box, bg=COLORS['panel'])
            row.pack(fill='x', pady=1)
            img = self.room_icon(t, 2)
            lab = tk.Label(row, text=f' {i + 1}. {T.kr(t)}', image=img or '', compound='left', anchor='w',
                           bg=COLORS['panel'], fg=COLORS['fg'], font=FONT)
            lab.image = img
            lab.pack(side='left', fill='x', expand=True)
            x = tk.Label(row, text='✕', bg=COLORS['panel'], fg=COLORS['dim'], font=FONT_B, cursor='hand2', padx=6)
            x.pack(side='right')
            x.bind('<Button-1>', lambda _e, k=i: self.drop_card(k))
        self.add_cb.configure(state='disabled' if len(self.hand) >= 6 else 'readonly')

    def clear_cards(self):
        self.hand = []
        self.changed()

    def place_rec(self, rec):
        if self.grid_.taken(rec['cell']):
            return
        self._remember()
        self.grid_.place(rec['cell'], rec['card'])
        # the card is used: take it out of the hand
        if rec['card'] in self.hand:
            self.hand.remove(rec['card'])
        self.changed()

    def apply_read(self, grid, cards, unsure=()):
        """An F6 read of the game's temple console: the board and the received cards as the game shows them
        (undo brings the old board back). Cells read as 'unknown' are marked 확인 필요."""
        self._remember()
        grid.max_tier = self.grid_.max_tier
        self.grid_ = grid
        self.unsure = set(unsure)
        self.hand = list(cards)[:6]
        self.msg.set('')
        self.changed()

    # ------------------------------------------------------------------ refresh
    def cards(self):
        return list(self.hand) + [''] * (6 - len(self.hand))

    def goal_key(self):
        return self.goal_names.get(self.goal.get(), 'atziri')

    def changed(self):
        goal = self.goal_key()
        self.idea.set('목표 요령: ' + T.GOALS[goal][1])
        # a cell read as "something there, not sure what" is never suggested (it may not be free)
        self.unsure = {c for c in self.unsure if not self.grid_.taken(c)}
        self.recs = T.recommend(self.grid_, self.cards(), goal, skip=self.unsure)
        self.focus_rec = None
        self._fill_hand()
        self._fill_recs()
        self.draw()
        try:
            T.save(self.grid_, self.cards(), goal, self.unsure)
        except OSError:
            pass

    def _fill_recs(self):
        for w in self.rec_box.winfo_children():
            w.destroy()
        if not any(self.cards()):
            ttk.Label(self.rec_box, text='위에서 받은 카드를 골라 줘.', foreground=COLORS['dim']).pack(anchor='w')
            return
        if not self.recs:
            ttk.Label(self.rec_box, text='놓을 수 있는 칸이 없어. 길부터 이어 줘.', foreground=COLORS['warn']
                      ).pack(anchor='w')
            return
        for i, rec in enumerate(self.recs):
            f = tk.Frame(self.rec_box, bg=COLORS['panel'], cursor='hand2')
            f.pack(fill='x', pady=2)
            img = self.room_icon(rec['card'], 2)
            head = tk.Label(f, text=f' {i + 1}. {T.kr(rec["card"])}  (점수 {rec["gain"]:+.1f})', image=img or '',
                            compound='left', anchor='w', bg=COLORS['panel'], fg=COLORS['gold'], font=FONT_B)
            head.image = img
            head.pack(fill='x')
            note = tk.Label(f, text='  ' + ' · '.join(rec['notes']), anchor='w', justify='left', wraplength=px(300),
                            bg=COLORS['panel'], fg=COLORS['fg'], font=FONT)
            note.pack(fill='x')
            b = button(f, '이 칸에 놓기', lambda r=rec: self.place_rec(r))
            b.pack(anchor='e', padx=4, pady=2)
            for w in (f, head, note):
                w.bind('<Enter>', lambda _e, k=i: self._focus(k))
                w.bind('<Button-1>', lambda _e, k=i: self._focus(k))

    def _focus(self, k):
        if self.focus_rec != k:
            self.focus_rec = k
            self.draw()

    def motion(self, e):
        cell = self.cell_at(e.x, e.y)
        if cell != self.hover:
            self.hover = cell
            self._show_info(cell)
            self.draw()

    def _show_info(self, cell):
        lines = T.cell_lines(self.grid_, cell) if cell else []
        if cell:
            lines.insert(0, f'칸 ({cell[0] + 1}, {cell[1] + 1})')
        self.info.configure(state='normal')
        self.info.delete('1.0', 'end')
        self.info.insert('end', '\n'.join(lines))
        self.info.configure(state='disabled')


class RoomCard(tk.Frame):
    """Hover card for a room in the picker: name + tier, effect box, then icon rows for
    "옆에 놓을 수 있는 방", "등급을 올려 주는 방" and "이 방이 등급을 올려 주는 방"."""
    W = 300

    def __init__(self, page):
        super().__init__(page, bg='#1d2129', highlightthickness=1, highlightbackground='#3a4252')
        self.page = page

    def hide(self):
        self.place_forget()

    def show(self, t, anchor):
        for w in self.winfo_children():
            w.destroy()
        bg = '#1d2129'
        tiers = T.types().get(t, {}).get('tiers', {})
        low = min(tiers, key=int) if tiers else '1'
        head = tk.Frame(self, bg=bg)
        head.pack(fill='x', padx=12, pady=(10, 6))
        tk.Label(head, text=T.kr(t), bg=bg, fg='#ffffff', font=FONT_B).pack(side='left')
        tk.Label(head, text=f'{low}등급' + (f' ~ {max(tiers, key=int)}등급' if len(tiers) > 1 else ''),
                 bg=bg, fg=COLORS['dim'], font=FONT).pack(side='right')
        eff = T.effects(t, int(low))
        if eff:
            box = tk.Frame(self, bg='#262b3a', highlightthickness=0)
            box.pack(fill='x', padx=12)
            tk.Frame(box, bg=COLORS['gold'], width=3).pack(side='left', fill='y')
            tk.Label(box, text='\n'.join(eff), bg='#262b3a', fg='#b7b9ff', font=FONT, justify='left', anchor='w',
                     wraplength=self.W - 40, padx=8, pady=6).pack(side='left', fill='x')
        need = T.NEEDS_POWER.get(t)
        if need:
            tk.Label(self, text=f'⚡ 전력 필요: 발전기 {need}개 (받으면 +1등급)', bg=bg, fg=COLORS['warn'], font=FONT,
                     anchor='w').pack(fill='x', padx=12, pady=(6, 0))
        conn = ['Path'] + sorted(T.CONNECTS.get(t, ()), key=list(T.types()).index) if t != 'Path' else ['*']
        self._row('옆에 놓을 수 있는 방:', conn if t != 'Path' else [], bg,
                  note='모든 방' if t == 'Path' else None)
        self._row('등급을 올려 주는 방:', T.upgraded_by(t), bg)
        self._row('이 방이 등급을 올려 주는 방:', T.upgrades(t), bg)
        self.update_idletasks()
        # right of the hovered tile, kept inside the page
        px = anchor.winfo_rootx() - self.page.winfo_rootx() + anchor.winfo_width() + 8
        py = anchor.winfo_rooty() - self.page.winfo_rooty()
        h = self.winfo_reqheight()
        py = max(0, min(py, self.page.winfo_height() - h - 4))
        self.place(x=px, y=py, width=self.W)
        self.lift()

    def _row(self, title, kinds, bg, note=None):
        if not kinds and not note:
            return
        tk.Frame(self, bg='#3a4252', height=1).pack(fill='x', padx=12, pady=(8, 4))
        tk.Label(self, text=title, bg=bg, fg=COLORS['dim'], font=FONT, anchor='w').pack(fill='x', padx=12)
        row = tk.Frame(self, bg=bg)
        row.pack(fill='x', padx=12, pady=(2, 8))
        if note:
            tk.Label(row, text=note, bg=bg, fg=COLORS['fg'], font=FONT).pack(side='left')
        for k in kinds:
            img = self.page.room_icon(k, 2)
            lab = tk.Label(row, image=img or '', text='' if img else T.kr(k), bg='#2a303c', fg=COLORS['fg'],
                           font=(FONT[0], 8), width=36 if img else 4, height=36 if img else 2, padx=2, pady=2)
            lab.image = img
            lab.pack(side='left', padx=2)
            tip = tk.Label(row, text=T.kr(k), bg=bg, fg=COLORS['dim'], font=(FONT[0], 8))
            if len(kinds) <= 3:
                tip.pack(side='left', padx=(0, 6))
