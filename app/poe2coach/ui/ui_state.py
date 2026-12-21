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
    if page in app.pages:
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
