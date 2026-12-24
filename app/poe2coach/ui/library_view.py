"""빌드 라이브러리 창: guide cards (skill picture first), what's on this PC, open in one click.

The guide list is links only; the .build files live in user_dir/build_library (never shipped)."""
from __future__ import annotations

import tkinter as tk
import webbrowser
from tkinter import filedialog, messagebox

from .. import build_library as L
from .. import datastore
from .common import COLORS, FONT, FONT_B, FONT_BIG, px, button
from .page_tips import _Scroll, _chip, _rrect, _bottom, _icons

GROUPS = (('Infiltrator', '인필트레이터 (Infiltrator)'), ('Assassin', '어쌔신 (Assassin)'), ('가져온 다른 가이드', '가져온 다른 가이드'))
SMALL = (FONT[0], FONT[1] - 1)


class LibraryWindow(tk.Toplevel):
    def __init__(self, master, on_open):
        super().__init__(master, bg=COLORS['bg'])
        self.title('빌드 라이브러리 · 쉐도우')
        self.on_open = on_open
        self.geometry(f'{px(1040)}x{px(720)}')
        self.minsize(px(720), px(480))
        top = tk.Frame(self, bg=COLORS['bg'])
        top.pack(fill='x', padx=px(12), pady=(px(10), px(4)))
        tk.Label(top, text='빌드 라이브러리', bg=COLORS['bg'], fg=COLORS['gold'], font=FONT_BIG).pack(side='left')
        tk.Label(top, text='  쉐도우 가이드 · 카드를 누르면 바로 빌드 탭에 열려요', bg=COLORS['bg'], fg=COLORS['dim'],
                 font=SMALL).pack(side='left')
        button(top, 'ZIP·.build 불러오기', self.import_files).pack(side='right')
        self.note = tk.Label(self, bg=COLORS['bg'], fg=COLORS['dim'], font=SMALL, anchor='w', justify='left',
                             text='원본 파일은 이 PC에만 저장돼요 (코치 폴더 build_library). '
                                  '공개 배포판에는 들어 있지 않아서, 파일이 없는 가이드는 "원본 페이지"에서 받은 뒤 불러오면 돼요.')
        self.note.pack(fill='x', padx=px(14))
        self.sc = _Scroll(self, self.draw)
        self.sc.pack(fill='both', expand=True, padx=px(6), pady=px(6))
        got = {}
        try:
            got = L.take_inbox()                     # files someone put in the inbox folder
        except OSError:
            pass
        if got:
            n = sum(v['added'] for v in got.values())
            self.note.configure(text=f'inbox 폴더에서 .build {n}개를 가이드 {len(got)}개로 가져왔어요.', fg=COLORS['good'])
            if n:
                self.after(10, lambda: self._to_cloud(self.note.cget('text')))

    def _to_cloud(self, first_line):
        """New guide files: also into the player's private GitHub repo (never the public one), or say it is off."""
        try:
            from .sync_view import saved_here
            page = getattr(self.on_open, '__self__', None)          # the build page that opened this window
            app = getattr(getattr(page, 'state', None), 'app', None)
            msg = saved_here(app, '가이드 파일')
        except Exception:                                   # noqa: BLE001
            return
        if msg:
            self.note.configure(text=f'{first_line}\n{msg}')

    def import_files(self):
        paths = filedialog.askopenfilenames(parent=self, title='가이드 ZIP 또는 .build 파일',
                                            filetypes=[('ZIP / 게임 빌드 파일', '*.zip *.build'), ('모든 파일', '*.*')])
        if not paths:
            return
        try:
            rep, skipped = L.import_paths(paths)
        except Exception as exc:                     # a broken ZIP must not close the window
            messagebox.showwarning('빌드 라이브러리', f'읽지 못했어요: {exc}', parent=self)
            return
        ok = any(not k.startswith('_') for k in rep)
        self.note.configure(text=L.summary(rep, skipped) if ok else '.build 파일을 찾지 못했어요.',
                            fg=COLORS['good'] if ok else COLORS['warn'])
        if ok:
            self._to_cloud(L.summary(rep, skipped))
        self.sc.redraw()

    # ------------------------------------------------------------------ cards
    def draw(self, c, W):
        ents = L.entries()
        names = datastore.en_to_ko_names()
        y = px(6)
        cw = px(316)
        gap = px(14)
        cols = max(1, int((W - px(20) + gap) // (cw + gap)))
        cw = (W - px(20) - gap * (cols - 1)) / cols
        for key, label in GROUPS:
            group = [e for e in ents if e.get('group') == key]
            if not group:
                continue
            have = sum(1 for e in group if e.get('have'))
            t = c.create_text(px(10), y + px(12), anchor='w', text=label, fill=COLORS['gold'], font=FONT_B)
            c.create_text(c.bbox(t)[2] + px(12), y + px(12), anchor='w', text=f'파일 있음 {have}/{len(group)}',
                          fill=COLORS['dim'], font=SMALL)
            y += px(30)
            row_bottom = y
            for k, e in enumerate(group):
                col = k % cols
                if col == 0 and k:
                    y = row_bottom + gap
                x = px(10) + col * (cw + gap)
                row_bottom = max(row_bottom, self._card(c, x, y, cw, e, names))
            y = row_bottom + px(22)
        return y

    def _card(self, c, x, y, w, e, names):
        pad = px(12)
        have = e.get('have', 0)
        tag = f'card_{e["id"]}'
        img = _icons(self).gem(e['gem'], px(56), dim=not have) if e.get('gem') else None
        if img is not None:
            c.create_image(x + pad + px(28), y + pad + px(28), image=img, tags=tag)
        else:
            c.create_oval(x + pad, y + pad, x + pad + px(56), y + pad + px(56), outline=COLORS['line'], width=2)
            c.create_text(x + pad + px(28), y + pad + px(28), text='📦', font=FONT_BIG)
        tx = x + pad + px(68)
        skill = names.get(e.get('gem', ''), '') if e.get('gem') else ''
        t = c.create_text(tx, y + pad, anchor='nw', font=(FONT[0], FONT[1] + 1, 'bold'), width=x + w - pad - tx,
                          text=e.get('title_kr') or skill or e['id'], fill=COLORS['fg'] if have else '#a7b0bf', tags=tag)
        yy = _bottom(c, t) + px(3)
        who = ' · '.join(a for a in e.get('authors', []) if a)
        when = f' · 갱신 {e["updated"]}' if e.get('updated') else ''
        t = c.create_text(tx, yy, anchor='nw', text=f'{who}{when}', fill='#a7b0bf', font=SMALL,
                          width=x + w - pad - tx, tags=tag)
        yy = _bottom(c, t) + px(2)
        if e.get('note_kr'):
            t = c.create_text(tx, yy, anchor='nw', text=e['note_kr'], fill=COLORS['dim'], font=SMALL,
                              width=x + w - pad - tx, tags=tag)
            yy = _bottom(c, t) + px(2)
        yy = max(yy, y + pad + px(60)) + px(4)
        stages = e.get('stages') or []
        cx = x + pad
        for i, s in enumerate(stages):
            label = s if i < 5 else f'+{len(stages) - 5}'
            if cx + px(70) > x + w - pad:
                cx, yy = x + pad, yy + px(22)
            cx = _chip(c, cx, yy + px(9), label, '#8fa0b8', (FONT[0], FONT[1] - 2)) + px(4)
            if i >= 5:
                break
        if stages:
            yy += px(24)
        if have:
            r = _chip(c, x + pad, yy + px(11), f'▶ 열기 · {have}단계', COLORS['good'], FONT_B)
            hit = c.create_rectangle(x + pad, yy, r, yy + px(22), outline='', fill='', tags=('open_' + e['id'],))
            c.tag_bind('open_' + e['id'], '<Button-1>', lambda _e, g=e['id']: self._open(g))
            c.addtag_overlapping('open_' + e['id'], x + pad, yy, r, yy + px(22))
            c.tag_raise(hit)
            left = r + px(8)
        else:
            left = _chip(c, x + pad, yy + px(11), '파일 없음', '#7d8799') + px(8)
        if e.get('url'):
            r = _chip(c, left, yy + px(11), '원본 페이지 ↗', COLORS['blue'])
            hit = c.create_rectangle(left, yy, r, yy + px(22), outline='', fill='', tags=('url_' + e['id'],))
            c.addtag_overlapping('url_' + e['id'], left, yy, r, yy + px(22))
            c.tag_raise(hit)
            c.tag_bind('url_' + e['id'], '<Button-1>', lambda _e, u=e['url']: webbrowser.open(u))
        for t in ('open_' + e['id'], 'url_' + e['id']):
            c.tag_bind(t, '<Enter>', lambda _e: c.configure(cursor='hand2'))
            c.tag_bind(t, '<Leave>', lambda _e: c.configure(cursor=''))
        if have:                                    # the whole card opens it too
            c.tag_bind(tag, '<Button-1>', lambda _e, g=e['id']: self._open(g))
        bottom = yy + px(22) + pad
        box = _rrect(c, x, y, x + w, bottom, px(10), fill=COLORS['panel'],
                     outline=COLORS['good'] if have else '#34405a', width=2 if have else 1, tags=tag)
        c.tag_lower(box)
        return bottom

    def _open(self, gid):
        try:
            self.on_open(gid)
        finally:
            self.destroy()
