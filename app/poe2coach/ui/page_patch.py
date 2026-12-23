"""패치노트 탭: 최신 패치노트(poe2db.tw가 옮겨 둔 공식 패치노트)에서 내 빌드에 영향 있는 변경을 먼저 보여줘요.
인터넷은 "최신 패치노트 받기"를 누를 때만 써요. 게임 화면·클립보드는 읽지 않아요."""
from __future__ import annotations

import time
import tkinter as tk
import webbrowser
from tkinter import ttk

from .. import patchnotes as P
from .common import px, FlowFrame, TextBox, button, run_bg

MINE = '내 빌드 (지금 불러온 빌드)'
ALL = '전체 변경'


class PatchPage(ttk.Frame):
    title = '패치노트'
    icon = 'patch'

    def __init__(self, parent, state):
        super().__init__(parent, padding=10)
        self.state = state
        self.notes = []
        self.fetched = None
        ttk.Label(self, text='최신 패치노트에서 내 빌드(스킬·보조 젬·고유 아이템·전직·찍은 특출/핵심 노드)가 나오는 변경을 먼저 보여줘요. '
                             '원문(영어)은 그대로 두고, 걸린 이름은 한글로 붙여요. 출처: poe2db.tw (공식 패치노트를 옮긴 페이지).',
                  wraplength=px(1000)).pack(anchor='w')
        r = FlowFrame(self)                       # wraps on narrow windows (the filters were pushed off-screen)
        r.pack(fill='x', pady=6)
        button(r, '최신 패치노트 받기 (인터넷)', self.fetch).pack(side='left')
        ttk.Label(r, text='보기:').pack(side='left')
        self.view = tk.StringVar(value=MINE)
        self.view_cb = ttk.Combobox(r, textvariable=self.view, width=30, state='readonly')
        self.view_cb.pack(side='left', padx=4)
        self.view_cb.bind('<<ComboboxSelected>>', lambda _e: self.render())
        ttk.Label(r, text='검색:').pack(side='left')
        self.q = tk.StringVar()
        e = ttk.Entry(r, textvariable=self.q, width=20)
        e.pack(side='left', padx=4)
        e.bind('<Return>', lambda _e: self.render())
        button(r, '찾기', self.render).pack(side='left')
        self.fix = tk.BooleanVar(value=True)
        ttk.Checkbutton(r, text='버그 수정도 보기', variable=self.fix, command=self.render).pack(side='left', padx=8)
        self.links = ttk.Frame(self)
        self.links.pack(fill='x')
        self.info = tk.StringVar(value='')
        ttk.Label(self, textvariable=self.info, foreground='#8a8a8a').pack(anchor='w')
        self.out = TextBox(self, height=30)
        self.out.pack(fill='both', expand=True)
        self.after(600, self.load_cache)
        state.on_build(self.render)

    # ------------------------------------------------------------------ data
    def load_cache(self):
        try:
            self.notes, self.fetched = P.cached()
        except Exception:
            self.notes, self.fetched = [], None
        self._fill_views()
        self.render()

    def fetch(self):
        def done(notes):
            self.notes, self.fetched = notes, time.time()
            self._fill_views()
            self.render()

        def fail(msg):
            self.info.set(f'패치노트를 받지 못했어요: {msg}')
        run_bg(self, P.fetch, done, fail=fail, state=self.state, busy='poe2db에서 패치노트 받는 중...')

    def _raw_classes(self):
        try:
            return self.state.get_tree().raw_classes
        except Exception:
            return []

    def _fill_views(self):
        views = [MINE, ALL]
        for c in self._raw_classes():
            name = c.get('name')
            if not name:
                continue
            views.append(f'직업: {name}')
            for a in c.get('ascendancies', []) or []:
                if a and a.get('name'):
                    views.append(f'전직: {name} · {a["name"]}')
        self.view_cb['values'] = views

    def _terms(self):
        v = self.view.get()
        if v == MINE:
            b = self.state.build
            if not b:
                return None
            try:
                tree = self.state.get_tree()
            except Exception:
                tree = None
            return P.build_terms(b, tree)
        if v.startswith('직업: '):
            return P.class_terms(v[4:], None, self._raw_classes())
        if v.startswith('전직: '):
            cls, asc = v[4:].split(' · ', 1)
            return P.class_terms(cls, asc, self._raw_classes())
        return []

    # ------------------------------------------------------------------ view
    def render(self):
        o = self.out
        o.clear()
        for w in self.links.winfo_children():
            w.destroy()
        if not self.notes:
            o.line('아직 받은 패치노트가 없어요. "최신 패치노트 받기"를 눌러 주세요.', 'dim')
            self.info.set('')
            return
        versions = []
        for n in self.notes:
            if n.version not in versions:
                versions.append(n.version)
        when = time.strftime('%m/%d %H:%M', time.localtime(self.fetched)) if self.fetched else '?'
        self.info.set(f'받은 버전: {", ".join(versions)} (받은 시각 {when}) · 분류(버그 수정/수치 변경)는 자동이라 틀릴 수 있어요')
        seen = set()
        for n in self.notes:
            if n.url and n.url not in seen:
                seen.add(n.url)
                button(self.links, f'{n.version} 원문 열기', lambda u=n.url: webbrowser.open(u)).pack(side='left', padx=2)
        notes = [n for n in self.notes if self.fix.get() or n.kind != '버그 수정']
        q = self.q.get().strip().lower()
        if q:
            notes = [n for n in notes if q in f'{n.section} {n.parent} {n.text}'.lower()]
        terms = self._terms()
        if terms is None:
            o.line('빌드 탭에서 빌드를 먼저 불러오면 내 빌드에 걸리는 변경을 골라 줄게요. 아래는 전체예요.', 'warn')
            terms = []
        if not terms:
            self._list(notes, f'{self.view.get()} · {len(notes)}줄', limit=400)
            return
        for n in notes:
            n.hits = []
        hit = P.match(notes, terms)
        b = self.state.build
        mine = b.ascendancy if (b and self.view.get() == MINE) else ''
        every = P.all_ascendancies(self._raw_classes())
        main = [n for n in hit if not P.other_ascendancy(n, mine, every)]
        other = [n for n in hit if P.other_ascendancy(n, mine, every)]
        names = ', '.join(sorted({t[2] for n in main for t in n.hits}))
        title = '내 빌드에 영향 있는 변경' if self.view.get() == MINE else f'{self.view.get()} 관련 변경'
        o.line(f'{title}: {len(main)}줄', 'big', 'gold')
        if names:
            o.line(f'걸린 이름: {names}', 'dim')
        if not main:
            o.line('  최근 패치노트에서 이 빌드가 쓰는 이름을 못 찾았어요.', 'dim')
        self._list(main, None)
        if other:
            o.line()
            o.line(f'다른 전직 항목에 나온 같은 이름 {len(other)}줄 (보통 내 빌드와 상관없어요)', 'bold')
            self._list(other, None, dim=True)
        if terms:
            o.line()
            o.line(f'검색 이름 {len(terms)}개: ' + ', '.join(t[2] for t in terms[:40])
                   + (' ...' if len(terms) > 40 else ''), 'dim')

    def _list(self, notes, header, limit=None, dim=False):
        o = self.out
        if header:
            o.line(header, 'big', 'gold')
        last = None
        for n in notes[:limit] if limit else notes:
            head = f'{n.version} · {n.section_ko}'
            if head != last:
                o.line()
                o.line(head, 'bold')
                last = head
            tag = '[버그 수정]' if n.kind == '버그 수정' else ('[수치 변경]' if n.kind == '수치 변경' else '[변경]')
            who = ' · '.join(f'{t[0]} {t[2]}' for t in n.hits)
            o.write(f'  {tag} ', 'dim' if dim or n.kind == '버그 수정' else 'warn')
            if who:
                o.write(f'({who}) ', 'gold' if not dim else 'dim')
            if n.parent:
                o.write(n.parent[:120] + ' → ', 'dim')
            o.line(n.text, 'dim' if dim else ())
        if limit and len(notes) > limit:
            o.line(f'... {len(notes) - limit}줄 더 (검색으로 좁혀 보세요)', 'dim')
