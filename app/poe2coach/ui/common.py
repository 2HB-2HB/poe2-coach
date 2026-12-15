"""Shared UI state, settings and small widgets."""
from __future__ import annotations

import json
import queue
import sys
import threading
import tkinter as tk
import traceback
from dataclasses import dataclass, field, asdict
from pathlib import Path
from tkinter import ttk

from .. import paths

FONT = ('Malgun Gothic', 10)
FONT_B = ('Malgun Gothic', 10, 'bold')
FONT_BIG = ('Malgun Gothic', 13, 'bold')
COLORS = {'bg': '#1b1b22', 'panel': '#24242d', 'fg': '#e8e6e3', 'dim': '#9a978f', 'gold': '#e8b64c',
          'good': '#6fd08c', 'bad': '#ef6b6b', 'warn': '#f0c060', 'blue': '#7fb8ff', 'input': '#2d2d38'}

DEFAULT_HOTKEYS = {
    'item': 'Ctrl+Alt+I',        # read the item the player just copied (Ctrl+C) and evaluate it
    'craft': 'Ctrl+Alt+K',       # read the copied item and send it to the crafting coach
    'ocr': 'Ctrl+Alt+P',         # OCR fallback: read the screen around the mouse once
    'overlay': 'Ctrl+Alt+O',     # show the route overlay again (same alignment)
    'realign': 'Ctrl+Alt+L',     # line the overlay up again (after moving/zooming the tree)
    'card_close': 'Ctrl+Alt+X',  # close the in-game card / arrows right away
    'level': 'Ctrl+Alt+J',       # read the character level from the screen (character panel / select screen)
    'tree_read': 'Ctrl+Alt+T',   # read the allocated passive nodes from the open tree (screen picture)
}


@dataclass
class Settings:
    league: str = 'Standard'
    korean_trade: bool = True
    pob_dir: str = ''
    luajit: str = ''
    hotkeys: dict = field(default_factory=lambda: dict(DEFAULT_HOTKEYS))
    overlay_seconds: int = 15
    ocr_language: str = 'ko-KR'
    advice_card: bool = True
    last_build_code: str = ''
    passive_goal: list = field(default_factory=list)
    route_points: int = 8
    auto_update: bool = True
    craft_owned: list | None = None     # keys of omens/currencies the player has; None = not told
    skip_version: str = ''
    char_level: int = 0                 # character level read from the game (0 = not known)
    use_my_gear: bool = False           # put my registered gear into every build/stage automatically

    @classmethod
    def load(cls):
        p = paths.settings_file()
        try:
            data = json.loads(p.read_text(encoding='utf-8'))
            s = cls(**{k: v for k, v in data.items() if k in cls.__dataclass_fields__})
            hk = dict(DEFAULT_HOTKEYS)
            hk.update(s.hotkeys or {})
            s.hotkeys = hk
            return s
        except (OSError, ValueError, TypeError):
            return cls()

    def save(self):
        p = paths.settings_file()
        tmp = p.with_suffix('.tmp')
        tmp.write_text(json.dumps(asdict(self), ensure_ascii=False, indent=1), encoding='utf-8')
        tmp.replace(p)


def bundled_pob() -> Path:
    """PoB2 engine shipped next to the app (packaging puts it in <install>/pob2)."""
    here = Path(sys.executable).resolve().parent
    for cand in (paths.PACKAGE.parent.parent / 'pob2', paths.PACKAGE.parent / 'pob2', here.parent / 'pob2', here / 'pob2'):
        if (cand / 'src' / 'HeadlessWrapper.lua').is_file():
            return cand
    return paths.pob_dir()


def bundled_tree() -> Path:
    cand = paths.DATA / 'tree-1.0.0.json'
    return cand if cand.is_file() else paths.tree_file()


class AppState:
    """What every page shares: settings, the loaded build, the engine, the passive tree."""

    def __init__(self, root):
        self.root = root
        self.settings = Settings.load()
        self.build_xml: bytes | None = None
        self.build = None               # BuildSummary
        self.build_stats = None         # engine eval result for the loaded build
        self.tree = None
        self.listeners = []
        self.status_var = tk.StringVar(value='준비됨')
        self.app = None                 # set by App (for page switching)
        self.extra_guides = []          # guides made from loaded .build files

    # ---- engine
    def engine(self):
        from ..engine.pob import Engine
        root = Path(self.settings.pob_dir) if self.settings.pob_dir else bundled_pob()
        return Engine(root, Path(self.settings.luajit) if self.settings.luajit else None)

    # ---- tree
    def get_tree(self):
        if self.tree is None:
            from ..passive import tree as T
            p = bundled_tree()
            self.tree = T.load(p) if p.is_file() else T.download(paths.tree_file())
        return self.tree

    # ---- build
    def set_build(self, xml, summary, gear=True):
        if gear and self.settings.use_my_gear and xml:
            try:
                from .. import gear_store
                from ..build import pob_code
                xml, put, _bad = gear_store.apply(xml)
                if put:
                    summary = pob_code.summary(xml)
            except Exception:
                traceback.print_exc()
        self.build_xml, self.build, self.build_stats = xml, summary, None
        for fn in list(self.listeners):
            try:
                fn()
            except Exception:
                traceback.print_exc()

    def on_build(self, fn):
        self.listeners.append(fn)

    def status(self, text):
        self.status_var.set(text)


_results = queue.Queue()


def run_bg(root, work, done, fail=None, state: AppState | None = None, busy='계산 중...'):
    """Run `work()` on a thread; done(result) or fail(message) is called later on the Tk thread.

    Worker threads never touch Tk: they put the outcome in a queue that pump_results() drains.
    """
    if state:
        state.status(busy)
    fail = fail or _default_fail(root)

    def target():
        try:
            res = work()
        except Exception as exc:          # shown to the user in plain words
            msg = str(exc) or exc.__class__.__name__
            traceback.print_exc()
            _results.put(lambda: (state and state.status('오류'), fail(msg)))
            return
        _results.put(lambda: (state and state.status('완료'), done(res)))

    threading.Thread(target=target, daemon=True).start()


def pump_results():
    """Call the finished callbacks (Tk thread only)."""
    while True:
        try:
            fn = _results.get_nowait()
        except queue.Empty:
            return
        try:
            fn()
        except Exception:
            traceback.print_exc()


def _default_fail(root):
    from tkinter import messagebox
    return lambda msg: messagebox.showwarning('POE2 코치', msg, parent=root)


class TextBox(ttk.Frame):
    """Scrollable Text with simple tags (gold, good, bad, warn, dim, big, bold)."""

    def __init__(self, parent, height=10, readonly=True, **kw):
        super().__init__(parent)
        self.readonly = readonly
        self.text = tk.Text(self, height=height, wrap='word', bg=COLORS['input'], fg=COLORS['fg'],
                            insertbackground=COLORS['fg'], relief='flat', font=FONT, padx=8, pady=6, **kw)
        sb = ttk.Scrollbar(self, orient='vertical', command=self.text.yview)
        self.text.configure(yscrollcommand=sb.set)
        self.text.pack(side='left', fill='both', expand=True)
        sb.pack(side='right', fill='y')
        for tag, opts in {'gold': {'foreground': COLORS['gold']}, 'good': {'foreground': COLORS['good']},
                          'bad': {'foreground': COLORS['bad']}, 'warn': {'foreground': COLORS['warn']},
                          'dim': {'foreground': COLORS['dim']}, 'blue': {'foreground': COLORS['blue']},
                          'big': {'font': FONT_BIG}, 'bold': {'font': FONT_B}}.items():
            self.text.tag_configure(tag, **opts)
        if readonly:
            self.text.configure(state='disabled')

    def clear(self):
        self.text.configure(state='normal')
        self.text.delete('1.0', 'end')
        if self.readonly:
            self.text.configure(state='disabled')

    def write(self, s, *tags):
        self.text.configure(state='normal')
        self.text.insert('end', s, tags)
        if self.readonly:
            self.text.configure(state='disabled')

    def line(self, s='', *tags):
        self.write(s + '\n', *tags)

    def get(self):
        return self.text.get('1.0', 'end').strip()

    def set(self, s):
        self.clear()
        self.write(s)


def button(parent, text, cmd, **kw):
    return ttk.Button(parent, text=text, command=cmd, **kw)


def fmt(v, digits=1):
    if v is None:
        return '-'
    if isinstance(v, float):
        if abs(v) >= 1000:
            return f'{v:,.0f}'
        return f'{v:,.{digits}f}'.rstrip('0').rstrip('.')
    return str(v)


def signed_pct(p):
    if p is None:
        return ''
    return f'{p:+.1f}%'
