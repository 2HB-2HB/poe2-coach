"""In-game advice card: a dark, game-styled box next to the copied item that never takes focus.

Rows are (text, style). Styles: title, good, bad, warn, gold, blue, dim, body, prefix, suffix, sep.
Size follows the game window height (designed at 1440p), height fits the content, and the card is put
on the other side of the screen centre from the mouse so it does not cover the game's item tooltip.
"""
from __future__ import annotations

import math
import time
import tkinter as tk

from . import winapi

BG = '#0e0c09'
BORDER = '#8a6d3b'
COLORS = {
    'title': '#f2d58a', 'good': '#7fdc8e', 'bad': '#f07a6a', 'warn': '#f3c35b', 'gold': '#e6c06a',
    'blue': '#8fb7ff', 'dim': '#9b958a', 'body': '#e9e4da', 'prefix': '#a9c4ff', 'suffix': '#a9c4ff',
}
FONT = 'Malgun Gothic'

# F7 price window (spec: research/poe-overlay-ii/PoE_Overlay_II_시세창_스펙.md section 4-6)
VBG, VBAR, VPANEL, VBAND, VLINE, VGOLD = '#141414', '#0d0d0d', '#1b1b1b', '#221d14', '#3a3a3a', '#8a6d3b'
VC = {'body': '#e6e1d6', 'sub': '#b5ad9e', 'dim': '#8f8a80', 'mod': '#9fb4ff', 'up': '#3ccf4e', 'down': '#e04848',
      'warn': '#f3c35b'}
RARITY_COL = {'Rare': '#e8d46a', 'Unique': '#d9823b', 'Magic': '#8f8fff', 'Normal': '#d0d0d0', 'Currency': '#c9b78a',
              'Gem': '#3fb7a8'}
TAG_COL = {'prefix': '#e06060', 'suffix': '#6aa0ff', 'roll': '#e0b050', 'dim': '#8f8a80'}
MOD_COL = {'body': '#9fb4ff', 'blue': '#9fb4ff', 'warn': '#f3c35b', 'gold': '#e6c06a', 'dim': '#8f8a80'}
REL_COL = {'high': '#3ccf4e', 'mid': '#e6c06a', 'low': '#e08a48'}


def _all_children(w):
    out = []
    for c in w.winfo_children():
        out.append(c)
        out += _all_children(c)
    return out


def layout(ctx_rect, mouse, card_w, card_h, margin):
    """Where to put the card: opposite half from the mouse, near the mouse height, inside the game window."""
    left, top, right, bottom = ctx_rect
    mx, my = mouse
    width = right - left
    if mx >= left + width / 2:          # item/tooltip on the right -> card left of the screen centre
        x = left + int(width * 0.62) - card_w - margin * 4
    else:
        x = left + int(width * 0.38) + margin * 4
    x = max(left + margin, min(x, right - card_w - margin))
    y = my - card_h // 3
    y = max(top + margin, min(y, bottom - card_h - margin))
    return int(x), int(y)


class Card:
    def __init__(self, root: tk.Misc):
        self.root = root
        self.win = None
        self.body = None
        self._after = None
        self.visible = False
        self.ctx = None
        self.rows = []
        self.until = 0.0            # time.monotonic() deadline
        self.shown_at = 0.0
        self.anchor = None          # mouse position when shown
        self.away = 450             # hide when the mouse moves this far (px) from the anchor
        self.view = None            # F7 price window model (market/price_view.py) or None = plain rows
        self.icons = None

    def _ensure(self):
        if self.win is not None:
            return
        w = tk.Toplevel(self.root)
        w.withdraw()
        w.overrideredirect(True)
        w.configure(bg=BORDER)
        try:
            w.attributes('-topmost', True)
            w.attributes('-alpha', 0.0)
        except tk.TclError:
            pass
        self.body = tk.Frame(w, bg=BG)
        self.body.pack(fill='both', expand=True, padx=2, pady=2)
        w.geometry('10x10+-4000+-4000')
        w.deiconify()                    # mapped once, off screen and invisible; later only moved/faded
        w.update_idletasks()
        winapi.make_click_through(w, transparent=False)   # never takes focus; a click on it closes it
        w.bind('<Button-1>', lambda _e: self.hide())
        w.bind('<Button-3>', lambda _e: self.hide())
        self.win = w

    def show(self, ctx, rows, seconds=12, sticky=False, view=None):
        """ctx = winapi.game_window() tuple. Returns True when shown. `view` = the F7 price window
        (market/price_view.py): drawn like the game tooltip + one value box; `rows` then go under it."""
        if not ctx:
            print('[card] not shown: game window not in front', flush=True)
            return False
        self._ensure()
        self.ctx, self.rows, self.view = ctx, list(rows), view
        print(f'[card] show: {len(rows)} rows' + (' + price window' if view else ''), flush=True)  # no card text
        mx, my, left, top, right, bottom = ctx[:6]
        scale = max(0.75, min(2.0, (bottom - top) / 1440))
        card_w = int((440 if view else 600) * scale)
        pad = int(14 * scale)
        for child in self.body.winfo_children():
            child.destroy()
        if view:
            self.body.configure(bg=VBG)
            inner = self._draw_view(view, scale, card_w)
        else:
            self.body.configure(bg=BG)
            inner = tk.Frame(self.body, bg=BG)
            inner.pack(fill='both', expand=True, padx=pad, pady=int(pad * 0.8))
        bg = VBG if view else BG
        for text, style in self.rows:
            if style == 'rmap':
                removal_canvas(inner, text, scale, card_w - 2 * pad, bg).pack(fill='x', pady=int(4 * scale))
                continue
            if style == 'sep':
                tk.Frame(inner, bg=BORDER, height=max(1, int(scale))).pack(fill='x', pady=int(6 * scale))
                continue
            size = (25 if style == 'title' else (17 if style == 'dim' else 20)) * (0.8 if view else 1)
            weight = 'bold' if style in ('title', 'good', 'bad', 'gold') else 'normal'
            tk.Label(inner, text=text, bg=bg, fg=COLORS.get(style, COLORS['body']), anchor='w', justify='left',
                     font=(FONT, -int(size * scale), weight), wraplength=card_w - 2 * pad - 4).pack(
                fill='x', padx=int(10 * scale) if view else 0)
        tk.Label(inner, text=('✕ · 클릭 · 같은 자리 F7 = 닫기' if view else '클릭하거나 마우스를 멀리 옮기면 닫혀요'),
                 bg=bg, fg=COLORS['dim'], anchor='e',
                 font=(FONT, -int(14 * scale * (0.85 if view else 1)))).pack(fill='x', pady=(int(4 * scale), 0),
                                                                             padx=int(10 * scale) if view else 0)
        for child in [self.body] + _all_children(self.body):
            child.bind('<Button-1>', lambda _e: self.hide())
            child.bind('<Button-3>', lambda _e: self.hide())
        self.win.update_idletasks()
        card_h = self.win.winfo_reqheight()
        x, y = layout((left, top, right, bottom), (mx, my), card_w, card_h, int(8 * scale))
        self.win.geometry(f'{card_w}x{card_h}+{x}+{y}')
        try:
            self.win.attributes('-alpha', 0.94)
            self.win.attributes('-topmost', True)
        except tk.TclError:
            pass
        refresh = self.visible_since_anchor(mx, my)
        diag = winapi.float_on_top(self.win, x, y, card_w, card_h, alpha=0.94)
        print(f'[card] placed: {diag}', flush=True)
        self.visible = True
        now = time.monotonic()
        self.until = now + seconds
        if not refresh:
            self.anchor = (mx, my)
            self.shown_at = now
        self.away = 10 ** 9 if sticky else int(450 * scale)
        if self._after:
            self.root.after_cancel(self._after)
        self._after = self.root.after(int(seconds * 1000) + 50, self.tick)
        return True

    def visible_since_anchor(self, mx, my):
        """True when this show() only refreshes the card already up for the same mouse spot."""
        return self.visible and self.anchor is not None and math.hypot(mx - self.anchor[0], my - self.anchor[1]) < 40

    def same_spot(self, ctx):
        """The hotkey was pressed again without moving the mouse -> caller toggles the card off."""
        return bool(ctx) and self.visible_since_anchor(ctx[0], ctx[1])

    def tick(self, mouse=None):
        """Called often by the app: hide when the time is up or the mouse went away from the item."""
        if not self.visible:
            return
        now = time.monotonic()
        if now >= self.until:
            self.hide()
            return
        if mouse is None:
            mouse = winapi.cursor_pos()
        if mouse and self.anchor and now - self.shown_at > 1.0:
            if math.hypot(mouse[0] - self.anchor[0], mouse[1] - self.anchor[1]) > self.away:
                self.hide()

    def update(self, extra_rows, seconds=12, drop=()):
        """Add rows (e.g. the PoB2 comparison) to the card if it is still up. `drop` = texts of "working on it"
        rows that this answer replaces (they must not stay on the card: home test 1.0.52)."""
        if self.visible and self.ctx:
            view = getattr(self, 'view', None)
            rows = [r for r in self.rows if r[0] not in drop]
            at = 0 if view else 1
            rows[at:at] = list(extra_rows)
            self.show(self.ctx, rows, seconds, view=view)

    def set_view(self, view, seconds=12):
        """Redraw the price window with a new model (the price arrived), keeping the rows under it."""
        if self.visible and self.ctx and getattr(self, 'view', None) is not None:
            self.show(self.ctx, self.rows, seconds, view=view)

    # ------------------------------------------------------------ F7 price window
    def _icon(self, en_name, size):
        try:
            if self.icons is None:
                from ..ui.game_icons import Icons
                self.icons = Icons(self.root)
            return self.icons.currency(en_name, size)
        except Exception:
            return None

    def _draw_view(self, v, scale, card_w):
        """Game-tooltip-like header + one value box + raise/lower lists (ideas from PoE Overlay II, own drawing)."""
        f = lambda n, w='normal': (FONT, -max(9, int(n * scale)), w)          # noqa: E731
        px = int(10 * scale)
        root = tk.Frame(self.body, bg=VBG)
        root.pack(fill='both', expand=True)
        # title bar
        bar = tk.Frame(root, bg=VBAR)
        bar.pack(fill='x')
        tk.Label(bar, text='⚖', bg=VBAR, fg=VC['dim'], font=f(15)).pack(side='left', padx=(px, 4))
        tk.Label(bar, text=v.get('bar', '시세'), bg=VBAR, fg=VC['sub'], font=f(13)).pack(side='left')
        tk.Label(bar, text='✕', bg=VBAR, fg=VC['dim'], font=f(15, 'bold')).pack(side='right', padx=px)
        # header = the tooltip again
        head = tk.Frame(root, bg=VPANEL, highlightthickness=1, highlightbackground=VLINE)
        head.pack(fill='x', padx=px, pady=(px, 0))
        col = RARITY_COL.get(v.get('rarity'), VC['body'])
        tk.Frame(head, bg=VGOLD, height=max(1, int(2 * scale))).pack(fill='x')
        tk.Label(head, text=v.get('name', ''), bg=VBAND, fg=col, font=f(20, 'bold'),
                 wraplength=card_w - 4 * px).pack(fill='x', ipady=int(4 * scale))
        if v.get('base'):
            tk.Label(head, text=v['base'], bg=VBAND, fg=col, font=f(16)).pack(fill='x')
        tk.Frame(head, bg=VGOLD, height=max(1, int(2 * scale))).pack(fill='x')
        for line in v.get('info', []):
            tk.Label(head, text=line, bg=VPANEL, fg=VC['sub'], font=f(14)).pack(fill='x')
        mods = v.get('mods', [])
        if mods:
            tk.Frame(head, bg=VLINE, height=1).pack(fill='x', pady=int(4 * scale), padx=px)
            grid = tk.Frame(head, bg=VPANEL)
            grid.pack(fill='x', padx=int(6 * scale), pady=(0, int(6 * scale)))
            grid.columnconfigure(1, weight=1)
            for i, (tag, tstyle, text, style, _en) in enumerate(mods):
                tk.Label(grid, text=tag, bg=VPANEL, fg=TAG_COL.get(tstyle, VC['dim']), font=f(13, 'bold'),
                         width=4, anchor='w').grid(row=i, column=0, sticky='nw')
                tk.Label(grid, text=text, bg=VPANEL, fg=MOD_COL.get(style, VC['mod']), font=f(14), anchor='center',
                         justify='center', wraplength=card_w - 9 * px).grid(row=i, column=1, sticky='ew')
        dps = v.get('dps')
        if dps:                                          # weapon: DPS row, big numbers (home 1.9.5)
            tk.Frame(head, bg=VLINE, height=1).pack(fill='x', padx=px)
            row = tk.Frame(head, bg=VPANEL)
            row.pack(fill='x', padx=px, pady=int(6 * scale))
            cells = [('물리 DPS', dps['phys'], VC['body'])]
            if dps.get('ele'):
                cells.append(('원소 DPS', dps['ele'], '#8fb3ff'))
            if dps.get('chaos'):
                cells.append(('카오스 DPS', dps['chaos'], '#c08ae0'))
            cells.append(('총 DPS', dps['total'], VGOLD))
            for i, (lab, val, colr) in enumerate(cells):
                row.columnconfigure(i, weight=1)
                cell = tk.Frame(row, bg=VPANEL)
                cell.grid(row=0, column=i, sticky='ew')
                tk.Label(cell, text=f'{val:.1f}', bg=VPANEL, fg=colr,
                         font=f(22 if lab == '총 DPS' else 18, 'bold')).pack()
                tk.Label(cell, text=lab, bg=VPANEL, fg=VC['sub'], font=f(12)).pack()
            note = '무기 자체 DPS (내 캐릭터 DPS는 앱 PoB2 비교)'      # review ec8bcf7: not the build's DPS
            if not dps.get('game'):
                note += ' · 게임 복사에 숫자가 없어 직접 계산'
            tk.Label(head, text=note, bg=VPANEL, fg=VC['dim'], font=f(11),
                     wraplength=card_w - 4 * px).pack(pady=(0, int(4 * scale)))
        # value box
        box = tk.Frame(root, bg=VPANEL, highlightthickness=1, highlightbackground=VLINE)
        box.pack(fill='x', padx=px, pady=(px, 0))
        tk.Label(box, text='예상 가치', bg=VPANEL, fg=VC['sub'], font=f(13, 'bold')).pack(pady=(int(4 * scale), 0))
        val = v.get('value') or {}
        if val.get('kind') == 'price':
            row = tk.Frame(box, bg=VPANEL)
            row.pack(pady=(0, 0))
            tk.Label(row, text=val['big'], bg=VPANEL, fg='#ffffff', font=f(28, 'bold')).pack(side='left')
            img = self._icon(val.get('unit_name'), int(30 * scale)) if val.get('unit_name') else None
            if img is not None:
                lb = tk.Label(row, image=img, bg=VPANEL)
                lb.image = img
                lb.pack(side='left', padx=(4, 0))
            else:
                tk.Label(row, text=' ' + val.get('unit_ko', ''), bg=VPANEL, fg=VC['sub'], font=f(16)).pack(side='left')
            if val.get('spark') and len(val['spark']) >= 2:
                self._spark(row, val['spark'], val.get('change'), scale).pack(side='left', padx=(int(10 * scale), 0))
            if val.get('change') is not None:
                ch = val['change']
                tk.Label(row, text=f'{ch:+.1f}%', bg=VPANEL, fg=VC['up'] if ch >= 0 else VC['down'],
                         font=f(13, 'bold')).pack(side='left', padx=(4, 0))
            sub = val.get('sub', '')
            if val.get('change') is not None:
                sub += ('  ·  ' if sub else '') + (val.get('trend') or '7일 변화')
            rel = val.get('rel')
            tk.Label(box, text=sub, bg=VPANEL, fg=REL_COL.get(rel, VC['sub']), font=f(13),
                     wraplength=card_w - 4 * px).pack(pady=(0, int(2 * scale)))
            if val.get('source'):
                tk.Label(box, text=val['source'], bg=VPANEL, fg=VC['dim'], font=f(12)).pack(pady=(0, int(4 * scale)))
        else:
            style = val.get('style') or 'dim'
            tk.Label(box, text=val.get('text', ''), bg=VPANEL, fg=COLORS.get(style, VC['body']), font=f(17, 'bold'),
                     wraplength=card_w - 4 * px, justify='center').pack(fill='x', padx=px, pady=int(6 * scale))
        for title, items, colour in (('가치를 올리는 옵션', v.get('raises') or [], VC['up']),
                                     ('가치에 안 보태는 옵션', v.get('lowers') or [], VC['dim'])):
            if not items:
                continue
            tk.Label(box, text=title, bg=VPANEL, fg=VC['sub'], font=f(13), anchor='w').pack(fill='x', padx=px,
                                                                                         pady=(int(4 * scale), 0))
            for text, mark, style in items:
                r = tk.Frame(box, bg=VPANEL)
                r.pack(fill='x', padx=px)
                tk.Label(r, text=mark, bg=VPANEL, fg=colour if style == 'good' else (VC['warn'] if style == 'warn'
                                                                                    else VC['dim']),
                         font=f(13, 'bold')).pack(side='right')
                tk.Label(r, text=text, bg=VPANEL, fg=VC['body'] if colour != VC['dim'] else VC['dim'], font=f(14),
                         anchor='w', justify='left', wraplength=card_w - 9 * px).pack(side='left', fill='x')
        if v.get('missing'):
            tk.Label(box, text='없는 비싼 옵션: ' + v['missing'], bg=VPANEL, fg=VC['dim'], font=f(13), anchor='w',
                     justify='left', wraplength=card_w - 4 * px).pack(fill='x', padx=px, pady=(int(4 * scale), 0))
        tk.Frame(box, bg=VPANEL, height=int(6 * scale)).pack()
        for text, style in v.get('notes', []):
            tk.Label(root, text=text, bg=VBG, fg=COLORS.get(style, VC['dim']), font=f(13), anchor='w', justify='left',
                     wraplength=card_w - 2 * px).pack(fill='x', padx=px, pady=(int(4 * scale), 0))
        if any(t and t != '·' and not t.endswith('%') for t, *_r in v.get('mods', [])):
            tk.Label(root, text='P = 접두 · S = 접미 · 숫자 = 위에서 몇 번째 단계 (1 = 최고)', bg=VBG, fg=VC['dim'],
                     font=f(11), anchor='w').pack(fill='x', padx=px, pady=(int(4 * scale), 0))
        elif any(t.endswith('%') for t, *_r in v.get('mods', [])):
            tk.Label(root, text='% = 옵션 수치가 범위 안에서 얼마나 높게 붙었나 (100% = 최고)', bg=VBG, fg=VC['dim'],
                     font=f(11), anchor='w').pack(fill='x', padx=px, pady=(int(4 * scale), 0))
        tk.Frame(root, bg=VBG, height=int(6 * scale)).pack()
        return root

    def _spark(self, parent, points, change, scale):
        w, h = int(70 * scale), int(22 * scale)
        cv = tk.Canvas(parent, width=w, height=h, bg=VPANEL, highlightthickness=0)
        lo, hi = min(points), max(points)
        span = (hi - lo) or 1
        xy = []
        for i, p in enumerate(points):
            xy += [2 + i * (w - 4) / (len(points) - 1), h - 3 - (p - lo) / span * (h - 6)]
        cv.create_line(*xy, fill=VC['up'] if (change or 0) >= 0 else VC['down'], width=max(1, int(1.5 * scale)))
        return cv

    def hide(self):
        if self._after:
            try:
                self.root.after_cancel(self._after)
            except (tk.TclError, ValueError):
                pass
        self._after = None
        self.visible = False
        self.anchor = None
        if self.win is not None:
            winapi.hide_window(self.win)          # plain Windows hide: works even if Tk's alpha/move did not
            try:
                self.win.attributes('-alpha', 0.0)
                self.win.geometry('10x10+-4000+-4000')
            except tk.TclError:
                pass

    def close(self):
        if self.win is not None:
            self.win.destroy()
        self.win = None


def _frac(h):
    if h >= 0.999:
        return '확정'
    n = round(1 / h) if h else 0
    return f'1/{n}' if n and abs(1 / n - h) < 0.01 else f'{h * 100:.0f}%'


def removal_canvas(parent, m, scale, width, bg=BG):
    """Picture of craft.coach.removal_map: item lines down, ways of removing across, each cell = the odds that
    way removes that line. Red = a must-keep line, orange = optional goal, green = a line you want gone."""
    import tkinter.font as tkfont
    f_body = tkfont.Font(family=FONT, size=-int(16 * scale))
    f_small = tkfont.Font(family=FONT, size=-int(12 * scale))
    f_bold = tkfont.Font(family=FONT, size=-int(16 * scale), weight='bold')
    cols, lines = m['cols'], m['lines']
    cw = int(70 * scale)
    rh = int(28 * scale)
    head = int(44 * scale)
    tag_w = int(34 * scale)
    name_w = max(int(120 * scale), width - cw * len(cols) - tag_w)
    h = head + rh * (len(lines) + 1) + int(4 * scale)
    cv = tk.Canvas(parent, width=width, height=h, bg=bg, highlightthickness=0, bd=0)
    x0 = tag_w + name_w
    cv.create_text(0, head // 2, text='지우면 어디가?', anchor='w', fill=COLORS['gold'], font=f_bold)
    for j, c in enumerate(cols):
        x = x0 + j * cw
        if c.get('now'):
            cv.create_rectangle(x + 2, 1, x + cw - 2, h - 2, outline=COLORS['gold'], width=max(1, int(2 * scale)))
        cv.create_text(x + cw / 2, head * 0.36, text=c['label'], fill=COLORS['gold'] if c.get('now') else
                       COLORS['body'], font=f_bold)
        cv.create_text(x + cw / 2, head * 0.78, text=('추천' if c.get('now') else c['sub']),
                       fill=COLORS['gold'] if c.get('now') else COLORS['dim'], font=f_small, width=cw - 4)
    for i, ln in enumerate(lines):
        y = head + i * rh
        if i % 2 == 0:
            cv.create_rectangle(0, y, width, y + rh, fill='#17130d', outline='')
        side = {'prefix': ('접두', TAG_COL['prefix']), 'suffix': ('접미', TAG_COL['suffix'])}.get(
            ln['side'], ('?', COLORS['dim']))
        cv.create_text(tag_w / 2, y + rh / 2, text=side[0], fill=side[1], font=f_small)
        mark = '✔ ' if ln['target'] else ''
        if ln['fractured']:
            mark = '🔒 '
        text = mark + ln['text']
        while f_body.measure(text) > name_w - 6 and len(text) > 4:
            text = text[:-2] + '…' if not text.endswith('…') else text[:-2] + '…'
        col = COLORS['good'] if ln['required'] else (COLORS['warn'] if ln['target'] else COLORS['dim'])
        cv.create_text(tag_w, y + rh / 2, text=text, anchor='w', fill=col if ln['target'] else COLORS['body'],
                       font=f_body)
        for j, c in enumerate(cols):
            x = x0 + j * cw
            hv = c['hits'][i]
            if ln['fractured']:
                if j == 0:
                    cv.create_text(x0 + cw * len(cols) / 2, y + rh / 2, text='분열 · 안 지워져요',
                                   fill=COLORS['dim'], font=f_small)
                continue
            if hv is None:
                cv.create_text(x + cw / 2, y + rh / 2, text='?', fill=COLORS['warn'], font=f_bold)
                continue
            if not hv:
                cv.create_text(x + cw / 2, y + rh / 2, text='·', fill='#4a443a', font=f_body)
                continue
            fill = '#7a2a22' if ln['required'] else ('#6b4e1a' if ln['target'] else '#245a30')
            cv.create_rectangle(x + 6, y + 3, x + cw - 6, y + rh - 3, fill=fill, outline='')
            cv.create_text(x + cw / 2, y + rh / 2, text=_frac(hv), fill='#ffffff', font=f_bold)
    y = head + len(lines) * rh
    cv.create_line(0, y + 1, width, y + 1, fill=BORDER)
    cv.create_text(0, y + rh / 2 + 2, text='꼭 지킬 줄을 잃을 확률', anchor='w', fill=COLORS['dim'], font=f_small)
    for j, c in enumerate(cols):
        x = x0 + j * cw
        if not c.get('known', True):
            t, fg = '?', COLORS['warn']
        else:
            r = c.get('risk', 0)
            t, fg = ('0', COLORS['good']) if r < 1e-9 else (f'{r * 100:.0f}%', COLORS['bad'])
        cv.create_text(x + cw / 2, y + rh / 2 + 2, text=t, fill=fg, font=f_bold)
    return cv
