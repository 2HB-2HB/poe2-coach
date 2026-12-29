"""In-app passive tree: my real tree (read from the game with F6 and saved), a planned "what if" tree on top of it,
PoB2 comparison (real vs plan) and a "next node" ranking. Nothing here reads the game screen."""
from __future__ import annotations

import math
import time
import tkinter as tk
from tkinter import ttk, messagebox

from .. import my_tree_store
from ..passive import planner as tplan
from . import tree_art as tart
from . import tree_raster as traster
from .common import COLORS, px, TextBox, button, run_bg, side_panel, FONT, FONT_B, place_tip, pointer_left, tree_search_box, tree_note, next_hit

BG = '#141820'
C_REAL = '#f2cf5b'        # taken in game (and still in the plan): bright yellow like the website
C_NEW = '#7dc9be'         # planned, not taken yet
C_DROP = '#f08a82'        # taken now, removed in the plan (refund)
C_GUIDE = '#4f7a55'       # in the guide build, not taken
C_OFF = '#2a313c'
C_OFF_LINE = '#2c333e'
C_HI = '#ffffff'


def _pct(v) -> str:
    """A change in %, or '-' when it was not calculated (never a made-up 0%)."""
    return '-' if v is None else f'{v:+.2f}%'
# nodes nobody took, by kind (dim, like the game's unlit tree)
C_OFF_NOTABLE = '#6b5a35'
C_OFF_KEYSTONE = '#7a4636'
C_OFF_JEWEL = '#3d5a6e'
C_OFF_ATTR = '#3b4656'
C_GUIDE_HI = '#5fbf72'    # guide path still to take (overlay view)
C_ASC = C_GUIDE_HI        # ascendancy: the build's picks, not read from the game
C_WS = {'1': '#e8433a', '2': '#a5d13c'}   # weapon set I (red) / II (green), like the game's I / II marks
# 갈래길 (branches of the take order, user 2026-12-20): one colour each, neighbours in the order never alike
BRANCH_NEAR = 1500                # tree units: branches closer than this try not to share a colour
# 11 clearly different hues (the old 12 had look-alike pairs: two pinks, two cyans, two greens, two oranges)
BRANCH_COLOURS = ('#ff7eb6', '#c6e94b', '#4fd1ff', '#ff9f43', '#b48cff', '#38e0a0', '#ff4d4d', '#5b7cff',
                  '#e040fb', '#dfe6ee', '#c08552')


def node_radius(n):
    return 70 if n.keystone else (48 if n.notable else 26)


# what a node is about, by its stat words (like the website viewers colour the zoomed-out tree)
STAT_COLOURS = (
    ('#c9503f', ('strength', 'armour', 'life', 'melee', 'stun', 'fire', 'block', 'physical', 'mace', 'axe',
                 'warcry', 'totem', 'endurance', 'rage')),
    ('#4fa35a', ('dexterity', 'evasion', 'projectile', 'bow', 'crossbow', 'spear', 'quiver', 'cold', 'accuracy',
                 'movement', 'attack speed', 'poison', 'frenzy', 'dodge', 'deflect')),
    ('#4b7bd0', ('intelligence', 'energy shield', 'mana', 'spell', 'lightning', 'chaos', 'minion', 'curse',
                 'cast', 'focus', 'wand', 'staff', 'power charge', 'spirit')),
)


def stat_colour(n):
    text = ' '.join(getattr(n, 'stats', ()) or ()).casefold() + ' ' + (n.name or '').casefold()
    best, hits = None, 0
    for col, words in STAT_COLOURS:
        h = sum(text.count(w) for w in words)
        if h > hits:
            best, hits = col, h
    return best


def dim(col, keep=0.38):
    """The colour pushed most of the way to the background (untaken nodes stay quiet, user ask 1.0.58)."""
    a = [int(col[i:i + 2], 16) for i in (1, 3, 5)]
    b = [int(BG[i:i + 2], 16) for i in (1, 3, 5)]
    return '#' + ''.join(f'{int(b[i] + (a[i] - b[i]) * keep):02x}' for i in range(3))


C_OFF_QUIET = '#3b4250'


def off_colour(n, raw=None):
    """Outline of an untaken node: keystone / jewel socket / its stat colour (red str, green dex, blue int)."""
    if n.keystone:
        return C_OFF_KEYSTONE
    if raw and raw.get('isJewelSocket'):
        return C_OFF_JEWEL
    if raw and raw.get('isGenericAttribute'):
        return C_OFF_ATTR
    return stat_colour(n) or (C_OFF_NOTABLE if n.notable else C_OFF_LINE)

from ..passive.tree import arc_between  # noqa: E402  (moved; tests import it from here)


class TreeWindow:
    def __init__(self, page, state, tree, parent=None):
        """parent = a frame to live in (the 패시브 길 tab); None = its own window."""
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
        # weapon sets (user 2026-12-29 "무기 패시브"): the build's own split, and mine (None = not split yet)
        self.build_sets = {ws: set(v) for ws, v in (getattr(b, 'weapon_sets', None) or {}).items() if ws in ('1', '2')}
        self.sets = None if self.from_build else my_tree_store.load_sets(self.key)
        self.mode = tk.StringVar(value='plan')
        # default = the build's plan only: the tree read with F6 is not exact yet (user 2026-12-21 "패시브 트리 계획만
        # 보이게", "냉정하게 지금 정확하게 읽질 못해"); the player's choice is kept (settings.tree_show)
        want = getattr(getattr(state, 'settings', None), 'tree_show', 'guide')
        if want not in ('both', 'mine', 'guide') or (want == 'guide' and not self.guide):
            want = 'both'
        self.show = tk.StringVar(value=want)      # both = my tree + what the guide still needs
        self.embedded = parent is not None
        if self.embedded:
            self.win = tk.Frame(parent, bg=BG)
            self.win.pack(fill='both', expand=True)
        else:
            self.win = tk.Toplevel(page.winfo_toplevel())
            self.win.title(f'패시브 트리 · {tree.class_ko(self.cls) if hasattr(tree, "class_ko") else self.cls}')
            sw, sh = self.win.winfo_screenwidth(), self.win.winfo_screenheight()
            self.win.geometry(f'{max(1200, int(sw * 0.8))}x{max(800, int(sh * 0.85))}')
            self.win.configure(bg=BG)
            self.win.protocol('WM_DELETE_WINDOW', self.close)
        self._build_ui()
        settings = getattr(state, 'settings', None)
        self.draw_mode = getattr(settings, 'tree_draw', 'picture') or 'picture'
        self.raster = traster.Raster(self.c, BG) if traster.available(self.draw_mode) else None
        self.perf = traster.Perf('passive tree')
        self.edge_col = {}         # raster mode: edge -> colour
        self._lit = set()
        self._grid = {}            # raster mode: world grid cell -> node keys (mouse hit test)
        self._bg_job = None
        self.items, self.edges, self.by_item = {}, {}, {}
        self.arcs = set()          # edge items drawn as curves (coloured with 'outline', not 'fill')
        self.pins = {}             # node key -> canvas window item of a pinned card
        self.scale = 1.0
        root = self.c.winfo_toplevel()
        self.art = getattr(root, '_tree_art', None)
        if self.art is None:
            self.art = root._tree_art = tart.Art(root)
        self._look = {}            # node -> (picture state, ring colour or '') from the last recolor
        self._oval = {}            # node -> (fill, outline) of the plain circle
        self._art_key = None
        self._hover = None
        self._drag = None
        self._touched = False      # zoomed or dragged by hand: stop refitting on resize
        self._settle_job = None    # pending width/picture update after zooming
        self._wheel, self._wheel_job = None, None
        self._width_key = None
        self.order = {}            # node -> (number, stage number): build take order (passive/order.py)
        self.order_items = {}      # node -> canvas items of its number badge (in view only)
        self.branches = []         # 갈래길: [{'nodes', 'stage', 'tip', 'parent'}] in take order (passive/order.py)
        self.branch_of = {}        # node -> branch index
        self.parent = {}           # node -> its parent on the shortest path from the start (through build nodes)
        self.order_source = 'guess'   # guide = the guide files' own order, stages = by stage, guess = app estimate
        self._draw()
        self._make_order()
        self.recolor()
        print(f'[perf] passive tree: mode={"picture" if self.raster else "canvas"} '
              f'canvas items={len(self.c.find_all())}'
              + (f' (picture unavailable: {traster.IMPORT_ERROR})' if traster.IMPORT_ERROR else ''), flush=True)
        self.c.bind('<Configure>', self._resized, add='+')
        self.win.after(50, self._first_view if self.c.winfo_width() > 300 else self.show_all)
        if self.embedded:                          # drawn before the tab had its size: fit once it has one
            self._fitted = False

            def fit(e):
                if e.width > 300 and e.height > 300 and not self._touched:
                    if self._fit_job:
                        self.win.after_cancel(self._fit_job)
                    # first real size: where you left it (saved), then follows window resizes until you zoom
                    self._fit_job = self.win.after(120, self.show_all if self._fitted else self._first_view)
                    self._fitted = True
            self._fit_job = None
            self.c.bind('<Configure>', fit, add='+')

    # ------------------------------------------------------------------ layout
    def _build_ui(self):
        outer, side = side_panel(self.win, 330, '앱 안 패시브 트리')
        outer.pack(side='right', fill='y')
        self.side_outer = outer
        self.c = tk.Canvas(self.win, bg=BG, highlightthickness=0)
        self.c.pack(side='left', fill='both', expand=True)
        self.src_var = tk.StringVar()
        ttk.Label(side, textvariable=self.src_var, wraplength=px(290), foreground='#aab6c5').pack(anchor='w', pady=(2, 6))
        self.colour_off = tk.BooleanVar(value=False)
        ttk.Checkbutton(side, text='안 찍은 노드도 색으로 (힘·민첩·지능)', variable=self.colour_off,
                        command=self.recolor).pack(anchor='w', pady=(0, 4))
        legend = tk.Canvas(side, height=94, bg=BG, highlightthickness=0)
        legend.pack(fill='x')
        for i, (col, txt, outline) in enumerate(((C_REAL, '게임에서 찍은 노드 (내 트리)', None),
                                                 (C_NEW, '계획: 새로 찍을 노드', None),
                                                 (BG, '계획: 환불할 노드', C_DROP),
                                                 (C_GUIDE, '빌드에서 더 찍을 노드 (갈래길마다 색)', C_GUIDE_HI))):
            y = 10 + i * 18
            legend.create_oval(6, y - 6, 18, y + 6, fill=col, outline=outline or col, width=2)
            legend.create_text(26, y, text=txt, anchor='w', fill='#e8edf3', font=FONT)
        y = 10 + 4 * 18                         # weapon sets: one line, two dots
        legend.create_oval(6, y - 6, 18, y + 6, fill=C_WS['1'], outline=C_WS['1'], width=2)
        legend.create_text(26, y, text='무기 세트 I', anchor='w', fill='#e8edf3', font=FONT)
        legend.create_oval(116, y - 6, 128, y + 6, fill=C_WS['2'], outline=C_WS['2'], width=2)
        legend.create_text(136, y, text='무기 세트 II (나머지는 공용)', anchor='w', fill='#e8edf3', font=FONT)
        # 찍는 순서 on / off (user 2026-12-29 "패시브트리 순서 안나오는 버전도"): number badges, branch colours,
        # circled branch numbers and the order list all follow it; remembered like the other view choices
        self.order_on = tk.BooleanVar(value=bool(getattr(getattr(self.state, 'settings', None), 'tree_order', True)))
        ttk.Checkbutton(side, text='찍는 순서 보이기 (번호 · 갈래길 색 · 순서 목록)', variable=self.order_on,
                        command=self._order_toggled).pack(anchor='w', pady=(0, 2))
        ttk.Label(side, text='보여줄 트리:', font=FONT_B).pack(anchor='w', pady=(6, 0))
        sv = ttk.Frame(side)
        sv.pack(fill='x')
        reading = bool(getattr(getattr(self.state, 'settings', None), 'passive_read', True))
        views = (('guide', '빌드 계획만'), ('both', '겹쳐 보기'), ('mine', 'F6로 읽은 내 트리'))
        for val, txt in (views if reading else views[:2]):   # F6 tree reading off: no "read tree" view
            ttk.Radiobutton(sv, text=txt, value=val, variable=self.show,      # one per line: the third was cut
                            command=self._show_changed).pack(anchor='w')
        ttk.Label(side, text='클릭하면:', font=FONT_B).pack(anchor='w', pady=(6, 0))
        ttk.Radiobutton(side, text='노드 찍기 (길까지 · 다시 누르면 빼기)', value='plan',
                        variable=self.mode).pack(anchor='w')
        ttk.Radiobutton(side, text='정보만 보기', value='view', variable=self.mode).pack(anchor='w')
        if reading:
            ttk.Radiobutton(side, text='내 트리 고치기 (잘못 읽은 노드)', value='fix',
                            variable=self.mode).pack(anchor='w')
            ttk.Radiobutton(side, text='무기 세트 나누기 (누를 때마다 공용 → I → II)', value='wset',
                            variable=self.mode).pack(anchor='w')
            self.ws_var = tk.StringVar(value='')
            ttk.Label(side, textvariable=self.ws_var, foreground=COLORS['dim'], wraplength=px(290)).pack(anchor='w')
            button(side, '빌드에 적힌 무기 세트대로 나누기', self.sets_from_build).pack(fill='x', pady=(2, 0))
        self.count_var = tk.StringVar()
        ttk.Label(side, textvariable=self.count_var, font=FONT_B, foreground=C_REAL,
                  wraplength=px(290)).pack(anchor='w', pady=(6, 2))
        v = ttk.Frame(side)
        v.pack(fill='x', pady=2)
        for i, (txt, cmd) in enumerate((('전체', self.show_all), ('내 트리로', self.center_on_start),
                                        ('카드 닫기', self.unpin_all))):   # three equal columns (the last was cut)
            button(v, txt, cmd, width=0).grid(row=0, column=i, sticky='ew', padx=(0 if i == 0 else 4, 0))
            v.columnconfigure(i, weight=1, uniform='viewbtn')
        button(side, 'PoB2로 계산: 지금 트리 vs 계획', self.compare).pack(fill='x', pady=2)
        self.next_btn = button(side, '🎯 다음 한 점 (PoB2로 바로 옆 노드 전부)', self.next_point)
        self.next_btn.pack(fill='x', pady=2)
        self.next_var = tk.StringVar(value='')
        self.next_lb = ttk.Label(side, textvariable=self.next_var, font=FONT_B, foreground=COLORS['gold'],
                                 wraplength=px(290))
        button(side, '다음 노드 추천 (PoB2, 점당 딜)', self.recommend).pack(fill='x', pady=2)
        button(side, '계획을 게임 화살표로', self.to_overlay).pack(fill='x', pady=2)
        button(side, '계획 = 내 트리로 되돌리기', self.reset_plan).pack(fill='x', pady=2)
        ttk.Label(side, text='내 특출·핵심 노드 (두 번 클릭 = 그 노드로 이동)', font=FONT_B,
                  wraplength=px(290)).pack(anchor='w', pady=(8, 0))
        self.mine_lb = tk.Listbox(side, height=6)
        self.mine_lb.pack(fill='x')
        self.mine_lb.bind('<Double-1>', lambda _e: self.goto_mine())
        self.mine_keys = []
        self.order_box = ob = ttk.Frame(side)               # hidden while 찍는 순서 is off
        self.order_anchor = ttk.Frame(side)                 # keeps the box's place in the panel
        self.order_anchor.pack(fill='x')
        ttk.Label(ob, text='빌드 찍는 순서: 갈래길 (두 번 클릭 = 그 갈래로 이동)', font=FONT_B,
                  wraplength=px(290)).pack(anchor='w', pady=(8, 0))
        self.show_order = tk.BooleanVar(value=True)
        ttk.Checkbutton(ob, text='확대하면 노드 위에 순서 번호', variable=self.show_order,
                        command=lambda: self._apply_art(force=True)).pack(anchor='w')
        self.show_branches = tk.BooleanVar(value=True)
        ttk.Checkbutton(ob, text='갈래길 색 · 순서 동그라미 보이기', variable=self.show_branches,
                        command=self.recolor).pack(anchor='w')
        self.order_lb = tk.Listbox(ob, height=9, bg='#10141b', fg='#e8edf3', selectbackground='#2f3a4c',
                                   highlightthickness=0, font=FONT)   # dark: the branch colours read on it
        self.order_lb.pack(fill='x')
        self.order_lb.bind('<Double-1>', lambda _e: self.goto_order())
        self.order_keys = []
        self.order_var = tk.StringVar()
        ttk.Label(ob, textvariable=self.order_var, wraplength=px(290), foreground='#8e9aab').pack(anchor='w')
        if self.order_on.get():
            ob.pack(fill='x', in_=self.order_anchor)
        ttk.Label(side, text='추천 (두 번 클릭 = 계획에 넣기)', font=FONT_B).pack(anchor='w', pady=(8, 0))
        self.rank_lb = tk.Listbox(side, height=5)
        self.rank_lb.pack(fill='x')
        self.rank_lb.bind('<Double-1>', lambda _e: self.take_ranked())
        self.ranked = []
        self.out = TextBox(side, height=12)
        self.out.pack(fill='both', expand=True, pady=(6, 0))
        self.hover_var = tk.StringVar(value='')
        self.q = tk.StringVar()
        tree_search_box(self.win, self.c, self.q, self.search)
        tree_note(self.win, self.c, self.hover_var)
        c = self.c
        c.bind('<ButtonPress-1>', self._press)
        c.bind('<B1-Motion>', self._motion_drag)
        c.bind('<ButtonRelease-1>', self._release)
        c.bind('<ButtonPress-3>', self._press)
        c.bind('<B3-Motion>', self._motion_drag)
        c.bind('<ButtonRelease-3>', self._release_right)
        c.bind('<Motion>', self._hover_at)
        c.bind('<Leave>', lambda _e: self._hide_tip())
        # floating node card next to the mouse (name, kind, state, every stat in Korean)
        self.tip = tk.Frame(self.win, bg=C_REAL, padx=1, pady=1)
        tb = tk.Frame(self.tip, bg='#10141b', padx=10, pady=7)
        tb.pack()
        self.tip_title = tk.Label(tb, bg='#10141b', fg=C_REAL, font=FONT_B, anchor='w', justify='left')
        self.tip_title.pack(fill='x')
        self.tip_kind = tk.Label(tb, bg='#10141b', fg='#8e9aab', font=FONT, anchor='w', justify='left')
        self.tip_kind.pack(fill='x')
        self.tip_body = tk.Label(tb, bg='#10141b', fg='#e8edf3', font=FONT, anchor='w', justify='left',
                                 wraplength=px(380))
        self.tip_body.pack(fill='x', pady=(4, 0))
        c.bind('<MouseWheel>', lambda e: self._user_zoom(1.15 if e.delta > 0 else 1 / 1.15, e.x, e.y))
        c.bind('<Button-4>', lambda e: self._user_zoom(1.15, e.x, e.y))
        c.bind('<Button-5>', lambda e: self._user_zoom(1 / 1.15, e.x, e.y))

    def alive(self):
        try:
            return self.win is not None and bool(self.win.winfo_exists())
        except tk.TclError:
            return False

    def lift(self):
        if self.embedded:
            return
        self.win.deiconify()
        self.win.lift()

    def close(self):
        self.perf.flush()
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
                arc = arc_between(t, a, b)
                if self.raster:
                    self.edges[(a, b)] = ('arc',) + tuple(arc) if arc else ('line', na.x, na.y, nb.x, nb.y)
                    self.edge_col[(a, b)] = C_OFF_LINE
                    continue
                if arc:
                    cx, cy, r, start, ext = arc
                    it = c.create_arc(cx - r, cy - r, cx + r, cy + r, start=start, extent=ext, style='arc',
                                      outline=C_OFF_LINE, width=2, tags=('edge',))
                    self.arcs.add(it)
                else:
                    it = c.create_line(na.x, na.y, nb.x, nb.y, fill=C_OFF_LINE, width=2, tags=('edge',))
                self.edges[(a, b)] = it
        for k in t.normal:
            n = t.nodes.get(k)
            if n is None:
                continue
            r = node_radius(n)
            if self.raster:
                self.items[k] = None
                self._grid.setdefault((int(n.x // 400), int(n.y // 400)), []).append(k)
                continue
            it = c.create_oval(n.x - r, n.y - r, n.x + r, n.y + r, fill=C_OFF, outline=off_colour(n, t.raw.get(k)),
                               width=2)
            self.items[k] = it
            self.by_item[it] = k
        self._draw_ascendancy()
        s = t.nodes.get(self.start)
        if s is not None:
            self.start_item = c.create_oval(s.x - 90, s.y - 90, s.x + 90, s.y + 90, outline=C_REAL, width=3)
        # game-like pictures (frame + icon) on top of the circles, made only for the nodes in view once zoomed in
        # enough (thousands of picture items made zooming and dragging slow on office PCs)
        self.pics = {}
        self.shown = {}            # node -> [icon item, frame item, ring item or None, (frame img, icon img, ring)]
        if self.art.ok:
            for k in self.items:
                n = t.nodes[k]
                raw = t.raw.get(k) or {}
                self.pics[k] = (tart.kind_of(n, raw), raw.get('icon'))

    def _draw_ascendancy(self):
        """The build's ascendancy tree inside the centre circle (like the website viewers). The game keeps those
        nodes far outside the tree, so they are moved, as one piece, to the middle. Shown only, not planned.
        F6 never reads the ascendancy (the game draws it inside the portrait), so these are the BUILD's picks: drawn
        in the plan's green, never in "taken in game" yellow (home 2026-12-22: a planned branch looked taken)."""
        from ..build import planner as bplan
        t, c = self.t, self.c
        self.asc = set()
        self.asc_taken = set()
        b = self.state.build
        aid = bplan.ascendancy_id(t, getattr(b, 'ascendancy', '') or '')
        if not aid:
            return
        keys = [k for k, raw in t.raw.items() if raw.get('ascendancyId') == aid and k in t.nodes]
        if not keys:
            return
        xs, ys = [t.nodes[k].x for k in keys], [t.nodes[k].y for k in keys]
        ox, oy = -(min(xs) + max(xs)) / 2, -(min(ys) + max(ys)) / 2
        r = max(max(xs) - min(xs), max(ys) - min(ys)) / 2 + 260
        c.create_oval(-r, -r, r, r, fill='#1a2029', outline='#3a4352', width=3)
        self.asc = set(keys)
        self.asc_taken = {str(k) for k in (getattr(b, 'nodes', None) or [])} & self.asc
        pos = {k: (t.nodes[k].x + ox, t.nodes[k].y + oy) for k in keys}
        for a in keys:
            raw = t.raw.get(a) or {}
            for m in set(raw.get('in') or []) | set(raw.get('out') or []):     # the tree's own ascendancy links
                if m in pos and a < m:
                    starts = raw.get('isAscendancyStart') or (t.raw.get(m) or {}).get('isAscendancyStart')
                    on = (a in self.asc_taken or starts) and (m in self.asc_taken or starts) and \
                        (a in self.asc_taken or m in self.asc_taken)
                    c.create_line(*pos[a], *pos[m], fill=C_ASC if on else C_OFF_LINE, width=4 if on else 2)
        for k in keys:
            n, raw = t.nodes[k], t.raw.get(k) or {}
            x, y = pos[k]
            if raw.get('isAscendancyStart'):
                c.create_oval(x - 30, y - 30, x + 30, y + 30, fill='#2a313c', outline=C_ASC, width=3)
                continue
            rr = 40 if n.notable else 22
            on = k in self.asc_taken
            it = c.create_oval(x - rr, y - rr, x + rr, y + rr, fill=C_ASC if on else '#2a313c',
                               outline=C_ASC if on else '#8a6a2c', width=3)
            self.by_item[it] = k
        name = next((a.get('name') for cl in (getattr(t, 'raw_classes', None) or [])
                     for a in cl.get('ascendancies') or [] if a.get('id') == aid), aid)
        c.create_text(0, -r + 90, text=name, fill=C_ASC, font=(FONT[0], 12, 'bold'))
        c.create_text(0, r - 70, text='빌드 계획 (F6로 안 읽음)', fill=C_ASC, font=(FONT[0], 9))

    def show_all(self):
        """The whole tree in the window (like the website view); my tree stays lit."""
        t, c = self.t, self.c
        w, h = max(200, c.winfo_width()), max(200, c.winfo_height())
        xs = [t.nodes[k].x for k in self.items]
        ys = [t.nodes[k].y for k in self.items]
        span_x, span_y = (max(xs) - min(xs)) * 1.04, (max(ys) - min(ys)) * 1.04
        want = min(w / span_x, h / span_y)
        self.zoom(want / self.scale, 0, 0)
        cx, cy = (min(xs) + max(xs)) / 2 * self.scale, (min(ys) + max(ys)) / 2 * self.scale
        bx, by = self._origin()
        c.move('all', w / 2 - (cx + bx), h / 2 - (cy + by))
        self._render()
        self._apply_art()

    # ------------------------------------------------------------------ how it was left (ui_state)
    def view(self):
        """(zoom, world x, world y at the middle of the canvas)."""
        w, h = max(200, self.c.winfo_width()), max(200, self.c.winfo_height())
        wx, wy = self.to_world(w / 2, h / 2)
        return self.scale, wx, wy

    def set_view(self, v):
        scale, wx, wy = v
        c = self.c
        w, h = max(200, c.winfo_width()), max(200, c.winfo_height())
        self.zoom(max(0.02, min(2.0, scale)) / self.scale, 0, 0)
        bx, by = self._origin()
        c.move('all', w / 2 - (bx + wx * self.scale), h / 2 - (by + wy * self.scale))
        self._touched = True
        self._render()
        self._apply_art()

    def _keep_view_soon(self):
        if getattr(self, '_keep_job', None):
            self.win.after_cancel(self._keep_job)
        self._keep_job = self.win.after(800, self._keep_view)

    def _keep_view(self):
        self._keep_job = None
        if not self.alive() or not self._touched or self.c.winfo_width() < 300:
            return
        from . import ui_state
        ui_state.set_tree_view(self.state.settings, self.key, self.view())
        app = getattr(self.state, 'app', None)
        if app is not None and hasattr(app, 'root'):
            ui_state.save_soon(app)

    def _first_view(self):
        """The first real size: the place you left it, else the whole tree."""
        from . import ui_state
        v = ui_state.tree_view(getattr(self.state, 'settings', None), self.key)
        if v and len(v) == 3:
            self.set_view(v)
        else:
            self.show_all()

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
        self._render()
        self._apply_art()

    def _origin(self):
        """Screen position of world (0, 0)."""
        n0 = self.t.nodes[self.start]
        x0, y0, x1, y1 = self.c.coords(self.start_item)
        return (x0 + x1) / 2 - n0.x * self.scale, (y0 + y1) / 2 - n0.y * self.scale

    def to_world(self, x, y):
        bx, by = self._origin()
        return (x - bx) / self.scale, (y - by) / self.scale

    def _box(self, k):
        """Screen box of a node's circle (works in both drawing modes)."""
        it = self.items.get(k)
        if it is not None:
            return self.c.coords(it)
        n = self.t.nodes[k]
        bx, by = self._origin()
        x, y, r = bx + n.x * self.scale, by + n.y * self.scale, node_radius(n) * self.scale
        return x - r, y - r, x + r, y + r

    # ------------------------------------------------------------------ one-picture background (tree_raster)
    def _render(self, fast=False):
        """Repaint the links and circles of the visible area as one picture (picture mode only)."""
        if not self.raster or not self.alive() or getattr(self, '_raster_broken', False):
            return
        if self._bg_job:
            self.win.after_cancel(self._bg_job)
            self._bg_job = None
        t = self.t
        base = self._width_key or 2
        lit_w = base * 2 + 1
        off, lit = [], []
        for e, g in self.edges.items():
            col = self.edge_col.get(e, C_OFF_LINE)
            if e in self._lit:
                lit.append((g, col, lit_w))
            else:
                off.append((g, col, base))
        nodes = []
        for k in self.items:
            n = t.nodes[k]
            fill, outline = self._oval.get(k, (C_OFF, C_OFF))
            nodes.append((n.x, n.y, node_radius(n), fill, outline))
        try:
            ms = self.raster.render(self.scale, self._origin(), off + lit, nodes, fast=fast)
        except Exception as exc:       # e.g. Pillow cannot reach Tk on this PC: draw the old way from now on
            traster.IMPORT_ERROR = f'render failed: {type(exc).__name__}: {str(exc)[:120]}'
            print(f'[perf] passive tree picture drawing failed, using the old drawing: {traster.IMPORT_ERROR}',
                  flush=True)
            self._raster_broken = True    # stay in picture bookkeeping until the tree is drawn again
            if hasattr(self.page, 'redraw_tree'):
                self.win.after_idle(self.page.redraw_tree)
            return
        self.perf.add('render', ms)

    def _render_soon(self, delay=60):
        if self.raster and self.alive():
            if self._bg_job:
                self.win.after_cancel(self._bg_job)
            self._bg_job = self.win.after(delay, self._render)

    def _resized(self, e):
        """Window resize: one repaint once the size stops changing, not one per pixel."""
        if self.raster and self._touched and not self.raster.covers():
            self._render_soon(80)          # (untouched view: the refit after a resize repaints anyway)

    def zoom(self, f, x, y, later=False):
        new = min(2.0, max(0.02, self.scale * f))
        f = new / self.scale
        if abs(f - 1) < 1e-9:
            return
        self.scale = new
        t0 = time.perf_counter()
        self.c.scale('all', x, y, f, f)
        self._render(fast=later)
        if later:
            try:
                self.c.update_idletasks()          # include the screen update in the measured frame
            except tk.TclError:
                return
            self.perf.add('zoom', (time.perf_counter() - t0) * 1000)
        if self._settle_job:
            self.win.after_cancel(self._settle_job)
            self._settle_job = None
        if later:
            # mouse wheel: line widths and picture sizes are the slow part (thousands of items), so do
            # them once the wheel stops, not on every notch; zooming stays smooth on slower PCs
            self._settle_job = self.win.after(140, self._settle)
        else:
            self._settle()

    def _settle(self):
        self._settle_job = None
        if not self.alive():
            return
        if self._touched:
            self._keep_view_soon()
        before = self._width_key
        self._widths()
        if self.raster and (before != self._width_key or self.raster.fast or not self.raster.covers()):
            self._render()
        self._apply_art()

    def _user_zoom(self, f, x, y):
        """Wheel notches that arrive close together are added up and applied once per frame."""
        self._touched = True
        self._wheel = (self._wheel[0] * f, x, y) if self._wheel else (f, x, y)
        if not self._wheel_job:
            self._wheel_job = self.win.after(16, self._wheel_apply)

    def _wheel_apply(self):
        self._wheel_job = None
        w, self._wheel = self._wheel, None
        if w and self.alive():
            self.zoom(w[0], w[1], w[2], later=True)

    def _widths(self, force=False):
        """Lines thin when zoomed out; my tree's links twice as thick so the path stands out.
        Two tag-wide calls (all links, lit links) instead of one call per link."""
        base = max(1, min(4, int(2 * math.sqrt(self.scale / 0.15))))
        if not force and base == self._width_key:
            return
        self._width_key = base
        if self.raster:
            return
        self.c.itemconfigure('edge', width=base)
        self.c.itemconfigure('lit', width=base * 2 + 1)

    def _mark_lit(self, lit):
        c = self.c
        if self.raster:
            self._lit = lit
            return
        c.dtag('lit', 'lit')
        for key in lit:
            c.addtag_withtag('lit', self.edges[key])
        self._lit = lit

    def _show_changed(self):
        st = getattr(self.state, 'settings', None)
        if st is not None and getattr(st, 'tree_show', None) != self.show.get():
            st.tree_show = self.show.get()
            st.save()
        self.recolor()

    def recolor(self):
        if self.show.get() == 'guide':
            self._recolor_guide()
            return
        both = self.show.get() == 'both'
        c = self.c
        # my tree not read from the game yet: the lit tree is the build's own, so show it by 갈래길 (user 2026-12-20)
        by_branch = both and self.from_build
        for k, it in self.items.items():
            bc = self._branch_colour(k) if by_branch and k in self.guide else None
            if bc and k in self.plan:
                wc = self._ws_col(k)
                self._set(k, bc, wc or bc, 'on', wc or bc)
            elif k in self.real and k in self.plan:
                wc = self._ws_col(k)
                self._set(k, wc or C_REAL, wc or C_REAL, 'on', wc or '')
            elif k in self.plan:
                self._set(k, C_NEW, C_NEW, 'path', C_NEW)
            elif k in self.real:
                self._set(k, BG, C_DROP, 'off', C_DROP)
            elif both and k in self.guide:
                bc = self._branch_colour(k)
                self._set(k, bc or C_GUIDE, bc or C_GUIDE_HI, 'path', bc or C_GUIDE_HI)
            else:
                oc = self._off(k)
                self._set(k, oc, oc, 'off', '')
        have_real = self.real | {self.start}
        have_plan = self.plan | {self.start}
        lit = set()
        for (a, b), it in self.edges.items():
            if a in have_plan and b in have_plan:
                col = C_REAL if a in have_real and b in have_real else C_NEW
                if by_branch:
                    col = self._edge_branch_colour(a, b) or col
                if col == C_REAL or by_branch:
                    col = self._ws_col(a) or self._ws_col(b) or col     # the line into a weapon-set node
            elif a in have_real and b in have_real:
                col = C_DROP
            elif both and a in self.guide | have_real and b in self.guide | have_real:
                col = self._edge_branch_colour(a, b) or C_GUIDE_HI   # the guide's path still to take
            else:
                col = C_OFF_LINE
            if col != C_OFF_LINE:
                lit.add((a, b))
            if self.raster:
                self.edge_col[(a, b)] = col
                continue
            if col != C_OFF_LINE:
                c.tag_raise(it)
            c.itemconfigure(it, **({'outline': col} if it in self.arcs else {'fill': col}))
        self._mark_lit(lit)
        self._widths(force=True)
        if self.raster:
            self._render()
        else:
            for it in self.items.values():
                c.tag_raise(it)
        self._apply_art(force=True)
        for it in self.pins.values():
            c.tag_raise(it)
        self.refresh_mine()
        self.refresh_order()
        add, drop = len(self.plan - self.real), len(self.real - self.plan)
        if self.from_build:      # nothing read from the game yet: the lit tree is the build's, not mine (review P0)
            self.count_var.set(f'내 트리 미등록 · 참고 빌드 트리 {len(self.real)}점 · 계획 {len(self.plan)}점')
        else:
            self.count_var.set(f'내 트리 {len(self.real)}점 · 계획 {len(self.plan)}점 (새로 {add} · 환불 {drop})')
        self._ws_note()
        if self.from_build:
            self.src_var.set('게임에서 읽은 내 트리가 아직 없어서 빌드(가이드) 트리로 시작했어요. '
                             '게임에서 화살표를 맞추고 F6을 누르면 내 트리가 저장돼요.')
        else:
            inf = my_tree_store.info(self.key)
            self.src_var.set(f'내 트리 = 게임에서 F6으로 읽은 노드 {len(self.real)}개 (저장됨'
                             + (', 직접 고친 적 있음' if inf.get('edited') else '') + '). 계획은 따로 저장돼요.')

    def _recolor_guide(self):
        """Only the imported build's tree, lit like the website view."""
        c = self.c
        have = self.guide | {self.start}
        for k, it in self.items.items():
            bc = self._branch_colour(k) if k in self.guide else None
            wc = self._ws_col(k, build=True)
            if bc:
                self._set(k, bc, wc or bc, 'on', wc or bc)
            elif k in have:
                self._set(k, wc or C_REAL, wc or C_REAL, 'on', wc or '')
            else:
                oc = self._off(k)
                self._set(k, oc, oc, 'off', '')
        lit = set()
        for (a, b), it in self.edges.items():
            on = a in have and b in have
            col = ((self._ws_col(a, build=True) or self._ws_col(b, build=True) or self._edge_branch_colour(a, b)
                    or C_REAL) if on else C_OFF_LINE)
            if on:
                lit.add((a, b))
            if self.raster:
                self.edge_col[(a, b)] = col
                continue
            if on:
                c.tag_raise(it)
            c.itemconfigure(it, **({'outline': col} if it in self.arcs else {'fill': col}))
        self._mark_lit(lit)
        self._widths(force=True)
        if self.raster:
            self._render()
        else:
            for it in self.items.values():
                c.tag_raise(it)
        self._apply_art(force=True)
        for it in self.pins.values():
            c.tag_raise(it)
        self.refresh_order()
        self._ws_note(build=True)
        if self.from_build:          # my tree not read: real is only the build standing in (review 99b58f5)
            self.count_var.set(f'내 트리 미등록 · 불러온 빌드 트리 {len(self.guide)}점')
        else:
            self.count_var.set(f'불러온 빌드 트리 {len(self.guide)}점 · 내 트리와 겹침 {len(self.guide & self.real)}점 '
                               f'· 더 찍을 것 {len(self.guide - self.real)}점')

    # ------------------------------------------------------------------ weapon sets
    def _ws_of(self, k, build=False):
        """'1' / '2' when node k counts only with that weapon set; None = shared or not split."""
        sets = self.build_sets if (build or self.from_build) else (self.sets or {})
        return next((ws for ws in ('1', '2') if k in sets.get(ws, ())), None)

    def _ws_col(self, k, build=False):
        ws = self._ws_of(k, build)
        return C_WS[ws] if ws else None

    def _ws_note(self, build=False):
        if not hasattr(self, 'ws_var'):
            return
        if build or self.from_build:
            b1, b2 = len(self.build_sets.get('1', ())), len(self.build_sets.get('2', ()))
            self.ws_var.set(f'빌드의 무기 세트: I {b1}점 · II {b2}점 (빨강 I · 초록 II)' if b1 or b2 else
                            '빌드에 무기 세트 전용 노드 없음')
        elif self.sets is None:
            self.ws_var.set('내 트리 무기 세트: 아직 안 나눔. 계산은 빌드에 적힌 세트를 써요 (나머지는 공용)')
        else:
            n1, n2 = len(self.sets['1'] & self.real), len(self.sets['2'] & self.real)
            self.ws_var.set(f'내 트리 무기 세트: I {n1}점 · II {n2}점 · 공용 {len(self.real) - n1 - n2}점 (빨강 I · 초록 II)')

    def ws_click(self, k):
        n = self.t.nodes.get(k)
        if k not in self.real:
            self.hover_var.set('무기 세트는 내 트리에 찍힌 노드만 나눌 수 있어요.')
            return
        if n is not None and (n.keystone or n.socket):     # PoB2: keystones / jewel sockets are always shared
            self.hover_var.set(f'{n.label}: 핵심 노드·쥬얼 소켓은 무기 세트로 못 나눠요 (게임·PoB2 규칙, 항상 공용).')
            return
        sets = self.sets if self.sets is not None else {'1': set(), '2': set()}
        now = '1' if k in sets['1'] else ('2' if k in sets['2'] else None)
        nxt = {None: '1', '1': '2', '2': None}[now]
        sets['1'].discard(k)
        sets['2'].discard(k)
        if nxt:
            sets[nxt].add(k)
        self.sets = sets
        my_tree_store.save_sets(self.key, sets)
        self.hover_var.set(f'{n.label if n else k}: ' + {None: '공용', '1': '무기 세트 I', '2': '무기 세트 II'}[nxt])

    def sets_from_build(self):
        """Copy the loaded build's WeaponSet1/2 marks onto my tree (only nodes I have), after asking."""
        if self.from_build:
            messagebox.showinfo('무기 세트', '내 트리가 아직 없어요. F6으로 내 트리를 읽은 뒤에 나눌 수 있어요.', parent=self.win)
            return
        if not self.build_sets:
            messagebox.showinfo('무기 세트', '불러온 빌드에 무기 세트 전용 노드가 없어요.', parent=self.win)
            return
        mine = bool(getattr(self.state, 'gear_is_mine', lambda: False)())
        if not messagebox.askyesno(
                '무기 세트',
                ('불러온 빌드는 내 캐릭터 빌드예요. ' if mine else '불러온 빌드는 참고 빌드예요: 내 캐릭터와 다를 수 있어요. ')
                + '빌드에 적힌 무기 세트 I·II 표시를 내 트리의 같은 노드에 붙일까요?\n(내 트리에 없는 노드는 건너뛰고, '
                '나머지는 공용이 돼요. 나중에 "무기 세트 나누기"로 하나씩 바꿀 수 있어요)', parent=self.win):
            return
        self.sets = {ws: set(self.build_sets.get(ws, ())) & self.real for ws in ('1', '2')}
        my_tree_store.save_sets(self.key, self.sets)
        self.recolor()

    def calc_sets(self):
        """My split for PoB2 (None = not split: the build's own WeaponSet lists stay)."""
        return None if self.from_build else self.sets

    def _off(self, k):
        """Untaken node: quiet grey (default), or its dimmed stat colour when asked for."""
        if getattr(self, 'colour_off', None) is not None and self.colour_off.get():
            return dim(off_colour(self.t.nodes[k], self.t.raw.get(k)), 0.7)
        n = self.t.nodes[k]
        return '#4a4436' if (n.notable or n.keystone) else C_OFF_QUIET

    def _set(self, k, fill, outline, pic, ring):
        self._oval[k] = (fill, outline)
        self._look[k] = (pic, ring)
        if not self.raster:
            self.c.itemconfigure(self.items[k], fill=fill, outline=outline)

    def _in_view(self, margin=120):
        """Nodes whose centre is on the canvas (plus a margin), from the node circles' current positions."""
        c = self.c
        w, h = c.winfo_width(), c.winfo_height()
        x0, y0 = c.canvasx(-margin), c.canvasy(-margin)
        x1, y1 = c.canvasx(w + margin), c.canvasy(h + margin)
        if self.raster:
            wx0, wy0 = self.to_world(x0, y0)
            wx1, wy1 = self.to_world(x1, y1)
            nodes = self.t.nodes
            return {k for k in self.pics if wx0 <= nodes[k].x <= wx1 and wy0 <= nodes[k].y <= wy1}
        found = set()
        for it in c.find_overlapping(x0, y0, x1, y1):
            k = self.by_item.get(it)
            if k is not None and k in self.pics:
                found.add(k)
        return found

    def _drop_pic(self, k):
        ic, fr, rg, _look = self.shown.pop(k)
        for it in (ic, fr, rg):
            if it:
                self.by_item.pop(it, None)
                self.c.delete(it)
        if self.alive() and not self.raster:
            self.c.itemconfigure(self.items[k], state='normal')

    def _apply_art(self, force=False):
        """Zoomed in: game pictures (frame + icon, dim when not taken) with a coloured ring for planned /
        guide / refund nodes, for the nodes in view only. Zoomed out: plain coloured circles."""
        c = self.c
        sizes = {kd: int(tart.FRAME_WORLD[kd] * self.scale) for kd in tart.FRAME_WORLD}
        on = bool(self.pics) and sizes['small'] >= 16
        self._art_key = (tuple(tart.nearest(self.art.frame_tile, v)[0] for v in sizes.values()) if on else None)
        if not on:
            for k in list(self.shown):
                self._drop_pic(k)
            self._order_badges(set())
            self._branch_marks()
            return
        view = self._in_view()
        for k in [k for k in self.shown if k not in view]:
            self._drop_pic(k)
        ring_w = max(2, int(10 * self.scale))
        for k in view:
            kind, icon = self.pics[k]
            pic, ring = self._look.get(k, ('off', ''))
            fimg, iimg = self.art.node(kind, pic, icon, sizes[kind], bright=pic != 'off')
            look = (fimg, iimg, ring, ring_w)
            got = self.shown.get(k)
            if got and got[3] == look:
                continue                                  # same pictures already there: nothing to touch
            x0, y0, x1, y1 = self._box(k)
            x, y = (x0 + x1) / 2, (y0 + y1) / 2
            img = self.art.combo(fimg, iimg)
            if got:
                fr, rg = got[1], got[2]
            else:
                fr = c.create_image(x, y, tags=('pic',))          # icon + frame as one picture
                rg = None
                self.by_item[fr] = k
            c.itemconfigure(fr, image=img or '', state='normal' if img else 'hidden')
            if ring and not rg:
                rr = (tart.FRAME_WORLD[kind] / 2 + 10) * self.scale
                rg = c.create_oval(x - rr, y - rr, x + rr, y + rr, tags=('pic',))
                c.tag_lower(rg, fr)
            if rg:
                if ring:
                    rr = (tart.FRAME_WORLD[kind] / 2 + 10) * self.scale
                    c.coords(rg, x - rr, y - rr, x + rr, y + rr)
                    c.itemconfigure(rg, outline=ring, width=ring_w, state='normal')
                else:
                    c.itemconfigure(rg, state='hidden')
            if not self.raster:
                c.itemconfigure(self.items[k], state='hidden' if img else 'normal')
            self.shown[k] = [None, fr, rg, look]
        c.tag_raise('pic')
        self._order_badges(view)
        self._branch_marks()
        for it in self.pins.values():
            c.tag_raise(it)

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
        if self.raster:
            tol = 6 / self.scale
            gx, gy = int(wx // 400), int(wy // 400)
            for cx in (gx - 1, gx, gx + 1):
                for cy in (gy - 1, gy, gy + 1):
                    for k in self._grid.get((cx, cy), ()):
                        n = self.t.nodes[k]
                        d = (n.x - wx) ** 2 + (n.y - wy) ** 2
                        if d <= (node_radius(n) + tol) ** 2 and (bd is None or d < bd):
                            best, bd = k, d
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
        t0 = time.perf_counter()
        self.c.move('all', e.x - lx, e.y - ly)
        self._touched = True
        self._drag = (x0, y0, e.x, e.y, True)
        if self.raster and not self.raster.covers():
            self._render()
        try:
            self.c.update_idletasks()
        except tk.TclError:
            return
        self.perf.add('drag', (time.perf_counter() - t0) * 1000)
        if self._art_key:                                  # new nodes came into view: their pictures soon
            if self._settle_job:
                self.win.after_cancel(self._settle_job)
            self._settle_job = self.win.after(120, self._settle)

    def _release(self, e):
        d, self._drag = self._drag, None
        if d and d[4]:
            self._keep_view_soon()
            return
        k = self._node_at(e.x, e.y)
        if k is None or k == self.start:
            return
        self.click(k)

    def _release_right(self, e):
        d, self._drag = self._drag, None
        if d and d[4]:
            return
        k = self._node_at(e.x, e.y)
        if k is not None:
            self.toggle_pin(k)

    def toggle_pin(self, k):
        """Keep a node's card on the tree (it moves and zooms with the tree). Again = close."""
        if k in self.pins:
            self.c.delete(self.pins.pop(k))
            return
        if k not in self.items:
            return
        title, kind, stats = self.node_info(k)
        box = tk.Frame(self.c, bg=C_REAL, padx=1, pady=1)
        inner = tk.Frame(box, bg='#10141b', padx=8, pady=5)
        inner.pack()
        head = tk.Frame(inner, bg='#10141b')
        head.pack(fill='x')
        tk.Label(head, text=title, bg='#10141b', fg=C_REAL, font=FONT_B, anchor='w').pack(side='left')
        x = tk.Label(head, text=' ✕', bg='#10141b', fg='#f08a82', font=FONT_B, cursor='hand2')
        x.pack(side='right')
        x.bind('<Button-1>', lambda _e, kk=k: self.toggle_pin(kk))
        tk.Label(inner, text=kind, bg='#10141b', fg='#8e9aab', font=FONT, anchor='w', justify='left',
                 wraplength=px(340)).pack(fill='x')
        tk.Label(inner, text='\n'.join(stats) or '(효과 정보 없음)', bg='#10141b', fg='#e8edf3', font=FONT,
                 anchor='w', justify='left', wraplength=px(340)).pack(fill='x', pady=(3, 0))
        x0, y0, x1, y1 = self._box(k)
        self.pins[k] = self.c.create_window(x1 + 6, (y0 + y1) / 2, window=box, anchor='w')
        self._hide_tip(force=True)

    def unpin_all(self):
        for it in self.pins.values():
            self.c.delete(it)
        self.pins.clear()

    def click(self, k):
        t = self.t
        if k in getattr(self, 'asc', ()):
            self.show_details(k)                   # the ascendancy is shown, not planned here
            return
        if self.show.get() == 'guide':
            # only the imported build is on screen: a click must not change a plan you can't see (review 1.0.47)
            self.show_details(k)
            self.hover_var.set('"빌드 계획만" 보기에서는 정보만 보여요. 직접 찍으려면 "겹쳐 보기"나 "F6로 읽은 내 트리"로 바꿔 주세요.')
            return
        if self.mode.get() == 'view':
            self.show_details(k)
            return
        if self.mode.get() == 'wset':
            self.ws_click(k)
            self.recolor()
            return
        if self.mode.get() == 'fix':
            self.real ^= {k}
            self.real = tplan.connected(t, self.cls, self.real) | ({k} & self.real)
            self.from_build = False
            my_tree_store.save(self.key, self.real, read=False, edited=True)
            self.sets = my_tree_store.load_sets(self.key)      # a refunded node leaves its weapon set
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
        if k is None:
            self._hover = None
            self._hide_tip(force=True)
            return
        if k != self._hover:
            self._hover = k
            title, kind, stats = self.node_info(k)
            self.tip_title.configure(text=title)
            self.tip_kind.configure(text=kind)
            self.tip_body.configure(text='\n'.join(stats) or '(효과 정보 없음)')
        self._place_tip(e.x, e.y)

    def _place_tip(self, x, y):
        place_tip(self.tip, self.c, x, y)

    def _hide_tip(self, force=False):
        try:
            if force or pointer_left(self.c, self.tip):
                self.tip.place_forget()
                self.tip._at = None
        except tk.TclError:
            pass

    def node_info(self, k):
        """(title, kind line, Korean stat lines) of a node for the hover card and the detail panel."""
        from .page_passive import stat_text
        n = self.t.nodes[k]
        if k in getattr(self, 'asc', ()):
            title = n.label + (f'  ({n.name})' if n.ko and n.name and n.name != n.ko else '')
            kind = '전직 노드 · ' + ('빌드에서 찍음' if k in self.asc_taken else '빌드에서 안 찍음')
            return title, kind, [stat_text(s) for s in n.stats]
        kind = '핵심 노드' if n.keystone else ('특출 노드' if n.notable else ('주얼 소켓' if n.socket else '일반 노드'))
        where = []
        if k in self.real:
            where.append('내 트리에 있음')
        if k in self.plan and k not in self.real:
            where.append('계획에 있음')
        if k in self.real and k not in self.plan:
            where.append('계획에서 환불')
        if k in self.guide and k not in self.real:
            where.append('가이드 빌드 노드')
        if k not in self.real:
            cost = self.cost_from_real(k)
            if cost:
                where.append(f'내 트리에서 {cost}점 더 찍으면 도달')
        title = n.label + (f'  ({n.name})' if n.ko and n.name and n.name != n.ko and not n.socket else '')
        stats = [stat_text(s) for s in n.stats]
        if n.socket and not stats:
            stats = self._socket_lines(k)
        return title, ' · '.join([kind] + where), stats

    def _socket_lines(self, k):
        """A jewel socket has no stats of its own: say what it is, and show the build's jewel planned there."""
        b = getattr(self.state, 'build', None)
        jw = (getattr(b, 'jewels', None) or {}).get(k)
        if jw is None:
            return [x for x in ['주얼을 끼우는 칸이에요. 끼운 주얼의 옵션이 캐릭터에 붙어요.',
                    '불러온 빌드엔 이 칸에 넣을 주얼 정보가 없어요. 원하는 주얼을 직접 골라 끼우면 돼요.' if b is not None else ''] if x]
        from .. import datastore
        from ..craft import moddb
        lines = [x.strip() for x in jw.text.splitlines() if x.strip()]
        head = [x for x in lines[:4] if not x.startswith(('Rarity:', 'Item Level', 'Item Class'))
                and ':' not in x][:2]
        mods = [x for x in lines if x not in head and ':' not in x and not x.startswith('--')]
        body = [datastore.ko_name(x) for x in head] + [moddb.ko_line(x) for x in mods]
        name = body[:len(head)]
        body = [''] * len(head) + body[len(head):]
        return ['빌드에서 이 칸에 넣는 주얼:', '  ' + ' · '.join(name)] + ['  ' + x for x in body[len(name):len(name) + 10]]

    def cost_from_real(self, k):
        """Points to reach k from my tree (the path planner's count), 0 if unreachable."""
        try:
            path = tplan.add_node(self.t, self.cls, set(self.real), k)
        except Exception:
            return 0
        return len(set(path) - set(self.real)) if path else 0

    def show_details(self, k):
        title, kind, stats = self.node_info(k)
        o = self.out
        o.clear()
        o.line(title, 'big', 'gold')
        o.line(kind, 'dim')
        for st in stats:
            o.line('• ' + st)
        if not stats:
            o.line('(효과 정보 없음)', 'dim')

    def refresh_mine(self):
        t = self.t
        keys = [k for k in self.real if k in t.nodes and (t.nodes[k].notable or t.nodes[k].keystone)]
        keys.sort(key=lambda k: (not t.nodes[k].keystone, t.nodes[k].label))
        self.mine_keys = keys
        self.mine_lb.delete(0, 'end')
        for k in keys:
            n = t.nodes[k]
            self.mine_lb.insert('end', ('◆ ' if n.keystone else '◇ ') + n.label)
        small = len([k for k in self.real if k in t.nodes and not (t.nodes[k].notable or t.nodes[k].keystone)])
        if not keys:
            self.mine_lb.insert('end', '(아직 찍은 특출·핵심 노드가 없어요)')
        self.mine_lb.insert('end', f'일반 노드 {small}개')

    def _make_order(self):
        """Number the build's nodes in a takeable order: stage by stage, nearest notable path first."""
        from ..passive import order as porder
        stages = []
        try:
            bp = self.state.app.pages.get('빌드') if getattr(self.state, 'app', None) else None
            stages = [set(n) & self.t.normal for _t, n in (bp.all_stage_nodes() if bp else [])]
        except Exception as exc:
            print(f'[tree] stages unread: {str(exc)[:80]}', flush=True)
        stages = [st for st in stages if st] or ([self.guide] if self.guide else [])
        self.stage_count = len(stages)
        lists = []
        try:
            lists = [[k for k in ks if k in self.t.normal] for ks in (bp.stage_click_orders() if bp else [])]
        except Exception as exc:
            print(f'[tree] guide order unread: {str(exc)[:80]}', flush=True)
        seq = []
        try:
            if any(lists):
                # the guide files' own order (Build Planner lists passives in the order the author placed them)
                seq = porder.from_lists(self.t, self.cls, [ks for ks in lists if ks])
                self.order_source = 'guide'
                self.stage_count = len([ks for ks in lists if ks])
                left = self.guide - {k for k, _s in seq}
                if left:                                   # anything the files' order can't reach: app order
                    seq += [(k, self.stage_count) for k, _s in porder.take_order(self.t, self.cls, [left | {k for k, _s in seq}])
                            if k in left]
            if not seq:
                seq = porder.take_order(self.t, self.cls, stages)
                self.order_source = 'stages' if len(stages) > 1 else 'guess'
        except Exception as exc:
            print(f'[tree] take order failed: {str(exc)[:80]}', flush=True)
            seq = []
        try:
            # only what's drawn: refunded guide nodes dropped, parent = the neighbour taken just before (review
            # 2026-12-21: a notable looked reached from a path numbered after it)
            have = set() if self.from_build else set(self.real) - set(self.guide)
            seq, self.parent = porder.final_order(self.t, self.cls, seq, self.guide, have)
        except Exception as exc:
            print(f'[tree] final order failed: {str(exc)[:80]}', flush=True)
            self.parent = {}
        self.order = {k: (i, st) for i, (k, st) in enumerate(seq, 1)}
        try:
            self.branches = porder.branches(self.t, self.cls, seq)
        except Exception as exc:
            print(f'[tree] branches failed: {str(exc)[:80]}', flush=True)
            self.branches = []
        # branches the guide refunds later (nothing of them in the current stage) get no number
        self.branches = [b for b in self.branches if any(k in self.guide for k in b['nodes'])]
        self.branch_of = {k: i for i, b in enumerate(self.branches) for k in b['nodes']}
        # one number series on screen (review 2026-12-21): zoomed in, a node reads "갈래-순서" like 2-3
        self.step_of = {}
        for b in self.branches:
            for j, k in enumerate([k for k in b['nodes'] if k in self.guide], 1):
                self.step_of[k] = j
        self.branch_cols = self._pick_branch_colours()

    def _order_shown(self) -> bool:
        v = getattr(self, 'order_on', None)
        return True if v is None else bool(v.get())

    def _branches_on(self) -> bool:
        v = getattr(self, 'show_branches', None)
        return self._order_shown() and v is not None and bool(v.get())

    def _numbers_on(self) -> bool:
        v = getattr(self, 'show_order', None)
        return self._order_shown() and v is not None and bool(v.get())

    def _order_toggled(self):
        """찍는 순서 on / off: save it, show or hide the order list, redraw colours, circles and badges."""
        on = bool(self.order_on.get())
        st = getattr(self.state, 'settings', None)
        if st is not None:
            st.tree_order = on
            try:
                st.save()
            except Exception:
                pass
        if on:
            self.order_box.pack(fill='x', in_=self.order_anchor)
        else:
            self.order_box.pack_forget()
        self.recolor()
        self._apply_art(force=True)

    def _branch_colour(self, k):
        """Colour of the branch a build node belongs to (None = branches off or not a build node)."""
        if not self._branches_on():
            return None
        i = self.branch_of.get(k)
        return None if i is None else self._bcol(i)

    def _bcol(self, i):
        cols = getattr(self, 'branch_cols', None) or []
        return BRANCH_COLOURS[(cols[i] if i < len(cols) else i) % len(BRANCH_COLOURS)]

    def _pick_branch_colours(self):
        """A colour per branch that differs from every branch it touches and from the few before it (12 colours
        for ~20 branches: two touching branches never share one, so a line never seems to change branch)."""
        n = len(BRANCH_COLOURS)
        touch = [set() for _ in self.branches]
        for k, i in self.branch_of.items():
            for m in self.t.adj.get(k, ()):
                j = self.branch_of.get(m)
                if j is not None and j != i:
                    touch[i].add(j)
        # branches drawn close to each other (not touching) also avoid sharing a colour where possible (user's
        # zoomed screenshot 2026-12-21: two pink branches side by side read as one)
        pts = [[(self.t.nodes[k].x, self.t.nodes[k].y) for k in b['nodes'] if k in self.t.nodes] for b in self.branches]
        near = [set() for _ in self.branches]
        d2 = BRANCH_NEAR ** 2
        for i in range(len(pts)):
            for j in range(i):
                if any((ax - bx) ** 2 + (ay - by) ** 2 < d2 for ax, ay in pts[i] for bx, by in pts[j]):
                    near[i].add(j)
        cols = []
        for i in range(len(self.branches)):
            used = {cols[j] for j in touch[i] if j < i} | set(cols[max(0, i - 4):i])
            close = {cols[j] for j in near[i]}
            free = [c for c in range(n) if c not in used]
            best = [c for c in free if c not in close] or free
            cols.append(min(best, key=lambda c: (cols.count(c), c)) if best else i % n)
        return cols

    def _edge_branch_colour(self, a, b):
        """A link takes the colour of the node it leads OUT to (the child on the path from the start), so a
        branch's line and its node rings always match (user 2026-12-20)."""
        par = getattr(self, 'parent', {}) or {}
        if par.get(b) == a:
            return self._branch_colour(b)
        if par.get(a) == b:
            return self._branch_colour(a)
        oa, ob = self.order.get(a, (0, 0))[0], self.order.get(b, (0, 0))[0]
        return self._branch_colour(b if ob >= oa else a)

    def _branches_todo(self):
        """Branches still to take (a branch is done once all its nodes are in my tree; 불러온 빌드 view: all)."""
        guide_view = self.show.get() == 'guide' or self.from_build     # nothing of mine read yet: all branches
        # a branch the guide refunds later (none of its nodes in the current stage) isn't shown
        return [(i, b) for i, b in enumerate(self.branches)
                if any(k in self.guide and (guide_view or k not in self.real) for k in b['nodes'])]

    def _branch_tip(self, b):
        """Where the number goes: the branch's last notable/keystone still in the build (else its last node)."""
        t = self.t
        keep = [k for k in b['nodes'] if k in self.guide] or b['nodes']
        big = [k for k in keep if t.nodes[k].notable or t.nodes[k].keystone]
        return big[-1] if big else keep[-1]

    def _branch_marks(self):
        """A circled order number in the branch colour next to each branch's end notable, at every zoom."""
        c = self.c
        c.delete('branchnum')
        if not self._branches_on() or self.show.get() == 'mine' or not self.branches:
            return
        if self.order_items:                  # zoomed in: the node badges read 2-3, no second number series
            return
        size = max(9, min(14, int(9 + 20 * self.scale)))
        r = size * 1.05
        for i, b in self._branches_todo():
            col = self._bcol(i)
            x0, y0, x1, y1 = self._box(self._branch_tip(b))
            x, y = x1 + r * 0.9, y0 - r * 0.9
            c.create_oval(x - r, y - r, x + r, y + r, fill='#10141b', outline=col, width=2, tags=('branchnum',))
            c.create_text(x, y, text=str(i + 1), fill=col, font=(FONT[0], size, 'bold'), tags=('branchnum',))
        c.tag_raise('branchnum')

    def refresh_order(self):
        """The list: the next nodes of the build order that are not in my tree yet."""
        t = self.t
        # only the CURRENT stage's nodes: a node an earlier stage used and this stage refunds is not "next" (review)
        todo = [(num, st, k) for k, (num, st) in self.order.items()
                if (k not in self.real or self.from_build) and k in self.guide]
        todo.sort()
        self.order_lb.delete(0, 'end')
        self.order_keys = []
        if self.branches and self._branches_on():
            # one line per 갈래길: number, where it ends, how many points left, its notables
            for j, (i, b) in enumerate(self._branches_todo()):
                left = [k for k in b['nodes'] if k not in self.real and k in self.guide]
                if self.show.get() == 'guide' or self.from_build:
                    left = list(b['nodes'])
                tip = self._branch_tip(b)
                bigs = [t.nodes[k].label for k in b['nodes'] if (t.nodes[k].notable or t.nodes[k].keystone)
                        and k in self.guide and k != tip] + [t.nodes[tip].label]
                stage = f' [{b["stage"]}단계]' if self.stage_count > 1 else ''
                extra = f' (+{", ".join(bigs[:-1])})' if len(bigs) > 1 else ''
                self.order_lb.insert('end', ('▶ ' if j == 0 else '') + f'{i + 1}. {t.nodes[tip].label}'
                                     f'{extra} · {len(left)}점{stage}')
                self.order_lb.itemconfigure('end', foreground=self._bcol(i))
                self.order_keys.append(tip)
        else:
            self.order_keys = [k for _n, _s, k in todo]
            for i, (num, st, k) in enumerate(todo[:60]):
                n = t.nodes[k]
                mark = '◆ ' if n.keystone else ('◇ ' if n.notable else '· ')
                stage = f'  [{st}단계]' if self.stage_count > 1 else ''
                self.order_lb.insert('end', ('▶ ' if i < 3 else '') + f'{num}. {mark}{n.label}{stage}')
                if i < 3:                                          # the next three first (review UI/UX)
                    self.order_lb.itemconfigure('end', foreground=C_REAL)
        if not self.order:
            self.order_lb.insert('end', '(불러온 빌드가 없어요)')
        elif not todo:
            self.order_lb.insert('end', '빌드 노드를 다 찍었어요')
        src = getattr(self, 'order_source', 'guess')
        if src == 'guide':
            how = (f'순서 기준: 공략 빌드 파일 {self.stage_count}개에 적힌 순서 그대로 (작성자가 찍은 순서, 단계별). ')
        elif src == 'stages':
            how = (f'순서 기준: 빌드 단계 {self.stage_count}개 (단계 안 순서는 파일에 없어서 앱 추정: '
                   '가까운 특출 노드부터). ')
        else:
            how = '순서 기준: 앱 추정 (이 빌드엔 단계도 찍은 순서도 없어요. 가까운 특출 노드부터). '
        self.order_var.set(how + '갈래길 하나 = 같은 색, 동그라미 번호 순서대로 찍으면 돼요.')

    def goto_order(self):
        sel = self.order_lb.curselection()
        if sel and sel[0] < len(self.order_keys):
            self.center_on(self.order_keys[sel[0]])

    def _order_badges(self, view):
        """Small numbers on the build's nodes in view (only when zoomed in enough to read them)."""
        c = self.c
        want = set()
        if self._numbers_on() and self._art_key and self.show.get() != 'mine':
            want = {k for k in view if k in self.order and (k not in self.real or self.from_build) and k in self.guide}
        for k in [k for k in self.order_items if k not in want]:
            for it in self.order_items.pop(k):
                c.delete(it)
        size = max(8, min(13, int(60 * self.scale)))
        for k in want:
            x0, y0, x1, y1 = self._box(k)
            x, y = x1, y0
            num = self._badge_text(k)
            if k in self.order_items:
                bg, tx = self.order_items[k]
                r = size * (0.55 + 0.3 * len(num))
                c.coords(bg, x - r, y - size * 0.8, x + r, y + size * 0.8)
                c.coords(tx, x, y)
                c.itemconfigure(tx, font=(FONT[0], size, 'bold'), text=num)
                c.itemconfigure(bg, outline=self._branch_colour(k) or C_GUIDE_HI)
            else:
                r = size * (0.55 + 0.3 * len(num))
                bg = c.create_oval(x - r, y - size * 0.8, x + r, y + size * 0.8, fill='#10141b',
                                   outline=self._branch_colour(k) or C_GUIDE_HI, width=2, tags=('ordernum',))
                tx = c.create_text(x, y, text=num, fill='#f4f0dc', font=(FONT[0], size, 'bold'), tags=('ordernum',))
                self.order_items[k] = (bg, tx)
        c.tag_raise('ordernum')

    def _by_branch_labels(self):
        return bool(self.branches) and self._branches_on()

    def _badge_text(self, k):
        if self._by_branch_labels() and k in self.branch_of and k in self.step_of:
            return f'{self.branch_of[k] + 1}-{self.step_of[k]}'
        return str(self.order[k][0])

    def center_on(self, k):
        if k not in self.items:
            return
        x0, y0, x1, y1 = self._box(k)
        w, h = self.c.winfo_width(), self.c.winfo_height()
        self.c.move('all', w / 2 - (x0 + x1) / 2, h / 2 - (y0 + y1) / 2)
        self._render()
        self._apply_art()
        x0, y0, x1, y1 = self._box(k)
        pad = 8
        hi = self.c.create_oval(x0 - pad, y0 - pad, x1 + pad, y1 + pad, outline=C_HI, width=4)
        self.win.after(1500, lambda: self.alive() and self.c.delete(hi))

    def goto_mine(self):
        sel = self.mine_lb.curselection()
        if not sel or sel[0] >= len(self.mine_keys):
            return
        k = self.mine_keys[sel[0]]
        self.center_on(k)
        self.show_details(k)

    def search(self):
        q = self.q.get().strip()
        if not q:
            return
        found = [n for n in self.t.find(q) if n.key in self.items]
        # my tree / plan / the build's nodes first (60 sockets: the build's own ones are the ones wanted)
        mine = set(self.real) | set(self.plan) | set(self.guide)
        found.sort(key=lambda n: n.key not in mine)
        if not found:
            self.hover_var.set(f'"{q}" 노드를 못 찾았어요.')
            return
        i = next_hit(self, q, found)
        n = found[i]
        self.center_on(n.key)
        self.show_details(n.key)
        self.hover_var.set(f'찾음: {n.label}' + (f' ({i + 1}/{len(found)}, 엔터 = 다음)' if len(found) > 1 else ''))

    def reset_plan(self):
        self.plan = set(self.real)
        my_tree_store.save_plan(self.key, None)
        self.recolor()

    # ------------------------------------------------------------------ PoB2
    def _xml(self, nodes):
        from ..build import pob_code
        return pob_code.with_node_set(self.state.build_xml,
                                      tplan.full_nodes(self.t, self.state.build.nodes, nodes), sets=self.calc_sets())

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
                + ' · 전직 노드는 빌드 것 그대로'
                + (' · 무기 세트: 내가 나눈 대로' if self.calc_sets() is not None else
                   ' · 무기 세트: 내 트리는 아직 안 나눔 (빌드에 적힌 세트대로)'))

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
        self.refresh_mine()
        self.refresh_order()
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

    def _clear_next(self, why=''):
        """Forget the last next-point answer (rings, list, label) so a failed or new run never leaves an old,
        clickable recommendation behind (review eb79b97)."""
        self._next_req = getattr(self, '_next_req', 0) + 1
        self.c.delete('nextpt')
        self.ranked = []
        self.rank_lb.delete(0, 'end')
        self.next_var.set(why)
        if why and not self.next_lb.winfo_manager():
            self.next_lb.pack(anchor='w', pady=(0, 4), after=self.next_btn)
        elif not why and self.next_lb.winfo_manager():
            self.next_lb.pack_forget()

    def next_point(self):
        """다음 노드 추천 (user list 2026-12-29 #3): every node one point from MY tree (else the plan), each
        calculated with PoB2; the best for damage and the best for survival are ringed on the tree."""
        self._clear_next()
        if not self._engine_ready():
            return
        t = self.t
        base = set(self.real) if self.real else set(self.plan)
        keys = tplan.frontier(t, self.cls, base)
        if not keys:
            self.out.clear()
            self.out.line('바로 옆에 찍을 수 있는 노드가 없어요.', 'dim')
            return
        # nodes with the same text are the same effect, unless a socketed jewel may change nodes in its radius
        groups = ({k: [k] for k in keys} if tplan.has_socketed_jewels(self.state.build_xml)
                  else tplan.same_effect(t, keys))
        reps = list(groups)
        try:
            xmls = [self._xml(base)] + [self._xml(base | {k}) for k in reps]
        except ValueError as exc:
            self._clear_next('🎯 계산 못 함 (빌드 만들기 실패)')
            messagebox.showwarning('트리 계산', str(exc), parent=self.win)
            return
        eng = self.state.engine()
        req = self._next_req
        want = (frozenset(base), self.cls, id(self.state.build_xml))

        def stale():
            now = (frozenset(set(self.real) if self.real else set(self.plan)), self.cls, id(self.state.build_xml))
            return req != self._next_req or now != want

        def fail(msg):
            if req == self._next_req:
                self._clear_next('🎯 계산 실패 (추천 없음)')
                self.out.clear()
                self.out.line('계산 실패: ' + str(msg)[:200], 'warn')

        def done(res):
            if stale():                    # the tree or build changed while PoB2 ran: this answer is not for it
                return
            best = tplan.best_single(res, reps)
            o = self.out
            o.clear()
            if not best['rows']:
                if best['unmeasured']:          # PoB2 answered but gave neither DPS nor EHP for any candidate
                    self._clear_next('🎯 계산된 값 없음 (확인 필요)')
                    o.line(f'PoB2가 후보 {best["unmeasured"]}가지에 딜·생존 값을 안 줬어요. 추천할 수 없어요 (확인 필요)',
                           'warn')
                    return
                self._clear_next('🎯 계산 실패 (추천 없음)')
                o.line('계산 실패: ' + str((res[0] if res else {}).get('error') or '결과 없음'), 'warn')
                return
            n_ok = {'dps': best['valid']['dps'], 'ehp': best['valid']['ehp']}
            failed = len(reps) - len(best['rows'])          # errors + candidates with no number at all
            o.line(f'1점으로 닿는 노드 {len(keys)}개 · 효과가 다른 것 {len(reps)}가지를 PoB2로 계산했어요. '
                   f'딜 계산 {n_ok["dps"]}가지 · 생존 계산 {n_ok["ehp"]}가지'
                   + (f' · 실패 {failed}가지 (목록에서 빠짐)' if failed else ''), 'dim')
            rings, heads = [], []
            for what, col, word in (('dps', COLORS['gold'], '딜'), ('ehp', COLORS['good'], '생존')):
                k = best[what]
                if not n_ok[what]:
                    o.line(f'{word}: 계산된 값이 없어요 (확인 필요)', 'warn')
                    heads.append(f'{word} 미확인')
                    continue
                if k is None:
                    o.line(f'{word}: 계산된 {n_ok[what]}가지 중 1점으로 늘어나는 노드가 없어요', 'dim')
                    continue
                row = next(r for r in best['rows'] if r[0] == k)
                more = len(groups.get(k, [])) - 1
                o.line(f'{word}에 제일: {t.nodes[k].label or k} · 딜 {_pct(row[1])} · EHP {_pct(row[2])}'
                       + (f' (같은 효과 노드 {more}개 더)' if more > 0 else '')
                       + (f' · 계산된 {n_ok[what]}가지 중' if n_ok[what] < len(reps) else ''),
                       'gold' if what == 'dps' else 'good')
                heads.append(f'{word}: {t.nodes[k].label or k} {_pct(row[1 if what == "dps" else 2])}')
                rings += [(x, col, word) for x in groups.get(k, [k])]
            self.ranked = [((t.nodes[x].label or x, 1, d, e, x), [x]) for k, d, e in best['rows'] for x in groups[k]]
            self.rank_lb.delete(0, 'end')
            for (label, _c, d, e, _k), _p in self.ranked:
                self.rank_lb.insert('end', f'{label} (1점): 딜 {_pct(d)} · EHP {_pct(e)}')
            o.line('목록은 딜 순서예요 (- = 계산 못 함). 두 번 클릭하면 계획에 넣어요.', 'dim')
            o.line(self._input_note() + ' · 젬·스킬 설정: 불러온 빌드 것', 'dim')
            whole = all(n_ok[w] == len(reps) for w in ('dps', 'ehp'))   # every effect measured on both axes
            if best['dps'] is None and best['ehp'] is None:
                head = ('1점으로 늘어나는 노드 없음' if whole
                        else f'계산된 범위(딜 {n_ok["dps"]}·생존 {n_ok["ehp"]}/{len(reps)}가지)에선 늘어나는 노드 없음')
                if not (n_ok['dps'] and n_ok['ehp']):
                    head += ' · ' + ' · '.join(h for h in heads if h.endswith('미확인'))
            else:
                head = ' · '.join(heads) + ('' if whole else f' (계산된 범위 안에서, {len(reps)}가지 중)')
            self.next_var.set('🎯 ' + head)
            if not self.next_lb.winfo_manager():
                self.next_lb.pack(anchor='w', pady=(0, 4), after=self.next_btn)
            self._focus_keys([k for k in (best['dps'], best['ehp']) if k in self.items])   # the evaluated ones
            for k, col, word in rings:                  # drawn after the zoom so they keep their size
                if k not in self.items:
                    continue
                x0, y0, x1, y1 = self._box(k)
                pad = 9
                self.c.create_oval(x0 - pad, y0 - pad, x1 + pad, y1 + pad, outline=col, width=4, tags=('nextpt',))
                self.c.create_text((x0 + x1) / 2, y0 - pad - 4, text=word, fill=col, font=FONT_B, anchor='s',
                                   tags=('nextpt',))
        run_bg(self.win, lambda: eng.evaluate(xmls), done, state=self.state, fail=fail,
               busy=f'PoB2로 바로 옆 노드 {len(keys)}개 ({len(reps)}가지 효과) 계산 중...')

    def _focus_keys(self, keys):
        """Zoom so these nodes sit in the middle with some tree around them (the next-point rings)."""
        t, c = self.t, self.c
        keys = [k for k in keys if k in t.nodes]
        if not keys:
            return
        w, h = max(200, c.winfo_width()), max(200, c.winfo_height())
        xs = [t.nodes[k].x for k in keys]
        ys = [t.nodes[k].y for k in keys]
        span = max(max(xs) - min(xs), max(ys) - min(ys), 2200) * 1.4
        self.zoom((min(w, h) / span) / self.scale, 0, 0)
        cx, cy = (min(xs) + max(xs)) / 2 * self.scale, (min(ys) + max(ys)) / 2 * self.scale
        bx, by = self._origin()
        c.move('all', w / 2 - (cx + bx), h / 2 - (cy + by))
        self._render()
        self._apply_art()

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
