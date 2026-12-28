"""Game keyword explanations on item cards (user 2026-12-28: pin the card, then hover "비취의 유산" to see what it
does). Texts are the game's own keyword popups (data/keywords_ko.json from poe2db Keywords, tools/poe2db_keywords.py);
a line with no keyword gets no underline and no card: nothing is written by the coach.
"""
from __future__ import annotations

import re
import tkinter as tk

from .. import datastore
from .common import COLORS, FONT, px

_KW = None
_RX = None
# a keyword counts only as a whole word: Korean particles may follow it ("회피를", "유산은")
_TAIL = r'(?:을|를|이|가|은|는|의|에|에서|으로|로|와|과|도|만|이며|이고)?'
SOURCE = '게임 키워드 설명 (poe2db)'


def table() -> dict:
    global _KW, _RX
    if _KW is None:
        try:
            raw = (datastore.load('keywords_ko.json') or {}).get('keywords') or {}
        except (OSError, ValueError, AttributeError):
            raw = {}
        _KW = {k: v for k, v in raw.items() if len(k) >= 2 and isinstance(v, dict) and v.get('ko_text')}
        names = sorted(_KW, key=len, reverse=True)
        _RX = re.compile(r'(?<![가-힣A-Za-z])(' + '|'.join(re.escape(n) for n in names) + r')' + _TAIL
                         + r'(?![가-힣A-Za-z])') if names else None
    return _KW


def find(text: str, most: int = 3) -> list:
    """[(Korean name, entry)] for the game keywords in one card line, the whole-line one first, then longest."""
    kw = table()
    if not text or _RX is None:
        return []
    t = text.strip()
    got = []
    if t in kw:
        got.append(t)
    for m in _RX.finditer(t):
        if m.group(1) not in got:
            got.append(m.group(1))
    head = got[:1] if got and got[0] == t else []
    rest = sorted([g for g in got if g not in head], key=len, reverse=True)
    return [(g, kw[g]) for g in (head + rest)[:most]]


class KeywordTip:
    """The second card: what the hovered line's keywords mean, beside the item card."""
    BG = '#0c1016'

    def __init__(self, owner):
        self.owner, self.win, self.key = owner, None, None

    def hide(self):
        if self.win is not None:
            try:
                self.win.destroy()
            except tk.TclError:
                pass
        self.win, self.key = None, None

    def show(self, found, anchor):
        """found = find(line); anchor = the widget the card sits beside (the item card's line)."""
        key = tuple(k for k, _e in found)
        if not found or (key == self.key and self.win is not None):
            return
        self.hide()
        w = tk.Toplevel(self.owner)
        w.overrideredirect(True)
        try:
            w.attributes('-topmost', True)
        except tk.TclError:
            pass
        w.configure(bg='#7f6a3a')
        box = tk.Frame(w, bg=self.BG, padx=10, pady=8)
        box.pack(padx=1, pady=1)
        for i, (name, e) in enumerate(found):
            if i:
                tk.Frame(box, bg='#2a2f38', height=1).pack(fill='x', pady=5)
            tk.Label(box, text=name, bg=self.BG, fg=COLORS['gold'], font=(FONT[0], 10, 'bold'),
                     anchor='w').pack(fill='x')
            tk.Label(box, text=e['ko_text'], bg=self.BG, fg='#dfe3ea', font=(FONT[0], 9), justify='left',
                     anchor='w', wraplength=px(320)).pack(fill='x')
        tk.Label(box, text=SOURCE, bg=self.BG, fg=COLORS['dim'], font=(FONT[0], 7), anchor='e').pack(fill='x',
                                                                                                    pady=(6, 0))
        self.win, self.key = w, key
        w.update_idletasks()
        sw, sh = w.winfo_screenwidth(), w.winfo_screenheight()
        tw, th = w.winfo_reqwidth(), w.winfo_reqheight()
        top = anchor.winfo_toplevel()
        lx, rx = top.winfo_rootx(), top.winfo_rootx() + top.winfo_width()
        y = anchor.winfo_rooty()
        nx = rx + 6 if rx + 6 + tw < sw else max(0, lx - 6 - tw)
        ny = min(max(0, y - 8), max(0, sh - th - 4))
        w.geometry(f'+{nx}+{ny}')


def attach(label, text, tip: KeywordTip, active=lambda: True) -> bool:
    """Underline a line that has game keywords and show their card on hover. active() False = do nothing (the
    item card is not pinned yet, so the mouse can't be on it anyway). True when the line got an underline."""
    found = find(text)
    if not found:
        return False
    try:
        f = label.cget('font')
        fam = f if isinstance(f, (tuple, list)) else label.tk.splitlist(f)
        label.configure(font=tuple(fam) + ('underline',), cursor='question_arrow')
    except tk.TclError:
        pass
    label.bind('<Enter>', lambda _e: tip.show(found, label) if active() else None, add='+')
    label.bind('<Leave>', lambda _e: tip.hide(), add='+')
    return True
