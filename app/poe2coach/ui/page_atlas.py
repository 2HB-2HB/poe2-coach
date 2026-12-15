"""아틀라스 탭: 아틀라스 트리 경로를 직접 찍어 저장하고, 나중에 게임 위에 화살표로 다시 보기.

POE2 1.0은 아틀라스 트리 공식 데이터가 공개되지 않아서, 플레이어가 한 번 찍은 경로를 저장하는 방식이에요.
"""
from __future__ import annotations

import tkinter as tk
import webbrowser
from tkinter import ttk, messagebox, simpledialog

from ..passive import atlas
from ..win import overlay as ov
from .common import TextBox, button, FONT_B


class AtlasPage(ttk.Frame):
    title = '아틀라스'
    icon = 'act'

    def __init__(self, parent, state):
        super().__init__(parent, padding=10)
        self.state = state
        self.plans = []
        self.overlay = None
        ttk.Label(self, text='게임에서 아틀라스 트리를 열고 "새 경로 기록"을 누르세요. 기준 노드 A·B를 찍고, 찍을 노드를 '
                             '순서대로 누르면 저장돼요. 다음부터는 A·B만 다시 찍으면 화살표가 나와요.',
                  wraplength=900).pack(anchor='w')
        r = ttk.Frame(self)
        r.pack(fill='x', pady=6)
        button(r, '새 경로 기록', self.record).pack(side='left')
        button(r, '게임 위에 화살표 표시', self.show).pack(side='left', padx=6)
        button(r, '삭제', self.delete).pack(side='left')
        ttk.Label(r, text='시작 번호').pack(side='left', padx=(16, 2))
        self.start = tk.IntVar(value=1)
        ttk.Spinbox(r, from_=1, to=200, width=4, textvariable=self.start).pack(side='left')
        ttk.Label(r, text='개수').pack(side='left', padx=(8, 2))
        self.count = tk.IntVar(value=12)
        ttk.Spinbox(r, from_=1, to=60, width=4, textvariable=self.count).pack(side='left')
        button(r, 'exile.kr 아틀라스 빌드 보기', lambda: webbrowser.open('https://exile.kr/poe2/builds/pob-atlas')
               ).pack(side='right')
        body = ttk.Frame(self)
        body.pack(fill='both', expand=True)
        ttk.Label(body, text='저장된 경로', font=FONT_B).pack(anchor='w')
        self.lb = tk.Listbox(body, height=10)
        self.lb.pack(fill='x')
        self.lb.bind('<<ListboxSelect>>', lambda _e: self.detail())
        self.out = TextBox(body, height=14)
        self.out.pack(fill='both', expand=True, pady=6)
        self.reload()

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
