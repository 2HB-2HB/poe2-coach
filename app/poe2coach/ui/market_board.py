"""시세표 화면 (시세 탭 첫 화면): 왼쪽 분류 목록 + 검색·정렬 + 표 (아이콘, 한글/영어 이름, 엑잘·디바인 가격,
한 달·일주일·하루 전 대비 흐름, 거래량/매물 수, 즐겨찾기 별, 비교 체크).

Data: market/board.py (poe.ninja public prices, at most one request per category per hour, kept on disk). Network
only: nothing here reads the screen or the game. Icons come from the price site's image links, downloaded once on
a worker thread and kept in user_dir/market_icons."""
from __future__ import annotations

import hashlib
import io
import queue
import threading
import time
import tkinter as tk
import urllib.request
import webbrowser
from tkinter import ttk
from tkinter import font as tkfont

from .. import datastore, paths
from ..market import board, prices
from .common import UI, px, COLORS, FONT, FONT_B, run_bg

try:
    from PIL import Image, ImageTk
except ImportError:                                  # icons are optional
    Image = ImageTk = None

ROW_H = 58          # at the 1280x800 size; row_h() is the real height for the chosen window size
UP, DOWN = '#ff6b81', '#5fa8ff'
BG, PANEL, LINE = '#10141c', '#161c27', '#253043'


_fonts = {}


class _Tip:
    """Small hover note under a widget (the long source / time details live here, not on screen)."""

    def __init__(self, widget, text):
        self.w, self.text, self.win = widget, text, None
        widget.bind('<Enter>', self.show, add='+')
        widget.bind('<Leave>', self.hide, add='+')

    def show(self, _e=None):
        if self.win or not self.text:
            return
        self.win = tk.Toplevel(self.w)
        self.win.wm_overrideredirect(True)
        tk.Label(self.win, text=self.text, bg=PANEL, fg=COLORS['fg'], font=FONT, padx=8, pady=4, justify='left',
                 wraplength=px(420), highlightthickness=1, highlightbackground=LINE).pack()
        self.win.geometry(f'+{self.w.winfo_rootx()}+{self.w.winfo_rooty() + self.w.winfo_height() + 4}')

    def hide(self, _e=None):
        if self.win:
            self.win.destroy()
            self.win = None


def row_h() -> int:
    return px(ROW_H)


def fit_text(text, font, width):
    """Cut text with … so it never runs into the price column."""
    if not text:
        return text
    f = _fonts.get(font)
    if f is None:
        f = _fonts[font] = tkfont.Font(font=font)
    if f.measure(text) <= width:
        return text
    while text and f.measure(text + '…') > width:
        text = text[:-1]
    return text + '…'


class IconLoader:
    """Downloads row icons one by one on a worker thread (disk cache), hands PhotoImages to the Tk thread."""

    def __init__(self, root, redraw, on_icons=lambda: None):
        self.root, self.redraw, self.on_icons = root, redraw, on_icons
        self.imgs, self.want, self.bad = {}, queue.Queue(), set()
        self.ready = queue.Queue()
        self.asked = set()
        self.dir = paths.user_dir() / 'market_icons'
        threading.Thread(target=self._work, daemon=True, name='market-icons').start()
        self._pump()

    def get(self, url, size=40):
        if not url or Image is None or url in self.bad:
            return None
        key = (url, size)
        if key in self.imgs:
            return self.imgs[key]
        if key not in self.asked:
            self.asked.add(key)
            self.want.put(key)
        return None

    def _work(self):
        """Disk hits go straight through (no wait, no folder scan): reopening the market shows its icons at once.
        Only real downloads wait a moment between them, and the folder is tidied after every 50 downloads
        (user 2026-12-21: "매번 열때마다 이미지를 다시 불러오는 느낌")."""
        self.dir.mkdir(parents=True, exist_ok=True)
        self._trim()
        downloads = 0
        while True:
            url, size = self.want.get()
            fetched = False
            try:
                f = self.dir / (hashlib.sha1(url.encode()).hexdigest()[:20] + '.img')
                try:
                    raw = f.read_bytes()
                except OSError:
                    req = urllib.request.Request(url, headers={'User-Agent': 'POE2-Coach (personal tool)'})
                    with urllib.request.urlopen(req, timeout=10) as r:
                        raw = r.read(2_000_000)
                    f.write_bytes(raw)
                    fetched = not url.startswith('file:')
                im = Image.open(io.BytesIO(raw)).convert('RGBA')
                im.thumbnail((size, size), Image.LANCZOS)
                self.ready.put(((url, size), im))
            except Exception as exc:                  # noqa: BLE001 - an icon is never worth an error
                self.bad.add(url)
                if len(self.bad) in (1, 50):          # one line is enough to tell why (1.4.8: WebP left out)
                    print(f'[app] market icon not shown ({len(self.bad)}): {type(exc).__name__} {str(exc)[:80]}',
                          flush=True)
            if fetched:
                downloads += 1
                if downloads % 50 == 0:
                    self._trim()
                time.sleep(0.05)                      # gentle on the image host

    def _trim(self, keep=2500):
        """Icons folder never grows past ~2500 small files (oldest go first)."""
        try:
            files = list(self.dir.iterdir())
            if len(files) > keep:
                files.sort(key=lambda f: f.stat().st_mtime)
                for f in files[:len(files) - keep]:
                    f.unlink()
        except OSError:
            pass

    def _pump(self):
        got = False
        t0 = time.monotonic()
        while not self.ready.empty() and time.monotonic() - t0 < 0.03:
            key, im = self.ready.get()
            self.imgs[key] = ImageTk.PhotoImage(im, master=self.root)
            got = True
        if got:
            self.redraw()
            self.on_icons()
        busy = got or not self.want.empty() or not self.ready.empty()
        self.root.after(40 if busy else 200, self._pump)


class MarketBoard(tk.Frame):
    def __init__(self, parent, state):
        super().__init__(parent, bg=BG)
        self.state = state
        self.rows, self.at, self.cat = [], 0, 'all'
        self.picked = set()
        self.only_picked = False
        self.hist = board.load_history()
        self.loading = False
        self.uniques_loaded = False
        self.shown = []
        self.icons = IconLoader(self, self._draw_rows, lambda: (self._cat_icons(), self._tablet_icons(), self._slot_icons()))
        self.tipwin = None
        self.tip_row = None

        # ---- left: categories
        left = tk.Frame(self, bg=PANEL, width=px(210))
        left.pack(side='left', fill='y')
        left.pack_propagate(False)
        self.left = left
        self.bind('<Configure>', lambda e: e.widget is self and left.configure(width=px(210) if e.width >= px(980) else px(160)),
                  add='+')
        hd = tk.Frame(left, bg=PANEL)
        hd.pack(fill='x', padx=12, pady=(10, 4))
        tk.Label(hd, text='카테고리', bg=PANEL, fg=COLORS['dim'], font=FONT).pack(side='left')
        tk.Label(hd, text='아이템 수', bg=PANEL, fg=COLORS['dim'], font=FONT).pack(side='right')
        self.cat_rows = {}
        for key, ko, _how in board.CATEGORIES:
            r = tk.Frame(left, bg=PANEL, cursor='hand2', highlightthickness=1, highlightbackground=PANEL)
            r.pack(fill='x', padx=8, pady=1)
            a = tk.Label(r, text=' ' + ko, bg=PANEL, fg=COLORS['fg'], font=FONT_B, anchor='w', padx=6, pady=2,
                         compound='left')
            a.pack(side='left', fill='x', expand=True)
            b = tk.Label(r, text='', bg=PANEL, fg=COLORS['dim'], font=FONT, padx=8)
            b.pack(side='right')
            for w in (r, a, b):
                w.bind('<Button-1>', lambda _e, k=key: self.pick_cat(k))
            self.cat_rows[key] = (r, a, b)

        # ---- right: search bar, table
        right = tk.Frame(self, bg=BG)
        right.pack(side='left', fill='both', expand=True, padx=(10, 0))
        # one row, one height, one look (review 08cbb16 / user 2026-12-25: only this button row changes):
        # [🔍 search ............] [⇅ sort ▾] [☑ 체크한 것만] [⟳]
        bar = tk.Frame(right, bg=BG)
        bar.pack(fill='x', pady=(8, 4))
        ctl_h = px(34)
        self.q = tk.StringVar()
        self.q.trace_add('write', lambda *_: (self._refilter(), self._state_changed()))
        sb = tk.Frame(bar, bg=COLORS['input'], highlightthickness=1, highlightbackground=LINE, height=ctl_h)
        sb.pack(side='left', fill='x', expand=True)
        sb.pack_propagate(False)
        tk.Label(sb, text='🔍', bg=COLORS['input'], fg=COLORS['dim']).pack(side='left', padx=(8, 2))
        self.entry = tk.Entry(sb, textvariable=self.q, bg=COLORS['input'], fg=COLORS['fg'], relief='flat',
                              insertbackground=COLORS['fg'], font=FONT, width=8)
        self.entry.pack(side='left', fill='both', expand=True)
        self.hint = tk.Label(sb, text='이름으로 찾기 — 쉼표로 여러 개 (예: 신성, 엑잘)', bg=COLORS['input'],
                             fg=COLORS['dim'], font=FONT)
        self.hint.place(x=34, rely=0.5, anchor='w')
        self.entry.bind('<FocusIn>', lambda _e: self.hint.place_forget())
        self.entry.bind('<FocusOut>', lambda _e: self._hint())
        self.sort_key = board.OLD_SORTS.get(state.settings.market_sort, state.settings.market_sort)
        if self.sort_key not in dict(board.SORTS):
            self.sort_key = board.SORTS[0][0]
        self.sort = tk.StringVar(value=dict(board.SORTS)[self.sort_key])

        def chip(text, cmd, tip=''):
            f = tk.Frame(bar, bg=COLORS['button'], height=ctl_h, cursor='hand2', takefocus=1,
                         highlightthickness=1, highlightbackground=LINE, highlightcolor=COLORS['gold'])
            f.pack(side='left', padx=(6, 0))
            f.pack_propagate(False)
            lab = tk.Label(f, text=text, bg=COLORS['button'], fg=COLORS['fg'], font=FONT, padx=10, cursor='hand2')
            lab.pack(fill='both', expand=True)
            f.configure(width=lab.winfo_reqwidth() + 2)
            for w in (f, lab):
                w.bind('<Button-1>', lambda _e: cmd())
            f.bind('<Return>', lambda _e: cmd())
            f.bind('<space>', lambda _e: cmd())
            if tip:
                _Tip(f, tip)
                _Tip(lab, tip)
            f.lab = lab
            return f
        self.sort_btn = chip(f'⇅ {self.sort.get()} ▾', self._sort_menu, '정렬 바꾸기 (표 머리를 눌러도 돼요)')
        self.sort.trace_add('write', lambda *_: self._chip_text(self.sort_btn, f'⇅ {self.sort.get()} ▾'))
        # slot filter (user 2026-12-22: "아이템은 부위별로 검색"): 투구 / 장갑 / 활 ... from each item's base
        self.slot = tk.StringVar(value=getattr(state.settings, 'market_slot', '') or board.ALL_SLOTS)
        self.pick_chip = chip('☑ 체크한 것만', self._toggle_only, '체크한 아이템만 보기')
        self.pick_btn = self.pick_chip.lab
        self.refresh_chip = chip('⟳', lambda: self.refresh(force=True),
                                 '시세 새로 받기 (poe.ninja는 1시간마다 정리돼요)')
        self.refresh_chip.configure(width=ctl_h)

        # slot buttons (user 2026-12-22: "드롭다운 말고, 클릭식으로" — 전체 first, then one button per slot)
        self.slot_row = tk.Frame(right, bg=BG)
        self.slot_row.pack(fill='x', pady=(0, 4))
        self.slot_row.bind('<Configure>', lambda e: e.width != getattr(self, '_slot_w', 0) and self._slot_flow(), add='+')
        self._slot_list = None
        self._slot_chips = {}

        info = tk.Frame(right, bg=BG)
        info.pack(fill='x')
        # one short status line; where the numbers come from is on hover. Stale / failed / other-league warnings are
        # still written out here (they change what the player should trust)
        self.when = tk.Label(info, text='', bg=BG, fg=COLORS['dim'], font=(FONT[0], FONT[1] - 1), anchor='w',
                             justify='left', wraplength=px(600))   # many failed categories wrap instead of being cut
        self.when.pack(side='left')
        self.when_tip = _Tip(self.when, board.SOURCE_NOTE)
        right.bind('<Configure>', lambda e: e.widget is right and self.when.configure(
            wraplength=max(200, e.width - 10)), add='+')

        # header
        self.head = tk.Canvas(right, height=px(54), width=200, bg=PANEL, highlightthickness=0)
        self.head.pack(fill='x', pady=(6, 0))
        body = tk.Frame(right, bg=BG)
        body.pack(fill='both', expand=True)
        self.body = body
        self.sbar = ttk.Scrollbar(body, orient='vertical', command=self._yview)
        self.sbar.pack(side='right', fill='y')          # packed first: a narrow window never cuts it off
        self.cv = tk.Canvas(body, bg=BG, highlightthickness=0, width=200, height=200)
        self.cv.pack(side='left', fill='both', expand=True)
        self.cv.configure(yscrollcommand=self._yset)
        self.cv.snap_y = lambda top: round(top / row_h()) * row_h()       # restored scroll starts on a row
        self.cv.bind('<Configure>', lambda _e: (self._draw_head(), self._draw_rows()))
        for w in (self.cv,):
            w.bind('<MouseWheel>', self._wheel)
            w.bind('<Button-4>', lambda _e: self._scroll(-3))
            w.bind('<Button-5>', lambda _e: self._scroll(3))
        self.cv.bind('<Button-1>', self._click)
        self.cv.bind('<Motion>', self._hover)
        self.cv.bind('<Leave>', lambda _e: self.after(80, self._leave_check))
        self.trade_box = None
        self.bind('<Map>', lambda _e: self.refresh(), add='+')
        self.after(1500, self._warm)
        self.after(HOUR_MS, self._hourly)

    # ------------------------------------------------------------ data
    def league(self):
        return prices.ninja_league(self.state.settings.league)

    def _warm(self):
        """At app start, before the market is opened: the last saved prices (disk only, no request) go into the
        table and the icons of the rows you see first are read into memory, so opening the market shows icons at
        once (user 2026-12-21: "껐다 켰는데 또 아이콘을 새로 불러와")."""
        if self.rows or self.loading:
            return
        want = self.league()

        def work():
            # saved unique prices too (home 1.7.8: 고유 아이템 sat on "시세 받는 중" until the network answered,
            # because only the exchange tabs were read from disk at start)
            return board.load(want, uniques=True, cached_only=True)

        def done(got):
            if self.rows or self.loading or want != self.league() or not got.get('rows'):
                return
            self.rows, self.at, self.lg = got['rows'], got['at'], want
            self.cats = got.get('cats') or {}
            self.uniques_loaded = bool((self.cats.get('unique') or {}).get('at'))
            self.failed = []
            self._when()
            self._counts()
            self._cat_icons()
            self._refilter()
            top = sorted(self.rows, key=lambda r: -(r.get('stock') or 0))[:80]
            for r in board.view(self.rows, self.cat, '', self._sort_key(), self.state.settings.market_favs,
                                self.picked, False)[:30] + top:
                self.icons.get(r.get('image'), px(40))

        run_bg(self, work, done, lambda _m: None)

    def league_changed(self):
        """The league was changed in settings: hide the old league's numbers at once and load the new one
        (its own cache if fresh). A late answer for the old league is dropped (review 2026-12-21 P1)."""
        if getattr(self, 'lg', '') == self.league():
            return
        self._clear_rows()
        self.refresh()

    def _clear_rows(self):
        self.rows, self.shown, self.at, self.cats, self.failed = [], [], 0, {}, []
        self.lg = ''
        self.uniques_loaded = False
        self.tipwin and self._tip_hide()
        self._counts()
        self._refilter()

    def refresh(self, force=False):
        """Fetch what's older than an hour (or, with force, older than 5 minutes). One request per category.
        Each answer is checked against the league asked for; another league's answer is never shown."""
        want = self.league()
        if self.rows and getattr(self, 'lg', '') != want:
            self._clear_rows()
        if self.loading and getattr(self, 'loading_lg', '') == want:
            return
        if not force and self.rows and time.time() - self.at < board.HOUR:
            return
        self.loading = True
        self.loading_lg = want
        self._busy(True)
        self._req = getattr(self, '_req', 0) + 1
        req = self._req
        if not self.rows:
            self.when.configure(text=f'{want} 시세 받는 중...')
        # with the saved table already shown it stays on screen; only categories older than an hour are asked for
        uniques = self.uniques_loaded or self.cat in ('unique', 'tablets')

        def work():
            return want, board.load(want, uniques=uniques, force=force), board.feed_history()

        def done(res):
            lg, got, feed = res
            if req != self._req or lg != self.league():
                return                                # an older request or another league: drop it
            if feed:
                board.merge(self.hist, feed)          # the GitHub job's hours while this PC was off
            self.loading = False
            self._busy(False)
            self.fail_msg = ''
            self.uniques_loaded = self.uniques_loaded or uniques
            self.rows, self.at, self.lg = got['rows'], got['at'], lg
            self.cats = got.get('cats') or {}
            board.record(self.hist, lg, self.rows, got['at'] or time.time())
            board.save_history(self.hist)
            self.failed = got['failed']
            self._when()
            self._counts()
            self._cat_icons()
            self._refilter()
            if self.cat in ('unique', 'tablets') and not self.uniques_loaded:
                self.after(10, lambda: self.refresh(force=True))   # picked while the first load was running
            elif self.cat == 'tablets':
                self._show_tablets()                  # unique tablet prices just arrived

        def fail(msg):
            if req != self._req:
                return
            self.loading = False
            self._busy(False)
            self.fail_msg = msg
            self.when.configure(text=f'{want} 시세를 못 받았어요: {msg} — "⟳ 새로 받기"를 누르면 다시 받아요.')
            self._draw_rows()

        run_bg(self, work, done, fail)

    def _when(self):
        """Top line: the chosen category's own fetch time (or the oldest one for 전체), stale/failed marked."""
        lg = getattr(self, 'lg', '')
        cats = getattr(self, 'cats', {})
        mine = board.cat_status(cats, self.cat)
        text = f'ⓘ {lg} · {mine or "가장 오래된 분류 " + board.when_text(self.at)}'
        stale = [board.CAT_KO[k] for k, c in cats.items() if c.get('stale') and c.get('at')]
        if self.cat in ('all', 'fav') and stale:
            text += f' · 갱신 실패(이전 값): {", ".join(stale)}'
        failed = getattr(self, 'failed', [])
        if failed:
            text += f' · 시세 없음: {", ".join(failed)}'
        self.when.configure(text=text)

    def _hourly(self):
        if self.winfo_ismapped():
            self.refresh()
        self.after(HOUR_MS, self._hourly)

    def _counts(self):
        c = board.counts(self.rows, self.state.settings.market_favs)
        for key, (_r, _a, b) in self.cat_rows.items():
            how = dict((k, h) for k, _ko, h in board.CATEGORIES).get(key)
            if how and how[0] == 'trade':
                b.configure(text='검색')
            elif key == 'unique' and not self.uniques_loaded:
                b.configure(text='—')
            else:
                b.configure(text=f'{c.get(key, 0)}개')
        self._mark_cat()

    def _cat_icons(self):
        """A real item icon per category: the most traded item of it (user 2026-12-21 '메뉴도')."""
        best = {}
        for r in self.rows:
            if r.get('image') and (r['cat'] not in best or (r.get('stock') or 0) > (best[r['cat']].get('stock') or 0)):
                best[r['cat']] = r
        pick = dict(best)
        if best:
            pick['all'] = next((r for r in self.rows if r['en'] == 'Divine Orb'), None) or max(
                best.values(), key=lambda r: r.get('stock') or 0)
        tablets = [r for r in self.rows if r['cat'] == 'unique' and 'Tablet' in (r.get('base') or '')]
        if tablets:
            pick['tablets'] = tablets[0]
        for key, (_r, a, _b) in self.cat_rows.items():
            row = pick.get(key)
            img = self.icons.get(row.get('image'), px(24)) if row else None
            if img is not None:
                a.configure(image=img)
                a.image = img
            elif key == 'fav':
                a.configure(text=' ★ 즐겨찾기')

    def _mark_cat(self):
        for key, (r, a, b) in self.cat_rows.items():
            on = key == self.cat
            bg = '#202a3b' if on else PANEL
            r.configure(bg=bg, highlightbackground=COLORS['gold'] if on else PANEL)
            a.configure(bg=bg, fg=COLORS['gold'] if on else COLORS['fg'])
            b.configure(bg=bg)

    def _state_changed(self):
        app = getattr(self.state, 'app', None)
        if app is not None and hasattr(app, 'root'):
            from . import ui_state
            ui_state.save_soon(app)

    def pick_cat(self, key):
        self.cat = key
        self._state_changed()
        self._mark_cat()
        self._draw_head()
        if self.rows:
            self._when()
        how = dict((k, h) for k, _ko, h in board.CATEGORIES).get(key)
        if key in ('unique', 'tablets') and not self.uniques_loaded and not self.loading:
            self.refresh(force=True)                  # unique prices (also the unique tablets) load on first use
        if how and how[0] == 'trade':
            self._show_trade(key)
            return
        self._hide_trade()
        self._refilter()

    def _sort_key(self):
        return self.sort_key

    def _slot_changed(self):
        self.state.settings.market_slot = '' if self.slot.get() == board.ALL_SLOTS else self.slot.get()
        self.state.settings.save()
        self._refilter()

    def pick_slot(self, v):
        self.slot.set(v)
        self._slot_changed()

    def _slot_values(self):
        rows = [r for r in self.rows if self.cat in ('all', 'fav') or r['cat'] == self.cat]
        vals = [board.ALL_SLOTS] + board.slots(rows)
        cur = self.slot.get()
        if cur not in vals and cur != board.ALL_SLOTS:
            vals.append(cur)                      # a saved pick whose list has not loaded yet stays chosen
        if vals != self._slot_list:
            self._slot_list = vals
            for w in self.slot_row.winfo_children():
                w.destroy()
            self._slot_chips = {}
            best = {}                             # most traded item of each slot = its picture
            for r in rows:
                k = board.slot_of(r)
                if r.get('image') and (k not in best or (r.get('stock') or 0) > (best[k].get('stock') or 0)):
                    best[k] = r
            for v in (vals if len(vals) > 2 or cur != board.ALL_SLOTS else []):
                b = tk.Label(self.slot_row, text=('전체' if v == board.ALL_SLOTS else v), font=(FONT[0], FONT[1] - 1), padx=6, pady=1,
                             cursor='hand2', compound='left', highlightthickness=1)
                row = best.get(v)
                img = self.icons.get(row.get('image'), px(18)) if row else None
                if img is not None:
                    b.configure(image=img)
                    b.image = img
                b.bind('<Button-1>', lambda _e, x=v: self.pick_slot(x))
                self._slot_chips[v] = b
            self._slot_flow()
        for v, b in self._slot_chips.items():
            on = v == cur
            b.configure(bg='#3a3220' if on else COLORS['button'], fg=COLORS['gold'] if on else COLORS['fg'],
                        highlightbackground=COLORS['gold'] if on else LINE)

    def _slot_icons(self):
        if not getattr(self, '_slot_chips', None) or not any(getattr(b, 'image', None) is None for b in self._slot_chips.values()):
            return
        self._slot_list = None                    # pictures came in: build the buttons again with them
        self._slot_values()

    def _slot_flow(self):
        """Lay the slot buttons out left to right, wrapping on a narrow window."""
        width = self.slot_row.winfo_width()
        self._slot_w = width
        if width <= 1:
            width = px(800)
        x = y = line_h = 0
        for b in self._slot_chips.values():
            ww, wh = b.winfo_reqwidth(), b.winfo_reqheight()
            if x and x + ww > width:
                x, y, line_h = 0, y + line_h + 4, 0
            b.place(x=x, y=y)
            x += ww + 4
            line_h = max(line_h, wh)
        self.slot_row.configure(height=(y + line_h) if self._slot_chips else 1)

    def _busy(self, on):
        """The refresh chip while a download runs: dimmed '…', presses ignored by refresh() itself."""
        c = getattr(self, 'refresh_chip', None)
        if c is not None:
            c.lab.configure(text='…' if on else '⟳', fg=COLORS['dim'] if on else COLORS['fg'])

    @staticmethod
    def _chip_text(c, text):
        c.lab.configure(text=text)
        c.configure(width=c.lab.winfo_reqwidth() + 2)

    def _sort_menu(self):
        m = tk.Menu(self, tearoff=0, bg=COLORS['panel'], fg=COLORS['fg'], activebackground=COLORS['line'],
                    activeforeground=COLORS['gold'])
        for _k, label in board.SORTS:
            m.add_radiobutton(label=label, variable=self.sort, value=label, command=self._sort_changed)
        b = self.sort_btn
        m.tk_popup(b.winfo_rootx(), b.winfo_rooty() + b.winfo_height())

    def _sort_changed(self):
        self.sort_key = {v: k for k, v in board.SORTS}.get(self.sort.get(), 'stock:desc')
        self._sort_saved()

    def _sort_saved(self):
        self.sort.set(dict(board.SORTS).get(self.sort_key, self.sort.get()))
        self.state.settings.market_sort = self.sort_key
        self.state.settings.save()
        self._draw_head()
        self._refilter()

    def sort_by(self, col):
        """Header click: same column again flips the direction (names start A-Z, numbers high first)."""
        cur, _, way = self.sort_key.partition(':')
        if cur == col:
            way = 'asc' if way == 'desc' else 'desc'
        else:
            way = 'asc' if col == 'name' else 'desc'
        self.sort_key = f'{col}:{way}'
        self._sort_saved()

    def _change(self, r, kind):
        lg = getattr(self, 'lg', '')
        return (board.day_change(self.hist, lg, r) if kind == 'day' else board.month_change(self.hist, lg, r))[0]

    def _toggle_only(self):
        self.only_picked = not self.only_picked
        self._state_changed()
        on = self.only_picked
        self.pick_btn.configure(bg=COLORS['gold'] if on else COLORS['button'], fg='#141923' if on else COLORS['fg'])
        self.pick_chip.configure(bg=COLORS['gold'] if on else COLORS['button'])
        self._refilter()

    def _hint(self):
        if not self.q.get():
            self.hint.place(x=34, rely=0.5, anchor='w')

    def _refilter(self):
        if self.q.get():
            self.hint.place_forget()
        else:
            try:
                focus = self.focus_get()
            except (KeyError, tk.TclError):            # focus inside a combobox popdown (home log 2026-12-27)
                focus = None
            if focus is not self.entry:
                self._hint()
        self._slot_values()
        self.shown = board.view(self.rows, self.cat, self.q.get(), self._sort_key(), self.state.settings.market_favs,
                                self.picked, self.only_picked, change=self._change, slot=self.slot.get())
        self.cv.yview_moveto(0)
        self._draw_rows()

    # ------------------------------------------------------------ trade-only categories
    def _show_tablets(self):
        """서판: every tablet type by name with what it adds, one button each for the official trade search by
        type only (mods differ per tablet, so no mod filters). Unique tablets with their poe.ninja price below
        (user 2026-12-21)."""
        self._hide_trade()
        self.head.pack_forget()                       # price/volume headers mean nothing for this list
        f = tk.Frame(self.cv, bg=BG)
        self.trade_box = self.cv.create_window(0, 0, window=f, anchor='nw')
        self.tablet_icons = []
        if not hasattr(self, '_blank'):
            self._blank = tk.PhotoImage(master=self, width=px(40), height=px(40))
        tk.Label(f, text='서판은 옵션이 제각각이라 교환소 시세가 없어요. 종류별로 공식 거래소에서 싼 순서로 찾아요 (옵션 조건 없음).',
                 bg=BG, fg=COLORS['dim'], font=FONT, anchor='w', justify='left', wraplength=px(760)
                 ).pack(fill='x', padx=10, pady=(8, 6))
        lg, kr = self.league(), self.state.settings.korean_trade

        def row(parent, img_url, title, sub, url, price=''):
            r = tk.Frame(parent, bg=PANEL, highlightthickness=1, highlightbackground=LINE)
            r.pack(fill='x', padx=10, pady=2)
            ic = tk.Label(r, bg=PANEL, image=self._blank)     # an image label: size in pixels, not text lines
            ic.pack(side='left', padx=(10, 8), pady=6)
            self.tablet_icons.append((ic, img_url))
            txt = tk.Frame(r, bg=PANEL)
            txt.pack(side='left', fill='x', expand=True)
            tk.Label(txt, text=title, bg=PANEL, fg=COLORS['fg'], font=FONT_B, anchor='w').pack(fill='x')
            tk.Label(txt, text=sub, bg=PANEL, fg=COLORS['dim'], font=(FONT[0], FONT[1] - 1), anchor='w').pack(fill='x')
            b = tk.Label(r, text='거래소에서 찾기 ↗', bg=COLORS['button'], fg=COLORS['fg'], font=FONT, padx=10, pady=4,
                         cursor='hand2')
            b.pack(side='right', padx=10)
            b.bind('<Button-1>', lambda _e: url and webbrowser.open(url))
            if price:
                tk.Label(r, text=price, bg=PANEL, fg=COLORS['gold'], font=FONT_B).pack(side='right', padx=10)

        for t in board.tablet_bases():
            sub = (t['effect'] if t.get('ko') else f'{t["en"]} · {t["effect"]}') + (f' · {t["uses"]}회 사용' if t.get('uses') else '')
            row(f, t['image'], t['ko'], sub, board.base_search_url(t['en'], lg, kr, normal=False))
        tk.Label(f, text='고유 서판 (poe.ninja 시세)', bg=BG, fg=COLORS['gold'], font=FONT_B, anchor='w'
                 ).pack(fill='x', padx=10, pady=(12, 4))
        uniq = sorted((r for r in self.rows if r['cat'] == 'unique' and 'Tablet' in (r.get('base') or '')),
                      key=lambda r: -(board.in_units(r)[1] or 0))
        if uniq:
            for u in uniq:
                a, b = board.price_texts(u)
                base_ko = datastore.en_to_ko_names().get(u['base'], u['base'])
                row(f, u.get('image'), u.get('ko') or u['en'], (base_ko if u.get('ko') else f'{u["en"]} · {base_ko}'),
                    board.unique_search_url(u['en'], u['base'], lg, kr),
                    price=f'{b} 디바인 · {a} 엑잘')
        elif self.uniques_loaded:
            tk.Label(f, text='고유 서판 시세가 없어요.', bg=BG, fg=COLORS['dim'], font=FONT).pack(anchor='w', padx=10)
        else:
            b = tk.Label(f, text='고유 서판 시세 불러오기', bg=COLORS['button'], fg=COLORS['fg'], font=FONT, padx=10,
                         pady=4, cursor='hand2')
            b.pack(anchor='w', padx=10)
            b.bind('<Button-1>', lambda _e: self.refresh(force=True))
        f.update_idletasks()
        self.cv.itemconfigure(self.trade_box, width=max(400, self.cv.winfo_width()))
        self.shown = []
        self.cv.delete('row')
        self.cv.configure(scrollregion=(0, 0, 1, f.winfo_reqheight() + 10))
        def wheel_all(w):
            w.bind('<MouseWheel>', self._wheel)
            w.bind('<Button-4>', lambda _e: self._scroll(-3))
            w.bind('<Button-5>', lambda _e: self._scroll(3))
            for ch in w.winfo_children():
                wheel_all(ch)
        wheel_all(f)
        self._tablet_icons()

    def _tablet_icons(self):
        for lab, url in getattr(self, 'tablet_icons', []):
            try:
                img = self.icons.get(url, px(40))
                if img is not None and lab.cget('image') == str(self._blank):
                    lab.configure(image=img)
            except tk.TclError:
                pass

    def _show_trade(self, key):
        if key == 'tablets':
            self._show_tablets()
            return
        self._hide_trade()
        self.head.pack_forget()
        f = tk.Frame(self.cv, bg=PANEL, padx=20, pady=16)
        self.trade_box = self.cv.create_window(10, 10, window=f, anchor='nw')
        what = '서판' if key == 'tablets' else '일반 베이스'
        tk.Label(f, text=f'{what}는 교환소 시세가 없어요 — 공식 거래소 등록가로 찾아요', bg=PANEL, fg=COLORS['fg'],
                 font=FONT_B).pack(anchor='w')
        tk.Label(f, text=('옵션 붙은 서판·장비는 게임에서 아이템에 마우스를 올리고 F7을 누르면 비슷한 매물을 찾아요. '
                          '여기서는 이름으로 바로 검색해요 (브라우저).'),
                 bg=PANEL, fg=COLORS['dim'], font=FONT, wraplength=px(700), justify='left').pack(anchor='w', pady=(4, 10))
        row = tk.Frame(f, bg=PANEL)
        row.pack(anchor='w')
        tk.Label(row, text='이름 (한글/영어):', bg=PANEL, fg=COLORS['fg'], font=FONT).pack(side='left')
        name = tk.StringVar(value='방사능 노출 서판' if key == 'tablets' else '')
        tk.Entry(row, textvariable=name, width=28, bg=COLORS['input'], fg=COLORS['fg'], relief='flat',
                 insertbackground=COLORS['fg'], font=FONT).pack(side='left', padx=6, ipady=4)
        ilvl = tk.StringVar(value='')
        if key == 'bases':
            tk.Label(row, text='아이템 레벨 이상:', bg=PANEL, fg=COLORS['fg'], font=FONT).pack(side='left')
            tk.Entry(row, textvariable=ilvl, width=5, bg=COLORS['input'], fg=COLORS['fg'], relief='flat',
                     insertbackground=COLORS['fg'], font=FONT).pack(side='left', padx=6, ipady=4)
        msg = tk.Label(f, text='', bg=PANEL, fg=COLORS['warn'], font=FONT)

        def go():
            lv = ilvl.get().strip()
            url = board.base_search_url(name.get(), self.league(), self.state.settings.korean_trade,
                                        int(lv) if lv.isdigit() else None, normal=(key == 'bases'))
            if not url:
                msg.configure(text='그 이름의 베이스를 못 찾았어요. 게임에 보이는 이름 그대로 적어 주세요.')
                return
            msg.configure(text='')
            webbrowser.open(url)

        tk.Button(row, text='공식 거래소에서 찾기', command=go, bg=COLORS['gold'], fg='#141923', relief='flat',
                  font=FONT_B, padx=12, pady=3, cursor='hand2').pack(side='left', padx=8)
        msg.pack(anchor='w', pady=(8, 0))
        self.shown = []
        self.cv.delete('row')
        self.cv.configure(scrollregion=(0, 0, 1, 1))

    def _hide_trade(self):
        if not self.head.winfo_manager():
            self.head.pack(fill='x', pady=(6, 0), before=self.body)
        if self.trade_box is not None:
            w = self.cv.nametowidget(self.cv.itemcget(self.trade_box, 'window'))
            self.cv.delete(self.trade_box)
            w.destroy()
            self.trade_box = None

    # ------------------------------------------------------------ drawing
    def _cols(self):
        """Columns measured from the right edge, so a narrow window keeps every number visible: the month
        column goes first, then the week column, and the spacing tightens (1.4.9: 50 % window on 1080p).
        Laid out at the 1280x800 size, then grown with the window size (px) like the letters."""
        real = max(px(420), self.cv.winfo_width())
        w = real / UI['scale']
        tight = w < 800
        c = {'star': 22, 'chk': 52, 'icon': 92, 'name': 122, 'w': w}
        x = w - 14
        c['stock'] = x
        x -= 84 if tight else 120
        step = 88 if tight else 100
        c['month_on'] = w >= 1050
        c['week_on'] = w >= 640
        for k in ('day', 'week', 'month'):
            c[k] = x - 42
            if k == 'day' or (k == 'week' and c['week_on']) or (k == 'month' and c['month_on']):
                x -= step
        c['dv'] = x - 6
        c['ex'] = x - (92 if tight else 110)
        c['name_w'] = max(60, c['ex'] - 84 - c['name'])
        c = {k: (px(v) if isinstance(v, (int, float)) and not isinstance(v, bool) else v) for k, v in c.items()}
        c['w'] = real
        return c

    def _draw_head(self):
        c = self._cols()
        h = self.head
        h.delete('all')
        col, _, way = self.sort_key.partition(':')
        arrow = ' ▼' if way == 'desc' else ' ▲'

        def head(x, y, text, key, anchor='center', dim=False):
            on = key == col
            t = h.create_text(x, y, text=text + (arrow if on else ''), anchor=anchor, font=FONT_B if not dim else FONT,
                              fill=COLORS['gold'] if on else (COLORS['dim'] if dim else COLORS['fg']))
            h.tag_bind(t, '<Button-1>', lambda _e, k=key: self.sort_by(k))
            h.tag_bind(t, '<Enter>', lambda _e: h.configure(cursor='hand2'))
            h.tag_bind(t, '<Leave>', lambda _e: h.configure(cursor=''))

        h.create_text(c['star'], px(27), text='☆', fill=COLORS['dim'], font=FONT_B)
        head(c['name'], px(27), '아이템', 'name', 'w')
        head(c['ex'], px(27), '엑잘 가격', 'price', 'e')
        head(c['dv'], px(27), '디바인 가격', 'price', 'e')
        left = c['month'] if c['month_on'] else c['week'] if c['week_on'] else c['day']
        h.create_text((left + c['day']) // 2, px(14), text='시세 흐름 · 각 기간 전 대비 (눌러서 정렬)' if c['month_on'] else '시세 흐름 (눌러서 정렬)'
                      if c['week_on'] else '시세 흐름', fill=COLORS['fg'],
                      font=FONT_B)
        h.create_line(left - px(40), px(25), c['day'] + px(40), px(25), fill=LINE)
        for k, t in (('month', '한 달 전'), ('week', '일주일 전'), ('day', '하루 전')):
            if c.get(k + '_on', True):
                head(c[k], px(40), t, k, dim=True)
        head(c['stock'], px(27), '매물 수' if self.cat == 'unique' else '거래량 (하루)', 'stock', 'e')

    def _yview(self, *a):
        self.cv.yview(*a)
        self._draw_rows()

    def _yset(self, a, b):
        self.sbar.set(a, b)

    def _scroll(self, n):
        self.cv.yview_scroll(n, 'units')
        self._draw_rows()

    def _wheel(self, e):
        self._scroll(-3 if e.delta > 0 else 3)

    def _draw_rows(self):
        if self.trade_box is not None:
            return
        cv = self.cv
        cv.delete('row')
        c = self._cols()
        ROW_H = row_h()
        total = len(self.shown) * ROW_H
        cv.configure(scrollregion=(0, 0, c['w'], max(total, 1)), yscrollincrement=ROW_H // 3)
        if not self.shown:
            if self.loading:
                txt = ('고유 아이템 시세를 처음 받는 중이에요 (10~20초). 다음부터는 저장된 시세가 바로 나와요.'
                       if self.cat in ('unique', 'tablets') else '시세 받는 중...')
            elif self.rows:
                txt = '검색에 맞는 아이템이 없어요.'
            elif getattr(self, 'fail_msg', ''):
                txt = f'시세를 못 받았어요: {self.fail_msg}\n오른쪽 위 "⟳ 새로 받기"를 누르면 다시 받아요.'
            else:
                txt = ''
            cv.create_text(c['w'] // 2, px(60), text=txt, fill=COLORS['dim'], font=FONT, tags='row')
            return
        top = cv.canvasy(0)
        first = max(0, int(top // ROW_H) - 1)
        last = min(len(self.shown), first + int(cv.winfo_height() // ROW_H) + 3)
        favs = set(self.state.settings.market_favs)
        lg = getattr(self, 'lg', '')
        for i in range(first, last):
            r = self.shown[i]
            y = i * ROW_H
            mid = y + ROW_H // 2
            picked = r['id'] in self.picked
            cv.create_rectangle(0, y + 1, c['w'], y + ROW_H - 1, fill='#1a2232' if picked else PANEL,
                                outline='', tags='row')
            cv.create_line(0, y + ROW_H - 1, c['w'], y + ROW_H - 1, fill=LINE, tags='row')
            cv.create_text(c['star'], mid, text='★' if r['id'] in favs else '☆',
                           fill=COLORS['gold'] if r['id'] in favs else COLORS['dim'], font=(FONT[0], 14),
                           tags=('row', f'star:{i}'))
            k8 = px(8)
            cv.create_rectangle(c['chk'] - k8, mid - k8, c['chk'] + k8, mid + k8, outline=COLORS['dim'],
                                fill=COLORS['gold'] if picked else '', tags=('row', f'chk:{i}'))
            img = self.icons.get(r.get('image'), px(40))
            if img is not None:
                cv.create_image(c['icon'], mid, image=img, tags='row')
            ko = r.get('ko') or r['en']
            cv.create_text(c['name'], mid - px(9), text=fit_text(ko + (' (타락)' if r.get('corrupted') else ''), FONT_B,
                                                             c['name_w']),
                           fill=COLORS['fg'], font=FONT_B, anchor='w', tags='row')
            sub = ''                              # no English alias under a Korean name (user: no English on screen;
            if r.get('base'):                     # English names still find the row in the search box)
                from .. import datastore
                bko = datastore.ko_name(r['base']) or r['base']      # base in Korean (user: no English on screen)
                sub = f'{bko} · {sub}' if sub else bko
            cv.create_text(c['name'], mid + px(11), text=fit_text(sub, (FONT[0], FONT[1] - 1), c['name_w']), fill=COLORS['dim'], font=(FONT[0], FONT[1] - 1),
                           anchor='w', tags='row')
            a, b = board.price_texts(r)
            ex, dv = board.in_units(r)
            big = (FONT[0], FONT[1] + 1)
            cv.create_text(c['ex'], mid, text=a, anchor='e', tags='row',          # prices one size up (review)
                           fill=COLORS['fg'], font=big + ('bold',) if dv is not None and dv < 1 else big)
            cv.create_text(c['dv'], mid, text=b, anchor='e', tags='row',
                           fill=COLORS['fg'], font=big + ('bold',) if dv is not None and dv >= 1 else big)
            if c['month_on']:
                mon, mpts = board.month_change(self.hist, lg, r)
                self._trend(c['month'], mid, mon, mpts)
            if c['week_on']:
                self._trend(c['week'], mid, r.get('week'), board.week_points(r))
            day, dpts = board.day_change(self.hist, lg, r)
            self._trend(c['day'], mid, day, dpts)
            st = r.get('stock')
            cv.create_text(c['stock'], mid, text=(f'{st:,}+' if st >= 10000 and r['cat'] == 'unique' else f'{st:,}')
                           if isinstance(st, int) else '—', fill=COLORS['fg'],
                           font=FONT, anchor='e', tags='row')

    def _trend(self, x, mid, pct, pts):
        cv = self.cv
        if pct is None and len(pts) < 2:
            cv.create_text(x, mid, text='—', fill=COLORS['dim'], font=FONT, tags='row')
            return
        col = UP if (pct or 0) >= 0 else DOWN
        if len(pts) >= 2:
            lo, hi = min(pts), max(pts)
            span = (hi - lo) or 1
            w, h = px(64), px(18)
            xy = []
            for k, p in enumerate(pts):
                xy += [x - w // 2 + k * w / (len(pts) - 1), mid - px(4) - (p - lo) / span * h]
            cv.create_line(*xy, fill=col, width=1.6, tags='row')
            cv.create_oval(xy[-2] - 2.5, xy[-1] - 2.5, xy[-2] + 2.5, xy[-1] + 2.5, fill=col, outline='', tags='row')
        if pct is not None:
            arrow = '▲' if pct >= 0 else '▼'
            cv.create_text(x, mid + px(14), text=f'{arrow} {"+" if pct >= 0 else "−"}{abs(pct):.1f}%', fill=col, font=FONT_B,
                           tags='row')

    def _row_at(self, e):
        i = int(self.cv.canvasy(e.y) // row_h())
        c = self._cols()
        if 0 <= i < len(self.shown) and e.x >= c['icon'] - px(24):
            return i
        return None

    def _hover(self, e):
        i = self._row_at(e)
        if i is None:
            self._tip_hide()
            return
        if self.tip_row != i:
            self._tip_hide()
            self.tip_row = i
            self._tip_job = self.after(350, lambda: self._tip_show(i))
        elif self.tipwin is not None:
            self._tip_place(e.x_root, e.y_root)

    def _leave_check(self):
        """Hide only when the mouse really left the table (a card popping up next to it is not leaving)."""
        try:
            under = self.winfo_containing(self.winfo_pointerx(), self.winfo_pointery())
        except (tk.TclError, KeyError):
            under = None
        if under is not self.cv:
            self._tip_hide()

    def _tip_hide(self):
        job = getattr(self, '_tip_job', None)
        if job:
            self.after_cancel(job)
            self._tip_job = None
        if self.tipwin is not None:
            self.tipwin.destroy()
            self.tipwin = None
        self.tip_row = None

    def _tip_place(self, x, y):
        w = self.tipwin
        w.update_idletasks()
        sw, sh = w.winfo_screenwidth(), w.winfo_screenheight()
        tw, th = w.winfo_reqwidth(), w.winfo_reqheight()
        nx = x + 18 if x + 18 + tw < sw else x - tw - 18
        ny = min(max(0, y + 12), max(0, sh - th - 8))
        w.geometry(f'+{nx}+{ny}')

    def _tip_show(self, i):
        self._tip_job = None
        if i >= len(self.shown) or self.tip_row != i:
            return
        d = board.card(self.shown[i])
        w = tk.Toplevel(self)
        w.overrideredirect(True)
        w.attributes('-topmost', True)
        outer = tk.Frame(w, bg='#3a4a66', padx=1, pady=1)
        outer.pack()
        f = tk.Frame(outer, bg='#121a29', padx=14, pady=10)
        f.pack()
        top = tk.Frame(f, bg='#121a29')
        top.pack(fill='x')
        img = self.icons.get(d['image'], px(52)) or self.icons.get(d['image'], px(40))
        if img is not None:
            tk.Label(top, image=img, bg='#121a29').pack(side='left', padx=(0, 10))
        nm = tk.Frame(top, bg='#121a29')
        nm.pack(side='left', anchor='n')
        tk.Label(nm, text=d['name'], bg='#121a29', fg=COLORS['fg'], font=(FONT_B[0], FONT_B[1] + 3, 'bold'),
                 anchor='w').pack(anchor='w')
        tk.Label(nm, text=d['kind'], bg='#121a29',
                 fg=COLORS['dim'], font=FONT, anchor='w').pack(anchor='w')
        pr = tk.Frame(top, bg='#121a29', padx=12, highlightthickness=0)
        pr.pack(side='right', anchor='n')
        tk.Frame(top, bg=LINE, width=1).pack(side='right', fill='y', padx=(12, 0))
        tk.Label(pr, text=f'{d["ex"]} 엑잘', bg='#121a29', fg=COLORS['fg'], font=FONT_B, anchor='e').pack(anchor='e')
        tk.Label(pr, text=f'{d["dv"]} 디바인', bg='#121a29', fg=COLORS['fg'], font=FONT_B, anchor='e').pack(anchor='e')
        if d['stock']:
            tk.Label(pr, text=d['stock'], bg='#121a29', fg=COLORS['dim'], font=FONT, anchor='e').pack(anchor='e')
        tr = d.get('trend')
        if tr:                                       # 시세 흐름 in words, under the price
            tk.Label(pr, text=tr['text'], bg='#121a29', font=FONT_B, anchor='e',
                     fg={'up': COLORS['good'], 'down': COLORS['bad']}.get(tr['style'], COLORS['dim'])).pack(anchor='e')
        for title, body in (('효과', '\n'.join(d['effect'])), ('사용 방법', d['use'])):
            if not body:
                continue
            tk.Frame(f, bg=LINE, height=1).pack(fill='x', pady=(8, 6))
            tk.Label(f, text=title, bg='#121a29', fg=COLORS['dim'], font=FONT, anchor='w').pack(anchor='w')
            tk.Label(f, text=body, bg='#121a29', fg=COLORS['fg'], font=FONT, anchor='w', justify='left',
                     wraplength=px(430)).pack(anchor='w', padx=(8, 0), pady=(2, 0))
        tk.Frame(f, bg=LINE, height=1).pack(fill='x', pady=(8, 4))
        tk.Label(f, text=d['note'], bg='#121a29', fg='#7d8799', font=(FONT[0], FONT[1] - 1), anchor='w').pack(anchor='w')
        self.tipwin = w
        self._tip_place(self.winfo_pointerx(), self.winfo_pointery())

    def _click(self, e):
        for item in self.cv.find_overlapping(e.x - 1, self.cv.canvasy(e.y) - 1, e.x + 1, self.cv.canvasy(e.y) + 1):
            for t in self.cv.gettags(item):
                if t.startswith('star:'):
                    r = self.shown[int(t[5:])]
                    favs = list(self.state.settings.market_favs)
                    favs.remove(r['id']) if r['id'] in favs else favs.append(r['id'])
                    self.state.settings.market_favs = favs
                    self.state.settings.save()
                    self._counts()
                    self._draw_rows()
                    return
                if t.startswith('chk:'):
                    r = self.shown[int(t[4:])]
                    self.picked.symmetric_difference_update({r['id']})
                    self._state_changed()
                    self._draw_rows()
                    return


HOUR_MS = 3600 * 1000
