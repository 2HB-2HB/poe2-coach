"""In-app passive tree: my real tree (read from the game with F6 and saved), a planned "what if" tree on top of it,
PoB2 comparison (real vs plan) and a "next node" ranking. Nothing here reads the game screen."""
from __future__ import annotations

import math
import tkinter as tk
from tkinter import ttk, messagebox

from .. import my_tree_store
from ..passive import planner as tplan
from .common import TextBox, button, run_bg, FONT, FONT_B

BG = '#141820'
C_REAL = '#ddb475'        # taken in game (and still in the plan)
C_NEW = '#7dc9be'         # planned, not taken yet
C_DROP = '#f08a82'        # taken now, removed in the plan (refund)
C_GUIDE = '#4f7a55'       # in the guide build, not taken
C_OFF = '#2a313c'
C_OFF_LINE = '#2e3642'
C_HI = '#ffffff'


def node_radius(n):
    return 70 if n.keystone else (48 if n.notable else 26)


class TreeWindow:
    def __init__(self, page, state, tree):
        self.page, self.state, self.t = page, state, tree
        b = state.build
        self.cls = b.class_name
        self.start = tree.start_of(self.cls)
        self.guide = set(b.nodes + b.weapon_nodes) & tree.normal
        self.from_build = not page.read_nodes
        self.real = set(page.read_nodes) if page.read_nodes else set(self.guide)
        self.key = page.tree_key() if hasattr(page, 'tree_key') else self.cls    # saved per build profile
        saved = my_tree_store.load_plan(self.key)
        self.plan = tplan.connected(tree, self.cls, saved) if saved else set(self.real)
        self.mode = tk.StringVar(value='plan')
        self.win = tk.Toplevel(page.winfo_toplevel())
        self.win.title(f'패시브 트리 · {tree.class_ko(self.cls) if hasattr(tree, "class_ko") else self.cls}')
        self.win.geometry('1400x860')
        self.win.configure(bg=BG)
        self.win.protocol('WM_DELETE_WINDOW', self.close)
        self._build_ui()
        self.items, self.edges, self.by_item = {}, {}, {}
        self.scale = 1.0
        self._hover = None
        self._drag = None
        self._draw()
        self.recolor()
        self.win.after(50, self.center_on_start)

    # ------------------------------------------------------------------ layout
    def _build_ui(self):
        side = ttk.Frame(self.win, padding=8, width=380)
        side.pack(side='right', fill='y')
        side.pack_propagate(False)
        self.c = tk.Canvas(self.win, bg=BG, highlightthickness=0)
        self.c.pack(side='left', fill='both', expand=True)
        ttk.Label(side, text='앱 안 패시브 트리', font=FONT_B).pack(anchor='w')
        self.src_var = tk.StringVar()
        ttk.Label(side, textvariable=self.src_var, wraplength=360, foreground='#aab6c5').pack(anchor='w', pady=(2, 6))
        legend = tk.Canvas(side, height=76, bg=BG, highlightthickness=0)
        legend.pack(fill='x')
        for i, (col, txt, outline) in enumerate(((C_REAL, '게임에서 찍은 노드 (내 트리)', None),
                                                 (C_NEW, '계획: 새로 찍을 노드', None),
                                                 (BG, '계획: 환불할 노드', C_DROP),
                                                 (BG, '가이드 빌드 노드 (아직 안 찍음)', C_GUIDE))):
            y = 10 + i * 18
            legend.create_oval(6, y - 6, 18, y + 6, fill=col, outline=outline or col, width=2)
            legend.create_text(26, y, text=txt, anchor='w', fill='#e8edf3', font=FONT)
        ttk.Radiobutton(side, text='계획 찍기 (클릭 = 길 추가 · 다시 클릭 = 빼기)', value='plan',
                        variable=self.mode).pack(anchor='w', pady=(6, 0))
        ttk.Radiobutton(side, text='내 트리 고치기 (잘못 읽은 노드 넣기·빼기)', value='fix',
                        variable=self.mode).pack(anchor='w')
        self.count_var = tk.StringVar()
        ttk.Label(side, textvariable=self.count_var, font=FONT_B, foreground=C_REAL).pack(anchor='w', pady=(6, 2))
        r = ttk.Frame(side)
        r.pack(fill='x', pady=2)
        self.q = tk.StringVar()
        e = ttk.Entry(r, textvariable=self.q, width=20)
        e.pack(side='left')
        e.bind('<Return>', lambda _e: self.search())
        button(r, '노드 찾기', self.search).pack(side='left', padx=4)
        button(side, 'PoB2로 계산: 지금 트리 vs 계획', self.compare).pack(fill='x', pady=2)
        button(side, '다음 노드 추천 (PoB2, 점당 딜)', self.recommend).pack(fill='x', pady=2)
        button(side, '계획을 게임 화살표로', self.to_overlay).pack(fill='x', pady=2)
        button(side, '계획 = 내 트리로 되돌리기', self.reset_plan).pack(fill='x', pady=2)
        ttk.Label(side, text='추천 (두 번 클릭 = 계획에 넣기)', font=FONT_B).pack(anchor='w', pady=(8, 0))
        self.rank_lb = tk.Listbox(side, height=8)
        self.rank_lb.pack(fill='x')
        self.rank_lb.bind('<Double-1>', lambda _e: self.take_ranked())
        self.ranked = []
        self.out = TextBox(side, height=12)
        self.out.pack(fill='both', expand=True, pady=(6, 0))
        self.hover_var = tk.StringVar(value='노드에 마우스를 올리면 효과가 보여요. 휠 = 확대, 끌기 = 이동.')
        tk.Label(self.win, textvariable=self.hover_var, bg='#1e2530', fg='#e8edf3', font=FONT, anchor='w',
                 justify='left', wraplength=1000).place(x=8, y=8)
        c = self.c
        c.bind('<ButtonPress-1>', self._press)
        c.bind('<B1-Motion>', self._motion_drag)
        c.bind('<ButtonRelease-1>', self._release)
        c.bind('<ButtonPress-3>', self._press)
        c.bind('<B3-Motion>', self._motion_drag)
        c.bind('<Motion>', self._hover_at)
        c.bind('<MouseWheel>', lambda e: self.zoom(1.15 if e.delta > 0 else 1 / 1.15, e.x, e.y))
        c.bind('<Button-4>', lambda e: self.zoom(1.15, e.x, e.y))
        c.bind('<Button-5>', lambda e: self.zoom(1 / 1.15, e.x, e.y))

    def alive(self):
        try:
            return self.win is not None and bool(self.win.winfo_exists())
        except tk.TclError:
            return False

    def lift(self):
        self.win.deiconify()
        self.win.lift()

    def close(self):
        try:
            self.win.destroy()
        except tk.TclError:
            pass
        self.win = None

    # ------------------------------------------------------------------ drawing (world units, then scaled)
    def _draw(self):
        t, c = self.t, self.c
        for a in t.adj:
            if a not in t.nodes:
                continue
            for b in t.adj[a]:
                if b <= a or b not in t.nodes:
                    continue
                na, nb = t.nodes[a], t.nodes[b]
                self.edges[(a, b)] = c.create_line(na.x, na.y, nb.x, nb.y, fill=C_OFF_LINE, width=2)
        for k in t.normal:
            n = t.nodes.get(k)
            if n is None:
                continue
            r = node_radius(n)
            it = c.create_oval(n.x - r, n.y - r, n.x + r, n.y + r, fill=C_OFF, outline=C_OFF_LINE, width=2)
            self.items[k] = it
            self.by_item[it] = k
        s = t.nodes.get(self.start)
        if s is not None:
            self.start_item = c.create_oval(s.x - 90, s.y - 90, s.x + 90, s.y + 90, outline=C_REAL, width=3)

    def center_on_start(self):
        """Fit the area around my tree (or the class start) in the window."""
        t, c = self.t, self.c
        w, h = max(200, c.winfo_width()), max(200, c.winfo_height())
        keys = (self.real | self.plan | {self.start}) & set(t.nodes)
        xs = [t.nodes[k].x for k in keys]
        ys = [t.nodes[k].y for k in keys]
        span = max(max(xs) - min(xs), max(ys) - min(ys), 3500) * 1.25
        want = min(w, h) / span
        self.zoom(want / self.scale, 0, 0)
        cx, cy = (min(xs) + max(xs)) / 2 * self.scale, (min(ys) + max(ys)) / 2 * self.scale
        bx, by = self._origin()
        c.move('all', w / 2 - (cx + bx), h / 2 - (cy + by))

    def _origin(self):
        """Screen position of world (0, 0)."""
        n0 = self.t.nodes[self.start]
        x0, y0, x1, y1 = self.c.coords(self.start_item)
        return (x0 + x1) / 2 - n0.x * self.scale, (y0 + y1) / 2 - n0.y * self.scale

    def to_world(self, x, y):
        bx, by = self._origin()
        return (x - bx) / self.scale, (y - by) / self.scale

    def zoom(self, f, x, y):
        new = min(2.0, max(0.02, self.scale * f))
        f = new / self.scale
        if abs(f - 1) < 1e-9:
            return
        self.scale = new
        self.c.scale('all', x, y, f, f)
        width = max(1, min(4, int(2 * math.sqrt(self.scale / 0.15))))
        for it in self.edges.values():
            self.c.itemconfigure(it, width=width)

    def recolor(self):
        c = self.c
        for k, it in self.items.items():
            if k in self.real and k in self.plan:
                c.itemconfigure(it, fill=C_REAL, outline=C_REAL)
            elif k in self.plan:
                c.itemconfigure(it, fill=C_NEW, outline=C_NEW)
            elif k in self.real:
                c.itemconfigure(it, fill=BG, outline=C_DROP)
            elif k in self.guide:
                c.itemconfigure(it, fill=C_OFF, outline=C_GUIDE)
            else:
                c.itemconfigure(it, fill=C_OFF, outline=C_OFF_LINE)
        have_real = self.real | {self.start}
        have_plan = self.plan | {self.start}
        for (a, b), it in self.edges.items():
            if a in have_plan and b in have_plan:
                col = C_REAL if a in have_real and b in have_real else C_NEW
            elif a in have_real and b in have_real:
                col = C_DROP
            else:
                col = C_OFF_LINE
            c.itemconfigure(it, fill=col)
        add, drop = len(self.plan - self.real), len(self.real - self.plan)
        self.count_var.set(f'내 트리 {len(self.real)}점 · 계획 {len(self.plan)}점 (새로 {add} · 환불 {drop})')
        if self.from_build:
            self.src_var.set('게임에서 읽은 내 트리가 아직 없어서 빌드(가이드) 트리로 시작했어요. '
                             '게임에서 화살표를 맞추고 F6을 누르면 내 트리가 저장돼요.')
        else:
            inf = my_tree_store.info(self.key)
            self.src_var.set(f'내 트리 = 게임에서 F6으로 읽은 노드 {len(self.real)}개 (저장됨'
                             + (', 직접 고친 적 있음' if inf.get('edited') else '') + '). 계획은 따로 저장돼요.')

    def real_changed(self):
        """The page read the game tree again (F6): show it."""
        if not self.alive():
            return
        self.from_build = False
        old = set(self.real)
        self.real = set(self.page.read_nodes)
        if self.plan == old:                      # untouched plan follows the real tree
            self.plan = set(self.real)
        self.recolor()

    # ------------------------------------------------------------------ mouse
    def _node_at(self, x, y):
        wx, wy = self.to_world(x, y)
        best, bd = None, None
        for it in self.c.find_overlapping(x - 6, y - 6, x + 6, y + 6):
            k = self.by_item.get(it)
            if k is None:
                continue
            n = self.t.nodes[k]
            d = (n.x - wx) ** 2 + (n.y - wy) ** 2
            if bd is None or d < bd:
                best, bd = k, d
        return best

    def _press(self, e):
        self._drag = (e.x, e.y, e.x, e.y, False)

    def _motion_drag(self, e):
        if not self._drag:
            return
        x0, y0, lx, ly, moved = self._drag
        if not moved and abs(e.x - x0) + abs(e.y - y0) < 5:
            return
        self.c.move('all', e.x - lx, e.y - ly)
        self._drag = (x0, y0, e.x, e.y, True)

    def _release(self, e):
        d, self._drag = self._drag, None
        if d and d[4]:
            return
        k = self._node_at(e.x, e.y)
        if k is None or k == self.start:
            return
        self.click(k)

    def click(self, k):
        t = self.t
        if self.mode.get() == 'fix':
            self.real ^= {k}
            self.real = tplan.connected(t, self.cls, self.real) | ({k} & self.real)
            self.from_build = False
            my_tree_store.save(self.key, self.real, read=False, edited=True)
            self.page.read_nodes = set(self.real)
            self.page._saved_cls = self.key
            self.page._saved_label()
        else:
            before = set(self.plan)
            self.plan = tplan.toggle(t, self.cls, self.plan, k)
            if self.plan == before and k not in self.plan:
                self.hover_var.set(f'{t.nodes[k].label}: 지금 트리에서 이어지는 길이 없어요 (다른 직업 시작점 너머).')
            my_tree_store.save_plan(self.key, self.plan)
        self.recolor()

    def _hover_at(self, e):
        if self._drag:
            return
        k = self._node_at(e.x, e.y)
        if k == self._hover:
            return
        self._hover = k
        if k is None:
            return
        n = self.t.nodes[k]
        kind = '핵심' if n.keystone else ('특출' if n.notable else '일반')
        state = ('내 트리' if k in self.real else '') + (' · 계획' if k in self.plan else '')
        from .page_passive import stat_text
        stats = ' / '.join(stat_text(s) for s in n.stats[:4])
        self.hover_var.set(f'{n.label} [{kind}] {("(" + state.strip(" ·") + ")") if state else ""}\n{stats}')

    def search(self):
        q = self.q.get().strip()
        if not q:
            return
        found = [n for n in self.t.find(q) if n.key in self.items]
        if not found:
            self.hover_var.set(f'"{q}" 노드를 못 찾았어요.')
            return
        n = found[0]
        it = self.items[n.key]
        x0, y0, x1, y1 = self.c.coords(it)
        w, h = self.c.winfo_width(), self.c.winfo_height()
        self.c.move('all', w / 2 - (x0 + x1) / 2, h / 2 - (y0 + y1) / 2)
        self.c.itemconfigure(it, outline=C_HI, width=4)
        self.win.after(1500, lambda: (self.c.itemconfigure(it, width=2), self.recolor()))
        self.hover_var.set(f'찾음: {n.label}' + (f' 외 {len(found) - 1}개' if len(found) > 1 else '')
                           + ' · 클릭하면 계획에 넣어요')

    def reset_plan(self):
        self.plan = set(self.real)
        my_tree_store.save_plan(self.key, None)
        self.recolor()

    # ------------------------------------------------------------------ PoB2
    def _xml(self, nodes):
        from ..build import pob_code
        return pob_code.with_node_set(self.state.build_xml,
                                      tplan.full_nodes(self.t, self.state.build.nodes, nodes))

    def _engine_ready(self):
        if not self.state.build_xml:
            messagebox.showinfo('트리 계산', '빌드 탭에서 빌드를 먼저 불러와 주세요.', parent=self.win)
            return False
        if self.state.engine_ok is False:
            self.out.clear()
            self.out.line('계산 엔진 미연결: PoB2가 준비되지 않아서 딜·생존 변화를 계산할 수 없어요.', 'warn')
            self.out.line('빌드 탭 아래 "계산 엔진" 상태를 확인해 주세요. 트리 계획은 그대로 쓸 수 있어요.', 'dim')
            return False
        return True

    def _input_note(self):
        gear = self.state.gear_put
        return ('계산 입력 · 패시브: ' + ('게임에서 읽은 내 트리' if not self.from_build else '빌드(가이드) 트리')
                + ' · 장비: ' + (f'내 장비 {gear}칸 + 빌드 장비' if gear else '빌드 장비')
                + ' · 전직 노드는 빌드 것 그대로')

    def compare(self):
        if not self._engine_ready():
            return
        if self.plan == self.real:
            self.out.clear()
            self.out.line('계획이 지금 트리와 같아요. 트리에서 노드를 클릭해서 계획을 만들어 보세요.', 'dim')
            return
        try:
            xmls = [self._xml(self.real), self._xml(self.plan)]
        except ValueError as exc:
            messagebox.showwarning('트리 계산', str(exc), parent=self.win)
            return
        eng = self.state.engine()
        add, drop = len(self.plan - self.real), len(self.real - self.plan)

        def done(res):
            o = self.out
            o.clear()
            if len(res) < 2 or res[0].get('error') or res[1].get('error'):
                o.line('계산 실패: ' + str((res[0] if res else {}).get('error') or (res[1] if len(res) > 1 else {})
                                         .get('error') or '결과 없음'), 'warn')
                return
            o.line(f'계획 트리 (새로 {add}점 · 환불 {drop}점) vs 지금 트리', 'big', 'gold')
            rows = tplan.deltas(res[0].get('stats') or {}, res[1].get('stats') or {})
            if not rows:
                o.line('바뀌는 수치가 없어요.', 'dim')
            for name, txt, good in rows:
                o.line(f'  {name}: {txt}', 'good' if good else 'bad')
            o.line()
            o.line(self._input_note(), 'dim')
        run_bg(self.win, lambda: eng.evaluate(xmls), done, state=self.state, busy='PoB2로 계획 트리 계산 중...')

    def recommend(self):
        if not self._engine_ready():
            return
        t = self.t
        cands = tplan.candidates(t, self.cls, self.plan, max_cost=6, limit=20)
        if not cands:
            self.out.clear()
            self.out.line('가까운 특출·핵심 노드가 없어요.', 'dim')
            return
        try:
            xmls = [self._xml(self.plan)] + [self._xml(self.plan | set(p)) for _k, p in cands]
        except ValueError as exc:
            messagebox.showwarning('트리 계산', str(exc), parent=self.win)
            return
        names = [(k, t.nodes[k].label, len(p)) for k, p in cands]
        paths = {k: p for k, p in cands}
        eng = self.state.engine()

        def done(res):
            rows = tplan.rank(res, names)
            self.ranked = [(r, paths[r[4]]) for r in rows]
            self.rank_lb.delete(0, 'end')
            for (label, cost, d, e, _k), _p in self.ranked:
                ds = f'{d:+.1f}%' if d is not None else '-'
                es = f'{e:+.1f}%' if e is not None else '-'
                per = f' · 점당 {d / cost:+.2f}%' if d is not None and cost else ''
                self.rank_lb.insert('end', f'{label} ({cost}점): 딜 {ds} · EHP {es}{per}')
            o = self.out
            o.clear()
            o.line(f'계획 트리에서 6점 안에 닿는 특출·핵심 {len(names)}개를 PoB2로 하나씩 계산했어요 (가는 길 포함).', 'dim')
            o.line('위에서부터 점당 딜이 큰 순서예요. 생존(EHP)도 같이 보세요.', 'dim')
            o.line(self._input_note(), 'dim')
        run_bg(self.win, lambda: eng.evaluate(xmls), done, state=self.state,
               busy=f'PoB2로 다음 노드 {len(cands)}개 계산 중...')

    def take_ranked(self):
        sel = self.rank_lb.curselection()
        if not sel or sel[0] >= len(self.ranked):
            return
        _row, path = self.ranked[sel[0]]
        self.plan |= set(path)
        my_tree_store.save_plan(self.key, self.plan)
        self.recolor()

    def to_overlay(self):
        """Arrows in game towards the plan (from my real tree)."""
        new = self.plan - self.real
        if not new:
            messagebox.showinfo('게임 화살표', '계획에 새로 찍을 노드가 없어요.', parent=self.win)
            return
        p = self.page
        p.plan_goal = set(self.plan)
        p.steps = self.t.plan_towards(self.cls, sorted(self.real), sorted(new), points=int(p.n.get()))['steps']
        p.show_overlay()
