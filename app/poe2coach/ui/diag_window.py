"""The "게임 연결 진단" window: runs the checks, the display test, and saves diag.txt."""
from __future__ import annotations

import tkinter as tk
from tkinter import ttk

from .. import diag
from ..win import winapi
from .common import TextBox, button, FONT_B


class DiagWindow:
    def __init__(self, app):
        self.app = app
        self.display = {'게임 위 카드': None, '게임 위 동그라미(패시브 길 표시)': None}
        self.win = tk.Toplevel(app.root)
        self.win.title('게임 연결 진단')
        self.win.geometry('900x700')
        top = ttk.Frame(self.win, padding=8)
        top.pack(fill='x')
        ttk.Label(top, text='게임 연결 진단', font=FONT_B).pack(side='left')
        button(top, '다시 점검', self.refresh).pack(side='left', padx=8)
        button(top, '표시 테스트 (5초 뒤 게임 위에)', self.display_test).pack(side='left')
        ans = ttk.Frame(self.win, padding=(8, 0))
        ans.pack(fill='x')
        for name in self.display:
            row = ttk.Frame(ans)
            row.pack(fill='x', pady=1)
            ttk.Label(row, text=name + ':', width=30).pack(side='left')
            button(row, '보였어요', lambda n=name: self.answer(n, True)).pack(side='left')
            button(row, '안 보였어요', lambda n=name: self.answer(n, False)).pack(side='left', padx=4)
        self.out = TextBox(self.win, height=30)
        self.out.pack(fill='both', expand=True, padx=8, pady=8)
        self.refresh()

    def refresh(self):
        text = diag.report(self.app.state.settings, self.app.hotkeys, winapi, self.display)
        path = diag.save(text)
        self.out.clear()
        for ln in text.splitlines():
            tag = 'good' if ln.startswith('✔') else ('bad' if ln.startswith('✖') else '')
            self.out.line(ln, *([tag] if tag else []))
        self.out.line('')
        self.out.line(f'저장됨: {path}', 'dim')

    def display_test(self):
        self.out.line('5초 안에 게임 화면으로 넘어가 주세요. 카드 1개와 동그라미 3개가 6초 동안 떠요.', 'gold')
        self.app.root.after(5000, self._show)

    def _show(self):
        sw, sh = self.app.root.winfo_screenwidth(), self.app.root.winfo_screenheight()
        ctx = winapi.game_window()
        screen = tuple(ctx[2:6]) if ctx else (0, 0, sw, sh)
        cx, cy = (screen[0] + screen[2]) // 2, (screen[1] + screen[3]) // 2
        print(f'[overlay] display test: game {"found" if ctx else "not in front"}', flush=True)
        card_ctx = ctx or (cx - 300, cy - 200, 0, 0, sw, sh, 0)
        self.app.card.show(card_ctx, [('진단: 이 카드가 보이나요?', 'title'),
                                      ('보였으면 코치 진단 창에서 "보였어요"를 눌러 주세요.', 'body')], 6)
        from ..win import overlay, markers
        badges = overlay.BADGES or markers.Badges(self.app.root)
        overlay.BADGES = badges
        size = 40
        items = [('step', str(i + 1), (cx - 200 + i * 200 - size // 2, cy + 160)) for i in range(3)]
        badges.show(items, '진단: 동그라미 1, 2, 3이 보이나요?', screen)
        self.app.root.after(6000, badges.hide)

    def answer(self, name, seen):
        self.display[name] = seen
        print(f'[overlay] display test answer: {name} = {"seen" if seen else "not seen"}', flush=True)
        self.refresh()
