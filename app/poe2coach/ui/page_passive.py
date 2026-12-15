"""패시브 길 탭: 목표 노드(한글 검색) -> 다음에 찍을 노드 순서, 게임 위 화살표, 게임 빌드 플래너 내보내기."""
from __future__ import annotations

import tkinter as tk
from tkinter import ttk, messagebox

from ..build import planner
from .. import paths
from ..win import overlay as ov
from .common import TextBox, button, run_bg, fmt, signed_pct, FONT_B


def stat_text(s):
    """'+5 to any [Attributes|Attribute]' -> Korean when known, markup removed otherwise."""
    import re
    from ..craft import moddb
    plain = re.sub(r'\[(?:[^|\]]*\|)?([^\]]*)\]', r'\1', s)
    return moddb.ko_line(plain)


class PassivePage(ttk.Frame):
    title = '패시브 길'
    icon = 'tree'

    def __init__(self, parent, state):
        super().__init__(parent, padding=10)
        self.state = state
        self.goals = list(state.settings.passive_goal)
        self.steps = []
        self.overlay = None
        ttk.Label(self, text='가고 싶은 특출/핵심 노드를 한글이나 영어로 찾아 목표에 넣으면, 지금 빌드에서 이어지는 '
                             '다음 노드 순서를 알려 주고 게임 화면 위에 화살표로 보여 줘요.', wraplength=900).pack(anchor='w')
        r = ttk.Frame(self)
        r.pack(fill='x', pady=4)
        ttk.Label(r, text='노드 검색:').pack(side='left')
        self.q = tk.StringVar()
        e = ttk.Entry(r, textvariable=self.q, width=26)
        e.pack(side='left', padx=4)
        e.bind('<Return>', lambda _e: self.search())
        button(r, '찾기', self.search).pack(side='left')
        ttk.Label(r, text='한 번에 보여줄 개수').pack(side='left', padx=(14, 2))
        self.n = tk.IntVar(value=state.settings.route_points)
        ttk.Spinbox(r, from_=1, to=30, width=4, textvariable=self.n).pack(side='left')
        body = ttk.Frame(self)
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
        button(lf, '게임 위에 화살표 표시', self.show_overlay).pack(fill='x', pady=2)
        button(lf, '게임 빌드 플래너로 내보내기', self.export).pack(fill='x', pady=2)
        self.out = TextBox(body, height=26)
        self.out.pack(side='left', fill='both', expand=True, padx=(8, 0))
        self.found_nodes = []
        self.after(300, self.fill_goals)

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
        t = self._need()
        if not t or not self.goals:
            return
        b = self.state.build
        alloc = b.nodes + b.weapon_nodes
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
        nxt = self.state.app.pages['빌드'].next_stage_nodes()
        if not nxt:
            messagebox.showinfo('패시브 길', '빌드 탭에서 단계가 있는 가이드 빌드를 불러오고, 마지막이 아닌 단계를 고르세요.',
                                parent=self)
            return
        title, goal = nxt
        b = self.state.build
        plan = t.plan_towards(b.class_name, b.nodes + b.weapon_nodes, [g for g in goal if g in t.normal],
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
            p = t.path_to(b.class_name, b.nodes + b.weapon_nodes, g) or []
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

    def show_overlay(self):
        t = self._need()
        if not t:
            return
        if not self.steps:
            self.route()
        if not self.steps:
            return
        b = self.state.build
        try:
            scene = ov.passive_scene(t, b.class_name, b.nodes + b.weapon_nodes, self.steps, self.goals)
        except ValueError as exc:
            messagebox.showwarning('게임 위 표시', str(exc), parent=self)
            return
        if self.overlay:
            self.overlay.close()
        self.overlay = ov.RouteOverlay(self.winfo_toplevel(), scene, self.state.settings.overlay_seconds,
                                       on_error=lambda m: messagebox.showwarning('게임 위 표시', m, parent=self))
        self.state.app.active_overlay = self.overlay
        try:
            self.overlay.calibrate()
        except RuntimeError as exc:
            messagebox.showinfo('게임 위 표시', str(exc), parent=self)

    def export(self):
        t = self._need()
        if not t:
            return
        b = self.state.build
        try:
            data = planner.make(f'POE2 코치 - {b.class_name} {b.level}', t, b.nodes + b.weapon_nodes, self.steps,
                                b.groups, ascendancy=b.ascendancy or None)
            path = planner.write(data, paths.build_planner_dir())
        except Exception as exc:
            messagebox.showwarning('내보내기', str(exc), parent=self)
            return
        messagebox.showinfo('내보내기', f'저장했어요:\n{path}\n\n게임의 패시브 트리 화면에서 빌드 플래너를 열면 보여요 '
                                     '(게임 기능이 실험 단계라 집에서 확인 필요).', parent=self)
