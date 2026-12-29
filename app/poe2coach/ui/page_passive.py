"""패시브 길 탭: 목표 노드(한글 검색) -> 다음에 찍을 노드 순서, 게임 위 화살표, 게임 빌드 플래너 내보내기."""
from __future__ import annotations

import time

import tkinter as tk
from tkinter import ttk, messagebox

from ..build import planner
from .. import paths, my_tree_store
from ..passive import planner as tplan
from ..win import overlay as ov
from .common import px, TextBox, button, run_bg, fmt, signed_pct, FONT_B


def stat_text(s):
    """'+5 to any [Attributes|Attribute]' -> Korean when known, markup removed otherwise."""
    import re
    from ..craft import moddb
    plain = re.sub(r'\[(?:[^|\]]*\|)?([^\]]*)\]', r'\1', s)
    return moddb.ko_line(plain)


def press_note(state):
    """note(kind=None, **facts) into THIS F6 press's record (taken now, on the Tk thread): what the tree read
    found or why it stopped, kept beside the picture in captures\\passive (never in log.txt)."""
    rec = getattr(getattr(state, 'app', None), '_rec', None)

    def note(kind=None, **facts):
        if rec is None:
            return
        try:
            if kind:
                rec.set_kind(kind)
            old = dict(rec.data.get('tree_read') or {})
            old.update(facts)
            rec.add(tree_read=old)
        except Exception:                          # a record must never break F6
            pass
    return note


class PassivePage(ttk.Frame):
    title = '패시브 길'
    tab = '패시브 트리'
    icon = 'passive'

    def __init__(self, parent, state):
        super().__init__(parent, padding=10)
        self.state = state
        self.goals = list(state.settings.passive_goal)
        self.steps = []
        self.overlay = None
        # the tree itself first (like the website tree viewers), the route/game tools on the second sub-tab
        self.sub = ttk.Notebook(self, style='Sub.TNotebook')
        self.sub.pack(fill='both', expand=True)
        self.tree_tab = ttk.Frame(self.sub)
        g = ttk.Frame(self.sub, padding=(0, 6, 0, 0))
        self.sub.add(self.tree_tab, text='🌳 패시브 트리')
        self.sub.add(g, text='길 안내 · 게임 위 화살표')
        self.tree_hint = ttk.Label(self.tree_tab, text='빌드 탭에서 빌드를 불러오면 여기에 패시브 트리가 그림으로 떠요.',
                                   wraplength=px(900))
        self.tree_hint.pack(anchor='w', padx=8, pady=8)
        self.sub.bind('<<NotebookTabChanged>>', lambda _e: self._tree_tab_shown())
        ttk.Label(g, text='가고 싶은 특출/핵심 노드를 한글이나 영어로 찾아 목표에 넣으면, 지금 빌드에서 이어지는 '
                             '다음 노드 순서를 알려 주고 게임 화면 위에 화살표로 보여 줘요.', wraplength=px(900)).pack(anchor='w')
        r = ttk.Frame(g)
        r.pack(fill='x', pady=4)
        ttk.Label(r, text='노드 검색:').pack(side='left')
        self.q = tk.StringVar()
        e = ttk.Entry(r, textvariable=self.q, width=26)
        e.pack(side='left', padx=4)
        e.bind('<Return>', lambda _e: self.search())
        button(r, '찾기', self.search).pack(side='left')
        button(r, '🌳 트리 그림으로 보기', self.open_tree_view).pack(side='left', padx=(14, 0))
        ttk.Label(r, text='한 번에 보여줄 개수').pack(side='left', padx=(14, 2))
        self.n = tk.IntVar(value=state.settings.route_points)
        ttk.Spinbox(r, from_=1, to=30, width=4, textvariable=self.n).pack(side='left')
        body = ttk.Frame(g)
        body.pack(fill='both', expand=True)
        lf = ttk.Frame(body)
        lf.pack(side='left', fill='y')
        ttk.Label(lf, text='검색 결과 (두 번 클릭 = 목표에 추가)', font=FONT_B).pack(anchor='w')
        self.found = tk.Listbox(lf, width=36, height=10)
        self.found.pack(fill='x')
        self.found.bind('<Double-1>', lambda _e: self.add_goal())
        ttk.Label(lf, text='목표 (두 번 클릭 = 빼기)', font=FONT_B).pack(anchor='w', pady=(8, 0))
        self.goal_lb = tk.Listbox(lf, width=36, height=8)
        self.goal_lb.pack(fill='x')
        self.goal_lb.bind('<Double-1>', lambda _e: self.remove_goal())
        button(lf, '길 계산', self.route).pack(fill='x', pady=(8, 2))
        button(lf, '가이드 다음 단계까지 길', self.to_next_stage).pack(fill='x', pady=2)
        button(lf, '목표 노드 효과 비교(PoB2)', self.value).pack(fill='x', pady=2)
        reading = bool(getattr(state.settings, 'passive_read', True))
        if reading:                        # arrows are lined up by F6 node reads: only with tree reading on
            button(lf, '게임 위에 화살표 표시', self.show_overlay).pack(fill='x', pady=2)
        button(lf, '화면에서 직접 맞추기(예전 방식)', self.calibrate_by_clicks).pack(fill='x', pady=2)
        button(lf, '게임 빌드 플래너로 내보내기', self.export).pack(fill='x', pady=2)
        button(lf, '게임 위 표시 테스트 (A·B·C)', self.display_test).pack(fill='x', pady=2)
        if reading:                        # settings.passive_read
            ttk.Label(lf, text='내 트리 화면에서 읽기', font=FONT_B).pack(anchor='w', pady=(10, 0))
            button(lf, '게임 트리 읽기 시작', self.read_tree_from_screen).pack(fill='x', pady=2)
            button(lf, '읽은 트리 정리 (추정)', self.tidy_read_tree).pack(fill='x', pady=2)
            button(lf, '읽은 트리를 내 빌드에 적용', self.apply_read_tree).pack(fill='x', pady=2)
            button(lf, '읽은 것 지우기', self.clear_read_tree).pack(fill='x', pady=2)
        self.saved_var = tk.StringVar(value='')
        ttk.Label(lf, textvariable=self.saved_var, wraplength=px(260), foreground='#8a8a8a').pack(anchor='w', pady=(4, 0))
        self.read_nodes = set()
        self.read_fit = None
        self.reader = None
        self.out = TextBox(body, height=26)
        self.out.pack(side='left', fill='both', expand=True, padx=(8, 0))
        self.found_nodes = []
        self.marks = []
        self.marking = False
        self.tree_view = None
        self.plan_goal = None                      # set by the in-app tree: arrows go towards this planned tree
        self._saved_cls = None
        self.after(300, self.fill_goals)
        self.after(400, self.load_saved)
        state.on_build(self.load_saved)
        state.on_build(self._build_switched)
        self.tree_tab.bind('<Map>', lambda _e: self.after(30, self._tree_tab_shown))   # drawn when first seen
        self.after(5000, self._prewarm_when_idle)

    # ------------------------------------------------------------ my real tree, kept across restarts
    def cls(self):
        b = self.state.build
        return b.class_name if b and b.class_name else None

    def tree_key(self):
        """Where my real tree is saved: per saved build profile (+ class), so two characters of the same class
        with different builds never share (and mix) one saved tree."""
        cls = self.cls()
        if not cls:
            return None
        from .. import builds_store
        cur = builds_store.current()
        return f'{cur["id"]}:{cls}' if cur else cls

    def pin_key(self):
        """Fix where this alignment's reads get saved (the build in use when it started)."""
        self._read_key = self.tree_key()

    def _end_read_session(self):
        """Close the arrows / tree reader that were lined up for the previous build."""
        for ov_ in (self.overlay, self.reader):
            if ov_ is not None:
                try:
                    ov_.close()
                except Exception:
                    pass
        app = self.state.app
        if app is not None and getattr(app, 'active_overlay', None) in (self.overlay, self.reader):
            app.active_overlay = None
        self.overlay = self.reader = None
        self.marking = False
        self.marks = []
        self.plan_goal = None
        self._read_key = None
        self.read_fit = None
        self._read_token = getattr(self, '_read_token', 0) + 1     # reads still running for the old build: dropped

    def _pinned_ok(self):
        """The build changed since the alignment started: don't save that read into the other build's tree."""
        if getattr(self, '_read_key', None) in (None, self.tree_key()):
            return True
        self.state.status('맞추기를 시작한 뒤 빌드가 바뀌어서 이번 읽기는 저장하지 않았어요. 화살표를 다시 맞춰 주세요.')
        return False

    def load_saved(self):
        """The real tree read earlier (F6) for this build profile, from disk."""
        key = self.tree_key()
        if key != self._saved_cls:
            if self._saved_cls is not None:
                self._end_read_session()           # build switched: the old alignment's reads must not leak over
            self._saved_cls = key
            self.read_nodes = my_tree_store.load(key) if key else set()
            self._tidy = None
        self._saved_label()

    def _saved_label(self):
        cls = self.cls()
        if not cls:
            self.saved_var.set('')
            return
        inf = my_tree_store.info(self.tree_key())
        if inf['nodes']:
            import time as _t
            when = _t.strftime('%m/%d %H:%M', _t.localtime(inf['updated'])) if inf.get('updated') else ''
            self.saved_var.set(f'저장된 내 트리: 노드 {inf["nodes"]}개 ({when}, F6 읽기 {inf["reads"]}번'
                               + (', 직접 고침' if inf.get('edited') else '') + ')\n길 안내는 이 트리에서 시작해요.')
        else:
            self.saved_var.set('저장된 내 트리 없음: 화살표를 맞추면 F6 때마다 읽어서 저장해요.')

    def have(self):
        """(allocated nodes to route from, where they came from)"""
        b = self.state.build
        if self.read_nodes:
            return sorted(self.read_nodes, key=int), f'게임에서 읽은 내 트리 ({len(self.read_nodes)}개)'
        return list(b.nodes + b.weapon_nodes), '빌드(가이드) 트리'

    def open_tree_view(self):
        """Show the tree sub-tab (the tree is drawn there, inside the app)."""
        self.sub.select(self.tree_tab)
        self._tree_tab_shown(ask=True)

    def _prewarm_when_idle(self, tries=0):
        if self.state.build is None and tries < 12:      # the saved build is still being read: wait a bit
            self.after(2500, lambda: self._prewarm_when_idle(tries + 1))
            return
        self.after_idle(self.prewarm_tree)

    def prewarm_tree(self):
        """Draw the tree in its (hidden) tab a few seconds after start, so opening it shows it at once, where
        it was left (user 2026-12-21)."""
        if self.tree_view is not None and self.tree_view.alive() and getattr(self.tree_view, 'cls', None) == self.cls():
            return
        if not self.state.build:
            return
        t = self._quiet_tree()
        if not t:
            return
        if self.tree_view is not None:
            self.tree_view.close()
        from .tree_view import TreeWindow
        self.tree_hint.pack_forget()
        try:
            self.tree_view = TreeWindow(self, self.state, t, parent=self.tree_tab)
        except Exception as exc:                   # noqa: BLE001 - it is drawn again when the tab opens
            self.tree_view = None
            print(f'[app] passive tree not pre-drawn: {str(exc)[:80]}', flush=True)

    def _tree_tab_shown(self, ask=False):
        if self.sub.select() != str(self.tree_tab) or not (ask or self.tree_tab.winfo_ismapped()):
            return
        if self.tree_view is not None and self.tree_view.alive():
            if getattr(self.tree_view, 'cls', None) == self.cls():
                return
            self.tree_view.close()                  # another class: draw again
            self.tree_view = None
        if not self.state.build:
            if ask:
                self._need()
            return
        t = self._need() if ask else self._quiet_tree()
        if not t:
            return
        from .tree_view import TreeWindow
        self.tree_hint.pack_forget()
        self.tree_view = TreeWindow(self, self.state, t, parent=self.tree_tab)

    def redraw_tree(self):
        """Draw the tree again (after the drawing mode changed)."""
        if self.tree_view is not None:
            self.tree_view.close()
            self.tree_view = None
        self._tree_tab_shown(ask=True)

    def _quiet_tree(self):
        try:
            return self.state.get_tree()
        except Exception:
            return None

    def _build_switched(self):
        """Another build: the drawn tree belongs to the old one."""
        if self.tree_view is not None and self.tree_view.alive():
            self.tree_view.close()
        self.tree_view = None
        if not self.state.build:
            self.tree_hint.pack(anchor='w', padx=8, pady=8)
        self.after(50, self._tree_tab_shown)
        self.after(1500, lambda: self.tree_view is None and self.prewarm_tree())

    def tree(self):
        try:
            return self.state.get_tree()
        except Exception as exc:
            messagebox.showwarning('패시브 트리', f'공식 1.0 패시브 트리 데이터를 불러오지 못했어요: {exc}', parent=self)
            return None

    def search(self):
        t = self.tree()
        if not t:
            return
        self.found_nodes = t.find(self.q.get())
        self.found.delete(0, 'end')
        for n in self.found_nodes:
            kind = '핵심' if n.keystone else ('특출' if n.notable else '일반')
            self.found.insert('end', f'[{kind}] {n.label}' + (f' ({n.name})' if n.ko and n.name != n.ko else ''))

    def add_goal(self):
        i = self.found.curselection()
        if i:
            n = self.found_nodes[i[0]]
            if n.key not in self.goals:
                self.goals.append(n.key)
            self.save()
            self.fill_goals()

    def remove_goal(self):
        i = self.goal_lb.curselection()
        if i:
            del self.goals[i[0]]
            self.save()
            self.fill_goals()

    def fill_goals(self):
        self.goal_lb.delete(0, 'end')
        if not self.goals:
            return
        t = self.tree()
        for k in self.goals:
            self.goal_lb.insert('end', t.nodes[k].label if t and k in t.nodes else k)

    def save(self):
        self.state.settings.passive_goal = list(self.goals)
        self.state.settings.route_points = int(self.n.get())
        self.state.settings.save()

    def _need(self):
        if not self.state.build:
            messagebox.showinfo('패시브 길', '먼저 빌드 탭에서 빌드를 불러오세요 (지금 찍은 노드를 알아야 해요).', parent=self)
            return None
        return self.tree()

    def route(self):
        self.plan_goal = None
        t = self._need()
        if not t or not self.goals:
            return
        b = self.state.build
        alloc, src = self.have()
        full = []
        have = list(alloc)
        unreach = []
        for g in self.goals:
            try:
                p = t.path_to(b.class_name, have, g)
            except ValueError as exc:
                messagebox.showwarning('패시브 길', str(exc), parent=self)
                return
            if p is None:
                unreach.append(g)
                continue
            for k in p:
                if k not in full:
                    full.append(k)
            have += p
        self.steps = full[:int(self.n.get())]
        self.save()
        o = self.out
        o.clear()
        o.line(f'목표까지 새로 찍을 노드 {len(full)}개 (패시브 포인트 {len(full)}점)', 'big', 'gold')
        o.line(f'기준: {src}', 'dim')
        o.line(f'다음 {len(self.steps)}개:', 'bold')
        for i, k in enumerate(self.steps, 1):
            n = t.nodes[k]
            kind = '핵심' if n.keystone else ('특출' if n.notable else '')
            o.line(f'  {i}. {n.label} {("[" + kind + "]") if kind else ""}', 'gold' if kind else ())
            for s in n.stats[:3]:
                o.line(f'       {stat_text(s)}', 'dim')
        for g in unreach:
            o.line(f'  ! {t.nodes[g].label if g in t.nodes else g}: 지금 트리에서 이어지는 길이 없어요.', 'warn')
        o.line()
        o.line('게임에서 패시브 트리를 열고 "게임 위에 화살표 표시"를 누르면 이 순서가 화면에 나와요.', 'dim')

    def to_next_stage(self):
        """Goal = the next stage of the loaded guide build: which new nodes to take, in a connected order."""
        t = self._need()
        if not t:
            return
        self.plan_goal = None
        nxt = self.state.app.pages['빌드'].next_stage_nodes()
        if not nxt:
            messagebox.showinfo('패시브 길', '빌드 탭에서 단계가 있는 가이드 빌드를 불러오고, 마지막이 아닌 단계를 고르세요.',
                                parent=self)
            return
        title, goal = nxt
        b = self.state.build
        plan = t.plan_towards(b.class_name, self.have()[0], [g for g in goal if g in t.normal],
                              points=int(self.n.get()))
        self.steps = plan['steps']
        o = self.out
        o.clear()
        o.line(f'다음 단계 "{title}"까지 새로 찍을 노드 {plan["remaining"]}개', 'big', 'gold')
        o.line(f'먼저 찍을 {len(self.steps)}개 (이어지는 순서):', 'bold')
        for i, k in enumerate(self.steps, 1):
            n = t.nodes[k]
            kind = '핵심' if n.keystone else ('특출' if n.notable else '')
            o.line(f'  {i}. {n.label} {("[" + kind + "]") if kind else ""}', 'gold' if kind else ())
            for s in n.stats[:2]:
                o.line(f'       {stat_text(s)}', 'dim')
        if plan['unreachable']:
            o.line(f'  (지금 트리에서 바로 이어지지 않는 노드 {len(plan["unreachable"])}개는 뒤에 찍어요)', 'dim')
        removed = [k for k in b.nodes if k not in set(goal)]
        if removed:
            o.line(f'  ※ 다음 단계에서는 지금 노드 {len(removed)}개를 빼요 (환불 포인트 필요).', 'warn')
        o.line()
        o.line('"게임 위에 화살표 표시"를 누르면 이 순서가 게임 화면에 나와요.', 'dim')

    def value(self):
        """How much each goal notable adds (path included), by PoB2."""
        t = self._need()
        if not t or not self.goals or not self.state.build_xml:
            return
        from ..build import pob_code
        b = self.state.build
        xml = self.state.build_xml
        variants, names = [], []
        for g in self.goals[:12]:
            p = t.path_to(b.class_name, self.have()[0], g) or []
            variants.append(pob_code.with_nodes(xml, p))
            names.append((t.nodes[g].label if g in t.nodes else g, len(p)))
        eng = self.state.engine()

        def done(res):
            base = res[0].get('stats') or {}
            o = self.out
            o.line()
            o.line('목표 노드 효과 (가는 길 포함, PoB2 계산)', 'bold')
            for (name, cost), r in zip(names, res[1:]):
                if r.get('error'):
                    o.line(f'  {name}: 계산 실패', 'dim')
                    continue
                s = r['stats']
                d = (s.get('CombinedDPS', 0) / base['CombinedDPS'] - 1) * 100 if base.get('CombinedDPS') else None
                e = (s.get('TotalEHP', 0) / base['TotalEHP'] - 1) * 100 if base.get('TotalEHP') else None
                o.line(f'  {name} ({cost}점): DPS {signed_pct(d)} · EHP {signed_pct(e)}'
                       + (f' · 점당 DPS {d / cost:+.2f}%' if d is not None and cost else ''))
        run_bg(self, lambda: eng.evaluate([xml] + variants), done, state=self.state, busy='PoB2로 노드 효과 계산 중...')

    def show_overlay(self, quiet=False):
        t = self._need()
        if not t:
            return
        if not self.steps and self.goals:
            self.route()
        b = self.state.build
        try:
            scene = ov.passive_scene(t, b.class_name, b.nodes + b.weapon_nodes, self.steps, self.goals)
        except ValueError as exc:
            messagebox.showwarning('게임 위 표시', str(exc), parent=self)
            return
        if self.overlay:
            self.overlay.close()
        self.pin_key()
        self.overlay = ov.RouteOverlay(self.winfo_toplevel(), scene, self.state.settings.overlay_seconds,
                                       on_error=lambda m: messagebox.showwarning('게임 위 표시', m, parent=self),
                                       rebuild=self.scene_for_taken, tree=t, class_name=b.class_name, follow=True)
        if self.read_nodes:                        # start from my saved real tree, not the guide
            try:
                self.overlay.taken = set(self.read_nodes)
                self.overlay.scene = self.scene_for_taken(self.read_nodes) or self.overlay.scene
            except ValueError:
                pass
        self.state.app.active_overlay = self.overlay
        self.start_marking(quiet=quiet)

    def calibrate_by_clicks(self):
        """The older way: click 2 points on a dimmed screen, then fine tune."""
        if not self.overlay:
            self.show_overlay()
        if not self.overlay:
            return
        self.marking = False
        try:
            self.overlay.calibrate()
        except RuntimeError as exc:
            messagebox.showinfo('게임 위 표시', str(exc), parent=self)

    # ------------------------------------------------------------ marking 3 nodes (hover + hotkey, name by OCR)
    def _hk(self, name):
        from .common import hotkey_for
        if name == 'realign':
            return hotkey_for(self.state.settings, 'smart', 'realign') or '(설정에서 "읽기" 키 지정)'
        return hotkey_for(self.state.settings, name)

    def _card(self, rows, seconds=60):
        card = self.state.app.card if self.state.app else None
        if card is None:
            return
        sw, sh = self.winfo_screenwidth(), self.winfo_screenheight()
        card.show((sw // 4, sh // 5, 0, 0, sw, sh, 0), rows, seconds, sticky=True)

    def start_marking(self, quiet=False, why=None):
        self.marks = []
        self.marking = True
        key = self._hk('realign')
        if not quiet:
            rows = [('패시브 화살표 맞추기', 'title')]
            if why:
                rows.append((why, 'warn'))
            rows += [(f'게임 트리에서 직업 초상화 근처 노드 3개에 하나씩 마우스를 올리고 {key} 키를 눌러요.', 'body'),
                     ('누를 때마다 화면을 한 번만 읽어서 설명창의 노드 이름을 알아내요. 이름이 서로 다른 노드면 더 정확해요.', 'dim'),
                     ('0/3', 'gold')]
            self._card(rows, 90)
        self.out.line()
        self.out.line(f'게임 트리에서 노드 3개에 마우스를 올리고 {key} 키를 하나씩 눌러 주세요 (초상화 근처 추천).', 'gold')
        self.out.line('잘 안 되면 "화면에서 직접 맞추기(예전 방식)"를 써도 돼요.', 'dim')

    def mark_point(self):
        """Hotkey while marking: the app's screen key does the one screenshot + OCR, then add_mark()."""
        if self.state.app:
            self.state.app.smart_read()

    def add_mark(self, ctx, text, shot, cands=None):
        self._marked(ctx, text, shot, cands)

    def _marked(self, ctx, text, shot, cands=None):
        from ..passive import triangulate as tri, snap
        t = self.tree()
        if not t or not self.marking:
            return
        x, y = ctx[0], ctx[1]
        if shot:
            x, y = tri.snap_click(x, y, snap.rgb_reader(*shot), shot[0], shot[1])
        if cands is None:
            cands = tri.nodes_from_ocr(t, text)
        self.marks.append(((x, y), cands))
        name = cands[0].label if cands else '(이름 못 읽음: 위치로 찾을게요)'
        k = len(self.marks)
        if k < 3:
            self._card([(f'노드 {k}/3: {name}', 'title'),
                        (f'다음 노드에 마우스를 올리고 {self._hk("realign")}', 'body')], 90)
            return
        self.marking = False
        b = self.state.build
        try:
            fit_, res, chosen = tri.solve_marks(t, self.marks[:3])
        except ValueError as exc:
            self._card([('다시 해 주세요', 'warn'), (str(exc), 'body'),
                        (f'처음부터: 노드 3개에 마우스 올리고 {self._hk("realign")}', 'dim')], 15)
            self.start_marking_silent()
            return
        self._card([(f'맞췄어요 ✔ (오차 {res:.0f}px)', 'title'),
                    ('노드: ' + ', '.join(n.label for n in chosen), 'gold'),
                    (f'트리를 옮기거나 확대하면 {self._hk("realign")} 한 번 = 다시 맞추기', 'body')], 6)
        if not self.overlay:
            return
        self.overlay.fit = fit_
        self.overlay.class_name = b.class_name if b else self.overlay.class_name
        self.overlay._read_capture(shot)            # same screenshot as this press: no second read

    def start_marking_silent(self):
        self.marks = []
        self.marking = True

    def scene_for_taken(self, taken, visible=None):
        """The arrows again, from what is REALLY taken in game (read off the screen): nodes the guide/build does not
        have are marked red, and the next steps lead to the missing guide nodes (or to the goals)."""
        t = self.tree()
        b = self.state.build
        if not t or not b:
            return None
        if visible is not None:                    # a fresh F6 read: merge into the saved tree and keep it
            if not self._pinned_ok():
                return None                        # other build now: change nothing (disk, memory, arrows)
            self._saved_cls = self.tree_key()
            taken = my_tree_store.add_read(self._saved_cls, taken, visible)
        taken = set(taken)
        self.read_nodes = set(taken)
        if self.overlay is not None:
            self.overlay.taken = set(taken)
        self._saved_label()
        if self.tree_view is not None and self.tree_view.alive():
            self.tree_view.real_changed()
        guide = set(b.nodes + b.weapon_nodes) & set(t.nodes)
        start = t.start_of(b.class_name)
        extras = sorted(k for k in taken - guide if k != start and k in t.nodes)
        n = int(self.n.get())
        if self.plan_goal:
            steps = t.plan_towards(b.class_name, list(taken), sorted(set(self.plan_goal) - taken), points=n)['steps']
        elif self.goals:
            steps, have = [], list(taken)
            for g in self.goals:
                p = t.path_to(b.class_name, have, g) or []
                for k in p:
                    if k not in steps:
                        steps.append(k)
                have += p
            steps = steps[:n]
        else:
            steps = t.plan_towards(b.class_name, list(taken), [k for k in guide if k in t.normal], points=n)['steps']
        self.steps = steps
        missing = [k for k in guide if k not in taken and k in t.normal and k != start]
        o = self.out
        o.clear()
        o.line(f'게임 화면에서 읽은 내 트리: 노드 {len(taken)}개 (저장됨: 껐다 켜도 남아요)', 'big', 'gold')
        if extras:
            o.line(f'가이드(지금 빌드 단계)와 다른 노드 {len(extras)}개 (설정에서 켜면 게임 위에 회색 X "가이드와 다름"). '
                   '잘못 찍었다는 뜻은 아니에요 (내 선택일 수도 있어요):', 'warn')
            for k in extras:
                nd = t.nodes[k]
                o.line(f'  ✕ {nd.label}' + (' [특출]' if nd.notable else ''), 'warn')
            o.line('  (가이드대로 바꾸려면 환불이 필요해요. 골드 비용은 게임 안에서 확인해 주세요)', 'dim')
        else:
            o.line('가이드와 다른 노드는 없어요 👍', 'good')
        o.line(f'가이드에서 아직 안 찍은 노드 {len(missing)}개 · 다음 {len(steps)}개를 화살표로 보여줘요:', 'bold')
        for i, k in enumerate(steps, 1):
            nd = t.nodes[k]
            o.line(f'  {i}. {nd.label}' + (' [특출]' if nd.notable else ''), 'gold' if nd.notable else ())
        return ov.passive_scene(t, b.class_name, list(taken), steps, self.goals, extras=extras)

    # ------------------------------------------------------------ read my tree from the game screen
    def _read_class(self):
        if self.state.build and self.state.build.class_name:
            return self.state.build.class_name
        messagebox.showinfo('내 트리 읽기', '먼저 빌드 탭에서 내 직업의 빌드를 불러와 주세요 (직업 시작점을 알아야 해요).',
                            parent=self)
        return None

    def read_tree_from_screen(self):
        """Hotkey / button: line up with the open game tree (2 clicks or last alignment), then read the gold path."""
        t = self.tree()
        cls = self._read_class() if t else None
        if not cls:
            return
        known = set(self.read_nodes) or set(self.state.build.nodes) & set(t.nodes)
        try:
            scene = ov.read_scene(t, cls, known)
        except ValueError as exc:
            messagebox.showwarning('내 트리 읽기', str(exc), parent=self)
            return
        self.pin_key()
        prev = self.reader.fit if self.reader else self.read_fit
        if self.reader:
            self.reader.close()
        self.reader = ov.RouteOverlay(self.winfo_toplevel(), scene, 8,
                                      on_confirm=lambda f, shot: self._read_done(cls, f, shot),
                                      on_error=lambda m: messagebox.showwarning('내 트리 읽기', m, parent=self),
                                      tree=t, class_name=cls, follow=False)
        self.reader.fit = prev
        self.reader.on_wait = self._reader_wait
        try:
            self.reader.calibrate(reuse=prev is not None)
        except RuntimeError as exc:
            messagebox.showinfo('내 트리 읽기', str(exc), parent=self)

    def read_fixed(self, shot, on_fail, min_nodes=8, still=None):
        """F6 on the open game tree with nothing lined up: find the tree at the fixed zoom on THIS picture (no
        new capture) and read the taken nodes. on_fail() when the tree can't be found (then ask for marks).
        still() False = a newer F6 press came meanwhile: nothing is saved or shown."""
        from ..passive import snap
        note = press_note(self.state)
        t = self.tree()
        cls = self._read_class() if t else None
        if not cls:
            print(f'[read] F6 fixed zoom: not tried ({"no tree data" if t is None else "no build class"})', flush=True)
            note(tried=False, why='no_tree_data' if t is None else 'no_build_class')
            return
        self.pin_key()
        before = len(self.read_nodes)
        key0 = self.tree_key()
        self._read_token = token = getattr(self, '_read_token', 0) + 1

        def current():
            # review c78d6e3: a slow read for build A must not land in B's tree after a switch (A->B->A included)
            return getattr(self, '_read_token', 0) == token and self.tree_key() == key0 \
                and getattr(self, '_saved_cls', key0) == key0 and (still is None or still())

        t0 = time.perf_counter()

        def work():
            f = snap.locate_fixed(t, shot)
            if f is None:
                return None
            # no 'known' nodes: an old wrong read must not keep a wrong piece alive (home 2026-12-21: 93 then 80
            # nodes for the same tree). The same tree gives the same answer wherever it sits on screen.
            return snap.read_tree(t, cls, f, shot, known=())

        def done(res):
            if getattr(self, '_read_note', None) is note:
                self._read_note = None             # only the _read_finish call below may use it
            ms = round((time.perf_counter() - t0) * 1000)
            print(f'[read] F6 fixed zoom: {"found " + str(len(res[0])) + " nodes" if res else "tree not found"}'
                  f' · {ms} ms', flush=True)
            fit = res[1] if res else None
            facts = dict(tried=True, cls=cls, ms=ms, found=len(res[0]) if res else 0, min_nodes=min_nodes,
                         nodes=sorted(res[0]) if res else [],
                         fit=[round(getattr(fit, k), 5) for k in ('scale', 'dx', 'dy', 'error') if hasattr(fit, k)] if fit else None)
            if not current():
                print('[read] F6 fixed zoom: build or read changed meanwhile -> not saved', flush=True)
                note('passive' if res else None, saved=False, why='changed_meanwhile', **facts)
                return
            if not res or len(res[0]) < min_nodes:
                print(f'[read] F6 fixed zoom: not used ({"tree not found" if not res else "fewer than " + str(min_nodes) + " nodes"})',
                      flush=True)
                note('passive' if res else None, saved=False, why='not_found' if not res else 'too_few_nodes', **facts)
                on_fail()
                return
            note('passive', **facts)
            if self.marking:                       # found by the picture: "hover 3 nodes" is no longer needed
                self.marking = False
                self.marks = []
            self._read_note = note
            self._read_finish(cls, shot, res, before, whole=True)
        def fail(m):
            if getattr(self, '_read_note', None) is note:
                self._read_note = None
            print(f'[read] F6 fixed zoom failed: {str(m).splitlines()[0][:120] if str(m) else "?"}', flush=True)
            note(saved=False, why='error', error=str(m).splitlines()[0][:120] if str(m) else '?')
            if current():
                on_fail()
        run_bg(self, work, done, fail=fail, state=self.state,
               busy='게임 화면에서 트리 읽는 중... (몇 초)', alive=current)

    def _reader_wait(self):
        """Enter was pressed in the align screen: the read itself happens on the next F6 in the game."""
        from .common import hotkey_for
        key = hotkey_for(self.state.settings, 'smart', 'realign') or 'F6'
        self.state.status(f'게임 화면을 클릭해서 앞으로 가져온 뒤 {key}를 누르면 트리를 한 번 읽어요.')
        card = self.state.app.card if self.state.app else None
        if card is not None:
            sw, sh = self.winfo_screenwidth(), self.winfo_screenheight()
            card.show((sw * 3 // 4, sh // 3, 0, 0, sw, sh, 0),
                      [('트리 읽을 준비 됐어요', 'title'),
                       (f'게임 창을 앞에 두고 {key} 한 번 = 화면 한 장 읽기', 'body')], 10)

    def _read_done(self, cls, fit_, shot):
        from ..passive import snap
        t = self.tree()
        if not shot:
            messagebox.showwarning('내 트리 읽기', '화면을 읽지 못했어요.', parent=self)
            return
        known = set(self.read_nodes)
        key0 = self.tree_key()
        self._read_token = token = getattr(self, '_read_token', 0) + 1

        def current():                          # same rule as read_fixed (review c78d6e3)
            return getattr(self, '_read_token', 0) == token and self.tree_key() == key0 \
                and getattr(self, '_saved_cls', key0) == key0
        note = press_note(self.state)

        def done(res):
            print(f'[read] F6 lined-up read: found {len(res[0]) if res else 0} nodes', flush=True)
            note('passive', tried=True, how='lined_up', cls=cls, found=len(res[0]) if res else 0,
                 nodes=sorted(res[0]) if res else [])
            if not current():
                print('[read] F6 lined-up read: build or read changed meanwhile -> not saved', flush=True)
                note(saved=False, why='changed_meanwhile')
                return
            self._read_note = note
            self._read_finish(cls, shot, res, len(known))

        def fail(m):
            print(f'[read] F6 lined-up read failed: {str(m).splitlines()[0][:120] if str(m) else "?"}', flush=True)
            note('passive', saved=False, why='error', error=str(m).splitlines()[0][:120] if str(m) else '?')
            if current():
                messagebox.showwarning('내 트리 읽기', f'트리를 읽지 못했어요: {m}', parent=self)
        run_bg(self, lambda: snap.read_tree(t, cls, fit_, shot, known=known), done, fail=fail,
               state=self.state, busy='게임 화면에서 트리 읽는 중... (몇 초)')

    def _read_finish(self, cls, shot, res, before, whole=False):
        """whole=True (fixed-zoom read, class start on screen): the agreement check with older reads is skipped
        (it would trust old mistakes); the read replaces the saved nodes in the tree area of this picture."""
        from ..passive import snap
        t = self.tree()
        found, better = res
        self.read_fit = better
        if self.reader:
            self.reader.fit = better
        visible = snap.visible_nodes(t, better, shot[0], shot[1], box=snap.game_box(shot))
        # replace only what this read could judge: the class start must be on screen (so every taken piece hangs
        # off it, nothing is "the biggest piece" guessing), and nodes under the HUD bands are kept (review 0b66bc4)
        try:
            start = t.start_of(cls)
        except ValueError:
            start = None
        start_seen = bool(start in t.nodes and snap.inside_picture(t, better, shot[0], shot[1],
                                                                   box=snap.game_box(shot), keys=(start,)))
        whole = whole and start_seen
        if not start_seen:
            # without the start the read keeps only its biggest piece: a real small branch joined off screen can be
            # missing from it, so this read only ADDS nodes and removes none (review cef6cb3)
            visible = set()
        note, self._read_note = getattr(self, '_read_note', None) or (lambda kind=None, **f: None), None
        if not self._pinned_ok():
            print('[read] tree read: build changed since lining up -> not saved', flush=True)
            note(saved=False, why='build_changed')
            return
        agree = snap._agree(t, better, found, self.read_nodes, shot[0], shot[1], box=snap.game_box(shot))
        print(f'[read] tree read: found={len(found)} agree={agree:.2f} start_seen={start_seen}', flush=True)
        note(agree=round(agree, 3), start_seen=start_seen)
        if not whole and 0 <= agree < 0.5:
            print('[read] tree read: most known nodes missing -> not saved', flush=True)
            note(saved=False, why='low_agree')            # most of what we knew on this screen is "gone": the alignment is off
            messagebox.showwarning(
                '내 트리 읽기',
                '이번 화면은 저장하지 않았어요. 전에 읽은 노드 대부분이 안 보여서, 트리 위치 맞추기가 어긋난 것 같아요.\n'
                '게임에서 트리를 움직였거나 확대를 바꿨다면 "게임 트리 읽기 시작"으로 다시 맞춘 뒤 F6을 눌러 주세요.',
                parent=self)
            return
        self._saved_cls = self.tree_key()
        self.read_nodes = my_tree_store.add_read(self._saved_cls, found, visible)
        self._suggest_tidy(cls)
        self._saved_label()
        if self.tree_view is not None and self.tree_view.alive():
            self.tree_view.real_changed()
        new = len(self.read_nodes) - before
        note(saved=True, total=len(self.read_nodes), new=new)
        print(f'[read] tree read: saved, {len(self.read_nodes)} nodes ({new:+d})', flush=True)
        self.show_read(new)
        card = self.state.app.card if self.state.app else None
        if card is not None:
            sw, sh = self.winfo_screenwidth(), self.winfo_screenheight()
            card.show((sw * 3 // 4, sh // 3, 0, 0, sw, sh, 0),
                      [(f'찍힌 노드 {len(self.read_nodes)}개 읽음 (새로 {new}개)', 'title'),
                       ('화면 밖에도 찍은 게 있으면 트리를 옮기고 앱의 "게임 트리 읽기"를 한 번 더 눌러요.', 'body'),
                       ('다 읽었으면 앱의 패시브 길 탭에서 "읽은 트리를 내 빌드에 적용"', 'gold')], 10)

    def _suggest_tidy(self, cls):
        """Work out (never apply) how the read tree could be tidied: gaps with one sure way, loose small bits."""
        self._tidy = None
        t = getattr(self.state, 'tree', None)
        if t is None or not cls or not self.read_nodes:
            return
        try:
            self._tidy = tplan.tidy(t, cls, self.read_nodes)
        except (ValueError, KeyError):
            return
        print(f'[read] tree tidy suggestion: gaps={len(self._tidy[1])} loose={len(self._tidy[2])}', flush=True)

    def tidy_read_tree(self):
        """Button: apply the suggestion after the user says which parts."""
        cls = self.cls()
        if not self.read_nodes or not cls:
            messagebox.showinfo('읽은 트리 정리', '아직 읽은 트리가 없어요.', parent=self)
            return
        self._suggest_tidy(cls)
        if not self._tidy or not (self._tidy[1] or self._tidy[2]):
            t = self.state.tree
            one = t is not None and not ({k for k in self.read_nodes if k in t.normal}
                                         - t.reachable_allocated(cls, self.read_nodes))
            messagebox.showinfo('읽은 트리 정리', '읽은 트리가 시작점에서 한 덩어리로 이어져 있어요.' if one else
                                '확실한 정리 제안이 없어요. 안 이어진 곳이 있지만, 이을 길이 여러 개이거나 '
                                '떨어진 덩어리가 커서 앱이 정하지 않았어요. 게임에서 그 부분을 화면에 띄우고 F6로 한 번 더 읽어 보세요.',
                                parent=self)
            return
        filled, added, loose = self._tidy
        nodes = set(self.read_nodes)
        msg = []
        if added and messagebox.askyesno(
                '읽은 트리 정리 (추정)',
                f'화면에서 못 본 길 노드 {len(added)}개를 채워서 끊긴 곳을 이을까요?\n'
                '(이을 수 있는 가장 짧은 길이 하나뿐인 곳만이에요. 게임에서 실제로 찍었는지는 앱이 확인 못 해요.)', parent=self):
            nodes |= added
            msg.append(f'{len(added)}개 이음')
        if loose:
            t = self.tree()
            names = ', '.join(sorted(t.nodes[k].label for k in loose if t and k in t.nodes)[:8])
            if messagebox.askyesno(
                    '읽은 트리 정리 (추정)',
                    f'트리와 안 이어진 작은 조각 {len(loose)}개를 뺄까요?\n{names}\n\n'
                    'From Nothing 주얼로 떨어진 곳을 찍었다면 "아니요"를 누르세요.', parent=self):
                nodes -= loose
                msg.append(f'{len(loose)}개 뺌')
        if not msg:
            return
        self.read_nodes = nodes
        my_tree_store.save(self._saved_cls or self.tree_key(), nodes, read=False, edited=True)
        self._suggest_tidy(cls)
        self._saved_label()
        if self.tree_view is not None and self.tree_view.alive():
            self.tree_view.real_changed()
        self.show_read()
        self.state.status('읽은 트리 정리: ' + ', '.join(msg))

    def show_read(self, new=0):
        t = self.tree()
        o = self.out
        o.clear()
        if not self.read_nodes:
            o.line('아직 읽은 트리가 없어요.', 'dim')
            return
        nodes = [t.nodes[k] for k in self.read_nodes if k in t.nodes]
        o.line(f'화면에서 읽은 내 트리: 노드 {len(nodes)}개 (이번에 새로 {new}개)', 'big', 'gold')
        tidy = getattr(self, '_tidy', None)
        if tidy and (tidy[1] or tidy[2]):
            _f, added, loose = tidy
            if added:
                o.line(f'끊겨 보이는 곳: 노드 {len(added)}개로 이을 수 있어요 (화면에서 못 본 길, 추정 · 길이 하나뿐일 때만).', 'warn')
            if loose:
                names = ', '.join(sorted(t.nodes[k].label for k in loose if k in t.nodes)[:6])
                o.line(f'트리와 안 이어진 작은 조각 {len(loose)}개: {names}. 잘못 읽은 것일 수 있어요 '
                       '(From Nothing 주얼로 찍은 거면 정상).', 'warn')
            o.line('"읽은 트리 정리 (추정)" 버튼을 누르면 확인 후에만 고쳐요. 안 누르면 읽은 그대로 둬요.', 'dim')
        build = set(self.state.build.nodes) if self.state.build else set()
        if build:
            extra = [n for n in nodes if n.key not in build]
            missing = len([k for k in build if k in t.nodes and k not in self.read_nodes])
            o.line(f'지금 불러온 빌드와 비교: 빌드에 없는 노드 {len(extra)}개, 빌드에만 있는 노드 {missing}개', 'dim')
        o.line('특출·핵심 노드:', 'bold')
        for n in sorted((n for n in nodes if n.notable or n.keystone), key=lambda n: n.label):
            o.line(f'  · {n.label}', 'gold')
        o.line()
        o.line('맞으면 "읽은 트리를 내 빌드에 적용"을 누르세요. 그러면 길 안내와 PoB2 계산이 이 트리로 돼요.', 'dim')
        o.line('트리가 한 화면에 다 안 보이면, 게임에서 트리를 옮기고 "게임 트리 읽기"를 다시 누르면 이어서 읽어요.', 'dim')

    def apply_read_tree(self):
        if not self.read_nodes:
            messagebox.showinfo('내 트리 읽기', '먼저 게임 트리를 읽어 주세요.', parent=self)
            return
        if not self.state.build_xml:
            messagebox.showinfo('내 트리 읽기', '빌드 탭에서 빌드를 먼저 불러와 주세요.', parent=self)
            return
        from ..build import pob_code
        t = self.tree()
        if not t:
            return
        b = self.state.build
        only_build = [k for k in b.nodes if k in t.normal and k not in self.read_nodes]
        if only_build and not messagebox.askyesno(
                '내 트리 읽기',
                f'읽은 트리에 없는 노드 {len(only_build)}개가 빌드에서 빠져요.\n'
                '화면에서 일부만 읽었다면(트리 끝까지 다 안 봤다면) 실제로 찍은 노드도 빠질 수 있어요.\n'
                '트리를 옮겨 가며 F6으로 다 읽었을 때만 적용하세요. 그래도 적용할까요?', parent=self):
            return
        xml = pob_code.with_node_set(self.state.build_xml, tplan.full_nodes(t, b.nodes, self.read_nodes),
                                     sets=my_tree_store.load_sets(self._saved_cls or self.tree_key()))
        # sets None = my tree not split yet: the build's own WeaponSet lists stay (nothing guessed)
        self.state.set_build(xml, pob_code.summary(xml), from_screen=True)
        self.state.status(f'게임에서 읽은 트리(노드 {len(self.read_nodes)}개)로 바꿨어요.')
        page = self.state.app.pages.get('빌드') if self.state.app else None
        if page is not None:
            page.show_summary()
            page.calc(quiet=True)
        messagebox.showinfo('내 트리 읽기', f'내 빌드의 패시브를 게임에서 읽은 노드 {len(self.read_nodes)}개로 바꿨어요.\n'
                                       'PoB2 계산도 다시 하고 있어요.', parent=self)

    def clear_read_tree(self):
        cls = self.cls()
        if self.read_nodes and not messagebox.askyesno('내 트리', '읽은 내 트리를 지울까요? (계획한 트리는 그대로 둬요. 다음 F6 때 다시 읽어요)',
                                                       parent=self):
            return
        if cls:
            my_tree_store.clear(self.tree_key())
        self.read_nodes = set()
        self._saved_label()
        self.read_fit = None
        self.show_read()

    def display_test(self):
        """Which on-top window kind shows over the game (arrows are invisible on the home PC, cards are not).
        5 s to click into the game, then A, B, C for 4 s each. Nothing is read from the screen."""
        from ..win import overlay as ov
        self.out.line()
        self.out.line('5초 안에 게임 창을 눌러 앞으로 가져오세요. 그다음 A, B, C 글자가 4초씩 차례로 떠요. '
                      '게임 위에서 보인 글자를 알려 주세요 (화면은 안 읽어요).', 'gold')
        print('[overlay] display test started', flush=True)
        self.after(5000, lambda: ov.display_test(self.winfo_toplevel(),
                                                 lambda: self.out.line('테스트 끝: 보인 글자(A/B/C)를 알려 주세요.', 'gold')))

    def export(self):
        t = self._need()
        if not t:
            return
        b = self.state.build
        try:
            data = planner.make(f'POE2 Coach - {b.ascendancy or b.class_name} {b.level}', t, b.nodes + b.weapon_nodes, self.steps,
                                b.groups, ascendancy=b.ascendancy or None)
            path = planner.write(data, paths.build_planner_dir())
        except Exception as exc:
            messagebox.showwarning('내보내기', str(exc), parent=self)
            return
        messagebox.showinfo('내보내기', f'저장했어요:\n{path}\n\n게임의 패시브 트리 화면에서 빌드 플래너를 열면 보여요 '
                                     '(게임 기능이 실험 단계라 집에서 확인 필요).', parent=self)
