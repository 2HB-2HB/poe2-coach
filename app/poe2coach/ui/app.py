"""Main window: one tab per feature, plus the global hotkeys."""
from __future__ import annotations

import re
import time
import sys
import threading
from pathlib import Path
import tkinter as tk
from tkinter import ttk, messagebox

from .. import APP_NAME, VERSION, paths
from ..win import winapi
from .common import UI, px, AppState, COLORS, FONT, pump_results, run_bg, hotkey_for, hotkey_sheet, fmt
from .page_build import BuildPage
from .page_guide import GuidePage
from .page_item import ItemPage
from .page_craft import CraftPage
from .page_gem import GemPage
from .page_passive import PassivePage
from .page_atlas import AtlasPage
from .page_market import MarketPage
from .page_patch import PatchPage
from .page_tips import TipsPage
from .page_temple import TemplePage
from .page_waystone import WaystonePage
from .page_design import DesignPage
from .page_settings import SettingsPage


def _same_who(a, b):
    """Two reads name the same character (class, and ascendancy when both have one)."""
    return a.get('class') == b.get('class') and (not a.get('asc') or not b.get('asc') or a['asc'] == b['asc'])


def _panel_stats(rows, ctx):
    """The character window's numbers from this picture's OCR boxes ({} when it isn't that window)."""
    from .. import char_panel
    try:
        height = (ctx[5] - ctx[3]) if ctx and len(ctx) > 5 and ctx[5] > ctx[3] else 1440
        return char_panel.read(rows or [], height)
    except Exception as exc:                            # never lose the level because of the stats
        print(f'[read] F6 window stats failed: {str(exc)[:80]}', flush=True)
        return {}


_SHOT_LOCK = threading.Lock()   # whole-window OCR memo / priced-reward marks are per picture (F6 workers)
_SHOT_KEEP = 3                  # a few recent pictures: overlapping presses each keep their own

PAGES = [BuildPage, GuidePage, ItemPage, CraftPage, GemPage, PassivePage, AtlasPage, WaystonePage, TemplePage, MarketPage, PatchPage, TipsPage, DesignPage, SettingsPage]
# few top tabs, the pages as small tabs inside them (11 tabs in a row did not fit a small window)
GROUPS = [('빌드', 'build', [BuildPage, TipsPage, GemPage, DesignPage]),
          ('아이템·제작', 'craft', [ItemPage, CraftPage, MarketPage]),
          ('트리', 'tree', [PassivePage, AtlasPage, WaystonePage, TemplePage]),
          ('설정·기타', 'settings', [SettingsPage, PatchPage])]
# made but not in the menu (user 2026-12-28 "레벨가이드는 없애자"): its saved ticks / private guide file stay, and
# the level/zone hooks still feed it, so bringing it back is one line here
HIDDEN = [GuidePage]


def dark_title_bar(root):
    """Windows 10 (20H1+) / 11: dark title bar to match the app (DWMWA_USE_IMMERSIVE_DARK_MODE). Ignored
    elsewhere or when Windows refuses (older builds, high-contrast mode keeps the system look)."""
    if sys.platform != 'win32':
        return
    try:
        import ctypes
        hwnd = ctypes.windll.user32.GetParent(root.winfo_id()) or root.winfo_id()
        on = ctypes.c_int(1)
        for attr in (20, 19):                   # 20 on current builds, 19 on early Windows 10 builds
            if ctypes.windll.dwmapi.DwmSetWindowAttribute(hwnd, attr, ctypes.byref(on), ctypes.sizeof(on)) == 0:
                break
    except Exception as exc:
        print(f'[app] dark title bar not set: {str(exc)[:60]}', flush=True)


def _theme(root):
    from .common import widen_comboboxes
    widen_comboboxes()
    """Dark navy theme: blocks told apart by brightness, thin quiet borders (ChatGPT UI review 2026-12-18),
    gold only for the selected tab and the one main action."""
    st = ttk.Style(root)
    st.theme_use('clam')
    bg, fg, panel, line = COLORS['bg'], COLORS['fg'], COLORS['panel'], COLORS['line']
    btn, btn_hi, inp = COLORS['button'], COLORS['button_hi'], COLORS['input']
    root.configure(bg=bg)
    st.configure('.', background=bg, foreground=fg, fieldbackground=inp, font=FONT,
                 bordercolor=line, lightcolor=panel, darkcolor=panel, troughcolor=bg, focuscolor=COLORS['gold'])
    st.configure('TFrame', background=bg)
    st.configure('TNotebook', background=bg, borderwidth=0, bordercolor=line, lightcolor=bg, darkcolor=bg)
    st.configure('TNotebook.Tab', background=panel, foreground=COLORS['dim'], padding=(px(14), px(6)), bordercolor=line,
                 lightcolor=panel, darkcolor=panel)
    st.map('TNotebook.Tab', background=[('selected', '#2b2a24')], foreground=[('selected', COLORS['gold'])],
           lightcolor=[('selected', '#2b2a24')], focuscolor=[('selected', '#2b2a24'), ('!selected', panel)])
    st.configure('Sub.TNotebook', background=bg, borderwidth=0, lightcolor=bg, darkcolor=bg)
    st.configure('Sub.TNotebook.Tab', background=bg, foreground=COLORS['dim'], padding=(px(9), px(4)), bordercolor=bg,
                 lightcolor=bg, darkcolor=bg)
    st.map('Sub.TNotebook.Tab', background=[('selected', panel)], foreground=[('selected', COLORS['gold'])],
           bordercolor=[('selected', line)])
    st.configure('TButton', background=btn, foreground=fg, padding=(px(8), px(4)), bordercolor=line, lightcolor=btn,
                 darkcolor=btn, focuscolor=btn)
    st.configure('Chip.TButton', padding=(px(8), px(2)))   # compact quick-pick row (craft presets fit one line)
    st.configure('Tool.TButton', padding=(px(4), 0))      # small button beside a box: same height as the box
    st.map('TButton', background=[('active', btn_hi), ('pressed', btn_hi)], lightcolor=[('active', btn_hi)],
           darkcolor=[('active', btn_hi)], bordercolor=[('focus', COLORS['gold'])])
    st.configure('TLabelframe', background=bg, bordercolor=line, lightcolor=bg, darkcolor=bg)
    st.configure('TLabelframe.Label', background=bg, foreground=COLORS['gold'])
    st.configure('Treeview', background=inp, fieldbackground=inp, foreground=fg, rowheight=px(22), bordercolor=line)
    st.configure('Treeview.Heading', background=panel, foreground=fg, bordercolor=line, lightcolor=panel,
                 darkcolor=panel)
    # clam paints a hovered heading near-white (the blank heading in the user's screenshot): keep it dark
    st.map('Treeview.Heading', background=[('pressed', btn_hi), ('active', btn_hi)],
           foreground=[('active', fg)], lightcolor=[('active', btn_hi)])
    st.map('Treeview', background=[('selected', '#4a3f2a')])
    st.configure('TCombobox', fieldbackground=inp, foreground=fg, background=btn, arrowcolor=fg,
                 selectbackground=inp, selectforeground=fg, bordercolor=line, lightcolor=inp, darkcolor=inp)
    # readonly comboboxes (단계, 제작법, 예산...) were grey on light grey: keep them dark with light text
    st.map('TCombobox',
           fieldbackground=[('readonly', inp), ('disabled', panel)],
           foreground=[('readonly', fg), ('disabled', COLORS['dim'])],
           background=[('readonly', btn), ('active', btn_hi)],
           selectbackground=[('readonly', inp)],
           selectforeground=[('readonly', fg)],
           arrowcolor=[('disabled', COLORS['dim'])],
           bordercolor=[('focus', COLORS['gold'])])
    st.configure('TSpinbox', fieldbackground=inp, foreground=fg, arrowcolor=fg, background=btn, bordercolor=line,
                 lightcolor=inp, darkcolor=inp)
    st.configure('TCheckbutton', background=bg, foreground=fg, indicatorbackground=inp, indicatorforeground=fg,
                 focuscolor=bg)
    st.map('TCheckbutton', background=[('active', bg)])
    st.configure('TRadiobutton', background=bg, foreground=fg, indicatorbackground=inp, indicatorforeground=fg,
                 focuscolor=bg)                     # no dotted focus ring (user screenshot)
    st.map('TRadiobutton', background=[('active', bg)])
    st.configure('TEntry', fieldbackground=inp, foreground=fg, insertcolor=fg, bordercolor=line, lightcolor=inp,
                 darkcolor=inp)
    st.map('TEntry', bordercolor=[('focus', COLORS['gold'])])
    for sb in ('Vertical.TScrollbar', 'Horizontal.TScrollbar'):
        st.configure(sb, background=panel, troughcolor=bg, bordercolor=bg, lightcolor=panel, darkcolor=panel,
                     arrowcolor=COLORS['dim'], gripcount=0)
        st.map(sb, background=[('active', btn_hi)])
    root.option_add('*TCombobox*Listbox.background', inp)
    root.option_add('*TCombobox*Listbox.foreground', fg)
    root.option_add('*Listbox.background', inp)
    root.option_add('*Listbox.foreground', fg)
    root.option_add('*Listbox.selectBackground', '#4a3f2a')
    root.option_add('*Listbox.borderWidth', 0)
    root.option_add('*Listbox.highlightThickness', 1)
    root.option_add('*Listbox.highlightBackground', line)
    root.option_add('*Listbox.highlightColor', COLORS['gold'])
    root.option_add('*Text.highlightThickness', 1)
    root.option_add('*Text.highlightBackground', line)
    root.option_add('*Text.highlightColor', line)
    root.option_add('*Font', FONT)



def copy_item_once(root, ctx, restore, then, wait_ms=80, tries=14, advanced=True):
    """One F7/F10 press: send ONE copy key to the game (F7 price: Ctrl+C, which the 1.0 client also does for
    stackable currency; F10 craft: Ctrl+Alt+C for the mod tiers; never both, never a retry), wait until Windows' clipboard change counter moves
    (looking at the counter reads no content), then read the clipboard ONCE. Copying the same item twice still
    works (the counter moves even when the text is the same). Only with restore=True (setting, off by default)
    is the old clipboard read first and put back afterwards: that is a second read, so it is opt-in."""
    prev = winapi.read_clipboard(root) if restore else None
    hold = {'n': 12}

    def send():
        # wait (max ~0.5 s) until F7/F10 is let go: with the F-key still held the game sees Ctrl+Alt+F7+C
        # and sometimes copies nothing (home log 1.0.39: 3 of 6 presses left the clipboard unchanged)
        if hold['n'] > 0 and winapi.fkeys_down():
            hold['n'] -= 1
            root.after(40, send)
            return
        seq = winapi.clipboard_seq()
        if not winapi.send_copy(ctx, advanced=advanced):
            then('')                                # game not in front: nothing sent, nothing more read
            return
        start(seq)

    def start(seq):
        left = {'n': tries}

        def look():
            moved = seq is None or winapi.clipboard_seq() != seq
            if not moved and left['n'] > 0:
                left['n'] -= 1
                root.after(wait_ms, look)
                return
            print(f'[hotkey] copy: clipboard {"changed" if moved else "unchanged"}', flush=True)
            if not moved:
                print(f'[hotkey] copy did nothing: {winapi.copy_diag()}', flush=True)
                print('[hotkey] clipboard did not change after the copy key (mouse not on an item, or the game runs as '
                      'administrator and Windows blocks the key)', flush=True)
            text = winapi.read_clipboard(root) if moved else ''
            if restore and prev:
                try:
                    root.clipboard_clear()
                    root.clipboard_append(prev)
                except tk.TclError:
                    pass
            then(text)
        root.after(wait_ms, look)
    send()


def start_watchdog(app, limit=5.0):
    """Home 2026-12-24 (1.9.5): F6/F7 presses sat unhandled for ~70 s, then ran all at once. When the window loop
    stops ticking for `limit` s, log once where it is stuck (code lines only, never screen/clipboard text) and how
    long it lasted."""
    import sys
    import threading
    import time
    import traceback
    main = threading.main_thread().ident

    def run():
        stuck_since = None
        while True:
            time.sleep(1.0)
            last = getattr(app, '_alive', None)
            if last is None:
                continue
            idle = time.monotonic() - last
            if idle >= limit and stuck_since is None:
                stuck_since = last
                frame = sys._current_frames().get(main)
                where = ''.join(traceback.format_stack(frame)[-8:]) if frame else '?'
                print(f'[ui] window loop busy {idle:.0f}s, stuck at:\n{where}', flush=True)
            elif idle < 1.0 and stuck_since is not None:
                print(f'[ui] window loop back after {time.monotonic() - stuck_since:.0f}s', flush=True)
                stuck_since = None
    t = threading.Thread(target=run, name='ui-watchdog', daemon=True)
    t.start()
    return t


TAG_KEYS = ('en', 'label', 'box', 'count', 'count_read', 'guess', 'score', 'total', 'price', 'best', 'ambiguous')


def _region(tags):
    boxes = [g['box'] for g in tags if g.get('box')]
    if not boxes:
        return None
    return [min(b[0] for b in boxes), min(b[1] for b in boxes), max(b[2] for b in boxes), max(b[3] for b in boxes)]


def temple_tags(recs, diamond, kr):
    """Gold tags for the suggested temple cells: one tag per cell, so two suggestions on the same cell never hide
    each other ("1 길 · 3 보물 금고실")."""
    by_cell = {}
    for i, rec in enumerate(recs, 1):
        by_cell.setdefault(rec['cell'], []).append((i, rec['card']))
    return [{'label': ' · '.join(f'{i} {kr(card)}' for i, card in items), 'price': '', 'best': items[0][0] == 1,
             'at': tuple(int(v) for v in diamond.centre(*cell))} for cell, items in by_cell.items()]


def note_capture(app, **facts):
    """Add what this press found to its F6 record (local file only, never log.txt)."""
    rec = getattr(app, '_rec', None)
    if rec is not None:
        try:
            rec.add(**facts)
        except Exception:
            pass


# One "창 크기" choice, picked like a monitor resolution; letters and UI grow with it (user 2026-12-21).
SIZES = ((1280, 800), (1440, 900), (1600, 1000), (1680, 1050), (1920, 1080), (1920, 1200), (2240, 1400),
         (2560, 1440), (2560, 1600))
MIN_W, MIN_H = SIZES[0]     # smallest window; the layout was made for it (letters at 100 %)


def size_text(wh) -> str:
    return f'{wh[0]}x{wh[1]}'


def parse_size(text):
    m = re.fullmatch(r'(\d+)x(\d+)', (text or '').strip())
    return (int(m.group(1)), int(m.group(2))) if m else None


def size_fits(root, wh) -> bool:
    return wh[0] <= root.winfo_screenwidth() and wh[1] <= root.winfo_screenheight() - 40


def sizes_for(root) -> list:
    """The sizes that fit this screen (1280x800 always)."""
    return [wh for wh in SIZES if wh == SIZES[0] or size_fits(root, wh)]


def auto_size(root):
    """First start: 1280x800 on a 1080p screen (the user's pick); a bigger screen with Windows scaling turned up
    (e.g. 4K at 150 %) starts at the size nearest to that scaling that fits."""
    try:
        win = root.winfo_fpixels('1i') / 96.0
    except tk.TclError:
        win = 1.0
    win = max(1.0, min(win, root.winfo_screenheight() / 1080.0))
    ok = sizes_for(root)
    return min(ok, key=lambda wh: (abs(size_scale(wh) - win), -wh[0]))


def size_of(root, st):
    wh = parse_size(st.window_res)
    return wh if wh in SIZES else auto_size(root)


def size_scale(wh) -> float:
    """Letters/UI grow with the window: 1280x800 = 1.0, 1600x1000 = 1.25 (16:9 sizes go by the smaller side)."""
    return min(wh[0] / MIN_W, wh[1] / MIN_H)


def ui_scale(root, wh=SIZES[0]) -> float:
    return size_scale(wh)


def window_size(root, wh=SIZES[0]) -> tuple[int, int]:
    """The chosen size, never bigger than the screen."""
    return min(wh[0], root.winfo_screenwidth()), min(wh[1], root.winfo_screenheight() - 40)


def min_size(root, wh=SIZES[0]) -> tuple[int, int]:
    return window_size(root, wh)


def parse_geom(text):
    m = re.fullmatch(r'(\d+)x(\d+)([+-]-?\d+)([+-]-?\d+)', (text or '').strip())
    return tuple(int(v) for v in m.groups()) if m else None


class App:
    def __init__(self, root: tk.Tk):
        self.root = root
        self.state = AppState(root)
        self.state.app = self
        self.active_overlay = None
        root.title(f'{APP_NAME} {VERSION}')     # version in the title so it's clear what runs (user 2026-12-20)
        root.after(50, lambda: dark_title_bar(root))
        st = self.state.settings
        if int(st.window_v or 0) < 2:           # 1.5.6: one 배율 replaces window % + letter % (start fresh)
            st.window_res, st.window_geom, st.window_ratio, st.window_v = '', '', 0, 2
            st.save()
        self.size = size_of(root, st)
        UI['scale'] = ui_scale(root, self.size)
        root.tk.call('tk', 'scaling', UI['scale'] * 96 / 72)   # before any widget is made
        self.apply_window_ratio(st.window_ratio, first=True)
        print(f'[app] window size {size_text(self.size)} (letters x{size_scale(self.size):.2f})', flush=True)
        _theme(root)
        self._icons = {}
        try:
            ico = paths.PACKAGE / 'assets' / 'poe2-coach.ico'
            if sys.platform == 'win32' and ico.is_file():
                root.iconbitmap(default=str(ico))
            else:
                # Windows uses the .ico (16-256 px). iconphoto with one 32 px picture replaced it and Windows blew it
                # up for the taskbar (blurry, 2026-12-18); elsewhere give every size we have, biggest first
                pics = [tk.PhotoImage(file=str(p)) for p in (paths.PACKAGE / 'assets' / f'poe2-coach-{n}.png'
                                                              for n in (64, 48, 32, 24)) if p.is_file()]
                if pics:
                    root.iconphoto(True, *pics)
                    self._icons['window'] = pics
        except tk.TclError:
            pass
        self.head_var = tk.StringVar(value='')
        top = ttk.Frame(root)
        top.pack(fill='x')
        ttk.Label(top, textvariable=self.head_var, foreground=COLORS['gold'], padding=(10, 4, 10, 0)).pack(side='left')
        # always visible on every tab: is the game window found (F-keys only work when it is)
        self.game_badge = ttk.Label(top, text='○ 게임 창 미감지',
                                    foreground=COLORS['warn'], padding=(10, 4, 10, 0))
        self.game_badge.pack(side='right')
        # the status bar goes in before the tabs so a tall tab can never push it off the window
        bar = ttk.Frame(root, padding=(8, 2))
        bar.pack(side='bottom', fill='x')
        # left menu + one page at a time (was two rows of tabs; ChatGPT UI review 2026-12-18)
        from .nav import Nav
        body = ttk.Frame(root)
        body.pack(fill='both', expand=True)
        self.content_body = body          # the update panel opens just under it, above the status bar
        self.nav = Nav(body, [(name, [(cls.title, getattr(cls, 'tab', cls.title), cls.icon) for cls in classes])
                              for name, _icon, classes in GROUPS],
                       self.show, icon=self._icon, hint=self.state.status, order=self.state.settings.nav_order,
                       on_order=self._save_nav_order, group_order=self.state.settings.nav_groups,
                       closed=self.state.settings.nav_closed, on_view=self._save_nav_view)
        if self.state.settings.nav_folded:
            self.nav.fold(True, save=False)
        self.nav.pack(side='left', fill='y')
        self.content = ttk.Frame(body)
        self.content.pack(side='left', fill='both', expand=True)
        self.pages = {}
        self.current_page = None
        for _name, _icon, classes in GROUPS:
            for cls in classes:
                self.pages[cls.title] = cls(self.content, self.state)
        for cls in HIDDEN:
            self.pages[cls.title] = cls(self.content, self.state)
        self.show(self.nav.order()[0])
        from . import ui_state
        self.root.after(150, lambda: ui_state.restore(self))      # back to how it was left
        self.root.bind_all('<<NotebookTabChanged>>', lambda _e: ui_state.save_soon(self), add='+')
        ttk.Label(bar, textvariable=self.state.status_var, foreground=COLORS['dim']).pack(side='left')
        self.size_btn = tk.Label(bar, text='', bg=COLORS['button'], fg=COLORS['fg'], padx=8, cursor='hand2',
                                 font=(FONT[0], 9))
        self.size_btn.pack(side='right', padx=(6, 0))
        self.size_btn.bind('<Button-1>', lambda _e: self._size_menu())
        self.root.bind('<Configure>', self._on_resize, add='+')
        self._size_text()
        self.hk_label = ttk.Label(bar, text='', foreground=COLORS['dim'])
        self.hk_label.pack(side='right')
        from .updater import ask_pending
        self.update_btn = tk.Button(bar, text='', command=lambda: ask_pending(self), relief='flat', bd=0, padx=10, pady=2,
                                    bg='#2f8f4e', fg='#ffffff', activebackground='#3aa85d', activeforeground='#ffffff',
                                    cursor='hand2', font=(FONT[0], 9, 'bold'))
        # shown when a new version is out: one press = update right away (user 2026-12-20, no later/skip)
        from ..win.card import Card
        self.card = Card(root)
        try:
            self.card._ensure()      # map the card window now, while the coach is in front: mapping it the first
        except Exception:            # time during a game key press would pull focus away from the game
            pass
        try:
            from ..win import overlay as _ov
            from ..win.markers import Badges
            _ov.BADGES = Badges(root)
            _ov.BADGES.ensure()      # the route badges too (same reason)
        except Exception as exc:
            print(f'[overlay] badges not ready: {exc}', flush=True)
        self.price_tags = None
        try:
            from ..win.price_tags import PriceTags
            self.price_tags = PriceTags(root)
            self.price_tags.ensure()  # reward-row price tags (same reason)
        except Exception as exc:
            print(f'[card] price tags not ready: {exc}', flush=True)
        self.hotkeys = None
        self.apply_hotkeys()
        self.state.on_build(lambda: self.head_var.set(self.state.header()))
        self.head_var.set(self.state.header())
        self.state.refresh_header = lambda: self.head_var.set(self.state.header())
        try:
            self.pages['빌드'].check_engine()
        except Exception:
            pass
        root.after(80, self._poll)
        try:                                             # Windows OCR straight from Python (no PowerShell per read)
            winapi.OCR_MODE = self.state.settings.ocr_engine if self.state.settings.ocr_engine in (
                'direct', 'powershell', 'compare') else 'compare'
            if winapi.OCR_MODE != 'powershell':
                from ..win import ocr_direct
                ocr_direct.warm_up()                     # loads the OCR library only; nothing is read
        except Exception as exc:                         # noqa: BLE001
            print(f'[read] direct OCR not prepared: {type(exc).__name__}', flush=True)
        from .sync_view import schedule
        schedule(self)                                   # 집·회사 같이 쓰기 (only when connected)
        self.start_client_log()
        self.follow_league()
        from .updater import check_on_start
        try:
            check_on_start(self)
        except Exception as exc:           # an update problem must never stop the app
            print('update check skipped:', exc)
        root.protocol('WM_DELETE_WINDOW', self.close)
        self.tray = None
        self.tray_menu = None
        self.start_tray()
        root.bind('<Unmap>', self._on_unmap, add='+')
        if self.tray and self.state.settings.start_in_tray:
            root.after(300, self.hide_to_tray)

    def follow_league(self):
        """League on auto: ask poe.ninja (internet only, never the game) which league is the season and use it."""
        s = self.state.settings
        if not s.league_auto:
            return

        def done(lg):
            if lg and lg != s.league and s.league_auto:
                print(f'[app] league auto: {s.league} -> {lg}', flush=True)
                s.league = lg
                s.save()
                self.head_var.set(self.state.header())
                page = self.pages.get('시세')
                if page is not None and hasattr(page, 'league'):
                    page.league.set(lg)
        from ..market import prices
        run_bg(self.root, prices.current_league, done, fail=lambda _m: None)

    # ------------------------------------------------------------------ tray
    def start_tray(self):
        """Tray icon on Windows. Without one, X and minimise behave as usual (nothing can get lost)."""
        if not winapi.IS_WIN:
            return
        try:
            from ..win.tray import Tray
            ico = paths.PACKAGE / 'assets' / 'poe2-coach.ico'
            t = Tray(str(ico), f'{APP_NAME} {VERSION}')
            self.tray = t if t.start() else None
        except Exception as exc:                 # no tray -> the app still works like before
            print('tray unavailable:', exc)
            self.tray = None

    def _on_unmap(self, event):
        if event.widget is self.root and self.tray and self.state.settings.minimize_to_tray:
            self.root.after(10, lambda: self.root.state() == 'iconic' and self.hide_to_tray())

    def hide_to_tray(self):
        from . import ui_state
        ui_state.save(self)
        if not self.tray:
            self.root.iconify()
            return
        self.root.withdraw()
        s = self.state.settings
        if not s.tray_tip_shown:
            self.tray.notify(APP_NAME, '트레이에서 계속 돌아가요. 단축키도 그대로예요. 아이콘을 누르면 다시 열려요.')
            s.tray_tip_shown = True
            s.save()

    def show_window(self):
        self.root.deiconify()
        self.root.state('normal')
        self.root.lift()
        self.root.focus_force()

    def on_tray(self, ev):
        if isinstance(ev, tuple) and ev[0] == 'menu':
            from .tray_menu import TrayMenu, default_items
            if self.tray_menu is not None and self.tray_menu.alive:
                self.tray_menu.close()
            keys = '·'.join(k for k in (self.state.settings.hotkeys.get(n) for n in ('smart', 'item', 'craft', 'toggle')) if k)
            items = default_items(self.state.settings.hotkeys.get('toggle', ''))
            up = getattr(self, 'pending_update', None)
            if up is not None:
                items.insert(0, ('update', 'check-24', f'새 버전 {up.version} 받기', '눌러서 업데이트 (설정·기록은 그대로)',
                                 '#6fd08c'))
            else:
                items.insert(2, ('check_update', 'check-24', '업데이트 확인', f'지금 {VERSION} · 새 버전이 있는지 바로 봐요',
                                 '#e8e6e3'))
            self.tray_menu = TrayMenu(self.root, ev[1], ev[2], self.on_tray, items,
                                      f'{APP_NAME} {VERSION}', f'단축키 {keys} 작동 중' if keys else '')
        elif ev == 'open':
            self.show_window()
        elif ev == 'update':
            self.show_window()
            from .updater import ask_pending
            self.root.after(200, lambda: ask_pending(self))
        elif ev == 'check_update':
            self.show_window()
            from .updater import check_now
            self.root.after(200, lambda: check_now(self, quiet=False))
        elif ev == 'toggle':
            self.toggle_shown()
        elif ev == 'quit':
            self.quit()

    def apply_hotkeys(self):
        """(Re)register the hotkeys from settings right away. Returns the combos Windows refused."""
        if self.hotkeys:
            self.hotkeys.stop()
        self.hotkeys = winapi.Hotkeys(dict(self.state.settings.hotkeys), self.state.settings.fkeys_always)
        from ..win import overlay as _ov
        st = self.state.settings
        _ov.VIEW.update(steps=st.overlay_steps or 3, diff=bool(st.show_guide_diff))
        _ov.KEYS.update(toggle=hotkey_for(st, 'toggle', 'overlay', 'card_close') or '(설정에서 키 지정)',
                        mark=hotkey_for(st, 'smart', 'realign') or '(설정에서 키 지정)')
        if not self.hotkeys.start():
            self.hk_label.configure(text='단축키는 Windows에서만 동작해요')
            return []
        main = [(k, w) for k, w in hotkey_sheet(self.state.settings)
                if k in [self.state.settings.hotkeys.get(n) for n in ('smart', 'item', 'craft', 'toggle')]]
        txt = '단축키: ' + ' · '.join(f'{k} {w}' for k, w in main) + ' (전체: 설정)'
        if not self.state.settings.fkeys_always and not getattr(self, '_game_seen', False):
            txt = '게임 창 못 찾음 · ' + txt
        self._hk_text = txt
        if self.hotkeys.failed:
            txt = '등록 실패한 단축키: ' + ', '.join(self.hotkeys.failed) + ' (다른 프로그램이 사용 중, 설정에서 바꾸세요)'
        self.hk_label.configure(text=txt)
        return list(self.hotkeys.failed)

    def _icon(self, name):
        """Menu icon: the line-icon family (tools/line_icons.py: 18/20/24/32 px, name-sel = gold for the selected
        page), else the old picture icons. Size follows the window size, so it stays sharp at any scale."""
        if name in self._icons:
            return self._icons[name]
        want = px(20)
        for stem, sizes in ((f'line-{name}', (18, 20, 24, 32)), (name, (18, 24, 32))):
            size = min(sizes, key=lambda n: (abs(n - want), n))
            p = paths.PACKAGE / 'assets' / f'{stem}-{size}.png'
            if not p.is_file():
                continue
            try:
                self._icons[name] = tk.PhotoImage(file=str(p))
                return self._icons[name]
            except tk.TclError:
                pass
        return None

    def _save_nav_view(self, view):
        st = self.state.settings
        st.nav_groups, st.nav_closed, st.nav_folded = view['groups'], view['closed'], view['folded']
        st.save()

    def _save_nav_order(self, order):
        self.state.settings.nav_order = order
        self.state.settings.save()
        if order:
            self.state.status('메뉴 순서를 저장했어요 (오른쪽 클릭 → "기본 순서로"로 되돌리기)')

    def show(self, title, payload=None):
        page = self.pages[title]
        if self.current_page is not page:
            if self.current_page is not None:
                self.current_page.pack_forget()
            page.pack(fill='both', expand=True, padx=(10, 6), pady=(6, 4))
            self.current_page = page
        self.nav.select(title)
        from . import ui_state
        ui_state.save_soon(self)
        if payload is not None and hasattr(page, 'receive'):
            page.receive(payload)
        return page

    # ------------------------------------------------------------ hotkeys
    def _poll(self):
        import time as _time
        self._alive = _time.monotonic()
        if not getattr(self, '_watchdog', None):
            self._watchdog = start_watchdog(self)
        pump_results()
        self._ticks = getattr(self, '_ticks', 0) + 1
        if self._ticks % 25 == 0:
            try:
                self.head_var.set(self.state.header())
            except Exception:
                pass
        if self.hotkeys and self._ticks % 4 == 0:            # ~3x a second: bare F-keys only while the game is in front
            try:
                front = winapi.game_in_front()
                if not front and getattr(self, '_game_seen', False) and getattr(self, '_badge_front', False):
                    # our own card / arrows / guide got focus while playing: keep the F-keys on
                    front = winapi.own_popup_in_front(winapi.toplevel_hwnd(self.root))
                if front:
                    self._admin_warning()
                if front != getattr(self, '_badge_front', None) and not getattr(self, '_admin_warned', False):
                    self._badge_front = front
                    if front:
                        self.game_badge.configure(text='● 게임 창 감지됨: F키 켜짐', foreground=COLORS['good'])
                    elif getattr(self, '_game_seen', False):
                        self.game_badge.configure(text='● 게임 창 찾음 (지금은 뒤에 있음: F키 쉬는 중)',
                                                  foreground=COLORS['dim'])
                if front and not getattr(self, '_game_seen', False):
                    self._game_seen = True
                    self.state.status('게임 창 감지됨: F키를 게임 안에서 쓸 수 있어요.')
                    if not self.hotkeys.failed:
                        self.hk_label.configure(text=getattr(self, '_hk_text', '').replace('게임 창 못 찾음 · ', '', 1))
                self.hotkeys.set_game_front(front)
                if not front and self.price_tags is not None:
                    if self.price_tags.shown:
                        self.price_tags.hide()         # Alt-Tab / another window: the reward window isn't in view
                    self.price_tags.cancel_pending('game left the front')
                if self.hotkeys.failed and not getattr(self, '_fail_shown', False):
                    self._fail_shown = True                # a bare F-key another program holds: say so on screen
                    self.hk_label.configure(text='등록 실패한 단축키: ' + ', '.join(self.hotkeys.failed)
                                            + ' (다른 프로그램이 사용 중, 설정에서 바꾸세요)', foreground=COLORS['bad'])
                    self.state.status('단축키 ' + ', '.join(self.hotkeys.failed) + ' 를 다른 프로그램이 쓰고 있어요. 설정 탭에서 바꿔 주세요.')
            except Exception as exc:
                print('[hotkey] game check failed:', exc, flush=True)
        if self._ticks % 3 == 0:
            try:
                self._follow_tick()
            except Exception as exc:
                print('[follow] tick failed:', type(exc).__name__, flush=True)
        if self._ticks % 19 == 0 and getattr(self, 'clog', None) is not None:   # ~1.5 s: new log lines only
            try:
                self._client_log_tick()
            except Exception as exc:
                print('[clientlog] tick failed:', type(exc).__name__, flush=True)
        try:
            self.card.tick()
        except Exception:
            pass
        try:
            if self.price_tags is not None:
                self.price_tags.tick()
        except Exception:
            pass
        while self.tray:
            try:
                ev = self.tray.events.get_nowait()
            except Exception:
                break
            try:
                self.on_tray(ev)
            except Exception as exc:
                self.state.status(f'트레이 처리 실패: {exc}')
        try:
            while True:
                name = self.hotkeys.events.get_nowait()
                try:
                    self.on_hotkey(name)
                except Exception as exc:           # never let a hotkey crash the app
                    self.state.status(f'단축키 처리 실패: {exc}')
        except Exception:
            pass
        self.root.after(80, self._poll)

    # ------------------------------------------------------------ arrows follow drag / wheel (off by default)
    def _follow_overlay(self):
        pp = self.pages.get('패시브 길')
        ov = getattr(pp, 'overlay', None)
        if ov is None or self.active_overlay is not ov or ov.fit is None or getattr(ov, 'mode', '') != 'shown':
            return None
        return ov

    def _follow_tick(self):
        """Mouse hook runs only while the setting is on and the tree arrows are in use; movements are applied only
        while the game is in front. Nothing is read from the screen."""
        from ..passive import overlay_math
        from ..win import mouse_follow as mf
        s = self.state.settings
        ov = self._follow_overlay() if s.follow_mouse else None
        watch = getattr(self, '_watch', None)
        if ov is None:
            if watch is not None and watch.running:
                watch.stop()
                self._follow_pending = 0.0
            return
        if watch is None:
            watch = self._watch = mf.MouseWatch()
        if not watch.running:
            watch.start()
            self._follow_pending = 0.0
        front = winapi.game_in_front() if winapi.IS_WIN else True
        moved = False
        while True:
            try:
                ev = watch.events.get_nowait()
            except Exception:
                break
            if not front:
                continue
            if ev[0] == 'drag':
                ov.hide()                                   # while dragging: no stale arrows
                self._follow_hidden = True
            elif ev[0] == 'up' and abs(ev[1]) + abs(ev[2]) >= mf.DRAG_MIN:
                ov.fit = overlay_math.nudge(ov.fit, ev[1], ev[2])
                moved = True
            elif ev[0] == 'wheel':
                factor = mf.factor_of(s.wheel_samples)
                if factor:
                    ov.fit = overlay_math.zoom(ov.fit, factor ** ev[1], ev[2], ev[3])
                    moved = True
                else:
                    self._follow_pending = getattr(self, '_follow_pending', 0.0) + ev[1]
                    ov.hide()
                    self._follow_hidden = False             # stays hidden until F6
                    if not getattr(self, '_wheel_told', False):
                        self._wheel_told = True
                        self.state.status('화살표 따라가기: 휠 배율을 아직 몰라요. 휠 뒤에 F6을 한 번 누르면 배율을 '
                                          '배워요 (두 번 맞으면 그 다음부터 휠도 따라가요).')
        if moved and (getattr(self, '_follow_hidden', False) or ov.is_up()):
            self._follow_hidden = False
            if not getattr(self, '_follow_pending', 0.0):
                ov.show()

    def _follow_learn(self, before, after):
        """An F6 realign after unmodelled wheel turns: learn how much one notch zooms."""
        from ..win import mouse_follow as mf
        n = getattr(self, '_follow_pending', 0.0)
        self._follow_pending = 0.0
        if not n or not before:
            return
        s = self.state.settings
        had = mf.factor_of(s.wheel_samples)
        s.wheel_samples, factor = mf.learn_wheel(s.wheel_samples, after / before, n)
        s.save()
        print(f'[follow] wheel estimate {len(s.wheel_samples)}: factor {"known" if factor else "not yet"}', flush=True)
        if factor and not had:
            self.state.status('화살표 따라가기: 휠 배율을 배웠어요. 이제 휠로 확대·축소해도 화살표가 따라가요.')

    # ------------------------------------------------------------ game log (Client.txt), off by default
    def start_client_log(self):
        """(Re)start or stop reading the game log as the settings say. Returns the file used or None."""
        from .. import client_log
        self.clog = None
        s = self.state.settings
        if not s.client_log:
            print('[clientlog] off', flush=True)
            return None
        path = s.client_log_path.strip()
        if not path:
            found = client_log.find_logs()
            path = str(found[0]) if found else ''
        if not path or not Path(path).is_file():
            print('[clientlog] no log file found', flush=True)
            self.state.status('게임 로그(Client.txt)를 못 찾았어요. 설정에서 파일을 직접 골라 주세요.')
            return None
        self.game_config = client_log.read_game_config()
        if self.game_config:
            gc = self.game_config
            print(f'[clientlog] game settings: language {gc.get("language", "?")}, '
                  f'{gc.get("width", "?")}x{gc.get("height", "?")}, {gc.get("mode", "?")}', flush=True)
            lang = client_log.ocr_language_for(gc.get('language', ''))
            if lang and lang != s.ocr_language:
                s.ocr_language = lang                 # read the screen in the game's own language
                s.save()
        self.clog = client_log.LogTail(path)
        from .. import campaign
        last = campaign.last_area(path)              # where the character is now (end of the same file)
        if last:
            self.state.zone, self.state.zone_level = last
            guide = self.pages.get('레벨 가이드') if hasattr(self, 'pages') else None
            if guide is not None:
                try:
                    guide.show(keep_scroll=True)
                except Exception:
                    pass
        self.clog_maps = client_log.MapTracker()
        self.clog_counts = {'area': 0, 'level': 0, 'death': 0}
        print('[clientlog] reading new lines of', Path(path).name, flush=True)   # never the lines themselves
        return path

    def _client_log_tick(self):
        from .. import client_log, loot_store
        s = self.state.settings
        for line in self.clog.poll():
            ev = client_log.parse(line, s.client_log_name)
            if ev is None:
                continue
            self.clog_counts[ev.kind] += 1
            if ev.kind == 'level':
                if not s.client_log_name:
                    s.client_log_name = ev.name
                    s.save()
                if ev.name == s.client_log_name:
                    self.pages['빌드'].set_char_level(ev.level, source='게임 로그')
                    self.state.status(f'게임 로그: 레벨 {ev.level}')
            elif ev.kind == 'death':
                if s.client_log_maps and loot_store.add_death():
                    self.state.status('게임 로그: 사망 1회 기록')
            elif ev.kind == 'area':
                self.state.zone, self.state.zone_level = ev.area, ev.area_level
                self._zone_status(ev.area)
                tp = self.pages.get('팁')
                if tp is not None and hasattr(tp, 'zone_changed'):
                    tp.zone_changed()                   # "지금 여기" on the act map (no screen read)
                act = self.clog_maps.on_area(ev)
                if s.client_log_maps and act:
                    if act[0] == 'start':
                        loot_store.start_map(act[1], league=s.league, unit='divine', source='log')
                        self.state.status(f'게임 로그: 새 맵 시작 기록 (T{act[1]} 추정)' if act[1] else
                                          '게임 로그: 새 맵 시작 기록')
                    elif act[0] == 'end':
                        m = loot_store.current_map()
                        if m and m.get('source') == 'log':
                            loot_store.end_map()
                            self.state.status('게임 로그: 맵 끝 기록')
                if s.client_log_maps and act:
                    try:
                        self.pages['시세'].refresh_runs()
                    except Exception:
                        pass
                guide = self.pages.get('레벨 가이드')
                if guide is not None and not client_log.is_map(ev.area):
                    try:
                        guide.show(keep_scroll=True)
                    except Exception:
                        pass

    def _zone_status(self, area_id):
        """One status line when I walk into a campaign zone that gives a permanent reward."""
        from .. import campaign
        z = campaign.zone(area_id)
        if not z:
            return
        rs = campaign.key_rewards(z)
        if rs:
            self.state.status(f'{z["kr"]}: 꼭 챙기기 — ' + ', '.join(campaign.reward_line(r) for r in rs) +
                              ' (팁 탭)')
        else:
            self.state.status(f'지금 지역: {z["kr"]} ({campaign.act_label(z)})')

    def on_hotkey(self, name):
        if name == 'smart':
            self.smart_read()
            return
        if name == 'toggle':
            self.toggle_shown()
            return
        if name == 'card_close':
            self.card.hide()
            if self.price_tags is not None:
                self.price_tags.hide()
            if self.active_overlay:
                self.active_overlay.hide()
            return
        if name in ('item', 'craft', 'copied'):
            ctx = winapi.game_window()
            # F7 again on the same spot = close. F10 never closes: crafting presses it again after each orb
            # to read the new result (review 2026-12-19, F9 closes)
            if name == 'item' and self.card.same_spot(ctx):
                self.card.hide()
                return
            if not ctx and winapi.IS_WIN:
                # the game is not in front (e.g. F-keys always on): read nothing at all, not even the clipboard
                print('[hotkey] item key outside the game: nothing read', flush=True)
                self.state.status('게임 창이 앞에 있을 때 아이템에 마우스를 올리고 눌러 주세요 (지금은 아무것도 안 읽었어요).')
                return
            if self.state.settings.send_copy and ctx and winapi.IS_WIN:
                # F7 price: plain Ctrl+C (the 1.0 client copies stackable currency only with it); craft keys:
                # Ctrl+Alt+C for the mod tiers. One key combination per press either way.
                self.copy_from_game(ctx, lambda text: self._got_copy(name, text, ctx), advanced=(name != 'item'))
                return
            text = winapi.read_clipboard(self.root)          # the one read of this press: the copied text
            self._got_copy(name, text, ctx)
        elif name == 'ocr':
            ctx = winapi.game_window()
            if not ctx:
                self.state.status('게임 창이 앞에 있고 마우스가 게임 위에 있을 때만 화면을 읽어요.')
                return
            self.state.status('화면 글자 읽는 중...')

            def work():
                return winapi.ocr(ctx, self.state.settings.ocr_language)
            run_bg(self.root, work, lambda t: self.show('아이템 평가', t), state=self.state)
        elif name == 'level':
            self.read_level()
        elif name == 'map_toggle':
            from .. import loot_store
            mp = self.pages['시세']
            started = loot_store.current_map() is None
            mp.map_start() if started else mp.map_end()
            ctx = winapi.game_window()
            if ctx and self.state.settings.advice_card:
                self.card.show(ctx, [('맵 시작 ✔' if started else '맵 끝 ✔', 'title'), (mp.run_var.get()[:120], 'dim')], 4)
        elif name == 'tree_read':
            if not self.state.settings.passive_read:
                self.state.status('패시브 트리 읽기는 꺼져 있어요 (설정 > 게임 위 표시에서 켤 수 있어요). 화면은 안 읽었어요.')
                return
            self.pages['패시브 길'].read_tree_from_screen()
        elif name == 'overlay':
            if self.active_overlay and not self.active_overlay.show():
                self.active_overlay.calibrate()
        elif name == 'realign':
            pp = self.pages['패시브 길']
            if pp.marking or (pp.overlay is not None and self.active_overlay is pp.overlay):
                self.smart_read()                               # one screenshot: mark a node / line up again
            elif self.active_overlay:
                self.active_overlay.calibrate(reuse=True)       # atlas: fine tuning from the last alignment

    def copy_from_game(self, ctx, then, advanced=True):
        """F7/F10: ONE copy key to the game, then ONE read of the copied text (see copy_item_once)."""
        if getattr(self, '_copying', False):
            return                                  # still finishing the last press
        self._copying = True

        def done(text):
            self._copying = False
            then(text)
        copy_item_once(self.root, ctx, self.state.settings.restore_clipboard, done, advanced=advanced)

    def _got_copy(self, name, text, ctx):
        # never the text itself: the clipboard may hold something that is not an item
        print(f'[hotkey] copied text: {len(text or "")} chars, item={looks_like_item(text)}', flush=True)
        self._item_rec = None
        if self.state.settings.save_captures:
            from ..win import capture_log           # the copy this press made (no picture, no new read)
            rec = self._item_rec = capture_log.Record(None, ctx, 'item')
            ok = bool(text.strip()) and looks_like_item(text)
            # only an item's text is kept; anything else on the clipboard is not stored (only its length)
            rec.add(press=name, copied_ok=ok, clipboard=text if ok else None, clipboard_chars=len(text or ''))
            if ok:
                try:
                    from ..items import reader
                    it = reader.read(text)
                    rec.add(parsed={'name': it.name, 'base': it.base, 'rarity': it.rarity, 'ilvl': it.item_level,
                                    'mods': [m.text for m in it.mods], 'unread': list(it.unknown_lines)})
                except Exception as exc:
                    rec.add(parsed={'error': type(exc).__name__})
            rec.save()
        if not text.strip() or not looks_like_item(text):
            self.state.status('아이템을 못 읽었어요. 아이템에 마우스를 올리고 다시 눌러 주세요.')
            if ctx and self.state.settings.advice_card:
                tip = ('아이템에 마우스를 올리고 다시 눌러 주세요. 계속 안 되면 게임이 관리자 권한으로 켜져 있는지 '
                       '확인해 주세요 (그럼 코치도 관리자 권한으로 켜야 해요).' if self.state.settings.send_copy else
                       '아이템에 마우스를 올리고 Ctrl+Alt+C 먼저 누르세요.')
                self.card.show(ctx, [('아이템을 못 읽었어요', 'warn'), (tip, 'body')], 5)
            return
        from .. import waystone
        if waystone.is_waystone(text):            # F7 on a waystone: danger check, not a price / item compare
            self.waystone_card(text, ctx)
            return
        if name == 'copied':
            name = self._route_copied(text)
        self.copied_item(name, text, ctx)
        self.price_loot(text, ctx, log=(name == 'item'), rec=self._item_rec)   # the price goes on the craft card too

    def waystone_card(self, text, ctx):
        """경로석 위험 검사: the waystone tab gets the copy, the game gets a short traffic-light card."""
        from .. import waystone
        from .page_waystone import card_rows
        page = self.show('경로석', text)
        bs = getattr(self.state, 'build_stats', None)
        res = page.res or waystone.check(text, stats=(bs.get('stats') if isinstance(bs, dict) else None) or None,
                                         stats_mine=self.state.gear_is_mine())
        print(f'[waystone] tier={res["tier"]} mods={res["mods"]} verdict={res["verdict"]} hits={len(res["hits"])}',
              flush=True)
        if ctx and self.state.settings.advice_card:
            self.card.show(ctx, card_rows(res, page.stable()), 12)

    def price_loot(self, text, ctx, log=True, rec=None):
        """Price of the item just checked (poe.ninja for uniques/currency) on the card + the loot log."""
        from .. import loot_store
        from ..items import reader
        from ..market import prices
        try:
            it = reader.read(text)
        except Exception:
            return
        name = it.name or it.base or '?'
        league = self.state.settings.league
        map_id = loot_store.map_at_press()       # the map this drop belongs to, even if the price comes late

        korean = self.state.settings.korean_trade
        keep = prices.PROFILES.get(getattr(self.state.settings, 'trade_profile', 'normal'), prices.PROFILES['normal'])[0]
        # this press owns its answer: a late price for item A never lands in B's record or on B's card (review 1.2.6)
        self._price_gen = gen = getattr(self, '_price_gen', 0) + 1

        def work():
            r = prices.loot_price(league, it)
            if r.get('value') is None and it.rarity in ('Rare', 'Magic') and self.state.settings.trade_lookup:
                # rares have no public price list: ONE trade search + ONE fetch of the cheapest similar listings
                from ..market import trade_api
                try:
                    t = trade_api.price_rare(it, prices.ninja_league(league), korean=korean, keep=keep)
                    r = {'value': t.get('median') if t.get('enough') else None, 'unit': t.get('unit', ''),
                         'source': '거래소 호가 (판매자가 부른 값)', 'league': t.get('league'),
                         'low': t.get('low'), 'high': t.get('high'), 'listings': t.get('same'),
                         'note': '', 'text': None, 'line': trade_api.card_line(t)}
                except prices.MarketError as exc:
                    r = dict(r, note=f'거래소 확인 못 함: {exc}')
            return r

        def done(r):
            if rec is not None:
                rec.add(price={k: r.get(k) for k in ('value', 'unit', 'source', 'league', 'note', 'line')})
            other = bool(r.get('league')) and r['league'] != league
            if log:   # the loot log keeps values of the league set in the app only (review 14:20)
                loot_store.add_loot(name, it.rarity, None if other else r.get('value'), r.get('unit'), r.get('source'),
                                    league=league, map_id=map_id)
            if other:
                r = dict(r, note=((r.get('note') or '') + f' · 시세 탭 리그({league})가 아닌 {r["league"]} 참고값').strip(' ·'))
                if r.get('line'):
                    r['line'] += f' · 시세 탭 리그({league})와 다름: 참고값'
            if r.get('line'):
                row = (r['line'], 'gold' if r.get('value') is not None else 'dim')
            elif r.get('value') is not None:
                row = (f'시세 {r.get("text") or fmt(r["value"])} ({r["source"]}{", " + r["note"] if r.get("note") else ""})',
                       'gold')
            else:
                row = (r.get('note') or '공개 시세 없음', 'dim')
            if self.card.visible and gen == self._price_gen:
                if getattr(self.card, 'view', None) is not None:   # F7 price window: the value box gets the answer
                    from ..market import price_view
                    self.card.set_view(price_view.with_price(self.card.view, r, it))
                else:
                    self.card.update([row], drop=(PRICE_WAIT,))
            self.pages['시세'].refresh_runs()

        def fail(msg):
            if log:
                loot_store.add_loot(name, it.rarity, None, '', '', league=league, map_id=map_id)
            if self.card.visible and gen == self._price_gen:
                if getattr(self.card, 'view', None) is not None:
                    from ..market import price_view
                    self.card.set_view(price_view.with_price(self.card.view, {'value': None,
                                                                              'note': f'시세 못 찾음: {msg[:60]}'}, it))
                else:
                    self.card.update([(f'시세 못 찾음: {msg[:60]}', 'dim')], drop=(PRICE_WAIT,))
            self.pages['시세'].refresh_runs()
        run_bg(self.root, work, done, fail, state=self.state, busy='시세 찾는 중...')

    def copied_item(self, name, text, ctx):
        """Item text (copied, or read off the screen) -> item page ('item') or crafting coach ('craft') + card."""
        if name == 'item':
            page = self.show('아이템 평가', text)
            ev = page.ev
            lg = getattr(page, 'last_gem', None)
            if page.registering.get() and lg and ctx and self.state.settings.advice_card:
                if 'error' in lg:
                    self.card.show(ctx, [('젬 등록 못 함', 'warn'), (lg['error'][:80], 'body')], 5)
                else:
                    lv = f'레벨 {lg["level"]}' if lg['level'] is not None else '레벨 확인 필요'
                    self.card.show(ctx, [(f'내 젬 저장: {lg["name"]}', 'title'), (lv, 'gold'),
                                         ('빌드 젬과 따로 보관 · 내 빌드 탭에서 비교', 'dim')], 4)
                return
            if page.registering.get() and ev and (ev.slots or ev.jewel) and ctx and self.state.settings.advice_card:
                slot, count = getattr(page, 'last_registered', (None, 0))
                from .page_item import slot_ko
                self.card.show(ctx, [(f'내 장비 저장: {slot_ko(slot)}', 'title'),
                                     (ev.item.name or ev.item.base or '', 'gold'),
                                     (f'지금까지 {count}칸 · 다 했으면 앱에서 "내 장비를 빌드에 적용"', 'dim')], 4)
                return
            if ev is None:                         # never silent: say on the game why nothing came up
                print('[card] F7: item copied but not read on the item tab', flush=True)
                self.state.status('복사한 아이템을 평가 탭에서 읽지 못했어요.')
                if ctx and self.state.settings.advice_card:
                    self.card.show(ctx, [('아이템을 읽지 못했어요', 'warn'),
                                         ('앱의 아이템 평가 탭에서 "붙여넣기"로 한 번 더 해 보세요.', 'body')], 6)
                return
            if ctx and self.state.settings.advice_card:
                comparing = bool(self.state.build_xml and ev.slots)
                view, rows = item_view(ev, comparing, self.state.settings.league)
                self.card.show(ctx, rows, view=view)
                if self.state.build_xml and ev.slots:
                    page.compare(quiet=True)           # result comes back through card_compare()
            return
        page = self.show('제작 코치', text)
        if ctx and self.state.settings.advice_card:
            plan = getattr(page, 'last_plan', None)
            a = getattr(page, 'last_short', None)
            key = hotkey_for(self.state.settings, 'craft', 'copied') or 'F10'
            err = getattr(page, 'last_error', None)
            if err:                                # never the previous item's advice for a copy that failed
                rows = [('이 아이템은 안내할 수 없어요', 'warn'), ('sep', 'sep'), (err, 'body'),
                        (f'다른 아이템에 마우스를 올리고 다시 {key} 키를 누르세요.', 'dim')]
            elif not page.chosen:
                rows = [('원하는 옵션을 아직 안 골랐어요', 'title'), ('sep', 'sep'),
                        (f'제작 코치 탭 "② 원하는 옵션" 목록에서 옵션을 클릭해 체크한 다음, 다시 {key} 키를 누르세요.', 'body')]
            elif plan and a and getattr(page, 'last_kind', 'real') == 'real':
                rows = craft_card_rows(plan, a, key)
            else:
                rows = [('아이템을 읽지 못했어요', 'warn')]
            self.card.show(ctx, rows, 15)

    def cheat_rows(self, title='단축키'):
        rows = [(title, 'title')]
        for key, what in hotkey_sheet(self.state.settings):
            rows.append((f'{key}  {what}', 'gold' if what in ('화면 읽기', '복사한 아이템', '닫기/화살표') else 'body'))
        rows += [('sep', 'sep'),
                 ('화면 읽기 = 누를 때 화면을 한 번만 읽어요: 패시브 노드(화살표 맞추기·다시 맞추기), 캐릭터 레벨, 보상 고르기(탐험 등) 시세 비교', 'dim'),
                 ('복사한 아이템 = 마우스 밑 아이템 평가·시세 (제작 중이면 제작 코치로)', 'dim'),
                 ('키는 앱 설정 탭에서 바꿀 수 있어요', 'dim')]
        return rows

    def toggle_shown(self):
        """One key for 'make it go away' and 'show the arrows again'."""
        ov = self.active_overlay
        up = ov is not None and ov.is_up()
        if self.card.visible or up:
            self.card.hide()
            if up:
                ov.close() if ov.mode in ('click', 'tune') else ov.hide()
            pp = self.pages['패시브 길']
            pp.marking = False
            return
        if ov is not None and ov.show():
            return
        ctx = winapi.game_window()
        if ctx and self.state.settings.advice_card:
            self.card.show(ctx, self.cheat_rows('지금 보여줄 화살표가 없어요'), 8)

    def _route_copied(self, text):
        """Copied item -> crafting coach when it is being crafted (craft tab open, or targets saved for its base)."""
        if self._current_page() is self.pages.get('제작 코치'):
            return 'craft'
        try:
            from ..items import reader
            from ..craft import moddb
            from .page_craft import _load_saved
            it = reader.read(text)
            b = moddb.base(it.base) if it.base else None
            if b and _load_saved().get(b.name, {}).get('targets'):
                return 'craft'
        except Exception:
            pass
        return 'item'

    def _current_page(self):
        try:
            return self.current_page
        except Exception:
            return None

    def smart_read(self):
        """The main screen key. One press = ONE screenshot (our own windows hidden first); that one picture is used
        for the text under the mouse (OCR) and for lining up the tree. Items stay on the copy (Ctrl+C) flow."""
        ctx = winapi.game_window()
        if not ctx:
            self.state.status('게임 창이 앞에 있고 마우스가 게임 위에 있을 때 눌러 주세요.')
            return
        pp = self.pages['패시브 길']
        if self.card.same_spot(ctx) and not pp.marking:
            self.card.hide()                       # pressed again without moving = close
            if self.price_tags is not None:
                self.price_tags.hide()
            return
        if getattr(self, '_reading', False):
            return                                 # still working on the last press
        self._reading = True
        ov = self.active_overlay
        if ov is not None and ov.is_up() and ov.mode == 'shown':
            ov.hide()                              # our arrows must not be in the picture
        self.card.hide()
        if self.price_tags is not None:
            self.price_tags.hide()                 # nor our price tags
            self._f6_token = self.price_tags.begin()   # closes on click / Esc / leaving the game while read
        self._f6_t0 = time.perf_counter()
        self._f6_seq = getattr(self, '_f6_seq', 0) + 1   # this press; a later answer of an older press is dropped
        self.root.after(160, lambda: self._smart_capture(ctx))

    def _whole_text(self, shot, ctx, lang):
        """Whole-window OCR of THIS key press's picture, done at most once per picture (review 2026-12-18)."""
        memo = self._whole_memo_of(shot)
        if memo:
            return memo[1]
        res = winapi.ocr_shot(shot, ctx, lang, whole=True, boxes=True)   # line positions come with the same OCR
        whole, rows = res if isinstance(res, tuple) else (res, [])
        with _SHOT_LOCK:                           # one entry per picture: a late older press never wipes this one's
            memos = [m for m in getattr(self, '_whole_memos', []) if m[0] is not shot]
            self._whole_memos = self._keep_newest(memos + [(shot, whole, rows)], lambda m: m[0])
        self._note_capture(whole_lines=[list(r) for r in rows] if rows else (whole or '').splitlines())
        return whole

    def _note_capture(self, **facts):
        note_capture(self, **facts)

    def _shot_from_press(self, shot, press):
        """Which press took this picture (worker thread): full memos drop the OLDEST press's picture first,
        never the newest press's one because older workers finished later."""
        with _SHOT_LOCK:
            known = [p for p in getattr(self, '_shot_presses', []) if p[0] is not shot]
            self._shot_presses = (known + [(shot, press)])[-_SHOT_KEEP * 4:]

    def _press_of(self, shot):
        return next((n for s, n in getattr(self, '_shot_presses', []) if s is shot), -1)

    def _keep_newest(self, items, shot_of):
        """At most _SHOT_KEEP entries, by press number (newest kept); call with _SHOT_LOCK held."""
        if len(items) <= _SHOT_KEEP:
            return items
        ranked = sorted(range(len(items)), key=lambda i: (self._press_of(shot_of(items[i])), i))
        keep = set(ranked[-_SHOT_KEEP:])
        return [x for i, x in enumerate(items) if i in keep]

    def _whole_memo_of(self, shot):
        with _SHOT_LOCK:
            return next((m for m in getattr(self, '_whole_memos', []) if m[0] is shot), None)

    def _whole_rows(self, shot):
        """Line positions of the whole-window OCR of this picture (from _whole_text; no new read)."""
        memo = self._whole_memo_of(shot)
        return memo[2] if memo else []

    def _mark_rewards_done(self, shot):
        """This picture's reward list was priced: the later steps of the same press don't price it again."""
        with _SHOT_LOCK:
            done = [s for s in getattr(self, '_rewards_shots', []) if s is not shot]
            self._rewards_shots = self._keep_newest(done + [shot], lambda s: s)

    def _rewards_done_for(self, shot) -> bool:
        with _SHOT_LOCK:
            return any(s is shot for s in getattr(self, '_rewards_shots', []))

    def _smart_capture(self, ctx):
        try:
            tree = self.state.get_tree()
        except Exception:
            tree = None
        lang = self.state.settings.ocr_language
        marking = self.pages['패시브 길'].marking

        t_start = time.perf_counter()
        press = getattr(self, '_f6_seq', 0)        # this press's number, taken on the Tk thread

        def work():
            t_grab = time.perf_counter()
            shot = winapi.grab(ctx)                # the only screen read of this key press
            if shot:
                self._shot_from_press(shot, press)
            self._f6_ms = {'wait': round((t_grab - getattr(self, '_f6_t0', t_start)) * 1000),
                           'grab': round((time.perf_counter() - t_grab) * 1000)}
            if not shot:
                return None, '', None
            self._rec = None
            if self.state.settings.save_captures:
                from ..win import capture_log      # keeps THIS picture + what was read (no new read)
                self._rec = capture_log.Record(shot, ctx, 'passive' if marking else 'other')
            whole = None
            try:
                text = winapi.ocr_shot(shot, ctx, lang)
                if marking:
                    # same picture, whole window: is the tree really open, and the node name if the tooltip
                    # was away from the mouse (home test 1.0.52)
                    whole = self._whole_text(shot, ctx, lang)
            except Exception as exc:
                print(f'[read] OCR failed: {str(exc).splitlines()[0][:120]}', flush=True)
                # which failure: only a missing language gets the "install OCR" card (review bfcd7f9)
                self._ocr_broken = 'language' if isinstance(exc, winapi.OcrLanguageMissing) else 'script'
                text = ''
            return shot, text, whole

        def done(r):
            self._reading = False
            shot, text, whole = r if r else (None, '', None)
            ms = getattr(self, '_f6_ms', {})
            t_done = time.perf_counter()
            print(f'[read] F6 time: wait {ms.get("wait", "?")} ms · grab {ms.get("grab", "?")} ms · '
                  f'read {round((t_done - t_start) * 1000) - ms.get("grab", 0)} ms · '
                  f'press->read {round((t_done - getattr(self, "_f6_t0", t_start)) * 1000)} ms', flush=True)
            rec = getattr(self, '_rec', None)
            if rec is not None and shot:
                from ..market import reward_pick
                pp = self.pages['패시브 길']
                if pp.marking or pp.reader is not None:
                    rec.set_kind('passive')
                elif text and reward_pick.maybe_reward_text(text):
                    rec.set_kind('reward')
                rec.add(near_text=text or '', near_box=list(winapi.ocr_box(ctx, False, shot)))
                rec.save()
            self._smart_done(ctx, tree, shot, text, whole)

        def fail(exc):
            self._reading = False
            self.state.status(f'화면을 읽지 못했어요: {exc}')
        run_bg(self.root, work, done, fail=fail, state=self.state, busy='화면 한 번 읽는 중...')

    def _smart_done(self, ctx, tree, shot, text, whole=None):
        card = self.state.settings.advice_card
        pp = self.pages['패시브 길']
        if not shot:
            self.state.status('화면을 읽지 못했어요 (게임 창이 앞에 있어야 해요).')
            return
        if pp.marking:                             # in the middle of "hover 3 nodes"
            self._marking_press(ctx, tree, shot, text, whole)
            return
        self._after_marking_check(ctx, tree, shot, text, card, pp)

    def _marking_press(self, ctx, tree, shot, text, whole):
        """One F6 press while "hover 3 nodes" is running. Counts as a node only when it looks like the tree:
        the character sheet / an item / another screen must not become node 2/3 (home test 1.0.52)."""
        from .. import builds_store
        from ..passive import triangulate as tri
        from ..passive.tree import CLASS_KO
        pp = self.pages['패시브 길']
        words = list(CLASS_KO.values()) + list(CLASS_KO.keys())
        cands = tri.nodes_from_ocr(tree, text) if tree is not None else []
        where = 'near' if cands else ''
        if not cands and whole and tree is not None:
            cands = tri.nodes_from_ocr(tree, whole, fuzzy=False)
            where = 'whole' if cands else ''
        tree_open = looks_like_tree_screen(whole) if whole is not None else None
        lv = builds_store.level_from_text(text, words) or (builds_store.level_from_text(whole, words) if whole else None)
        self._lv_text = '\n'.join(t for t in (text, whole) if t)        # who is on screen: same picture
        note_capture(self, marking={'node_names': [str(getattr(c, 'name', c)) for c in cands[:8]], 'where': where,
                                    'tree_screen': tree_open, 'level_seen': bool(lv), 'marks_before': len(pp.marks)})
        print(f'[read] F6 marking: node name {"found " + where if cands else "not found"}, tree screen {tree_open}, '
              f'level {bool(lv)}, ocr {len(text or "")}/{len(whole or "")} chars, {short_line_stats(text)}',
              flush=True)
        # counts only with a node name or a screen we know is the tree; an empty or unknown screen keeps k/3
        # (review 2026-12-17). Without a whole-window reading (OCR error) the old position-only mark stays.
        item_like = ocr_looks_like_item(text)
        if not cands and tree_open is False and not lv and not item_like and getattr(self.state.settings, 'passive_read', False) \
                and getattr(self.state, 'build', None) and tree is not None:
            # home 2026-12-22: the tree WAS open but OCR missed its title ("패시브 트리가 안 열려 있어서..."). Same
            # picture, no new capture: find the tree by its drawing; only many taken nodes count as the tree.
            print('[read] F6 marking: no tree title read, trying the picture alone (fixed zoom)', flush=True)
            seq = getattr(self, '_f6_seq', None)
            pp.read_fixed(shot, lambda: self._not_tree_mark(ctx, None), min_nodes=PICTURE_ONLY_MIN_NODES,
                          still=lambda: getattr(self, '_f6_seq', seq) == seq)
            return
        if not cands and (tree_open is False or lv or item_like):
            self._not_tree_mark(ctx, lv)
            return
        pp.add_mark(ctx, text if where != 'whole' else whole, shot, cands)

    def _not_tree_mark(self, ctx, lv):
        pp = self.pages['패시브 길']
        if True:
            k = len(pp.marks)
            if lv:
                self._level_found(ctx, lv)
            if self.state.settings.advice_card:
                row = (f'패시브 트리가 안 열려 있어서 노드로 안 셌어요 (지금 {k}/3 그대로)', 'warn')
                if lv and self.card.visible:
                    self.card.update([row], 8)
                else:
                    self.card.show(ctx, [row, ('트리를 열고 노드에 마우스를 올린 뒤 다시 눌러 주세요.', 'body')], 8)

    def _after_marking_check(self, ctx, tree, shot, text, card, pp):
        if pp.reader is not None and pp.reader.use_shot(shot):
            return                                 # "read my tree" was waiting for this press's picture
        broken = getattr(self, '_ocr_broken', False)
        if broken and not text:
            self._ocr_broken = False
            if broken != 'language':
                self.state.status('글자 인식(OCR) 중 코치 쪽 오류가 났어요. Windows 설정 문제는 아니에요 (log.txt에 남김).')
                if card:
                    self.card.show(ctx, [('화면 글자를 못 읽었어요', 'title'),
                                         ('코치의 글자 인식(OCR) 중 오류가 났어요. Windows 설정 문제는 아니에요.', 'body'),
                                         ('log.txt에 남겼으니 알려 주세요. 아이템은 F7·F10(복사)이라 상관없어요.', 'dim')], 12)
                return
            self.state.status('Windows 한국어 글자 인식(OCR)이 없어서 화면 글자를 못 읽었어요.')
            if card:
                self.card.show(ctx, [('화면 글자를 못 읽었어요', 'title'),
                                     ('Windows에 한국어 "광학 문자 인식(OCR)"이 설치돼 있어야 해요.', 'body'),
                                     ('설정 > 시간 및 언어 > 언어 및 지역 > 한국어 ⋯ > 언어 옵션 > 광학 문자 인식 → 다운로드', 'gold'),
                                     ('설치 후 코치를 다시 켜 주세요. 아이템은 F7·F10(복사)이라 상관없어요.', 'dim')], 15)
            return
        self._temple_check(ctx, tree, shot, text)

    def _press_stale(self, seq, what) -> bool:
        """A later step of an older F6 press: a newer press came, so this one shows, records and changes nothing
        (its answer would land on the newer press's card, tags or capture record)."""
        if seq is not None and getattr(self, '_f6_seq', seq) != seq:
            print(f'[read] F6 {what}: older press, answer dropped', flush=True)
            return True
        return False

    def _temple_check(self, ctx, tree, shot, text):
        """The Atziri's Temple console on screen? Its board and received cards are read from THIS press's picture
        (no new screen read); anything else goes on to the reward-list check."""
        try:
            from .. import temple_read as TR
        except Exception:                                          # noqa: BLE001
            TR = None
        game = getattr(shot, 'game', None)
        if TR is None or TR.Image is None or not TR.READY or not game:
            self._reward_check(ctx, tree, shot, text)
            return
        seq, token = getattr(self, '_f6_seq', 0), getattr(self, '_f6_token', None)   # taken at THIS press

        def work():
            t0 = time.perf_counter()
            res = TR.read_console(TR.shot_image(shot), game)
            res['ms'] = round((time.perf_counter() - t0) * 1000)
            return res

        def done(res):
            if self._press_stale(seq, 'temple'):
                return
            info = TR.summary(res)
            print(f'[read] F6 temple: found {res["found"]} · {res["ms"]} ms · fit {info["fit"]} · atziri '
                  f'{info["atziri"]} · rooms {info["rooms"]} · paths {info["paths"]} · unsure {info["unknown"]} · '
                  f'cards {info["cards"]} (unsure {info["unknown_cards"]})', flush=True)
            if not res['found']:
                self._reward_check(ctx, tree, shot, text)
                return
            self._temple_found(ctx, res, info, seq, token)

        def fail(exc):
            print(f'[read] F6 temple check failed: {str(exc).splitlines()[0][:120]}', flush=True)
            if not self._press_stale(seq, 'temple'):
                self._reward_check(ctx, tree, shot, text)
        run_bg(self.root, work, done, fail=fail)

    def _temple_found(self, ctx, res, info, seq=None, token=None):
        """Put what was read on the temple tab, then show the top suggestions on the game: a short card plus gold
        numbered tags on the suggested cells (same click-through windows as the reward price tags). An answer of
        an older press (a newer F6 came) or of a press closed by click/Esc while reading changes nothing."""
        from .. import temple as T, temple_read as TR
        page = self.pages.get('바알 사원')
        if page is None:
            return
        pt = self.price_tags
        if seq is not None and getattr(self, '_f6_seq', seq) != seq:
            print('[card] temple answer dropped: a newer F6 press came', flush=True)
            return
        if pt is not None and token is not None and not pt.still_wanted(token):
            print('[card] temple answer dropped: click/Esc while reading', flush=True)
            return
        if pt is not None and token is not None:
            pt.done(token)
        self._note_capture(temple=info)
        unsure = [cell for cell, (kind, _s) in res['cells'].items() if kind == 'unknown']
        page.apply_read(TR.to_grid(res['cells'], page.grid_), TR.card_types(res['cards']), unsure)
        self.state.status(f'사원 콘솔을 읽었어요: 방 {info["rooms"]} · 길 {info["paths"]} · 받은 카드 '
                          f'{info["cards"] - info["unknown_cards"]}장 (앱 "바알 사원" 탭)')
        rows = [('바알 사원 읽었어요 ✔', 'title'),
                (f'방 {info["rooms"]}개 · 길 {info["paths"]}개 · 받은 카드 {info["cards"] - info["unknown_cards"]}장', 'body')]
        if info['unknown'] or info['unknown_cards']:
            rows.append((f'확인 필요: 칸 {info["unknown"]}개 · 카드 {info["unknown_cards"]}장 (앱에서 주황 칸·빠진 카드를 '
                         '골라 줘)', 'warn'))
        recs = page.recs[:3]
        for i, rec in enumerate(recs, 1):
            rows.append((f'{i}. {T.kr(rec["card"])} → 게임 위 금색 {i}번 칸', 'gold' if i == 1 else 'body'))
        if not recs:
            rows.append(('추천할 칸이 없어요 (카드가 없거나 놓을 자리가 없어요)', 'dim'))
        rows.append((f'목표: {T.GOALS[page.goal_key()][0]} · 규칙·점수는 커뮤니티 규칙 기반 추정', 'dim'))
        if recs and pt is not None and getattr(self.state.settings, 'reward_tags', True):
            pt.show(temple_tags(recs, res['diamond'], T.kr), tuple(ctx[2:6]), 25)
        self._note_capture(card=[r[0] for r in rows])
        if self.state.settings.advice_card:
            self.card.show(ctx, rows, 25)

    def _reward_gone(self, token) -> bool:
        """The reward window of this F6 press was closed (click/Esc/left the game) while it was being read, or a
        newer press came: its answer is not shown (review 4a3af22). No new screen read."""
        pt = self.price_tags
        if pt is None or token is None:
            return False
        if pt.still_wanted(token):
            pt.done(token)
            return False
        self.state.status('보상 창이 닫혀서 시세는 안 띄웠어요. 다시 보려면 창을 열고 F6.')
        print('[card] reward answer not shown: window closed or newer press', flush=True)
        return True

    def _reward_check(self, ctx, tree, shot, text):
        """A "pick one reward" list (expedition remnant recipes etc.) on screen? Rank the choices by poe.ninja price.
        Uses the SAME picture as this key press (whole-window OCR of it); no second screen read."""
        from ..market import reward_pick
        settings = self.state.settings
        lang = settings.ocr_language
        seq = getattr(self, '_f6_seq', None)          # this press: an older one's late answer is dropped
        held = {}                                     # this call's price tags (never another press's)

        def fresh():
            return getattr(self, '_f6_seq', seq) == seq
        if not text or not reward_pick.maybe_reward_text(text):
            self._smart_rest(ctx, tree, shot, text)   # nothing price-like near the mouse: no network, carry on
            return

        def by_guide(why):
            # ritual omens without prices: the generic order from data/pick_tiers.json (same picture, no new read)
            near = {c['en'] for c in reward_pick.tier_choices(text)}
            if not near:
                return None
            whole = self._whole_text(shot, ctx, lang)
            self._mark_rewards_done(shot)
            omens = reward_pick.tier_choices(whole)
            print(f'[read] F6 rewards: {len(omens)} guide names on screen (no prices)', flush=True)
            return reward_pick.tier_rows(omens, why, near=near) if len(omens) >= 2 else None

        def work():
            try:
                table, meta = reward_pick.priced_names(settings.league)
            except Exception as exc:
                print(f'[read] F6 rewards: no prices ({str(exc)[:80]})', flush=True)
                table = None
            if not table:
                return by_guide('시세 서버(poe.ninja)에 연결하지 못해서 범용 순서로 보여줘요.')
            forms = reward_pick.name_forms(table)
            near = reward_pick.find_choices(text, forms)
            if not near:
                return by_guide('시세가 잡힌 이름이 없어서 범용 순서로 보여줘요.')
            whole = self._whole_text(shot, ctx, lang)
            self._mark_rewards_done(shot)              # the later steps of this press don't price it again
            # the whole picture already holds the lines near the mouse: read it alone so nothing counts twice
            choices = reward_pick.find_choices(whole, forms)
            n = len({c['en'] for c in choices})
            near_names = {c['en'] for c in near}
            print(f'[read] F6 rewards: {len(near)} names near the mouse, {n} different on screen', flush=True)
            if n < 2:
                omens = reward_pick.tier_choices(whole)
                return reward_pick.tier_rows(omens, '시세가 잡힌 이름이 2개 미만이라 범용 순서로 보여줘요.',
                                             near=near_names) if len(omens) >= 2 else None
            tags = reward_pick.row_tags(self._whole_rows(shot), forms, table, meta)
            self._note_capture(raw_tags=[{k: g.get(k) for k in TAG_KEYS if k in g} for g in tags],
                               league=meta.get('league'))
            # only the list under the mouse (an open inventory beside it must not get tags or the gold mark)
            tags, sure = reward_pick.one_list(tags, (ctx[0], ctx[1]))
            unsure = not (sure and len(tags) >= 2)
            if not unsure:
                # the card ranks the very rows the tags sit on, not every same-name line on screen (review 1.2.5)
                choices = reward_pick.choices_of_tags(tags)
            else:
                # list edges not found: only names read next to the mouse, never the rest of the screen
                # (an open inventory could hold pricier things); no gold mark, no ★ (review 2026-12-19)
                tags = []
                choices = [c for c in choices if c['en'] in near_names]
                if len({c['en'] for c in choices}) < 2:
                    omens = reward_pick.tier_choices(whole)
                    return reward_pick.tier_rows(omens, '보상 목록 범위를 확실히 못 찾아서 범용 순서로 보여줘요.',
                                                 near=near_names) if len(omens) >= 2 else None
            self._note_capture(reward={'near': sorted(near_names), 'on_screen': n, 'unsure': unsure,
                                       'region': _region(tags),
                                       'tags': [{k: g.get(k) for k in TAG_KEYS
                                                 if k in g} for g in tags]})
            if not reward_pick.same_league(settings.league, meta.get('league')):
                for g in tags:
                    g.pop('best', None)                # other league's prices: no "pick this" mark
            held['tags'] = tags if len(tags) >= 2 else []
            return reward_pick.card_rows(reward_pick.rank(choices, table), meta, settings_league=settings.league,
                                         near=near_names, unsure=unsure)

        token = getattr(self, '_f6_token', None)

        def done(rows):
            if self._press_stale(seq, 'rewards'):
                return
            if rows:
                if self._reward_gone(token):
                    return
                self._note_capture(card=[r[0] for r in rows])
                self.state.status('보상 시세를 비교했어요 (게임 위 카드).')
                tags = held.get('tags') or []
                if tags and self.price_tags is not None and getattr(self.state.settings, 'reward_tags', True):
                    l, t, r, b = ctx[2:6]
                    self.price_tags.show(tags, (l, t, r, b), 25)
                    rows = rows[:1] + [('목록 옆에 줄마다 시세를 띄웠어요. 금색 테두리 = 제일 비싼 것.', 'gold')] + rows[1:]
                self.card.show(ctx, rows, 25)
                return
            self._smart_rest(ctx, tree, shot, text)

        def fail(exc):
            print(f'[read] F6 rewards failed: {str(exc).splitlines()[0][:120]}', flush=True)
            if not self._press_stale(seq, 'rewards'):
                self._smart_rest(ctx, tree, shot, text)
        run_bg(self.root, work, done, fail=fail, state=self.state, busy='보상 시세 확인 중...', alive=fresh)

    def _level_whole_check(self, ctx, shot, text, lv, seq, fresh):
        """The level was read near the mouse but not whose it is (the crop can cut "애컬라이트 오브 차율라", home
        2026-12-27): the whole OCR of the SAME picture names the character when its level agrees. No new capture."""
        from .. import builds_store
        lang = self.state.settings.ocr_language

        def work():
            whole = self._whole_text(shot, ctx, lang)
            same = builds_store.level_from_text(whole) == lv
            near, who = builds_store.who_from_text(text), builds_store.who_from_text(whole)
            # the window's numbers count only when the whole picture names the SAME character as the crop (or the
            # crop names none): two different names = whose window it is isn't sure, nothing saved (review 1de58fd)
            agree = same and who is not None and (near is None or _same_who(near, who))
            stats = _panel_stats(self._whole_rows(shot), ctx) if agree else {}
            whole_lv = builds_store.level_from_text(whole)
            if builds_store.who_clash(whole) or builds_store.who_clash(text) or \
                    (near is not None and who is not None and not _same_who(near, who)) or \
                    (who is not None and whole_lv is not None and not same):
                # two names, or another level for the named window, in ONE picture: nothing is written until the
                # player confirms (reviews ccfeb19, e8bbcff); a crop that simply names nobody is not a clash
                return text, {}, True
            if near is not None and not near.get('asc') and agree and who.get('asc'):
                return whole, stats, False             # the crop lost the ascendancy, the whole picture has it
            if near is not None:
                return text, stats, False
            return (whole if who is not None and same else text), stats, False

        def done(r):
            if self._press_stale(seq, 'level'):
                return
            self._lv_text, self._lv_stats, self._lv_unsure = r
            self._level_found(ctx, lv)

        def fail(_msg):
            if self._press_stale(seq, 'level'):
                return
            self._lv_text, self._lv_stats, self._lv_unsure = text, {}, False
            self._level_found(ctx, lv)

        run_bg(self.root, work, done, fail, state=self.state, busy='캐릭터 확인 중...', alive=fresh)

    def _smart_rest(self, ctx, tree, shot, text):
        token = getattr(self, '_f6_token', None)       # this press (a newer one must not get its answer)
        seq = getattr(self, '_f6_seq', None)
        held = {}                                     # this call's price tags / level text

        def fresh():
            return getattr(self, '_f6_seq', seq) == seq
        from .. import builds_store
        from ..passive.tree import CLASS_KO
        card = self.state.settings.advice_card
        pp = self.pages['패시브 길']
        copy_key = hotkey_for(self.state.settings, 'item', 'craft', 'copied') or 'Ctrl+V'
        if ocr_looks_like_item(text):
            if card:
                self.card.show(ctx, [('아이템이네요', 'title'),
                                     ((f'아이템은 마우스를 올린 채로 {copy_key} 키를 눌러 주세요 (앱이 복사해요).'
                                       if self.state.settings.send_copy else
                                       f'아이템은 Ctrl+Alt+C로 복사하고 {copy_key} 키를 눌러 주세요.'), 'body'),
                                     ('화면 글자보다 복사한 글이 정확해요.', 'dim')], 6)
            return
        words = list(CLASS_KO.values()) + list(CLASS_KO.keys())
        lv = builds_store.level_from_text(text, words)
        if lv:
            if shot is not None:                       # whole picture: who it is + the window's stats
                self._level_whole_check(ctx, shot, text, lv, seq, fresh)
                return
            self._lv_text = text
            self._level_found(ctx, lv)
            return
        cands = []
        if tree is not None:
            from ..passive import triangulate as tri
            cands = tri.nodes_from_ocr(tree, text)
        aligned = pp.overlay is not None and pp.overlay.fit is not None and self.active_overlay is pp.overlay
        if not self.state.settings.passive_read:
            cands, aligned = [], False     # passive tree reading is off (settings.passive_read)
        print(f'[read] F6: ocr {len(text or "")} chars, node names found {len(cands)}, arrows lined up {aligned}, '
              f'build {bool(self.state.build)}', flush=True)
        if text and not cands:
            print(f'[read] F6 near mouse: {short_line_stats(text)}', flush=True)
        if aligned:
            # the tree was lined up before: the player moved/zoomed it and pressed the key once -> line up again
            before = pp.overlay.fit.scale
            if pp.overlay.realign(shot):
                self._follow_learn(before, pp.overlay.fit.scale)
                if card:
                    self.card.show(ctx, [('화살표 다시 맞췄어요 ✔', 'title'),
                                         (f'트리를 또 옮기면 {hotkey_for(self.state.settings, "smart", "realign")} 한 번 더', 'dim')], 3)
                return
            self._ask_marks(ctx, cands, text, shot, '자동으로 못 맞췄어요 (트리가 많이 움직였거나 길이 잘 안 보여요).')
            return
        # A node name near the mouse is not enough: the character window's stat words (회피, 생명력 ...) are also
        # small-node names (home 2026-12-21: F6 on the character window showed a node). The SAME picture's whole
        # text must show the passive tree window too; otherwise this press is about something else.
        near = cands
        reading = bool(self.state.settings.passive_read)
        # nothing (sure) near the mouse: look for the level in the rest of the SAME picture, else show the key list
        lang = self.state.settings.ocr_language

        league = self.state.settings.league

        def work():
            whole = self._whole_text(shot, ctx, lang)
            tree_open = looks_like_tree_screen(whole)
            lv2 = None if (near and tree_open) else builds_store.level_from_text(whole, words)
            if lv2:
                held['lv_text'] = whole                # this press's text (set on the Tk thread in done)
                # the whole-picture-only path follows the same "whose level is it" rule as the crop path
                held['lv_unsure'] = builds_store.who_clash(whole)     # (review 8994562)
                held['lv_stats'] = {} if held['lv_unsure'] else _panel_stats(self._whole_rows(shot), ctx)
                return lv2, None
            if near and not tree_open:
                print(f'[read] F6: {len(near)} node name(s) near the mouse but no passive tree window on screen '
                      '-> not a node', flush=True)
            if tree_open and not reading:
                return None, ('tree_off',)
            if tree_open:
                if near:
                    return None, ('tree', near, text)
                found = []
                if tree is not None:
                    from ..passive import triangulate as tri
                    found = tri.nodes_from_ocr(tree, whole, fuzzy=False)
                return None, ('tree', found, whole)
            from ..market import reward_pick
            if self._rewards_done_for(shot):
                return None, None                  # this picture's rewards were already checked on this press
            try:                                   # a reward list away from the mouse (same picture)
                res = reward_pick.price_choices(whole, league, self._whole_rows(shot))
                rows = res[0]
                held['tags'] = res[2] if len(res) > 2 else []
                self._note_capture(reward={'away_from_mouse': True, 'one_list': len(res) > 2,
                                           'region': _region(res[2]) if len(res) > 2 else None,
                                           'tags': [{k: g.get(k) for k in TAG_KEYS if k in g}
                                                    for g in (res[2] if len(res) > 2 else [])]})
            except Exception as exc:
                print(f'[read] F6 rewards (whole): no prices ({str(exc)[:80]})', flush=True)
                rows = None
            return None, rows

        def done(r):
            if self._press_stale(seq, 'level/tree'):
                return
            lv2, rows = r
            if lv2:
                self._lv_text = held.get('lv_text', '')
                self._lv_stats = held.get('lv_stats') or {}
                self._lv_unsure = bool(held.get('lv_unsure'))
                self._level_found(ctx, lv2)
                return
            if isinstance(rows, tuple) and rows[0] in ('tree_off', 'tree'):
                rec = getattr(self, '_rec', None)  # the tree was on screen: keep this press in captures\passive
                if rec is not None:
                    rec.set_kind('passive')
                note_capture(self, tree_screen=True, tree_read={'tried': False, 'why': 'reading_off'}
                             if rows[0] == 'tree_off' else {'node_names': [str(getattr(c, 'name', c)) for c in rows[1][:8]]})
            if isinstance(rows, tuple) and rows[0] == 'tree_off':
                print('[read] F6: passive tree screen, tree reading is off', flush=True)
                if card:
                    self.card.show(ctx, [('패시브 트리네요', 'title'),
                                         ('트리 읽기는 지금 꺼 뒀어요. 앱의 "패시브 트리"에서 빌드 계획을 보세요.', 'body')], 6)
                return
            if isinstance(rows, tuple) and rows[0] == 'tree':
                # the passive tree is open; the node card was not read near the mouse (home tests 1.0.50/1.0.52)
                _t, found, whole = rows
                print(f'[read] F6: passive tree screen, node name {"near the mouse" if near else "in the whole picture"}'
                      f' {bool(found)} -> start marking', flush=True)
                if not self.state.build:
                    print('[read] F6: passive tree screen, no build loaded -> not read', flush=True)
                    note_capture(self, tree_read={'tried': False, 'why': 'no_build'})
                    self.card.show(ctx, [('패시브 트리네요', 'title'),
                                         ('화살표를 띄우려면 앱 빌드 탭에서 빌드를 먼저 불러와 주세요.', 'body')], 10)
                    return
                # the fixed zoom (user 2026-12-21) lets the same picture be lined up without marks; marks only
                # when that fails
                def marks():
                    if found:
                        self._ask_marks(ctx, found, whole, shot, None)
                    else:
                        self._ask_marks(ctx, [], text, shot, '트리 위치를 못 찾았어요. 확대·축소를 평소 배율로 두고 다시 F6')
                pp.read_fixed(shot, marks, still=fresh)
                return
            if rows:
                if self._reward_gone(token):
                    return
                self.state.status('보상 시세를 비교했어요 (게임 위 카드).')
                tags = held.get('tags') or []
                if tags and self.price_tags is not None and getattr(self.state.settings, 'reward_tags', True):
                    self.price_tags.show(tags, tuple(ctx[2:6]), 25)
                self._note_capture(card=[r[0] for r in rows])
                self.card.show(ctx, rows, 25)
                return
            def nothing():
                self.state.status('읽을 걸 못 찾았어요. 노드·레벨 숫자 위에 마우스를 올리고 눌러 주세요. 아이템은 복사해서.')
                if card:
                    self.card.show(ctx, self.cheat_rows('뭘 읽을지 못 찾았어요'), 10)
            # home 2026-12-22: the tree window was open but OCR missed its title words ("뭘 읽을지 못 찾았어요").
            # Same picture, no new capture: try to find the tree by its drawing alone at the fixed zoom; it counts
            # only with many taken nodes found, so another screen doesn't turn into a tree read.
            if reading and self.state.build and pp.tree() is not None:
                print('[read] F6: no tree title read, trying the picture alone (fixed zoom)', flush=True)
                pp.read_fixed(shot, nothing, min_nodes=PICTURE_ONLY_MIN_NODES, still=fresh)
                return
            nothing()

        def fail(msg):
            if not self._press_stale(seq, 'level/tree'):
                self.state.status(f'화면을 읽지 못했어요: {msg}')
        run_bg(self.root, work, done, fail=fail, state=self.state, busy='같은 화면에서 레벨 찾는 중...', alive=fresh)

    def _ask_marks(self, ctx, cands, text, shot, why):
        """Not sure where the tree is: start "hover 3 nodes"; this press counts as the first one if a node was read."""
        pp = self.pages['패시브 길']
        if pp.overlay is None or self.active_overlay is not pp.overlay:
            pp.show_overlay(quiet=bool(cands))
            if pp.overlay is None:
                return
        else:
            pp.start_marking(quiet=bool(cands), why=why)
        if cands:
            pp.add_mark(ctx, text, shot, cands)

    def _level_found(self, ctx, lv):
        from .. import builds_store
        text, self._lv_text = getattr(self, '_lv_text', ''), ''
        stats, self._lv_stats = getattr(self, '_lv_stats', None) or {}, {}
        unsure, self._lv_unsure = bool(getattr(self, '_lv_unsure', False)), False
        # the one gate every F6 level path goes through (crop, whole, whole-only, level key): the level to write
        # and the name must come from the same "레벨 N <name>" line, else nothing is written (review ea42512)
        unsure = unsure or builds_store.who_clash(text) or not builds_store.level_fits(text, lv)
        who = builds_store.who_from_text(text)
        print(f'[read] F6 level {lv}: character {"seen " + who["class"] + "/" + str(who["asc"]) if who else "not read"}'
              f' · window stats {len(stats)}' + (' · unsure' if unsure else ''), flush=True)
        self._panel_now = {}
        if not unsure and who and stats and self._save_panel_stats(who, lv, stats):
            self._panel_now = stats                         # the card says "저장 ✔" only when it really was saved
        me = self.state.build
        if not self.state.settings.build_is_mine:          # a guide is open: compare with the character in use
            from .. import gear_store
            from types import SimpleNamespace
            own = gear_store.owner()
            me = SimpleNamespace(class_name=own.split('/')[0], ascendancy=own.split('/')[1]) if own else None
        if not unsure and builds_store.other_character(who, me):
            self._other_character(ctx, lv, who)
            return
        if who is not None and not who.get('asc') and me is not None and (getattr(me, 'ascendancy', '') or '') \
                not in ('', 'None'):
            unsure = True       # "몽크" only, my Monk has an ascendancy: maybe another Monk, maybe a lost name
        if unsure:
            who = None
        if (who is None and me is not None or unsure) and '빌드' in self.pages \
                and hasattr(self.pages['빌드'], 'offer_level'):
            # only the number was read: whose level it is isn't known, so nothing is written yet (review 26c1c71)
            self.pages['빌드'].offer_level(lv)
            self.state.status(f'레벨 {lv}만 읽었어요 (캐릭터는 못 읽음). 맞으면 빌드 탭에서 "레벨 {lv} 넣기"를 눌러 주세요.')
            if self.state.settings.advice_card:
                self.card.show(ctx, [(f'레벨 {lv}로 보여요', 'title'),
                                     ('어느 캐릭터인지는 못 읽어서 아직 안 넣었어요', 'body'),
                                     ('캐릭터 창(C)을 연 채로 다시 F6 · 또는 앱 빌드 탭에서 "넣기"', 'dim')], 7)
            return
        title = self.pages['빌드'].set_char_level(lv, source='화면에서 읽음')
        if self.state.settings.advice_card:
            rows = [(f'캐릭터 레벨 {lv}', 'title')]
            rows.append((f'빌드 단계: {title}', 'gold') if title else ('빌드 단계는 그대로예요', 'dim'))
            rows.append(('레벨 가이드도 이 레벨로 바꿨어요', 'body'))
            rows += self._panel_rows()
            self.card.show(ctx, rows, 6)

    def _panel_rows(self):
        from .. import char_panel
        st = getattr(self, '_panel_now', None) or {}
        return [('캐릭터 창 능력치 저장 ✔', 'gold'), (char_panel.summary(st), 'body')] if st else []

    def _save_panel_stats(self, who, lv, stats):
        """The character window's numbers go on THAT character's record (never on another one's)."""
        from .. import chars
        if not who.get('asc'):
            # no ascendancy read: it may be an unascended character or a name the OCR lost, and the only record of
            # that class may be someone else's, so nothing is written (review 1de58fd)
            print('[read] window stats not saved: ascendancy not read', flush=True)
            return False
        key = chars.find(who['class'], who['asc']) or f"{who['class']}/{who['asc']}"
        if key:
            chars.set_stats(key, lv, stats)
            page = self.pages.get('빌드')
            if page is not None and hasattr(page, 'show_game_stats'):
                page.show_game_stats()
                if self.state.build is not None and hasattr(page, 'show_summary'):
                    try:
                        page.show_summary()               # "계산값 ≠ 게임 창" right away
                    except Exception as exc:
                        print(f'[read] build tab refresh failed: {str(exc)[:80]}', flush=True)
            return True
        return False

    def _other_character(self, ctx, lv, who):
        """Another class/ascendancy is on screen: nothing of the loaded build changes (level, stage, guide)."""
        from .. import builds_store, build_library
        b = self.state.build
        if not self.state.settings.build_is_mine:
            from .. import gear_store
            from types import SimpleNamespace
            own = gear_store.owner() or '/'
            b = SimpleNamespace(class_name=own.split('/')[0], ascendancy=own.split('/')[1])
        seen = ' · '.join(x for x in (builds_store.CLASS_KR.get(who['class'], who['class']),
                                       builds_store.asc_kr(who['asc']) if who.get('asc') else '') if x)
        mine = ' · '.join(x for x in (builds_store.CLASS_KR.get(b.class_name, b.class_name),
                                       builds_store.asc_kr(b.ascendancy) if b.ascendancy not in ('', 'None') else '') if x)
        from .. import chars
        key = chars.find(who['class'], who.get('asc'))
        bid = chars.build_of(key) if key else None
        if bid and builds_store.load(bid) and '빌드' in self.pages:
            # this character was used here before: switch to its build, with the level just read
            chars.set_level(key, lv)
            self.pages['빌드'].open_saved(bid, auto_calc=True)
            name = next((i.get('name', '') for i in builds_store.items() if i['id'] == bid), '')
            self.state.status(f'캐릭터를 바꿨어요: {seen} {lv}레벨 → 빌드 "{name}"')
            if self.state.settings.advice_card:
                self.card.show(ctx, [('캐릭터를 바꿨어요', 'title'), (f'{seen} · 레벨 {lv}', 'gold'),
                                     (f'빌드: {name}', 'body'), (f'{mine} 기록은 그대로 있어요', 'dim')], 6)
            return
        guides = [g for g in build_library.entries() if who.get('asc') and g.get('group') == who['asc']]
        self.state.status(f'다른 캐릭터({seen} {lv}레벨)라서 지금 빌드({mine})의 레벨은 그대로 뒀어요.')
        if self.state.settings.advice_card:
            rows = [('다른 캐릭터예요', 'warn'), (f'화면: {seen} · 레벨 {lv}', 'title'),
                    (f'지금 빌드: {mine}', 'body'), ('레벨·빌드 단계·레벨 가이드는 그대로 뒀어요', 'body')]
            if guides:
                rows.append((f'이 캐릭터 빌드: 앱 → 빌드 → 📚 빌드 라이브러리 ({builds_store.asc_kr(who["asc"])} 가이드 {len(guides)}개)',
                             'gold'))
            rows += self._panel_rows()
            rows.append(('그 빌드를 열고 "이 빌드는 내 캐릭터예요"를 체크하면 다음부터 F6으로 바로 바뀌어요', 'dim'))
            self.card.show(ctx, rows, 8)

    def read_level(self):
        """Character level from the screen (character panel / character select), read once on the hotkey."""
        ctx = winapi.game_window()
        if not ctx:
            self.state.status('게임 창이 앞에 있고 마우스가 게임 위에 있을 때만 화면을 읽어요.')
            return
        from .. import builds_store
        from ..passive.tree import CLASS_KO
        words = list(CLASS_KO.values()) + list(CLASS_KO.keys())
        lang = self.state.settings.ocr_language
        self.state.status('화면에서 캐릭터 레벨 읽는 중...')
        # the level key shares F6's press counter: whichever key was pressed last owns the answer
        self._f6_seq = getattr(self, '_f6_seq', 0) + 1
        seq = self._f6_seq

        def fresh():
            return getattr(self, '_f6_seq', seq) == seq

        def work():
            shot = winapi.grab(ctx)                       # one screenshot for this press
            if not shot:
                return None
            near = winapi.ocr_shot(shot, ctx, lang)
            lv = builds_store.level_from_text(near, words)
            text = near
            if lv is None:                                # same picture, whole window
                whole = winapi.ocr_shot(shot, ctx, lang, whole=True)
                lv = builds_store.level_from_text(whole, words)
                text = whole
            return (lv, text) if lv else None             # the text goes with its own answer (Tk thread sets it)

        def done(r):
            if self._press_stale(seq, 'level key'):
                return                                    # a newer F6 / level key press owns the card and character
            lv, text = r if r else (None, '')
            self._lv_text = text
            if not lv:
                msg = '레벨을 못 읽었어요. 캐릭터 창(C)이나 캐릭터 선택 화면에서 "레벨 숫자" 위에 마우스를 올리고 다시 눌러 주세요.'
                self.state.status(msg)
                if self.state.settings.advice_card:
                    self.card.show(ctx, [('레벨을 못 읽었어요', 'warn'), (msg, 'body')], 6)
                return
            self._level_found(ctx, lv)
        def fail(msg):
            if not self._press_stale(seq, 'level key'):
                self.state.status('레벨 읽기 실패: ' + msg[:80])

        run_bg(self.root, work, done, fail, state=self.state, busy='화면에서 캐릭터 레벨 읽는 중...', alive=fresh)

    def card_compare(self, res):
        """PoB2 comparison finished (item page; res None = failed): put the verdict on the card if still up."""
        if self.card.visible:
            ev = getattr(self.pages['아이템 평가'], 'ev', None)
            unread = len(ev.unknown) if ev else 0
            rows = compare_rows(res, unread) if res else [('PoB2 비교를 못 했어요 (아이템 평가 탭 참고)', 'dim')]
            if ev is not None:                     # 낄지 · 팔지 · 버릴지 on top (same answer as the item tab)
                from .. import evaluate
                swap = evaluate.swap_verdict(res, unread) if res and any(
                    r['key'] == 'CombinedDPS' for r in res.get('rows', [])) else {'style': 'warn', 'short': '판단 보류'}
                d = evaluate.decide(evaluate.three_uses(ev, swap, True, bool(ev.slots)), swap, True, bool(ev.slots))
                rows = [(f'{d["icon"]} {d["label"]}: {d["text"]}', d['style'] if d['style'] != 'dim' else 'body')] + rows
            if res:
                src = self.state.input_summary()
                if src:
                    rows.append((src.replace('계산 입력 · ', '기준: '), 'dim'))
            self.card.update(rows or [('PoB2 비교 결과에 DPS가 없어요', 'dim')], drop=(COMPARE_WAIT,))

    def close(self):
        """Window X: to the tray when that is on (and a tray icon exists), else quit."""
        if getattr(self, 'tray', None) and self.state.settings.close_to_tray:
            self.hide_to_tray()
            return
        self.quit()

    def apply_window_ratio(self, ratio, first=False):
        """Window = the chosen size (1280x800 ...), centred, never smaller (ratio 100 = maximised). Dragged bigger, the last
        size/place is kept across restarts."""
        root = self.root
        ratio = int(ratio or 0)
        mw, mh = min_size(root, self.size)
        root.minsize(mw, mh)
        if first and ratio < 100:
            g = parse_geom(self.state.settings.window_geom)
            sw, sh = root.winfo_screenwidth(), root.winfo_screenheight()
            if g and sys.platform == 'win32' and winapi.on_a_monitor(g[2], g[3], g[0], g[1]):
                # back where the player left it, also on a second monitor (home check 2026-12-21: it always came
                # back on the main monitor because the place was held to the main screen's size)
                w, h = max(g[0], mw), max(g[1], mh)
                x, y = g[2], g[3]
                area = winapi.work_area_at(x + min(w, 400) // 2, y + 12)
                if area:                        # whole window inside that monitor's work area (review 7f9c133)
                    x, y = winapi.fit_in(area, x, y, w, h)
                root.geometry(f'{w}x{h}+{x}+{y}')
                print(f'[app] window back at {x},{y} ({w}x{h})', flush=True)
                return
            if g and g[0] <= sw and g[1] <= sh and -50 < g[2] < sw - 100 and -10 < g[3] < sh - 100:
                w, h = max(g[0], mw), max(g[1], mh)
                x, y = min(g[2], max(0, sw - w)), min(g[3], max(0, sh - h - 40))
                root.geometry(f'{w}x{h}+{x}+{y}')      # the size the player left it at
                return
        if ratio >= 100:
            try:
                root.state('zoomed')
            except tk.TclError:
                root.attributes('-zoomed', True)
            return
        if not first:
            try:
                root.state('normal')
            except tk.TclError:
                pass
        w, h = mw, mh
        sw, sh = root.winfo_screenwidth(), root.winfo_screenheight()
        geo = f'{w}x{h}+{max(0, (sw - w) // 2)}+{max(0, (sh - h) // 2 - 20)}'
        root.geometry(geo)

        def again():
            try:
                if root.state() != 'normal':
                    return
                if (root.winfo_width(), root.winfo_height()) != (w, h):
                    root.geometry(geo)
                root.update_idletasks()
                print(f'[app] window {size_text(self.size)}: want {w}x{h}, got {root.winfo_width()}x{root.winfo_height()} '
                      f'(screen {sw}x{sh})', flush=True)
            except tk.TclError:
                pass
        root.after(200, again)

    def set_size(self, wh):
        """창 크기 (with letters/UI to match). Tk sizes every widget once, so it applies on a restart."""
        st = self.state.settings
        if wh == self.size and parse_size(st.window_res) == wh:
            return
        st.window_res, st.window_geom, st.window_ratio = size_text(wh), '', 0
        st.save()
        from .. import update
        here = update.install_root()
        if here and messagebox.askyesno(APP_NAME, f'창 크기를 {size_text(wh)}로 바꿨어요 (글씨도 같이 커져요). '
                                                  f'지금 다시 켜서 적용할까요?', parent=self.root):
            if self.hotkeys:
                self.hotkeys.stop()
            update.restart(here)
            self.quit()
        else:
            self.state.status(f'창 크기 {size_text(wh)}: 다음에 켤 때 적용돼요')
        self._size_text()

    def maximize(self):
        self.state.settings.window_ratio = 100
        self.state.settings.save()
        self.apply_window_ratio(100)

    def _size_text(self):
        want = size_of(self.root, self.state.settings)
        txt = f'⤢ 창 크기 {size_text(self.size)}' + (f' → {size_text(want)} (다시 켜면)' if want != self.size else '')
        try:
            if self.root.state() == 'zoomed':
                txt += ' · 최대화'
        except tk.TclError:
            pass
        self.size_btn.configure(text=txt)

    def _on_resize(self, e):
        if e.widget is not self.root:
            return
        if self._dpi_changed():
            return
        self._size_text()
        if getattr(self, '_geom_job', None):
            self.root.after_cancel(self._geom_job)
        self._geom_job = self.root.after(1000, self._remember_size)

    def _frame_hwnd(self):
        try:
            return int(self.root.wm_frame(), 16)
        except (tk.TclError, ValueError):
            return 0

    def _dpi_changed(self) -> bool:
        """Windows: the monitor's 배율 changed (or the window went to a monitor with another 배율). Windows then
        blows the window up (1280x800 -> ~1600x1000) while the coach keeps its pixel layout, leaving empty space
        (home check 2026-12-21). The chosen size is in screen pixels, so put the window back to the size it had."""
        if sys.platform != 'win32':
            return False
        dpi = winapi.window_dpi(self._frame_hwnd())
        if not dpi:
            return False
        old = getattr(self, '_dpi', 0)
        self._dpi = dpi
        try:
            normal = self.root.state() == 'normal'
            wh = (self.root.winfo_width(), self.root.winfo_height())
        except tk.TclError:
            return False
        if not old or old == dpi or not normal:
            if normal:
                self._good_wh = wh
            return False
        good = getattr(self, '_good_wh', None)
        print(f'[app] monitor 배율 {old * 100 // 96}% -> {dpi * 100 // 96}%: window kept at {good}', flush=True)
        if good and good != wh:
            self.root.after(120, lambda: self.root.geometry(f'{good[0]}x{good[1]}'))
        return True

    def _remember_size(self):
        """Keep the size/place the player left the window at; maximised is remembered as maximised."""
        self._geom_job = None
        st = self.state.settings
        try:
            state = self.root.state()
            if state == 'zoomed':
                if st.window_ratio != 100:
                    st.window_ratio = 100
                    st.save()
                return
            if state != 'normal':
                return
            g = self.root.wm_geometry()
        except tk.TclError:
            return
        if parse_geom(g) and (g != st.window_geom or st.window_ratio):
            st.window_geom, st.window_ratio = g, 0
            st.save()

    def _size_menu(self):
        m = tk.Menu(self.root, tearoff=0, bg=COLORS['panel'], fg=COLORS['fg'], activebackground=COLORS['button_hi'],
                    activeforeground=COLORS['gold'])
        want = size_of(self.root, self.state.settings)
        m.add_command(label='창 크기 (글씨도 같이, 다시 켜면 적용)', state='disabled')
        for wh in sizes_for(self.root):
            mark = '● ' if wh == want else '   '
            m.add_command(label=f'{mark}{size_text(wh)}' + ('  (최소)' if wh == SIZES[0] else ''),
                          command=lambda wh=wh: self.set_size(wh))
        m.add_separator()
        m.add_command(label='창 최대화', command=self.maximize)
        x, y = self.size_btn.winfo_rootx(), self.size_btn.winfo_rooty()
        m.tk_popup(x, y - 10 - 26 * (len(sizes_for(self.root)) + 3))

    def relaunch_as_admin(self):
        """Start the coach again as administrator (UAC prompt), then close this one."""
        from ..win import single
        exe = winapi._launcher_exe()
        if not exe:
            messagebox.showinfo(APP_NAME, '설치된 코치에서만 돼요. POE2Coach.exe를 오른쪽 클릭 → 관리자 권한으로 실행.',
                                parent=self.root)
            return
        if self.hotkeys:
            self.hotkeys.stop()                    # free the keys for the new coach
        single.release()
        if not winapi.run_as_admin(exe):
            single.acquire(0)
            self.apply_hotkeys()
            self.state.status('관리자 권한 실행이 취소됐어요.')
            return
        self.quit()

    def _admin_warning(self):
        """Game runs as administrator and we don't: Windows drops our hotkeys while the game is in front."""
        if getattr(self, '_admin_warned', False) or winapi.is_elevated() or not winapi.game_looks_elevated():
            return
        self._admin_warned = True
        print('[hotkey] game runs as administrator, coach does not: F-keys are blocked by Windows', flush=True)
        self.game_badge.configure(text='⚠ 게임이 관리자 권한인 것 같아요 (F키가 막힐 수 있음) → 설정 탭 "관리자 권한으로 다시 켜기"',
                                  foreground=COLORS['bad'])
        self.state.status('게임이 관리자 권한으로 켜진 것 같아요 (실행 파일을 못 읽음). F키가 안 먹으면 코치도 관리자 권한으로 켜 주세요.')
        if self.tray:
            self.tray.notify('F키가 막힐 수 있어요', '게임이 관리자 권한인 것 같아요. F키가 안 먹으면 코치도 관리자 권한으로 (설정 탭 맨 위 버튼).')

    def quit(self):
        try:
            from . import ui_state
            ui_state.save(self)
        except Exception:                                     # noqa: BLE001
            pass
        try:
            self._remember_size()
        except Exception:                                     # noqa: BLE001
            pass
        try:
            if getattr(self, 'tray', None):
                self.tray.stop()
            if self.hotkeys:
                self.hotkeys.stop()
            self.card.close()
        finally:
            self.root.destroy()


SIDE_STYLE = {'접두': 'prefix', '접미': 'suffix', '훼손': 'warn', '분열': 'gold', '제작': 'gold'}


ITEM_WORDS = ('희귀도', '아이템 종류', 'Rarity', 'Item Class')


def looks_like_item(text: str) -> bool:
    """Text copied from the game with Ctrl+C on an item."""
    return bool(text) and '--------' in text and any(w in text for w in ITEM_WORDS)


def short_line_stats(text):
    """For the log: how many short lines (node-title-like) OCR found and their lengths. Never the text itself:
    the log goes into diag.txt that the user shares (review 2026-12-17)."""
    short = [len(ln.strip()) for ln in (text or '').splitlines() if 2 <= len(ln.strip()) <= 24][:6]
    return f'short lines {len(short)} (letters {short})'


PICTURE_ONLY_MIN_NODES = 20       # tree found by its drawing alone (title not read): this many taken nodes


def looks_like_tree_screen(text: str) -> bool:
    """The game's passive tree window: its title and the point counters at the top right."""
    flat = ''.join((text or '').split())
    return '패시브스킬' in flat and ('스킬포인트' in flat or '전직포인트' in flat or '무기세트' in flat) \
        or 'PassiveSkill' in flat and ('SkillPoints' in flat or 'AscendancyPoints' in flat)


def ocr_looks_like_item(text: str) -> bool:
    """OCR text of an item tooltip (no separators survive OCR)."""
    if not text:
        return False
    flat = text.replace(' ', '')
    hits = sum(w.replace(' ', '') in flat for w in ITEM_WORDS + ('요구사항', 'Requires', '아이템레벨', 'ItemLevel'))
    return hits >= 1 and ('희귀도' in flat or '아이템종류' in flat or 'Rarity' in flat or 'ItemClass' in flat
                          or hits >= 2)


def same_item(copied: str, ocr_text: str) -> bool:
    """The copied item's name line shows up in the OCR'd tooltip."""
    flat = ocr_text.replace(' ', '')
    for ln in copied.splitlines()[:5]:
        ln = ln.strip().replace(' ', '')
        if len(ln) >= 3 and ':' not in ln and '-' not in ln and ln in flat:
            return True
    return False


PRICE_WAIT = '시세 확인 중...'
COMPARE_WAIT = '내 장비와 비교 중 (PoB2)...'


def item_title(it):
    """The item's own name for the card title (Korean when we know it)."""
    from .. import datastore
    name = it.name or it.base or ''
    if name in ('Coach Candidate', 'Unknown Unique'):
        name = it.base or ''
    try:
        ko = datastore.ko_name(name) if name.isascii() else name
    except Exception:
        ko = name
    return ko or name or '아이템'


def item_card_rows(ev, comparing):
    """Conclusion first (what to do with it), then at most 4 mod lines; the rest is in the app.
    Rows ending in "..." are placeholders that the price / PoB2 answers replace (Card.update drop=)."""
    it = ev.item
    priced = it.rarity in ('Unique', 'Currency')
    if comparing:
        act = COMPARE_WAIT
    elif priced:
        act = PRICE_WAIT
    elif ev.slots:
        act = '비교 가능: 앱 아이템 평가 탭에서 내 빌드와 비교'
    else:
        act = '시세는 앱의 거래소 버튼으로 확인'
    # conclusion first (장착 검토 / 판매 검토 / 제작 검토 / 판단 보류), then the reason, then details (UI review)
    name = item_title(it)
    if priced:
        title = name
    elif ev.unknown:
        title = f'판단 보류 · {name}'
    elif comparing:
        title = f'장착 검토 · {name}'
    elif ev.value and ev.value.get('style') == 'good':
        title = f'판매 검토 · {name}'
    elif it.rarity in ('Normal', 'Magic') and ev.craft_note:
        title = f'제작 검토 · {name}'
    else:
        title = name
    rows = [(title, 'title'), (act, 'gold')]
    if ev.verdict and not priced:
        rows.append((ev.verdict, 'dim'))
    if comparing and priced:
        rows.append((PRICE_WAIT, 'dim'))
    if ev.unknown:
        rows.append((f'못 읽은 줄 {len(ev.unknown)}개: 판단 보류 (Ctrl+Alt+C로 다시 복사)', 'warn'))
    rows.append(('sep', 'sep'))
    if ev.value:                       # rare gear: the slot's money mods instead of the raw mod list
        from ..market import value_mods
        rows.append((ev.value['verdict'], ev.value['style']))
        rows.extend(value_mods.short_rows(ev.value, limit=4))
        rows.append(('이 부위 비싼 옵션 기준 (시세 아님 · 상위 1~2 = 그 옵션의 최고·두 번째 단계)', 'dim'))
        return rows
    lines = [(label, ko, note) for label, ko, _en, note in ev.lines if label not in ('고정', '룬', '인챈트')]
    for label, ko, note in lines[:4]:
        rows.append((f'{ko}' + (f'  · {note}' if note else ''), SIDE_STYLE.get(label, 'body')))
    if len(lines) > 4:
        rows.append((f'옵션 {len(lines) - 4}줄 더 (앱에서 보기)', 'dim'))
    if ev.craft_note:
        rows.append(('제작: ' + ev.craft_note, 'dim'))
    return rows


def item_view(ev, comparing, league):
    """F7: (price window model, rows under it). The window is the game tooltip again + one value box
    (market/price_view.py); the rows are what comes later (PoB2 comparison) or a pointer to the app."""
    from ..market import price_view
    view = price_view.build(ev, league, item_title(ev.item))
    rows = []
    if comparing:
        rows.append((COMPARE_WAIT, 'dim'))
    else:                                      # no PoB2 compare coming: 낄지 · 팔지 · 버릴지 from what is known
        from .. import evaluate
        try:
            d = evaluate.decide(evaluate.three_uses(ev, None, False, bool(ev.slots)), None, False, bool(ev.slots))
            rows.append((f'{d["icon"]} {d["label"]}: {d["text"]}', d['style'] if d['style'] != 'dim' else 'body'))
        except Exception:                      # noqa: BLE001 - the card must still show
            pass
        if ev.slots and ev.item.rarity in ('Rare', 'Magic'):
            rows.append(('내 빌드와 비교: 앱 아이템 평가 탭 (PoB2)', 'dim'))
    return view, rows


def compare_rows(res, unread=0):
    from .. import evaluate
    if not any(r['key'] == 'CombinedDPS' for r in res.get('rows', [])):
        return []
    v = evaluate.swap_verdict(res, unread)
    nums = ' · '.join(f'{k} {x:+.1f}%' if x is not None else f'{k} 미계산' for k, x in (('DPS', v['dps']), ('생존', v['ehp'])))
    out = [(f'{v["short"]}  ·  {nums}', v['style'])]
    if v['res_drop'] and not unread:
        out.append(('저항 상한 아래로: ' + ', '.join(v['res_drop']), 'warn'))
    return out


def removal_rows(plan):
    """The "what would each removal take" picture, only when something on the item is not wanted or the advice
    itself removes a line."""
    from ..craft import coach
    st = getattr(plan, 'state', None)
    if st is None or plan.verdict in ('중단', '베이스 교체', '완성'):
        return []
    try:
        m = coach.removal_map(st, plan.best)
    except Exception as exc:                                  # noqa: BLE001 - the card must still show
        print(f'[card] removal map failed: {type(exc).__name__}', flush=True)
        return []
    if not m:
        return []
    if not any(c['now'] for c in m['cols']) and all(ln['target'] or ln['fractured'] for ln in m['lines']):
        return []
    rows = [(m, 'rmap')]
    if not m['levels_known']:
        rows.append(('절사 칸 ?: 옵션 레벨을 확실히 모르는 줄이 있어서 판정 안 해요 (추측 안 함)', 'dim'))
    elif any(c['key'] == 'whittle' and c['risk'] > 0 for c in m['cols']):
        rows.append(('절사는 가장 낮은 레벨 줄을 지워요. 지금은 지킬 줄이 걸려 있어요', 'bad'))
    rows.append(('sep', 'sep'))
    return rows


def craft_card_rows(plan, a, key='F7'):
    rows = [(('지금: ' if a['uses'] else '') + a['now'], 'title')]
    if a['uses']:
        rows.append(('준비물: ' + ', '.join(a['uses']), 'blue'))
    if a['odds']:
        rows.append((a['odds'], 'body'))
    rm = removal_rows(plan)
    rows.append(('sep', 'sep'))
    rows += rm
    if a['ok']:
        rows.append(('되면 → ' + a['ok'], 'good'))
    if a['fail']:
        rows.append(('안 되면 → ' + a['fail'], 'bad'))
    if not a['uses'] and a['why']:
        rows.append((a['why'], 'body'))
    if a['left']:
        rows.append(('남은 목표: ' + ', '.join(a['left'][:4]), 'dim'))
    try:
        from ..craft import coach as _cc
        cv = _cc.craft_vs_buy(plan)
        dc = _cc.divine_chaos()
        if cv['avg'] is not None and dc and cv['p'] != 1.0:
            rows.append((f'제작 비용: 보통 {cv["avg"] / dc:.1f} div · 운 나쁘면 {cv["bad"] / dc:.1f} div (다음 1줄)', 'dim'))
    except Exception:                                # noqa: BLE001 - a cost line must never break the card
        pass
    caps = getattr(plan, 'level_caps', None) or []
    if caps:                                   # base level: the wanted tier can't roll at this item level
        from ..craft import coach as _coach
        for row in caps[:2]:
            rows.append(('▽ ' + _coach.level_cap_text(row, plan.state.ilvl), 'warn' if row['state'] == 'capped' else 'bad'))
    rows.append((f'오브를 쓴 뒤 아이템에 마우스 올리고 다시 {key}', 'dim'))
    return rows


def main():
    import os
    import time
    print(f'[app] {time.strftime("%Y-%m-%d %H:%M:%S")} start {APP_NAME} {VERSION} p{os.getpid()}', flush=True)
    try:
        from .. import update
        root_dir = update.install_root()
        if root_dir and (root_dir / 'app.new' / '.ready').exists():
            # POE2Coach.exe swaps app.new in before starting us; still here = the swap failed this time
            print(f'[app] update waiting in app.new was not applied (folder busy?); still {VERSION}', flush=True)
    except Exception as exc:                                  # noqa: BLE001 - diagnostics only
        print(f'[app] update check of app.new failed: {str(exc)[:60]}', flush=True)
    winapi.set_dpi_aware()
    from ..win import single
    restart = single.is_restart()
    first = single.acquire(20 if restart else 0)
    woke = second = False
    if not first and not restart:
        woke = single.wake_existing()
        second = False if woke else single.acquire(8)     # no tray to ask: maybe it is just closing
    elif not first:
        second = single.acquire(10)
    what = single.start_decision(restart, first, woke, second)
    if what == 'woke':
        return
    if what == 'busy':
        r = tk.Tk()
        r.withdraw()
        messagebox.showinfo(APP_NAME, '코치가 이미 켜져 있어요. 작업 표시줄 오른쪽 아래 트레이 아이콘을 눌러 주세요.')
        r.destroy()
        return
    root = tk.Tk()
    try:
        App(root)
    except Exception as exc:
        messagebox.showerror(APP_NAME, f'시작하지 못했어요: {exc}')
        raise
    root.mainloop()
    # Window closed for good: leave at once. A slow interpreter shutdown (threads, loaded engine) kept the app
    # folder busy after an update restart, so the swap to the new version failed (2026-12-18).
    print(f'[app] {time.strftime("%H:%M:%S")} exit p{os.getpid()}', flush=True)
    try:
        sys.stdout.flush()
        sys.stderr.flush()
    except Exception:                                         # noqa: BLE001
        pass
    os._exit(0)
