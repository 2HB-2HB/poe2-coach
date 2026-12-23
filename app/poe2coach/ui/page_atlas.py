"""아틀라스 탭: 아틀라스 트리 경로를 직접 찍어 저장하고, 나중에 게임 위에 화살표로 다시 보기.

POE2 1.0은 아틀라스 트리 공식 데이터가 공개되지 않아서, 플레이어가 한 번 찍은 경로를 저장하는 방식이에요.
"""
from __future__ import annotations

import tkinter as tk
import webbrowser
from tkinter import ttk, messagebox, simpledialog

from ..passive import atlas
from ..win import overlay as ov
from .common import px, TextBox, button, FONT_B


class AtlasPage(ttk.Frame):
    title = '아틀라스'
    icon = 'atlas'

    def __init__(self, parent, state):
        super().__init__(parent, padding=10)
        self.state = state
        self.plans = []
        self.overlay = None
        # the atlas tree itself first, the old "record a route + arrows" tools on the second sub-tab
        self.sub = ttk.Notebook(self, style='Sub.TNotebook')
        self.sub.pack(fill='both', expand=True)
        self.tree_tab = ttk.Frame(self.sub)
        g = ttk.Frame(self.sub, padding=(0, 6, 0, 0))
        self.sub.add(self.tree_tab, text='🗺 아틀라스 트리')
        self.sub.add(g, text='경로 기록 · 게임 위 화살표 · 진행표')
        self.tree_view = None
        self.tree_tab.bind('<Map>', lambda _e: self.after(30, self._make_tree))       # drawn when first seen
        ttk.Label(g, text='게임에서 아틀라스 트리를 열고 "새 경로 기록"을 누르세요. 기준 노드 A·B를 찍고, 찍을 노드를 '
                             '순서대로 누르면 저장돼요. 다음부터는 A·B만 다시 찍으면 화살표가 나와요.',
                  wraplength=px(900)).pack(anchor='w')
        r = ttk.Frame(g)
        r.pack(fill='x', pady=6)
        button(r, '새 경로 기록', self.record).pack(side='left')
        button(r, '게임 위에 화살표 표시', self.show).pack(side='left', padx=6)
        button(r, '삭제', self.delete).pack(side='left')
        button(r, '진행표 · 포인트 기록', self.open_progress).pack(side='left', padx=6)
        ttk.Label(r, text='시작 번호').pack(side='left', padx=(16, 2))
        self.start = tk.IntVar(value=1)
        ttk.Spinbox(r, from_=1, to=200, width=4, textvariable=self.start).pack(side='left')
        ttk.Label(r, text='개수').pack(side='left', padx=(8, 2))
        self.count = tk.IntVar(value=12)
        ttk.Spinbox(r, from_=1, to=60, width=4, textvariable=self.count).pack(side='left')
        button(r, 'exile.kr 아틀라스 빌드 보기', lambda: webbrowser.open('https://exile.kr/poe2/builds/pob-atlas')
               ).pack(side='right')
        body = ttk.Frame(g)
        body.pack(fill='both', expand=True)
        ttk.Label(body, text='저장된 경로', font=FONT_B).pack(anchor='w')
        self.lb = tk.Listbox(body, height=10)
        self.lb.pack(fill='x')
        self.lb.bind('<<ListboxSelect>>', lambda _e: self.detail())
        self.out = TextBox(body, height=14)
        self.out.pack(fill='both', expand=True, pady=6)
        self.reload()

    def _make_tree(self):
        if self.tree_view is not None:
            return
        try:
            from .atlas_view import AtlasTreeView
            self.tree_view = AtlasTreeView(self.tree_tab, self.state)
        except Exception as exc:                    # data missing etc.: the rest of the tab still works
            print(f'[app] atlas tree not drawn: {str(exc)[:120]}', flush=True)
            ttk.Label(self.tree_tab, text=f'아틀라스 트리를 그리지 못했어요: {exc}', wraplength=px(900)).pack(anchor='w')

    def open_progress(self):
        ProgressWindow(self, self.state)

    def reload(self):
        self.plans = atlas.load_all()
        self.lb.delete(0, 'end')
        for p in self.plans:
            self.lb.insert('end', f'{p.name}  ({len(p.points)}개 · 기준 {p.anchor_names[0]} / {p.anchor_names[1]})')

    def _plan(self):
        i = self.lb.curselection()
        return self.plans[i[0]] if i else None

    def detail(self):
        p = self._plan()
        self.out.clear()
        if not p:
            return
        self.out.line(p.name, 'big', 'gold')
        self.out.line(f'기준 A: {p.anchor_names[0]} · 기준 B: {p.anchor_names[1]}')
        for i, lab in enumerate(p.labels, 1):
            self.out.line(f'  {i}. {lab}')

    def record(self):
        name = simpledialog.askstring('아틀라스 기록', '경로 이름 (예: 보스 위주, 결정 탑):', parent=self)
        if not name:
            return
        a = simpledialog.askstring('기준 A', '기준 노드 A 이름 (나중에 알아볼 수 있게, 예: 가운데 시작 노드):', parent=self)
        b = simpledialog.askstring('기준 B', '기준 노드 B 이름 (A에서 멀리 떨어진 노드):', parent=self)
        if not a or not b:
            return
        top = self.winfo_toplevel()

        def finish(data):
            top.deiconify()
            if not data:
                return
            (ax, ay), (bx, by), clicks = data
            try:
                plan = atlas.record(name, [a, b], (ax, ay), (bx, by), clicks)
                atlas.save(plan)
            except ValueError as exc:
                messagebox.showwarning('아틀라스 기록', str(exc), parent=self)
                return
            self.reload()
            messagebox.showinfo('아틀라스 기록', f'{len(clicks)}개 노드를 저장했어요. 목록에서 골라 이름(설명)을 확인하세요.',
                                parent=self)
        try:
            top.iconify()
            self.after(400, lambda: ov.AtlasRecorder(top, finish))
        except RuntimeError as exc:
            top.deiconify()
            messagebox.showinfo('아틀라스 기록', str(exc), parent=self)

    def show(self):
        p = self._plan()
        if not p:
            messagebox.showinfo('아틀라스', '목록에서 경로를 고르세요.', parent=self)
            return
        scene = ov.atlas_scene(p, max(0, int(self.start.get()) - 1), int(self.count.get()))
        if self.overlay:
            self.overlay.close()
        self.overlay = ov.RouteOverlay(self.winfo_toplevel(), scene, self.state.settings.overlay_seconds,
                                       on_error=lambda m: messagebox.showwarning('게임 위 표시', m, parent=self))
        self.state.app.active_overlay = self.overlay
        try:
            self.overlay.calibrate()
        except RuntimeError as exc:
            messagebox.showinfo('게임 위 표시', str(exc), parent=self)

    def delete(self):
        p = self._plan()
        if p and messagebox.askyesno('삭제', f'"{p.name}" 경로를 지울까요?', parent=self):
            import re
            safe = re.sub(r'[^\w가-힣 -]', '_', p.name)[:60] or 'atlas'
            (atlas.folder() / f'{safe}.json').unlink(missing_ok=True)
            self.reload()


class ProgressWindow:
    """Atlas progress table + reward log, kept in the app (manual: nothing is ticked from the screen)."""

    def __init__(self, page, state):
        from .. import atlas_progress as AP
        self.AP, self.state = AP, state
        self.win = tk.Toplevel(page.winfo_toplevel())
        self.win.title('아틀라스 진행표 · 포인트 기록')
        self.win.geometry('980x760')
        f = ttk.Frame(self.win, padding=10)
        f.pack(fill='both', expand=True)
        ttk.Label(f, text='엔드게임 목표를 직접 체크하고, 실제로 받은 포인트를 받을 때마다 한 줄씩 남겨요. '
                          '앱이 화면을 보고 자동으로 체크하거나 적립하지 않아요. 반복 보상(중재자 처치 등)은 클리어마다 따로 기록.',
                  wraplength=px(940)).pack(anchor='w')
        r = ttk.Frame(f)
        r.pack(fill='x', pady=6)
        ttk.Label(r, text='리그').pack(side='left')
        self.league = tk.StringVar(value=getattr(state.settings, 'league', '') or '')
        ttk.Entry(r, textvariable=self.league, width=18).pack(side='left', padx=4)
        ttk.Label(r, text='모드').pack(side='left')
        self.mode = tk.StringVar(value='소프트코어')
        ttk.Combobox(r, textvariable=self.mode, values=('소프트코어', '하드코어', 'SSF', 'HC SSF'), width=10,
                     state='readonly').pack(side='left', padx=4)
        ttk.Label(r, text='진행 이름(캐릭터)').pack(side='left')
        self.name = tk.StringVar(value='')
        ttk.Entry(r, textvariable=self.name, width=16).pack(side='left', padx=4)
        button(r, '불러오기', self.refresh).pack(side='left')
        ttk.Label(f, text='목표 (두 번 클릭 = 다음 상태: 미확인 → 발견 → 완료 → 보상 수령)', font=FONT_B).pack(anchor='w')
        self.lb = tk.Listbox(f, height=15)
        self.lb.pack(fill='x')
        self.lb.bind('<Double-1>', lambda _e: self.cycle())
        rw = ttk.LabelFrame(f, text='받은 포인트 기록 (받을 때마다 한 줄)', padding=6)
        rw.pack(fill='x', pady=6)
        ttk.Label(rw, text='어디서').pack(side='left')
        self.what = tk.StringVar()
        ttk.Combobox(rw, textvariable=self.what, width=34,
                     values=[t for _i, t in AP.OBJECTIVES] + ['신성의 중재자 처치 (반복)', '재의 중재자 처치 (반복)',
                                                               '포인트 표시 요새 지도', '고대 속성 지역 완료']
                     ).pack(side='left', padx=4)
        ttk.Label(rw, text='트리').pack(side='left')
        self.tree = tk.StringVar(value=AP.TREES[0])
        ttk.Combobox(rw, textvariable=self.tree, values=AP.TREES, width=12, state='readonly').pack(side='left', padx=4)
        ttk.Label(rw, text='포인트').pack(side='left')
        self.amount = tk.IntVar(value=1)
        ttk.Spinbox(rw, from_=1, to=20, width=4, textvariable=self.amount).pack(side='left', padx=4)
        self.repeat = tk.BooleanVar(value=False)
        ttk.Checkbutton(rw, text='반복 보상', variable=self.repeat).pack(side='left')
        button(rw, '기록', self.add).pack(side='left', padx=6)
        button(rw, '선택 기록 지우기', self.remove).pack(side='left')
        self.rlb = tk.Listbox(f, height=8)
        self.rlb.pack(fill='x')
        self.sum_var = tk.StringVar()
        ttk.Label(f, textvariable=self.sum_var, font=FONT_B).pack(anchor='w', pady=4)
        src = ttk.Frame(f)
        src.pack(fill='x')
        ttk.Label(src, text='출처(브라우저):').pack(side='left')
        for label, url in AP.SOURCES:
            button(src, label, lambda u=url: webbrowser.open(u)).pack(side='left', padx=2)
        self.rewards = []
        self.refresh()

    def key(self):
        return self.AP.profile_key(self.league.get(), self.mode.get(), self.name.get())

    def refresh(self):
        AP, key = self.AP, self.key()
        data = AP.load(key)
        self.lb.delete(0, 'end')
        for oid, text in AP.OBJECTIVES:
            st = data['states'].get(oid, {}).get('state', AP.STATES[0])
            mark = {'미확인': '  ', '발견': '◇ ', '완료': '◆ ', '보상 수령': '✔ '}[st]
            self.lb.insert('end', f'{mark}[{st}] {text}')
        self.rewards = data['rewards']
        self.rlb.delete(0, 'end')
        import time as _t
        for r in self.rewards:
            when = _t.strftime('%m/%d %H:%M', _t.localtime(r['at']))
            self.rlb.insert('end', f'{when} · {r["tree"]} +{r["amount"]} · {r["what"]}'
                                   + (' (반복)' if r['repeat'] and '반복' not in r['what'] else '') + f' · 패치 {r["patch"]}')
        tot = AP.totals(key)
        self.sum_var.set('기록한 포인트: ' + (', '.join(f'{k} {v}점' for k, v in tot.items()) or '아직 없음')
                         + '   (게임에서 받은 만큼만 적어 주세요)')

    def cycle(self):
        i = self.lb.curselection()
        if not i:
            return
        self.AP.next_state(self.key(), self.AP.OBJECTIVES[i[0]][0])
        self.refresh()
        self.lb.selection_set(i[0])

    def add(self):
        what = self.what.get().strip()
        if not what:
            messagebox.showinfo('포인트 기록', '어디서 받았는지 골라 주세요.', parent=self.win)
            return
        try:
            self.AP.add_reward(self.key(), what, self.tree.get(), int(self.amount.get()), self.repeat.get())
        except (ValueError, tk.TclError) as exc:
            messagebox.showwarning('포인트 기록', str(exc), parent=self.win)
            return
        self.refresh()

    def remove(self):
        i = self.rlb.curselection()
        if not i or i[0] >= len(self.rewards):
            return
        self.AP.remove_reward(self.key(), self.rewards[i[0]]['id'])
        self.refresh()
