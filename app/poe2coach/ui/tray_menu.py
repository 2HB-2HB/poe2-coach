"""The tray icon's right-click menu: a small dark popup in the app's own style (not the plain Windows menu).

Header with the app icon, name, version and a one-line status (which keys are live), then big rows with an icon,
a title and a dim hint. Hover lights a row in gold. It closes on a pick, Esc, or a click anywhere else.
"""
from __future__ import annotations

import tkinter as tk

from .. import paths

BG = '#141820'          # darker than the app panels so it reads as a floating card
EDGE = '#3a3424'        # thin warm border
ROW_HOVER = '#262116'
GOLD = '#e8b64c'
FG = '#e8e6e3'
DIM = '#8e8a80'
BAD = '#ef6b6b'
WIDTH = 288


def default_items(toggle_key: str = 'F9'):
    """(key, icon asset, title, hint, colour) rows of the menu."""
    return [
        ('open', 'poe2-coach-24', '코치 열기', '창을 다시 띄워요', FG),
        ('toggle', 'tree-24', '인게임 카드·화살표 켜기/끄기', f'단축키 {toggle_key}와 같아요' if toggle_key else '', FG),
        None,
        ('quit', 'power', '종료', '단축키도 같이 꺼져요', BAD),
    ]


class TrayMenu:
    def __init__(self, root, x: int, y: int, on_pick, items=None, title='POE2 Coach', status=''):
        self.root = root
        self.on_pick = on_pick
        self._imgs = []
        self.top = top = tk.Toplevel(root)
        top.withdraw()
        top.overrideredirect(True)
        top.attributes('-topmost', True)
        top.configure(bg=EDGE)
        body = tk.Frame(top, bg=BG)
        body.pack(fill='both', expand=True, padx=1, pady=1)

        head = tk.Frame(body, bg=BG)
        head.pack(fill='x', padx=14, pady=(12, 8))
        logo = self._img('poe2-coach-32')
        if logo:
            tk.Label(head, image=logo, bg=BG).pack(side='left', padx=(0, 10))
        txt = tk.Frame(head, bg=BG)
        txt.pack(side='left', fill='x')
        tk.Label(txt, text=title, bg=BG, fg=GOLD, font=('Malgun Gothic', 11, 'bold'), anchor='w').pack(fill='x')
        if status:
            tk.Label(txt, text=status, bg=BG, fg=DIM, font=('Malgun Gothic', 8), anchor='w').pack(fill='x')
        tk.Frame(body, bg=EDGE, height=1).pack(fill='x', padx=10)

        self.rows = []
        for it in (items if items is not None else default_items()):
            if it is None:
                tk.Frame(body, bg=EDGE, height=1).pack(fill='x', padx=10, pady=2)
                continue
            self._row(body, *it)
        tk.Frame(body, bg=BG, height=6).pack(fill='x')

        top.update_idletasks()
        w = max(WIDTH, top.winfo_reqwidth())
        h = top.winfo_reqheight()
        sw, sh = top.winfo_screenwidth(), top.winfo_screenheight()
        # the tray is usually bottom-right: open up and to the left of the mouse, and stay on screen
        px = min(max(0, x - w + 12), sw - w)
        py = y - h - 8 if y - h - 8 >= 0 else min(y + 8, sh - h)
        top.geometry(f'{w}x{h}+{px}+{py}')
        top.deiconify()
        top.lift()
        top.focus_force()
        top.bind('<Escape>', lambda e: self.close())
        top.bind('<FocusOut>', self._focus_out)

    def _img(self, name):
        f = paths.PACKAGE / 'assets' / f'{name}.png'
        if not f.is_file():
            return None
        try:
            img = tk.PhotoImage(file=str(f))
        except tk.TclError:
            return None
        self._imgs.append(img)
        return img

    def _row(self, parent, key, icon, title, hint, colour):
        row = tk.Frame(parent, bg=BG, cursor='hand2')
        row.pack(fill='x', padx=6, pady=1)
        bar = tk.Frame(row, bg=BG, width=3)                 # gold accent on the left while hovered
        bar.pack(side='left', fill='y')
        parts = [row]
        if icon == 'power':
            lab_i = tk.Canvas(row, width=24, height=24, bg=BG, highlightthickness=0)
            lab_i.create_arc(4, 4, 20, 20, start=120, extent=300, style='arc', outline=colour, width=2)
            lab_i.create_line(12, 2, 12, 11, fill=colour, width=2)
        else:
            img = self._img(icon)
            lab_i = tk.Label(row, image=img, bg=BG, width=28) if img else tk.Label(row, text='', bg=BG, width=3)
        lab_i.pack(side='left', padx=(6, 10), pady=7)
        col = tk.Frame(row, bg=BG)
        col.pack(side='left', fill='x', expand=True, pady=5)
        t = tk.Label(col, text=title, bg=BG, fg=colour, font=('Malgun Gothic', 10, 'bold'), anchor='w')
        t.pack(fill='x')
        hnt = tk.Label(col, text=hint, bg=BG, fg=DIM, font=('Malgun Gothic', 8), anchor='w')
        hnt.pack(fill='x')
        parts += [lab_i, col, t, hnt]

        def paint(bg):
            for p in parts:
                p.configure(bg=bg)
            bar.configure(bg=GOLD if bg == ROW_HOVER else BG)
        for p in parts:
            p.bind('<Enter>', lambda e: paint(ROW_HOVER))
            p.bind('<Leave>', lambda e: paint(BG))
            p.bind('<ButtonRelease-1>', lambda e, k=key: self.pick(k))
        bar.bind('<ButtonRelease-1>', lambda e, k=key: self.pick(k))
        self.rows.append((key, row))

    def _focus_out(self, _e=None):
        # a click on one of our own rows moves focus inside the popup first; only close when it left us
        self.top.after(120, lambda: self.close() if self.alive and self.top.focus_get() is None else None)

    @property
    def alive(self):
        try:
            return bool(self.top.winfo_exists())
        except tk.TclError:
            return False

    def pick(self, key):
        self.close()
        self.on_pick(key)

    def close(self):
        if self.alive:
            self.top.destroy()
