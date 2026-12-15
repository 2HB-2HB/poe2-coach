"""Update prompt: check GitHub on launch (background), ask, download with a progress bar, then restart."""
from __future__ import annotations

import threading
import tkinter as tk
import traceback
from tkinter import ttk, messagebox

from .. import APP_NAME, VERSION, update
from .common import COLORS, FONT_B, TextBox, button


def check_on_start(app, delay_ms=1500):
    """Called once from App.__init__. Silent when offline, up to date, or running from source."""
    update.cleanup()
    if not app.state.settings.auto_update:
        return
    app.root.after(delay_ms, lambda: check_now(app, quiet=True))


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
        ask(app, offer)

    t = threading.Thread(target=work, daemon=True)
    t.start()
    root.after(200, lambda: wait(t))


def ask(app, offer):
    root = app.root
    here = update.install_root()
    base = update.installed_base(here)
    method = offer.method(base)
    win = tk.Toplevel(root)
    win.title('업데이트')
    win.configure(bg=COLORS['bg'])
    win.transient(root)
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
    notes.line(offer.notes.strip() or '(변경 내용 없음)')
    bar = ttk.Progressbar(frm, mode='determinate', maximum=100)
    msg = tk.StringVar(value='')
    row = ttk.Frame(frm, padding=(0, 8, 0, 0))
    row.pack(fill='x')

    def skip():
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
    button(row, '나중에', win.destroy).pack(side='right', padx=4)
    button(row, '이 버전 건너뛰기', skip).pack(side='left')
    win.geometry('560x380')
    win.grab_set()


def start(app, offer, method, here, bar, msg, win):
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
        root.after(300, app.close)

    root.after(150, tick)
