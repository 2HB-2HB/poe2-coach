"""Update prompt: check GitHub on launch (background), ask, download with a progress bar, then restart."""
from __future__ import annotations

import threading
import tkinter as tk
import traceback
from tkinter import ttk, messagebox

from .. import APP_NAME, VERSION, update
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
    """A newer version was found. Coach window up and not playing -> ask now. Otherwise keep it as pending:
    one tray note, an "update" row in the tray menu, and the question when the window is opened again
    (or, with the silent-install setting, install by itself as soon as the game is not in front)."""
    app.pending_update = offer
    if _window_shown(app) and not _busy_playing(app):
        ask(app, offer)
        return
    s = app.state.settings
    if getattr(s, 'update_silently', False):
        _install_when_free(app, offer)
        return
    told = getattr(app, '_update_told', None)
    if told != offer.version and getattr(app, 'tray', None):
        app._update_told = offer.version
        app.tray.notify(f'새 버전 {offer.version}', '트레이 아이콘을 누르면 업데이트할지 물어봐요. 게임 중엔 안 끼어들어요.')


def _install_when_free(app, offer):
    if getattr(app, 'pending_update', None) is not offer:
        return
    if _busy_playing(app):
        app.root.after(60_000, lambda: _install_when_free(app, offer))     # try again in a minute
        return
    ask(app, offer, auto=True)


def ask_pending(app):
    """The coach window was opened again: ask about the update found while it was hidden."""
    offer = getattr(app, 'pending_update', None)
    if offer is not None and not getattr(app, '_asking', False):
        ask(app, offer)


def check_now(app, quiet=False):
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
            if not quiet:
                messagebox.showwarning(APP_NAME, '업데이트를 확인하지 못했어요 (인터넷 연결 확인).\n' + result['error'],
                                       parent=root)
            return
        if not offer:
            if not quiet:
                messagebox.showinfo(APP_NAME, f'지금 버전({VERSION})이 최신이에요.', parent=root)
            return
        if quiet and offer.version == app.state.settings.skip_version:
            return
        if quiet:
            deliver(app, offer)
        else:
            app.pending_update = offer
            ask(app, offer)

    t = threading.Thread(target=work, daemon=True)
    t.start()
    root.after(200, lambda: wait(t))


def ask(app, offer, auto=False):
    root = app.root
    if getattr(app, '_asking', False):
        return
    app._asking = True
    here = update.install_root()
    base = update.installed_base(here)
    method = offer.method(base)
    win = tk.Toplevel(root)
    win.title('업데이트')
    win.configure(bg=COLORS['bg'])
    win.transient(root)

    def closed(_e=None):
        app._asking = False
    win.bind('<Destroy>', lambda e: closed() if e.widget is win else None)
    frm = ttk.Frame(win, padding=12)
    frm.pack(fill='both', expand=True)
    ttk.Label(frm, text=f'새 버전 {offer.version} 이 나왔어요 (지금 {VERSION}).', font=FONT_B,
              foreground=COLORS['gold']).pack(anchor='w')
    size = offer.download_size(base) / 1_048_576
    how = '앱 파일만 받아요' if method == 'app' else '설치 파일 전체를 받아요'
    ttk.Label(frm, text=f'{how} (약 {size:.0f}MB). 끝나면 자동으로 다시 켜져요.\n설정·가이드·저장한 목표는 그대로 남아요.',
              foreground=COLORS['dim']).pack(anchor='w', pady=(2, 6))
    notes = TextBox(frm, height=8)
    notes.pack(fill='both', expand=True)
    notes.line(offer.notes_since().strip() or '(변경 내용 없음)')
    bar = ttk.Progressbar(frm, mode='determinate', maximum=100)
    msg = tk.StringVar(value='')
    row = ttk.Frame(frm, padding=(0, 8, 0, 0))
    row.pack(fill='x')

    def later():
        win.destroy()                     # stays pending: asked again when the window is opened from the tray

    def skip():
        app.pending_update = None
        app.state.settings.skip_version = offer.version
        app.state.settings.save()
        win.destroy()

    def go():
        for w in row.winfo_children():
            w.configure(state='disabled')
        bar.pack(fill='x', pady=(8, 0))
        ttk.Label(frm, textvariable=msg, foreground=COLORS['dim']).pack(anchor='w')
        start(app, offer, method, here, bar, msg, win)

    if not here or not method:
        ttk.Label(frm, text='설치된 앱이 아니라서(소스 실행) 자동 업데이트는 못 해요. 아래 버튼으로 페이지를 열어 받아 주세요.',
                  foreground=COLORS['warn'], wraplength=480).pack(anchor='w', pady=4)
        import webbrowser
        button(row, '릴리스 페이지 열기', lambda: webbrowser.open(offer.page)).pack(side='right')
    else:
        button(row, '지금 업데이트', go).pack(side='right')
    button(row, '나중에', later).pack(side='right', padx=4)
    button(row, '이 버전 건너뛰기', skip).pack(side='left')
    win.geometry('560x380')
    win.grab_set()
    if auto and here and method:
        win.after(800, go)                # silent-install setting: no click needed (the game is not in front)


def start(app, offer, method, here, bar, msg, win):
    root = app.root
    state = {'done': 0, 'total': 1, 'error': None, 'ok': False}
    asset = offer.app_zip if method == 'app' else offer.installer

    def progress(done, total):
        state['done'], state['total'] = done, total or 1

    def work():
        nonlocal asset, method
        try:
            # a newer version may have come out while this window was open: always take the latest one
            try:
                newest = update.check()
            except Exception:                             # noqa: BLE001 - keep the offer we have
                newest = None
            if newest and update.is_newer(newest.version, offer.version):
                m2 = newest.method(update.installed_base(here))
                a2 = newest.app_zip if m2 == 'app' else newest.installer
                if a2 is not None:
                    print(f'[app] update: {offer.version} -> newer {newest.version} found at download time', flush=True)
                    asset, method = a2, m2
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
        msg.set(f"받는 중... {state['done'] / 1_048_576:.1f} / {state['total'] / 1_048_576:.1f} MB")
        if t.is_alive():
            root.after(150, tick)
            return
        if state['error']:
            messagebox.showwarning(APP_NAME, '업데이트 실패: ' + state['error'] + '\n지금 버전은 그대로 쓸 수 있어요.',
                                   parent=win)
            win.destroy()
            return
        msg.set('다시 켜는 중...')
        root.after(300, app.quit)

    root.after(150, tick)
