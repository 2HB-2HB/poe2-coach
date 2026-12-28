"""Everything as it was when the coach was closed (user 2026-12-21: "모든 것들은 다 끄기전 상태를 저장해").

Kept in settings.ui_state: the open menu page, the selected tab of every tab row, the market table's
category / search / ticks / "checked only", and the in-app passive tree's zoom and place (per build)."""
from __future__ import annotations

import tkinter as tk
from tkinter import ttk


def _notebooks(w):
    out = []
    for ch in w.winfo_children():
        if isinstance(ch, ttk.Notebook):
            out.append(ch)
        out += _notebooks(ch)
    return out


def _walk(w):
    for ch in w.winfo_children():
        yield ch
        yield from _walk(ch)


def _typed(w) -> bool:
    """A box you type into (not a read-only pick list, not the settings page: those are saved by its button)."""
    if 'settingspage' in str(w):
        return False
    if isinstance(w, ttk.Combobox):
        return str(w.cget('state')) != 'readonly'
    return isinstance(w, (tk.Entry, ttk.Entry, tk.Spinbox, ttk.Spinbox))


def _scrolls(w) -> bool:
    if isinstance(w, (tk.Listbox, ttk.Treeview, tk.Text)):
        return True
    if isinstance(w, tk.Canvas):
        try:
            return bool(w.cget('scrollregion')) and bool(w.cget('yscrollcommand'))
        except tk.TclError:
            return False
    return False


def capture(app) -> dict:
    st = dict(getattr(app.state.settings, 'ui_state', None) or {})
    page = getattr(app, 'current_page', None)
    if page is not None and getattr(page, 'title', None):
        st['page'] = page.title
    tabs = {}
    for nb in _notebooks(app.content):
        try:
            cur = nb.select()
            if cur:
                tabs[str(nb)] = nb.index(cur)
        except tk.TclError:
            pass
    st['tabs'] = tabs
    texts, scroll = {}, {}
    for w in _walk(app.content):
        try:
            if _typed(w):
                v = w.get()
                if v and len(v) < 500:
                    texts[str(w)] = v
            elif _scrolls(w):
                y = w.yview()[0]
                if y > 0:
                    scroll[str(w)] = round(y, 4)
        except tk.TclError:
            pass
    st['texts'], st['scroll'] = texts, scroll
    mp = app.pages.get('시세')
    board = getattr(mp, 'board', None)
    if board is not None:
        st['market'] = {'cat': board.cat, 'q': board.q.get(), 'only': bool(board.only_picked),
                        'picked': sorted(board.picked)[:500]}
    return st


def save(app):
    try:
        s = app.state.settings
        s.ui_state = capture(app)
        s.save()                                     # (the tree view is put in memory first, so always write)
    except Exception as exc:                         # noqa: BLE001 - never block closing
        print(f'[app] ui state not saved: {str(exc)[:80]}', flush=True)


def save_soon(app, ms=1500):
    job = getattr(app, '_ui_state_job', None)
    if job:
        app.root.after_cancel(job)
    app._ui_state_job = app.root.after(ms, lambda: (setattr(app, '_ui_state_job', None), save(app)))


def restore(app):
    """Called once the pages exist."""
    st = getattr(app.state.settings, 'ui_state', None) or {}
    page = st.get('page')
    hidden = {c.title for c in getattr(__import__('poe2coach.ui.app', fromlist=['HIDDEN']), 'HIDDEN', [])}
    if page in app.pages and page not in hidden:
        try:
            app.show(page)
        except Exception:                            # noqa: BLE001
            pass
    for path, idx in (st.get('tabs') or {}).items():
        try:
            nb = app.root.nametowidget(path)
            if isinstance(nb, ttk.Notebook) and 0 <= int(idx) < len(nb.tabs()):
                nb.select(int(idx))
        except (KeyError, tk.TclError, ValueError):
            pass
    app.root.after(800, lambda: _restore_texts(app, st.get('texts') or {}))
    for ms in (2500, 6000):              # lists fill in after their data loads: put the scroll back then
        app.root.after(ms, lambda: _restore_scroll(app, st.get('scroll') or {}))
    m = st.get('market') or {}
    board = getattr(app.pages.get('시세'), 'board', None)
    if board is not None and m:
        try:
            board.picked = set(m.get('picked') or [])
            if m.get('only') and not board.only_picked:
                board._toggle_only()
            if m.get('q'):
                board.q.set(m['q'])
            if m.get('cat') and m['cat'] != board.cat:
                board.pick_cat(m['cat'])
        except Exception as exc:                     # noqa: BLE001
            print(f'[app] market state not restored: {str(exc)[:80]}', flush=True)


def _restore_texts(app, texts):
    for path, v in texts.items():
        try:
            w = app.root.nametowidget(path)
            if _typed(w) and w.get() != v:
                w.delete(0, 'end')
                w.insert(0, v)
        except (KeyError, tk.TclError):
            pass


def _restore_scroll(app, scroll):
    board = getattr(app.pages.get('시세'), 'board', None)
    for path, y in scroll.items():
        try:
            w = app.root.nametowidget(path)
            if _scrolls(w) and abs(w.yview()[0] - y) > 0.001:
                w.yview_moveto(y)
                _snap(w)
                if board is not None and w is board.cv:
                    board._draw_rows()               # the market table draws only the rows in view
        except (KeyError, tk.TclError):
            pass


def _snap(w):
    """Lists drawn on a canvas open at the top of a row, not halfway through one (home check 2026-12-21): the
    canvas can carry snap_y(top) -> the row top to show."""
    snap = getattr(w, 'snap_y', None)
    if snap is None:
        return
    try:
        region = [float(v) for v in str(w.cget('scrollregion')).split()]
        total = region[3] - region[1] if len(region) == 4 else 0
        if total <= 0:
            return
        top = w.canvasy(0)
        want = max(0.0, float(snap(top)))
        if abs(want - top) >= 1:
            w.yview_moveto(want / total)
    except (tk.TclError, ValueError, TypeError):
        pass


def tree_view(settings, key):
    return ((getattr(settings, 'ui_state', None) or {}).get('tree') or {}).get(str(key))


def set_tree_view(settings, key, view):
    st = dict(getattr(settings, 'ui_state', None) or {})
    trees = dict(st.get('tree') or {})
    trees[str(key)] = [round(v, 5) for v in view]
    if len(trees) > 20:
        trees = dict(list(trees.items())[-20:])
    st['tree'] = trees
    settings.ui_state = st
