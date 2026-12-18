"""레벨 가이드 탭: 가이드 팁을 지금 캐릭터 레벨에 맞춰 보여주기 (+ PoB 빌드 안 작성자 메모)."""
from __future__ import annotations

import tkinter as tk
import webbrowser
from tkinter import ttk, messagebox, simpledialog, filedialog

from .. import guides
from ..build.pob_code import SLOT_KO
from .gem_board import ko
from .common import TextBox, button, FONT_B, FlowFrame

KIND_TAG = {'젬': 'blue', '장비': 'gold', '패시브': 'good', '퀘스트': 'warn'}


class GuidePage(ttk.Frame):
    title = '레벨 가이드'
    icon = 'check'

    def __init__(self, parent, state):
        super().__init__(parent, padding=10)
        self.state = state
        self.all = []
        top = FlowFrame(self)
        top.pack(fill='x')
        ttk.Label(top, text='가이드:').pack(side='left')
        self.pick = ttk.Combobox(top, width=40, state='readonly')
        self.pick.pack(side='left', padx=4)
        self.pick.bind('<<ComboboxSelected>>', lambda _e: self.show())
        ttk.Label(top, text='내 레벨').pack(side='left', padx=(14, 2))
        self.level = tk.IntVar(value=1)
        sp = ttk.Spinbox(top, from_=1, to=100, width=5, textvariable=self.level, command=self.show)
        sp.pack(side='left')
        sp.bind('<Return>', lambda _e: self.show())
        button(top, '빌드 레벨로', self.from_build).pack(side='left', padx=4)
        button(top, '원문 열기', self.open_url).pack(side='left', padx=4)
        button(top, '내 가이드 만들기(붙여넣기)', self.make_own).pack(side='right')
        button(top, '가이드 파일 불러오기', self.import_file).pack(side='right', padx=4)
        self.out = TextBox(self, height=20)
        self.out.pack(fill='both', expand=True, pady=6)
        self.notes_lbl = ttk.Label(self, text='불러온 PoB 빌드 안의 작성자 메모', font=FONT_B)
        self.notes = TextBox(self, height=9)          # shown only when the build has notes (UI review)
        state.on_build(self.on_build)
        self.reload()
        self.on_build()

    def reload(self, select=None):
        self.all = list(self.state.extra_guides) + guides.load_all()
        self.pick['values'] = [g.title + ('' if g.builtin else ' (내 가이드)') for g in self.all]
        if self.all:
            idx = next((i for i, g in enumerate(self.all) if g.id == select), 0)
            self.pick.current(idx)
        self.show()

    def guide(self):
        i = self.pick.current()
        return self.all[i] if 0 <= i < len(self.all) else None

    def on_build(self):
        cur = self.guide()
        if [g.id for g in self.all[:len(self.state.extra_guides)]] != [g.id for g in self.state.extra_guides]:
            self.reload(select=self.state.extra_guides[0].id if self.state.extra_guides else (cur.id if cur else None))
        b = self.state.build
        if self.state.settings.char_level:
            self.level.set(self.state.settings.char_level)      # the real character level beats the stage level
        elif b:
            self.level.set(b.level)
        text = guides.pob_notes(self.state.build_xml) if self.state.build_xml else ''
        self.notes.set(text or '')
        if text and not self.notes.winfo_manager():
            self.notes_lbl.pack(anchor='w')
            self.notes.pack(fill='both', expand=False)
        elif not text and self.notes.winfo_manager():
            self.notes_lbl.pack_forget()
            self.notes.pack_forget()
        self.show()

    def from_build(self):
        if self.state.build:
            self.level.set(self.state.build.level)
            self.show()

    def open_url(self):
        g = self.guide()
        if g and g.url:
            webbrowser.open(g.url)

    def show(self):
        g = self.guide()
        o = self.out
        o.clear()
        if not g:
            if getattr(self.state, 'stage_delta', None):
                self._delta()
                o.line()
            o.line('불러온 가이드가 없어요. "가이드 파일 불러오기"나 "내 가이드 만들기"로 넣을 수 있어요.', 'dim')
            return
        try:
            lv = int(self.level.get())
        except (tk.TclError, ValueError):
            lv = 1
        o.line(g.title, 'big', 'gold')
        src = ' · '.join(x for x in (g.author, f'게임 {g.game_version} 기준' if g.game_version else '') if x)
        if src:
            o.line(src, 'dim')
        if g.note:
            o.line(g.note, 'dim')
        now, soon, always = g.for_level(lv)
        self._delta()
        o.line()
        o.line(f'▶ 지금 레벨 {lv}', 'big')
        for t in now or []:
            self._tip(t)
        if not now:
            o.line('  이 레벨에 딱 맞는 팁은 없어요.', 'dim')
        if soon:
            o.line()
            o.line('곧 (5레벨 안)', 'bold')
            for t in soon:
                self._tip(t)
        if always:
            o.line()
            o.line('항상 챙길 것', 'bold')
            for t in always:
                self._tip(t)

    def _delta(self):
        """Guide build stages: what changes from the stage before, first (UI review)."""
        d = getattr(self.state, 'stage_delta', None)
        if not d:
            return
        o = self.out
        o.line()
        o.line(f'▶ 이전 단계 대비 바뀌는 것 ({d["from"]} → {d["to"]})', 'big')
        if d['gems_in']:
            o.line('  새 젬: ' + ', '.join(ko(x) for x in d['gems_in']), 'good')
        if d['gems_out']:
            o.line('  빼는 젬: ' + ', '.join(ko(x) for x in d['gems_out']), 'warn')
        for slot, old, new in d['gear']:
            o.line(f'  장비 {SLOT_KO.get(slot, slot)}: {old or "(없음)"} → {new or "(뺌)"}', 'gold')
        if d['points']:
            o.line(f'  패시브 {d["points"]:+d}점', 'blue')
        if not (d['gems_in'] or d['gems_out'] or d['gear'] or d['points']):
            o.line('  빌드 파일 기준으로는 바뀌는 게 없어요.', 'dim')
        o.line('  (빌드 탭에서 고른 단계 기준 · 내 캐릭터에 이미 했는지는 몰라요)', 'dim')

    def _tip(self, t):
        o = self.out
        o.write(f'  [{t.kind or "팁"}] ', KIND_TAG.get(t.kind, 'dim'))
        if t.when and not t.text.startswith(t.when):
            o.write(f'({t.when}) ', 'dim')
        o.line(t.text)

    def import_file(self):
        path = filedialog.askopenfilename(parent=self, title='가이드 파일(.json) 고르기',
                                          filetypes=[('가이드 파일', '*.json'), ('모든 파일', '*.*')])
        if not path:
            return
        try:
            dest = guides.import_file(path)
        except ValueError as exc:
            messagebox.showwarning('가이드 불러오기', str(exc), parent=self)
            return
        self.reload(select=next((g.id for g in guides.load_all() if g.path == dest), None))
        self.state.status('가이드를 불러왔어요. 업데이트해도 계속 남아 있어요.')

    def make_own(self):
        win = tk.Toplevel(self)
        win.title('내 가이드 만들기')
        ttk.Label(win, text='가이드에서 본 팁을 한 줄에 하나씩 적거나 붙여 넣으세요.\n'
                            '형식: "1-12: 내용", "31: 내용", "31+: 내용", "항상: 내용". 레벨 없는 줄은 바로 위 줄 구간에 붙어요.',
                  padding=8).pack(anchor='w')
        box = TextBox(win, height=16, readonly=False)
        box.pack(fill='both', expand=True, padx=8)
        row = ttk.Frame(win, padding=8)
        row.pack(fill='x')
        ttk.Label(row, text='이름').pack(side='left')
        name = tk.StringVar(value='내 레벨링 가이드')
        ttk.Entry(row, textvariable=name, width=30).pack(side='left', padx=4)
        ttk.Label(row, text='원문 링크(선택)').pack(side='left', padx=(10, 2))
        url = tk.StringVar()
        ttk.Entry(row, textvariable=url, width=36).pack(side='left')

        def save():
            try:
                p = guides.save_user(name.get(), box.get(), url.get().strip())
            except ValueError as exc:
                messagebox.showwarning('내 가이드', str(exc), parent=win)
                return
            win.destroy()
            self.reload(select=p.stem)
        button(row, '저장', save).pack(side='right')
