"""마지막 F6 보기: the picture an F6 press took, with what the coach read on it (boxes over the picture, facts beside).
Opens saved records only (user_dir/captures); nothing is read from the screen here."""
from __future__ import annotations

import json
import os
import subprocess
import tkinter as tk

from ..win import capture_log
from .common import COLORS, FONT, button

KIND_KO = {'passive': '패시브 트리', 'reward': '보상 목록', 'other': '기타'}


def _records():
    root = capture_log.folder()
    if not root.exists():
        return []
    return sorted((f for k in capture_log.KINDS for f in (root / k).glob('*.json')), key=lambda p: p.name,
                  reverse=True)


class CaptureView:
    MAX_W, MAX_H = 1100, 640

    def __init__(self, master):
        self.win = tk.Toplevel(master, bg=COLORS['bg'])
        self.win.title('마지막 F6 보기')
        self.files = _records()
        self.i = 0
        top = tk.Frame(self.win, bg=COLORS['bg'])
        top.pack(fill='x', padx=8, pady=6)
        button(top, '◀ 이전', lambda: self.go(1)).pack(side='left')
        button(top, '다음 ▶', lambda: self.go(-1)).pack(side='left', padx=4)
        button(top, '📂 폴더 열기', self.open_folder).pack(side='left', padx=4)
        self.head = tk.Label(top, text='', bg=COLORS['bg'], fg=COLORS['gold'], font=FONT)
        self.head.pack(side='left', padx=10)
        body = tk.Frame(self.win, bg=COLORS['bg'])
        body.pack(fill='both', expand=True, padx=8, pady=(0, 8))
        self.cv = tk.Canvas(body, width=self.MAX_W, height=self.MAX_H, bg='#000000', highlightthickness=0)
        self.cv.pack(side='left')
        self.txt = tk.Text(body, width=46, bg=COLORS['panel'], fg=COLORS['fg'], font=FONT, wrap='word',
                           relief='flat', padx=8, pady=6)
        self.txt.pack(side='left', fill='both', expand=True, padx=(8, 0))
        self.txt.tag_configure('h', foreground=COLORS['gold'])
        self.txt.tag_configure('dim', foreground=COLORS['dim'])
        self._img = None
        self.show()

    def go(self, step):
        if self.files:
            self.i = max(0, min(len(self.files) - 1, self.i + step))
            self.show()

    def open_folder(self):
        p = capture_log.folder()
        p.mkdir(parents=True, exist_ok=True)
        try:
            if os.name == 'nt':
                os.startfile(str(p))                      # noqa: S606 (opens Explorer on our own folder)
            else:
                subprocess.Popen(['xdg-open', str(p)])
        except Exception:
            pass

    def _line(self, text, tag=()):
        self.txt.insert('end', text + '\n', tag)

    def show(self):
        self.cv.delete('all')
        self.txt.configure(state='normal')
        self.txt.delete('1.0', 'end')
        if not self.files:
            self.head.configure(text='저장된 F6 기록이 없어요')
            self._line('게임에서 F6을 누르면 그때 찍은 화면 한 장과 읽은 내용이 여기 남아요 (최근 20개씩).', 'dim')
            self.txt.configure(state='disabled')
            return
        f = self.files[self.i]
        try:
            d = json.loads(f.read_text(encoding='utf-8'))
        except (OSError, ValueError):
            d = {}
        self.head.configure(text=f'{self.i + 1}/{len(self.files)} · {KIND_KO.get(d.get("kind"), "기타")} · '
                                 f'{d.get("time", "")}')
        scale = self._draw_picture(f, d)
        self._facts(d, scale)
        self.txt.configure(state='disabled')

    def _draw_picture(self, f, d):
        pic = capture_log.picture_of(f)
        if pic is None:
            self.cv.create_text(20, 20, anchor='nw', fill=COLORS['dim'], text='그림 파일이 없어요')
            return 1.0
        try:
            from PIL import Image, ImageTk
        except ImportError:
            self.cv.create_text(20, 20, anchor='nw', fill=COLORS['dim'], text=f'그림: {pic}')
            return 1.0
        im = Image.open(pic)
        scale = min(self.MAX_W / im.width, self.MAX_H / im.height, 1.0)
        im = im.resize((max(1, int(im.width * scale)), max(1, int(im.height * scale))))
        self._img = ImageTk.PhotoImage(im)
        self.cv.configure(width=im.width, height=im.height)
        self.cv.create_image(0, 0, anchor='nw', image=self._img)

        def rect(box, colour, width=1, dash=None):
            l, t, r, b = box[:4]
            self.cv.create_rectangle(l * scale, t * scale, r * scale, b * scale, outline=colour, width=width,
                                     dash=dash)
        for row in d.get('whole_lines') or []:
            if isinstance(row, list) and len(row) >= 4:
                rect(row, '#4f8fe8')
        if d.get('near_box'):
            rect(d['near_box'], '#e8c34f', 2, (4, 3))
        for g in (d.get('reward') or {}).get('tags') or []:
            if g.get('box'):
                rect(g['box'], '#f0b020' if g.get('best') else '#45c07a', 2)
        if d.get('mouse'):
            x, y = d['mouse'][0] * scale, d['mouse'][1] * scale
            self.cv.create_line(x - 10, y, x + 10, y, fill='#ff4040', width=2)
            self.cv.create_line(x, y - 10, x, y + 10, fill='#ff4040', width=2)
        return scale

    def _facts(self, d, scale):
        self._line('표시: 빨간 + = 마우스, 노란 점선 = 마우스 근처 읽은 범위, 파란 상자 = 읽은 줄, '
                   '초록/금색 = 시세 붙인 줄', 'dim')
        m = d.get('marking')
        if m:
            self._line('패시브 노드 표시', 'h')
            self._line(f'노드 이름: {", ".join(m.get("node_names") or []) or "못 찾음"} ({m.get("where") or "-"})')
            self._line(f'트리 화면으로 보임: {m.get("tree_screen")} · 레벨 글자: {m.get("level_seen")} · '
                       f'누르기 전 {m.get("marks_before", 0)}/3')
        r = d.get('reward')
        if r:
            self._line('보상 목록', 'h')
            self._line(f'마우스 근처 이름: {", ".join(r.get("near") or []) or "없음"}')
            self._line(f'화면 전체에서 찾은 다른 이름: {r.get("on_screen", 0)}개 · 범위 확실하지 않음: {r.get("unsure")}')
            for g in r.get('tags') or []:
                self._line(f'  {"★ " if g.get("best") else ""}{g.get("label") or g.get("en")}: {g.get("price", "")}')
        if d.get('card'):
            self._line('게임 위 카드', 'h')
            for line in d['card']:
                self._line('  ' + str(line))
        self._line('마우스 근처에서 읽은 글자', 'h')
        self._line(d.get('near_text') or '(없음)', 'dim')
        lines = d.get('whole_lines') or []
        if lines:
            self._line(f'화면 전체에서 읽은 줄 ({len(lines)}개)', 'h')
            for row in lines[:80]:
                self._line(str(row[4] if isinstance(row, list) and len(row) > 4 else row), 'dim')


def open_view(master):
    try:
        return CaptureView(master)
    except Exception as exc:
        print('[capture] view failed:', type(exc).__name__, flush=True)
        return None
