"""Update prompt: check GitHub on launch (background), ask, download with a progress bar, then restart."""
from __future__ import annotations

import threading
import tkinter as tk
import traceback
from tkinter import ttk

from .. import VERSION, update
from .common import COLORS, FONT_B, TextBox, button


CHECK_EVERY_MIN = 15          # while the coach runs (often hidden in the tray): look for a new release this often


def check_on_start(app, delay_ms=1500):
    """Called once from App.__init__. Silent when offline, up to date, or running from source.
    Then keeps checking every CHECK_EVERY_MIN minutes while the coach runs (a GitHub request, no screen read)."""
    update.cleanup()
    app.root.after(CHECK_EVERY_MIN * 60_000, lambda: _periodic(app))
    if not app.state.settings.auto_update:
        return
    app.root.after(delay_ms, lambda: check_now(app, quiet=True))


def _periodic(app):
    try:
        if app.state.settings.auto_update and getattr(app, 'pending_update', None) is None:
            check_now(app, quiet=True)
    finally:
        app.root.after(CHECK_EVERY_MIN * 60_000, lambda: _periodic(app))


def _busy_playing(app) -> bool:
    """The game is in front: never pop a window over it."""
    try:
        from ..win import winapi
        return bool(winapi.game_in_front())
    except Exception:
        return False


def _window_shown(app) -> bool:
    try:
        return app.root.state() == 'normal'
    except tk.TclError:
        return False


def deliver(app, offer):
    """A newer version was found: never a pop-up. The status bar at the bottom gets a "새 버전 ▸ 업데이트" button
    (user, 2026-12-18); hidden in the tray -> one tray note. With the silent-install setting it installs by itself
    as soon as the game is not in front."""
    app.pending_update = offer
    show_button(app, offer)
    s = app.state.settings
    if getattr(s, 'update_silently', False):
        _install_when_free(app, offer)
        return
    told = getattr(app, '_update_told', None)
    if not _window_shown(app) and told != offer.version and getattr(app, 'tray', None):
        app._update_told = offer.version
        app.tray.notify(f'새 버전 {offer.version}', '코치 창 아래쪽 "업데이트" 버튼으로 받을 수 있어요. 게임 중엔 안 끼어들어요.')


def show_button(app, offer):
    btn = getattr(app, 'update_btn', None)
    if btn is None:
        return
    btn.configure(text=f'새 버전 {offer.version} · 업데이트 ▸')
    if not btn.winfo_ismapped():
        btn.pack(side='right', padx=(8, 0), before=app.hk_label)


def _install_when_free(app, offer):
    if getattr(app, 'pending_update', None) is not offer:
        return
    if _busy_playing(app):
        app.root.after(60_000, lambda: _install_when_free(app, offer))     # try again in a minute
        return
    ask(app, offer, auto=True)


def ask_pending(app):
    """The status-bar button / tray row: look again (always the newest release) and open the update panel."""
    offer = getattr(app, 'pending_update', None)
    if getattr(app, '_asking', False):
        return
    if offer is None:
        check_now(app)
        return
    check_now(app, quiet=False, then_panel=True)


def check_now(app, quiet=False, then_panel=False):
    root = app.root
    result = {}

    def work():
        try:
            result['offer'] = update.check()
        except Exception as exc:          # offline, GitHub down, rate limit...
            result['error'] = str(exc) or exc.__class__.__name__
            print('update check failed:', result['error'])

    def wait(t):
        if t.is_alive():
            root.after(200, lambda: wait(t))
            return
        offer = result.get('offer')
        if 'error' in result:
            if then_panel and getattr(app, 'pending_update', None) is not None:
                ask(app, app.pending_update)
                return
            if not quiet:
                app.state.status('업데이트를 확인하지 못했어요 (인터넷 연결 확인).')
            return
        if not offer:
            if then_panel and getattr(app, 'pending_update', None) is not None:
                ask(app, app.pending_update)                # offline now: still show what we found earlier
                return
            if not quiet:
                app.state.status(f'지금 버전({VERSION})이 최신이에요.')
            return
        if quiet and offer.version == app.state.settings.skip_version:
            return
        if quiet:
            deliver(app, offer)
        else:
            app.pending_update = offer
            show_button(app, offer)
            ask(app, offer)

    t = threading.Thread(target=work, daemon=True)
    t.start()
    root.after(200, lambda: wait(t))


def ask(app, offer, auto=False):
    """The update panel: opens inside the coach window, just above the status bar (no separate pop-up)."""
    root = app.root
    if getattr(app, '_asking', False):
        return
    app._asking = True
    here = update.install_root()
    base = update.installed_base(here)
    method = offer.method(base)
    win = ttk.Frame(root, padding=(12, 8))
    if getattr(app, 'content_body', None) is not None:
        win.pack(side='bottom', fill='x', before=app.content_body)
    else:
        win.pack(side='bottom', fill='x')

    badge = getattr(app, 'update_btn', None)
    if badge is not None and badge.winfo_ismapped():
        badge.pack_forget()                         # the panel says it already (was shown twice)

    def closed(_e=None):
        app._asking = False
        if getattr(app, 'pending_update', None) is not None:
            try:
                show_button(app, app.pending_update)
            except tk.TclError:
                pass
    win.bind('<Destroy>', lambda e: closed() if e.widget is win else None)
    frm = win
    # ONE row (user 2026-12-19): title · 바뀐 점 ▸ · state + small progress bar · buttons. Plain tk labels with
    # the panel colour (a ttk label showed a yellow block on Windows), no emoji (Windows fonts drew a box)
    size = offer.download_size(base) / 1_048_576
    bg = COLORS['bg']
    row = tk.Frame(frm, bg=bg)
    row.pack(fill='x')
    what = f'새 버전 {offer.version} (지금 {VERSION})'
    if here and method:
        what += f' · 약 {size:.0f}MB · 받은 뒤 자동 재시작'
    tk.Label(row, text=what, bg=bg, fg=COLORS['gold'], font=FONT_B).pack(side='left')
    notes = TextBox(frm, height=7)
    notes.line(offer.notes_since().strip() or '(변경 내용 없음)')
    fold = tk.StringVar(value='바뀐 점 ▸')

    def toggle_notes():
        if notes.winfo_ismapped():
            notes.pack_forget()
            fold.set('바뀐 점 ▸')
        else:
            notes.pack(fill='x', pady=(6, 0))
            fold.set('바뀐 점 ▾')
    fl = tk.Label(row, textvariable=fold, bg=bg, fg=COLORS['blue'], cursor='hand2')
    fl.pack(side='left', padx=(12, 0))
    fl.bind('<Button-1>', lambda _e: toggle_notes())
    msg = tk.StringVar(value='')
    state_lab = tk.Label(row, textvariable=msg, bg=bg, fg=COLORS['dim'])
    bar = ttk.Progressbar(row, mode='determinate', maximum=100, length=200)
    buttons = tk.Frame(row, bg=bg)
    buttons.pack(side='right')

    def later():
        win.destroy()                     # stays pending: the status-bar button stays

    def skip():
        app.pending_update = None
        app.state.settings.skip_version = offer.version
        app.state.settings.save()
        btn = getattr(app, 'update_btn', None)
        if btn is not None:
            btn.pack_forget()
        win.destroy()

    def go():
        buttons.pack_forget()                       # nothing to press while it downloads
        msg.set('확인 중...')
        state_lab.pack(side='left', padx=(16, 6))
        res = {}

        def recheck():
            try:
                res['offer'] = update.check()
            except Exception:                             # noqa: BLE001 - offline: go on with what was shown
                res['offer'] = None

        t = threading.Thread(target=recheck, daemon=True)
        t.start()

        def after_check():
            if t.is_alive():
                root.after(150, after_check)
                return
            newest = res.get('offer')
            if newest and update.is_newer(newest.version, offer.version):
                # never download something other than what this panel showed: show the newer one, ask again
                app.pending_update = newest
                show_button(app, newest)
                win.destroy()
                ask(app, newest)
                return
            bar.pack(side='left', padx=(0, 6))
            start(app, offer, method, here, bar, msg, win, state_lab)
        root.after(150, after_check)

    if not here or not method:
        tk.Label(frm, text='설치된 앱이 아니라서(소스 실행) 자동 업데이트는 못 해요. 페이지를 열어 받아 주세요.',
                 bg=bg, fg=COLORS['warn'], wraplength=480).pack(anchor='w', pady=4)
        import webbrowser
        button(buttons, '릴리스 페이지 열기', lambda: webbrowser.open(offer.page)).pack(side='left')
        button(buttons, '나중에', later).pack(side='left', padx=4)
        button(buttons, '이 버전 건너뛰기', skip).pack(side='left')
    elif auto:
        win.after(300, go)                # install-without-asking setting: no buttons at all, it just goes
    else:
        button(buttons, '지금 업데이트', go).pack(side='left')
        button(buttons, '나중에', later).pack(side='left', padx=4)
        button(buttons, '이 버전 건너뛰기', skip).pack(side='left')


def start(app, offer, method, here, bar, msg, win, state_lab=None):
    root = app.root
    state = {'done': 0, 'total': 1, 'error': None, 'ok': False}
    asset = offer.app_zip if method == 'app' else offer.installer

    def progress(done, total):
        state['done'], state['total'] = done, total or 1

    def work():
        try:
            dest = update.download_dir() / asset.name
            update.download(asset, dest, progress)
            if method == 'app':
                update.stage_app_zip(dest, here)
                dest.unlink(missing_ok=True)
                update.restart(here)
            else:
                update.run_installer(dest, here)
            state['ok'] = True
        except Exception as exc:
            traceback.print_exc()
            state['error'] = str(exc) or exc.__class__.__name__

    t = threading.Thread(target=work, daemon=True)
    t.start()

    def tick():
        bar['value'] = 100 * state['done'] / max(1, state['total'])
        msg.set(f"받는 중 · {state['done'] / 1_048_576:.1f} / {state['total'] / 1_048_576:.1f} MB")
        if t.is_alive():
            root.after(150, tick)
            return
        if state['error']:
            msg.set('실패 · ' + state['error'] + ' · 지금 버전은 그대로 쓸 수 있어요.')
            if state_lab is not None:
                state_lab.configure(foreground=COLORS['bad'])
            win.after(8000, win.destroy)
            return
        msg.set('받기 완료 · 다시 켜는 중...')
        if state_lab is not None:
            state_lab.configure(foreground=COLORS['good'])
        root.after(300, app.quit)

    root.after(150, tick)
