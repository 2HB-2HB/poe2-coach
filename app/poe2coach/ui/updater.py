"""Update prompt: check GitHub on launch (background), ask, download with a progress bar, then restart."""
from __future__ import annotations

import threading
import tkinter as tk
import traceback
from tkinter import ttk

from .. import VERSION, update
from .common import px, COLORS, FONT_B, TextBox, button


CHECK_EVERY_MIN = 15          # while the coach runs (often hidden in the tray): look for a new release this often


def check_on_start(app, delay_ms=1500):
    """Called once from App.__init__. Silent when offline, up to date, or running from source.
    Then keeps checking every CHECK_EVERY_MIN minutes while the coach runs (a GitHub request, no screen read)."""
    here = update.install_root()
    app.update_stuck = bool(here and (here / 'app.new' / '.ready').exists())
    if app.update_stuck:
        # the last small update was downloaded but POE2Coach.exe could not swap it in (folder busy): never loop
        # on it again by itself (user 2026-12-21: 1.5.6 kept restarting). The next try uses the full installer.
        print(f'[app] update: app.new still waiting at start ({VERSION}) -> no automatic update this run', flush=True)
        app.state.status('지난 업데이트를 적용하지 못했어요. 아래 초록 버튼을 누르면 설치 파일로 다시 해요.')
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
    if getattr(s, 'update_silently', False) and not failed_before(app, offer):
        _install_when_free(app, offer)
        return
    told = getattr(app, '_update_told', None)
    if not _window_shown(app) and told != offer.version and getattr(app, 'tray', None):
        app._update_told = offer.version
        app.tray.notify(f'새 버전 {offer.version}', '코치 창 아래쪽 초록 버튼을 누르면 바로 업데이트돼요. 게임 중엔 안 끼어들어요.')


def failed_before(app, offer) -> bool:
    """This version was already tried and we still run the old one (or app.new is stuck): no automatic install,
    and the next try uses the installer instead of swapping the app folder."""
    tries = getattr(app.state.settings, 'update_tries', None)
    n = tries.get(offer.version, 0) if isinstance(tries, dict) else 0
    return getattr(app, 'update_stuck', False) is True or (isinstance(n, int) and n >= 1)


def show_button(app, offer):
    btn = getattr(app, 'update_btn', None)
    if btn is None:
        return
    btn.configure(text=f'새 버전 {offer.version} 업데이트')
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
    """The green status-bar button / tray row: update right away (user 2026-12-20: no 나중에 / 건너뛰기).
    go() looks again first, so it always installs the newest release."""
    offer = getattr(app, 'pending_update', None)
    if getattr(app, '_asking', False):
        return
    if offer is None:
        check_now(app)
        return
    ask(app, offer, auto=True)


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
                ask(app, app.pending_update, auto=True)
                return
            if not quiet:
                app.state.status('업데이트를 확인하지 못했어요 (인터넷 연결 확인).')
            return
        if not offer:
            if then_panel and getattr(app, 'pending_update', None) is not None:
                ask(app, app.pending_update, auto=True)     # offline now: still install what we found earlier
                return
            if not quiet:
                app.state.status(f'지금 버전({VERSION})이 최신이에요.')
            return
        if then_panel:
            app.pending_update = offer
            show_button(app, offer)
            ask(app, offer, auto=True)
        elif quiet:
            deliver(app, offer)
        else:                                  # "업데이트 확인": just the green button, one press installs
            deliver(app, offer)
            app.state.status(f'새 버전 {offer.version}이 있어요. 아래 초록 버튼을 누르면 바로 업데이트돼요.')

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
    if method == 'app' and failed_before(app, offer) and offer.installer:
        method = 'installer'                        # the folder swap failed before: the installer replaces files
        print(f'[app] update: {offer.version} tried before -> installer', flush=True)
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
                app.state.status(f'더 새 버전 {newest.version}이 막 나왔어요. 초록 버튼을 한 번 더 누르면 그걸로 받아요.')
                return
            bar.pack(side='left', padx=(0, 6))
            start(app, offer, method, here, bar, msg, win, state_lab)
        root.after(150, after_check)

    if not here or not method:
        tk.Label(frm, text='설치된 앱이 아니라서(소스 실행) 자동 업데이트는 못 해요. 페이지를 열어 받아 주세요.',
                 bg=bg, fg=COLORS['warn'], wraplength=px(480)).pack(anchor='w', pady=4)
        import webbrowser
        button(buttons, '릴리스 페이지 열기', lambda: webbrowser.open(offer.page)).pack(side='left')
        button(buttons, '닫기', later).pack(side='left', padx=4)
    else:
        win.after(100, go)                # the green button was the yes: no 나중에 / 건너뛰기, it just goes


def start(app, offer, method, here, bar, msg, win, state_lab=None):
    root = app.root
    state = {'done': 0, 'total': 1, 'error': None, 'ok': False}
    asset = offer.app_zip if method == 'app' else offer.installer

    def progress(done, total):
        state['done'], state['total'] = done, total or 1

    st = app.state.settings
    tries = getattr(st, 'update_tries', None)
    tries = dict(tries) if isinstance(tries, dict) else {}
    tries = {k: v for k, v in tries.items() if k == offer.version}      # only the version being installed
    tries[offer.version] = tries.get(offer.version, 0) + 1
    st.update_tries = tries
    st.save()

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
