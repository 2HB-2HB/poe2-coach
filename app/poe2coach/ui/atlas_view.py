"""In-app atlas passive tree: the main atlas tree and the league trees drawn like the game (icons in frames),
click-click planning with a points count per tree, and a card for each node (Korean text, unlock rule).
Nothing here reads the game screen."""
from __future__ import annotations

import tkinter as tk
from tkinter import messagebox, ttk

from .. import paths
from ..passive import atlas_tree as A
from ..passive import atlas_recs as R
from . import tree_art as tart
from .common import px, TextBox, button, side_panel, FONT, FONT_B, place_tip, pointer_left, tree_search_box, tree_note, next_hit

BG = '#11141b'
C_ON = '#ddb475'
C_LINE = '#2f3744'
C_LINE_ON = '#e0b56a'
C_CAN = '#5fd3ff'           # legend only (can be taken next = picture in colour, can't yet = grey; user 2026-12-20)
C_NUM = '#3d7be0'           # take-order number bubbles: blue with white digits
TREE_COLOUR = {'core': '#d9b26c', 'abyss': '#9d7ddc', 'breach': '#d86ad0', 'delirium': '#a9b0ba',
               'expedition': '#5ea9e0', 'ritual': '#d9605a', 'temple': '#68c88a', 'unique_maps': '#e8e070'}
KIND_KO = {'small': '일반', 'notable': '특출', 'keystone': '핵심'}


C_PATCH = '#f0954a'


def patch_notes() -> dict:
    """Atlas nodes changed by the newest patch (our note; tree data itself may still be older)."""
    global _PATCH
    if _PATCH is None:
        try:
            from .. import datastore
            _PATCH = datastore.load('atlas_patch_notes.json')
        except (OSError, ValueError):
            _PATCH = {}
    return _PATCH


_PATCH = None


def node_r(kind):
    return {'keystone': 60, 'notable': 44, 'small': 26}.get(kind, 26)



def _dim(col):
    """A darker shade of a tree colour (fill of a can-take dot when zoomed out)."""
    try:
        r, g, b = (int(col[i:i + 2], 16) for i in (1, 3, 5))
    except (ValueError, TypeError):
        return '#2f4f5f'
    return '#%02x%02x%02x' % (r * 45 // 100, g * 45 // 100, b * 45 // 100)

class AtlasTreeView:
    def __init__(self, parent, state):
        self.state = state
        self.t = A.load()
        self.league = state.settings.league or ''
        self.plan = self.t.connected(A.load_plan(self.league))
        self.order = [k for k in A.load_order(self.league) if k in self.plan]
        self.order += sorted(k for k in self.plan if k not in self.order)
        self.win = tk.Frame(parent, bg=BG)
        self.win.pack(fill='both', expand=True)
        outer, side = side_panel(self.win, 320, '앱 안 아틀라스 트리')   # scrolls and folds in a small window
        outer.pack(side='right', fill='y')
        self.side_outer = outer
        self.c = tk.Canvas(self.win, bg=BG, highlightthickness=0)
        self.c.pack(side='left', fill='both', expand=True)
        ttk.Label(side, text='노드를 누르면 길까지 같이 찍혀요 (다시 누르면 빼기). 계획은 리그별로 저장돼요. '
                             '마우스를 올리면 효과·잠금 조건이 보여요.', wraplength=px(280),
                  foreground='#aab6c5').pack(anchor='w', pady=(2, 6))
        rec = ttk.LabelFrame(side, text=' 추천 트리 불러오기 ')
        rec.pack(fill='x', pady=(0, 6))
        self.rec_list = R.presets()
        self.rec_var = tk.StringVar()
        names = [f"{p['title']} ({len(p['order']) - 1}점)" for p in self.rec_list]
        self.rec_box = ttk.Combobox(rec, values=names, textvariable=self.rec_var, state='readonly', width=30,
                                    height=min(len(names), 20) or 1)   # all 17 at once, grouped by tree
        self.rec_box.pack(fill='x', padx=4, pady=(4, 2))
        self.rec_box.bind('<<ComboboxSelected>>', lambda _e: self.show_rec())
        self.rec_var.set('추천 트리 선택 ▾')
        rr = ttk.Frame(rec)
        rr.pack(fill='x', padx=4, pady=(0, 4))
        button(rr, '이 순서로 찍기', self.load_rec).pack(side='left')
        button(rr, '설명 보기', self.show_rec).pack(side='left', padx=4)
        ttk.Label(side, text='트리별 포인트 (찍은 수 / 최대)', font=FONT_B).pack(anchor='w')
        self.pts = tk.Listbox(side, height=9)
        self.pts.pack(fill='x')
        self.pts.bind('<Double-1>', lambda _e: self._goto_tree())
        r = ttk.Frame(side)
        r.pack(fill='x', pady=4)
        button(r, '전체 보기', self.show_all).pack(side='left')
        button(r, '계획 지우기', self.clear).pack(side='left', padx=4)
        button(side, '찍는 순서 목록 보기', self.show_order).pack(fill='x', pady=(0, 2))
        self.show_nums = tk.BooleanVar(value=True)
        ttk.Checkbutton(side, text='트리 위에 찍는 순서 번호 보이기', variable=self.show_nums,
                        command=self._draw_nums).pack(anchor='w')
        legend = tk.Canvas(side, height=82, bg=BG, highlightthickness=0)
        legend.pack(fill='x', pady=(4, 0))
        legend.create_oval(6, 4, 18, 16, fill='#232a35', outline=C_ON, width=3)
        legend.create_text(26, 10, text='찍은 노드 (금색 실선)', anchor='w', fill='#e8edf3', font=FONT)
        legend.create_oval(6, 23, 18, 35, fill='#2f6f8f', outline='#8fd8ff', width=2)
        legend.create_text(26, 29, text='찍을 수 있음 = 컬러 · 아직 못 찍음 = 흑백', anchor='w',
                           fill='#e8edf3', font=FONT)
        legend.create_oval(4, 40, 20, 56, fill=C_NUM, outline='#ffffff')
        legend.create_text(12, 48, text='1', fill='#ffffff', font=(FONT[0], 8, 'bold'))
        legend.create_text(26, 48, text='찍는 순서 (파란 번호, 확대하면 보여요)', anchor='w', fill='#e8edf3', font=FONT)
        pn = patch_notes()
        if pn.get('nodes'):
            legend.create_rectangle(2, 60, 22, 76, fill=C_PATCH, outline='')
            legend.create_text(12, 68, text='new', fill='#1b1b1b', font=(FONT[0], 7, 'bold'))
            legend.create_text(26, 68, text=f'{pn["version"]} 패치로 바뀐 노드 (눌러서 내용 보기)', anchor='w',
                               fill='#e8edf3', font=FONT)
        self.out = TextBox(side, height=10)
        self.out.pack(fill='both', expand=True, pady=(6, 0))
        self.hover_var = tk.StringVar(value='')
        self.q = tk.StringVar()
        tree_search_box(self.win, self.c, self.q, self.search)
        tree_note(self.win, self.c, self.hover_var)
        self.tip = tk.Frame(self.win, bg=C_ON, padx=1, pady=1)
        tb = tk.Frame(self.tip, bg='#10141b', padx=10, pady=7)
        tb.pack()
        self.tip_title = tk.Label(tb, bg='#10141b', fg=C_ON, font=FONT_B, anchor='w', justify='left')
        self.tip_title.pack(fill='x')
        self.tip_kind = tk.Label(tb, bg='#10141b', fg='#8e9aab', font=FONT, anchor='w', justify='left')
        self.tip_kind.pack(fill='x')
        self.tip_body = tk.Label(tb, bg='#10141b', fg='#e8edf3', font=FONT, anchor='w', justify='left',
                                 wraplength=px(380))
        self.tip_body.pack(fill='x', pady=(4, 0))
        root = self.c.winfo_toplevel()
        self.art = getattr(root, '_atlas_art', None)
        if self.art is None:
            self.art = root._atlas_art = tart.Art(root, paths.DATA / 'atlas_art')
        self.scale = 1.0
        self.items, self.pics, self.edges, self.by_item, self.labels = {}, {}, {}, {}, []
        self._art_key = None
        self._drag = None
        self._hover = None
        self._draw()
        self.recolor()
        c = self.c
        c.bind('<ButtonPress-1>', self._press)
        c.bind('<B1-Motion>', self._motion)
        c.bind('<ButtonRelease-1>', self._release)
        c.bind('<Motion>', self._hover_at)
        c.bind('<Leave>', lambda _e: self._hide_tip())
        c.bind('<MouseWheel>', lambda e: self._user_zoom(1.15 if e.delta > 0 else 1 / 1.15, e.x, e.y))
        c.bind('<Button-4>', lambda e: self._user_zoom(1.15, e.x, e.y))
        c.bind('<Button-5>', lambda e: self._user_zoom(1 / 1.15, e.x, e.y))
        self._fitted = False
        c.bind('<Configure>', self._first_fit, add='+')
        def first():
            if self._fitted:
                return
            if c.winfo_width() > 300:
                self._fitted = True
                self._first_view()
            else:
                self.show_all()                    # no size yet: the first real size brings the saved view
        self.win.after(60, first)

    # ------------------------------------------------------------------ drawing (world units, then scaled)
    def _draw(self):
        t, c = self.t, self.c
        for a in t.adj:
            for b in t.adj[a]:
                if b <= a:
                    continue
                na, nb = t.nodes[a], t.nodes[b]
                self.edges[(a, b)] = c.create_line(na.x, na.y, nb.x, nb.y, fill=C_LINE, width=2)
        for tree in t.trees():                     # the name of each tree above its nodes
            if tree == 'unique_maps':              # sits inside the main tree: no big title over it
                continue
            pts = [n for n in t.nodes.values() if n.tree == tree]
            x = sum(n.x for n in pts) / len(pts)
            y = min(n.y for n in pts) - 260
            self.labels.append(c.create_text(x, y, text=t.name_of(tree), fill=TREE_COLOUR.get(tree, C_ON),
                                             font=(FONT[0], 14, 'bold')))
        for k, n in t.nodes.items():
            r = node_r(n.kind)
            it = c.create_oval(n.x - r, n.y - r, n.x + r, n.y + r, fill='#232a35', outline=C_LINE, width=2)
            self.items[k] = it
            self.by_item[it] = k
            if self.art.ok:
                kind = n.kind if n.kind in tart.FRAME_WORLD else 'small'
                ic = c.create_image(n.x, n.y, state='hidden', tags=('pic',))
                fr = c.create_image(n.x, n.y, state='hidden', tags=('pic',))
                self.pics[k] = (kind, n.icon, ic, fr)
                self.by_item[ic] = k
                self.by_item[fr] = k

    def _state(self, k):
        if k in self.plan or k in self.t.starts:
            return 'on'
        if any(m in self.plan or m in self.t.starts for m in self.t.adj.get(k, ())):
            return 'path'                         # can be taken next
        return 'off'

    def recolor(self):
        c, t = self.c, self.t
        have = self.plan | t.starts
        for (a, b), it in self.edges.items():
            on = a in have and b in have
            c.itemconfigure(it, fill=C_LINE_ON if on else C_LINE, width=4 if on else 2)
            if on:
                c.tag_raise(it)
        for k, it in self.items.items():
            st = self._state(k)
            col = TREE_COLOUR.get(t.nodes[k].tree, C_ON)
            c.itemconfigure(it, fill=col if st == 'on' else _dim(col) if st == 'path' else '#232a35',
                            outline='#fff3d6' if st == 'on' else col if st == 'path' else C_LINE,
                            width=3 if st == 'on' else 2)      # zoomed out: can-take = tree colour, else grey
            c.tag_raise(it)
        self._art_key = None
        self._apply_art()
        self._draw_can()
        self._draw_nums()
        self.pts.delete(0, 'end')
        self.tree_order = [x for x in t.trees() if x != 'unique_maps']
        for tree in self.tree_order:
            mx = t.points.get(tree)
            self.pts.insert('end', f'{t.name_of(tree)}: {t.used(self.plan, tree)}' + (f' / {mx}' if mx else ''))
        self.tree_order.append('unique_maps')
        self.pts.insert('end', f'{t.name_of("unique_maps")}: 지도에 들어가면 자동')

    def _apply_art(self):
        c = self.c
        sizes = {kd: int(tart.FRAME_WORLD[kd] * self.scale) for kd in ('small', 'notable', 'keystone')}
        on = bool(self.pics) and sizes['small'] >= 14
        key = tuple(sizes.values()) if on else None
        if key == self._art_key and key is not None:
            return
        self._art_key = key
        if not on:
            c.itemconfigure('pic', state='hidden')
            for it in self.items.values():
                c.itemconfigure(it, state='normal')
            return
        for k, (kind, icon, ic, fr) in self.pics.items():
            st = self._state(k)
            fimg = self.art.frame(kind, st, sizes[kind])
            iimg = self.art.icon(icon, int(tart.ICON_WORLD[kind] * self.scale), bright=st != 'off')
            c.itemconfigure(fr, image=fimg or '', state='normal' if fimg else 'hidden')
            c.itemconfigure(ic, image=iimg or '', state='normal' if iimg else 'hidden')
            c.itemconfigure(self.items[k], state='hidden' if (fimg or iimg) else 'normal')
        c.tag_raise('pic')

    # ------------------------------------------------------------------ view
    def _first_fit(self, e):
        """Fit the whole atlas when the tab gets its size, and again when the window is resized,
        until you zoom or drag by hand."""
        if getattr(self, '_touched', False) or e.width <= 300 or e.height <= 300:
            return
        first = not self._fitted
        self._fitted = True
        if getattr(self, '_fit_job', None):
            self.win.after_cancel(self._fit_job)
        self._fit_job = self.win.after(120, self._first_view if first else self.show_all)

    # ------------------------------------------------------------------ how it was left (ui_state)
    def _to_world(self, x, y):
        sx, sy = self.to_screen(0, 0)
        return (x - sx) / self.scale, (y - sy) / self.scale

    def _first_view(self):
        from . import ui_state
        v = ui_state.tree_view(getattr(self.state, 'settings', None), 'atlas')
        if not v or len(v) != 3:
            self.show_all()
            return
        c = self.c
        w, h = max(200, c.winfo_width()), max(200, c.winfo_height())
        self.zoom(max(0.02, min(3.0, v[0])) / self.scale, 0, 0)
        sx, sy = self.to_screen(v[1], v[2])
        c.move('all', w / 2 - sx, h / 2 - sy)
        self._touched = True

    def _keep_view_soon(self):
        if getattr(self, '_keep_job', None):
            self.win.after_cancel(self._keep_job)
        self._keep_job = self.win.after(800, self._keep_view)

    def _keep_view(self):
        self._keep_job = None
        c = self.c
        if not self.alive() or not getattr(self, '_touched', False) or c.winfo_width() < 300:
            return
        wx, wy = self._to_world(c.winfo_width() / 2, c.winfo_height() / 2)
        from . import ui_state
        ui_state.set_tree_view(self.state.settings, 'atlas', (self.scale, wx, wy))
        app = getattr(self.state, 'app', None)
        if app is not None and hasattr(app, 'root'):
            ui_state.save_soon(app)

    def _fit(self, keys):
        c, t = self.c, self.t
        w, h = max(200, c.winfo_width()), max(200, c.winfo_height())
        xs = [t.nodes[k].x for k in keys]
        ys = [t.nodes[k].y for k in keys]
        span_x = max(max(xs) - min(xs), 1500) * 1.15
        span_y = max(max(ys) - min(ys), 1500) * 1.15 + 500
        self.zoom(min(w / span_x, h / span_y) / self.scale, 0, 0)
        cx, cy = (min(xs) + max(xs)) / 2, (min(ys) + max(ys)) / 2
        sx, sy = self.to_screen(cx, cy)
        c.move('all', w / 2 - sx, h / 2 - sy)

    def show_all(self):
        self._fit(list(self.t.nodes))

    def _goto_tree(self):
        sel = self.pts.curselection()
        if not sel:
            return
        tree = self.tree_order[sel[0]]
        self.focus_tree = tree
        self._draw_can()
        self._touched = True
        self._fit([k for k, n in self.t.nodes.items() if n.tree == tree])

    def to_screen(self, wx, wy):
        k = next(iter(self.items))
        n = self.t.nodes[k]
        x0, y0, x1, y1 = self.c.coords(self.items[k])
        return (x0 + x1) / 2 + (wx - n.x) * self.scale, (y0 + y1) / 2 + (wy - n.y) * self.scale

    def zoom(self, f, x, y, later=False):
        new = min(3.0, max(0.02, self.scale * f))
        f = new / self.scale
        if abs(f - 1) < 1e-9:
            return
        self.scale = new
        self.c.scale('all', x, y, f, f)
        if getattr(self, '_settle_job', None):
            self.win.after_cancel(self._settle_job)
            self._settle_job = None
        if later:                                  # mouse wheel: pictures once the wheel stops
            self._settle_job = self.win.after(140, self._settle)
        else:
            self._settle()

    def _settle(self):
        self._settle_job = None
        if not self.alive():
            return
        size = max(8, int(14 * min(1.6, self.scale / 0.12)))
        for it in self.labels:
            self.c.itemconfigure(it, font=(FONT[0], min(size, 40), 'bold'))
        self._apply_art()
        self._draw_can()
        self._draw_nums()
        self._draw_patch()
        if getattr(self, '_touched', False):
            self._keep_view_soon()

    def _user_zoom(self, f, x, y):
        self._touched = True
        self.zoom(f, x, y, later=True)

    # ------------------------------------------------------------------ mouse
    def _node_at(self, x, y):
        for it in reversed(self.c.find_overlapping(x - 4, y - 4, x + 4, y + 4)):
            k = self.by_item.get(it)
            if k is not None:
                return k
        return None

    def _press(self, e):
        self._drag = (e.x, e.y, False)

    def _motion(self, e):
        if not self._drag:
            return
        x, y, moved = self._drag
        if moved or abs(e.x - x) + abs(e.y - y) > 4:
            self.c.move('all', e.x - x, e.y - y)
            self._touched = True
            self._drag = (e.x, e.y, True)

    def _release(self, e):
        d, self._drag = self._drag, None
        if d and d[2]:
            self._keep_view_soon()
        if d and not d[2]:
            k = self._node_at(e.x, e.y)
            if k:
                self.click(k)

    def click(self, k):
        n = self.t.nodes[k]
        self.focus_tree = n.tree
        self.show_info(k)
        if n.tree == 'unique_maps' or k in self.t.starts:
            return
        new = self.t.toggle(self.plan, k)
        if new == self.plan:
            return
        before = self.t.used(self.plan, n.tree)
        self.order = self.t.add_order(self.order, self.plan, k)
        self.plan = new
        A.save_plan(self.order, self.league)
        self.recolor()
        mx = self.t.points.get(n.tree)
        used = self.t.used(self.plan, n.tree)
        if mx and used > mx:
            self.out.line(f'※ {self.t.name_of(n.tree)} 포인트 {used}/{mx}: 최대보다 많아요.', 'warn')
        elif used != before:
            self.out.line(f'{self.t.name_of(n.tree)}: {used}' + (f'/{mx}' if mx else '') + '점', 'dim')

    def _hover_at(self, e):
        k = self._node_at(e.x, e.y)
        if k == self._hover:
            if k:
                self._place_tip(e.x, e.y)
            return
        self._hover = k
        if not k:
            self.tip.place_forget()
            self.tip._at = None
            return
        title, kind, body = self.node_card(k)
        self.tip_title.configure(text=title)
        self.tip_kind.configure(text=kind)
        self.tip_body.configure(text=body)
        self._place_tip(e.x, e.y)

    def _place_tip(self, x, y):
        place_tip(self.tip, self.c, x, y)

    def _hide_tip(self):
        if pointer_left(self.c, self.tip):
            self.tip.place_forget()
            self.tip._at = None
            self._hover = None

    def _draw_can(self):
        """Gold ring over taken nodes. Nodes you can take next have no ring (the dashed cyan ring was dropped,
        user 2026-12-20): their picture is in colour, nodes you can't take yet stay grey."""
        c = self.c
        c.delete('can')
        k_zoom = max(0.25, min(1.0, self.scale / 0.12))  # rings, gaps and widths shrink when zoomed out
        for k in self.items:
            st = self._state(k)
            if st != 'on':
                continue
            n = self.t.nodes[k]
            x, y = self.to_screen(n.x, n.y)
            # just outside what is drawn: the game frame when pictures are on, else the plain dot
            fw = tart.FRAME_WORLD.get(n.kind if n.kind in tart.FRAME_WORLD else 'small', 0) if self._art_key else 0
            r = max(node_r(n.kind) * 1.1, fw / 2) * self.scale + 3 * k_zoom
            c.create_oval(x - r, y - r, x + r, y + r, outline=C_ON, width=max(1, round(3 * k_zoom)),
                          tags=('can',))
        c.tag_raise('can')

    def _draw_nums(self):
        """Take-order numbers on planned nodes (per tree: 1, 2, 3 ... in each tree), only when zoomed in enough."""
        c = self.c
        c.delete('num')
        if not self.show_nums.get() or self.scale < 0.09 or not self.order:
            return
        seen = {}
        size = max(7, min(12, int(9 * self.scale / 0.14)))
        for k in self.order:
            n = self.t.nodes.get(k)
            if n is None:
                continue
            seen[n.tree] = seen.get(n.tree, 0) + 1
            x, y = self.to_screen(n.x, n.y)
            fw = tart.FRAME_WORLD.get(n.kind if n.kind in tart.FRAME_WORLD else 'small', 0) if self._art_key else 0
            r = max(node_r(n.kind) * 1.1, fw / 2) * self.scale + 3
            rb = max(8, size)                      # badge outside the gold ring (top-right), never on the icon
            bx, by = x + r * 0.71 + rb * 0.75, y - r * 0.71 - rb * 0.75
            c.create_oval(bx - rb, by - rb, bx + rb, by + rb, fill=C_NUM, outline='#ffffff', width=1, tags=('num',))
            c.create_text(bx, by, text=str(seen[n.tree]), fill='#ffffff', font=(FONT[0], size, 'bold'),
                          tags=('num',))
        c.tag_raise('num')

    def _draw_patch(self):
        """Small orange tag on nodes the newest patch changed (data/atlas_patch_notes.json), top-left of the node."""
        c = self.c
        c.delete('patch')
        if self.scale < 0.05:
            return
        size = max(7, min(11, int(8 * self.scale / 0.14)))
        for k, txt in (patch_notes().get('nodes') or {}).items():
            n = self.t.nodes.get(k)
            if n is None:
                continue
            x, y = self.to_screen(n.x, n.y)
            r = node_r(n.kind) * 1.1 * self.scale + 3
            bx, by = x - r * 0.71 - size * 1.4, y - r * 0.71 - size
            t = c.create_text(bx, by, text='new', fill='#1b1b1b', font=(FONT[0], size, 'bold'), tags=('patch',))
            bb = c.bbox(t)
            rect = c.create_rectangle(bb[0] - 3, bb[1] - 1, bb[2] + 3, bb[3] + 1, fill=C_PATCH, outline='',
                                      tags=('patch',))
            c.tag_raise(t, rect)
        c.tag_raise('patch')

    def order_of(self, k):
        n = self.t.nodes[k]
        same = [x for x in self.order if self.t.nodes[x].tree == n.tree]
        return same.index(k) + 1 if k in same else None

    def show_order(self):
        self.out.clear()
        if not self.order:
            self.out.line('아직 찍은 노드가 없어요. 노드를 누르면 길까지 같이 찍히고, 누른 순서가 찍는 순서가 돼요.', 'dim')
            return
        for tree in self.t.trees():
            ks = [k for k in self.order if self.t.nodes[k].tree == tree]
            if not ks:
                continue
            self.out.line(f'{self.t.name_of(tree)} ({len(ks)}점)', 'bold')
            for i, k in enumerate(ks, 1):
                n = self.t.nodes[k]
                mark = {'keystone': ' ◆', 'notable': ' ◇'}.get(n.kind, '')
                self.out.line(f'  {i}. {n.name}{mark}', *(('gold',) if mark else ()))

    def node_card(self, k):
        n = self.t.nodes[k]
        title = n.name + (f'  ({n.name_en})' if n.name_en and n.name_en != n.name else '')
        st = {'on': '찍음', 'path': '바로 찍을 수 있음', 'off': '아직 못 찍음'}[self._state(k)]
        if n.tree == 'unique_maps':
            st = '지도에 들어가면 자동'
        kind = f'{self.t.name_of(n.tree)} · {KIND_KO.get(n.kind, n.kind)} · {st}'
        no = self.order_of(k) if k in self.plan else None
        if no:
            kind += f' · 찍는 순서 {no}번째'
        lines = list(n.stats)
        for i, ch in enumerate(n.choices, 1):
            lines.append(f'  선택 {i}: ' + ' / '.join(ch.get('kr') or ch.get('en') or []))
        if n.unlock:
            lines.append(f'잠금: {n.unlock}')
        if n.area_level:
            lines.append(f'지역 레벨 {n.area_level} 이상에서만 효과')
        pn = patch_notes()
        if k in (pn.get('nodes') or {}):
            lines.append(f'{pn["version"]} 변경: {pn["nodes"][k]}')
            lines.append(f'(위 효과 글은 {pn.get("data_version", "이전")} 자료예요)')
        return title, kind, '\n'.join(lines) or '(효과 없음)'

    def show_info(self, k):
        title, kind, body = self.node_card(k)
        self.out.clear()
        self.out.line(title, 'big', 'gold')
        self.out.line(kind, 'dim')
        for ln in body.splitlines():
            self.out.line(ln)

    def search(self):
        q = self.q.get().strip().casefold()
        if not q:
            return
        hits = [k for k, n in self.t.nodes.items()
                if q in n.name.casefold() or q in n.name_en.casefold() or any(q in s.casefold() for s in n.stats)]
        if not hits:                       # close spellings of a node name (typos)
            import difflib
            names = {}
            for k, n in self.t.nodes.items():
                for nm in (n.name.casefold(), n.name_en.casefold()):
                    if nm:
                        names.setdefault(nm, []).append(k)
            hits = [k for nm in difflib.get_close_matches(q, list(names), n=5, cutoff=0.7) for k in names[nm]]
        if not hits:
            self.hover_var.set(f'"{self.q.get().strip()}" 노드를 못 찾았어요.')
            return
        i = next_hit(self, q, hits)
        k = hits[i]
        n = self.t.nodes[k]
        more = f' ({i + 1}/{len(hits)}, 엔터 = 다음)' if len(hits) > 1 else ''
        self.hover_var.set(f'찾음: {self.t.name_of(n.tree)} · {n.name}{more}')
        if self.scale < 0.25:
            self.zoom(0.3 / self.scale, 0, 0)
        sx, sy = self.to_screen(n.x, n.y)
        self.c.move('all', self.c.winfo_width() / 2 - sx, self.c.winfo_height() / 2 - sy)
        it = self.items[k]
        self.c.itemconfigure(it, state='normal', outline='#ffffff', width=6)
        self.c.tag_raise(it)
        self.win.after(1500, self.recolor)

    def _rec(self):
        i = self.rec_box.current()
        return self.rec_list[i] if 0 <= i < len(self.rec_list) else None

    def show_rec(self):
        p = self._rec()
        self.out.clear()
        if not p:
            self.out.line('위 목록에서 추천 트리를 고르세요.', 'dim')
            return
        self.out.line(p['title'], 'big', 'gold')
        if p.get('purpose'):
            self.out.line(p['purpose'], 'dim')
        self.out.line('주요 노드 (번호 = 트리 위 찍는 순서, 여러 커뮤니티 의견 종합, 1.0.1 기준)', 'bold')
        stage = None
        for i, st in enumerate(p['steps'], 1):
            n = self.t.nodes.get(st['skill'])
            if not n:
                continue
            if st.get('stage') and st['stage'] != stage:
                stage = st['stage']
                self.out.line(stage, 'dim')
            no = st.get('points') or i            # = the number drawn on the tree once loaded
            self.out.line(f'  {no}. {n.name}', 'gold' if n.kind != 'small' else None)
            if st.get('choice'):
                self.out.line(f"     선택: {st['choice']}")
            if st.get('note'):
                self.out.line(f"     {st['note']}", 'dim')
        if p.get('then'):
            self.out.line(p['then'], 'dim')
        pn = patch_notes()
        changed = [self.t.nodes[st['skill']].name for st in p['steps']
                   if st['skill'] in (pn.get('nodes') or {}) and st['skill'] in self.t.nodes]
        if pn.get('general'):
            self.out.line(f'{pn["version"]}: {pn["general"]}', 'warn')
        if changed:
            self.out.line(f'이 추천에서 {pn["version"]}에 바뀐 노드: {", ".join(changed)} (노드를 눌러 내용 확인)', 'warn')
        for cs in R.choice_sets(p['tree']):
            self.out.line(cs['title'], 'bold')
            if cs.get('purpose'):
                self.out.line(cs['purpose'], 'dim')
            for pk in cs['picks']:
                n = self.t.nodes.get(pk['skill'])
                if n:
                    self.out.line(f"  {n.name}: {pk['choice']}")
                    if pk.get('why'):
                        self.out.line(f"     {pk['why']}", 'dim')

    def load_rec(self):
        p = self._rec()
        if not p:
            self.show_rec()
            return
        name = self.t.name_of(p['tree'])
        new_order = R.apply(self.t, self.order, p)
        add = [k for k in new_order if k not in self.plan]
        drop = [k for k in self.order if k not in set(new_order)]
        mx = self.t.points.get(p['tree'])
        need = sum(1 for k in new_order if self.t.nodes[k].tree == p['tree'] and k not in self.t.starts)
        msg = (f'{name} 트리를 추천 순서로 바꾸면:\n· 새로 찍는 노드 {len(add)}개\n· 빠지는 노드 {len(drop)}개\n'
               f'· 이 트리에 필요한 포인트 {need}' + (f' / 최대 {mx}' if mx else '') +
               '\n\n다른 트리와 경로 기록은 그대로예요. 바꿀까요?')
        if not messagebox.askyesno('추천 트리 미리보기', msg, parent=self.win):
            return
        self.focus_tree = p['tree']
        self.order = new_order
        self.plan = set(self.order)
        A.save_plan(self.order, self.league)
        self.recolor()
        self._touched = True
        self._fit([k for k, n in self.t.nodes.items() if n.tree == p['tree']])
        self.show_rec()
        mx = self.t.points.get(p['tree'])
        self.out.line(f'→ {name}: 추천 계획 {len(p["order"]) - 1}' + (f'/{mx}' if mx else '') +
                      '점을 앱 계획에 넣었어요 (번호 = 찍는 순서). 게임에 실제로 찍은 것과는 별개예요.', 'good')

    def clear(self):
        if self.order and not messagebox.askyesno('계획 지우기', '이 리그의 아틀라스 계획을 전부 지울까요?',
                                                  parent=self.win):
            return
        self.plan = set()
        self.order = []
        A.save_plan(self.order, self.league)
        self.recolor()

    def alive(self):
        try:
            return bool(self.win.winfo_exists())
        except tk.TclError:
            return False

    def close(self):
        try:
            self.win.destroy()
        except tk.TclError:
            pass
