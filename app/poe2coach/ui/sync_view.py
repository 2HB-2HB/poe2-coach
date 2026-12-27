"""집·회사 같이 쓰기 (GitHub 개인 저장소): the picture panel in Settings, the 3-step connect window, the runner.

Picture first (user rule): two PCs and the private store between them, arrows coloured by state; the 3 steps are
numbered circles with one button each. Text only where needed (names, times, the conflict choices)."""
from __future__ import annotations

import time
import tkinter as tk
import webbrowser
from tkinter import ttk

from .. import sync
from .common import COLORS, FONT, FONT_B, px, button, run_bg

BG = COLORS['bg']
PANEL = COLORS['panel']
SMALL = (FONT[0], FONT[1] - 1)
REPO_NEW = ('https://github.com/new?name=poe2-coach-sync&visibility=private'
            '&description=POE2+Coach+sync+(private)')


def key_url(device: str) -> str:
    from urllib.parse import quote
    return ('https://github.com/settings/personal-access-tokens/new?name=' + quote(f'POE2Coach sync {device}')
            + '&description=' + quote('POE2 Coach: home/work sync, one private repo only')
            + '&expires_in=366&contents=' + ('read' if device == '회사' else 'write'))   # work PC only reads


def _ago(t):
    if not t:
        return '아직 안 함'
    m = int((time.time() - t) // 60)
    return '방금' if m < 1 else (f'{m}분 전' if m < 60 else (f'{m // 60}시간 전' if m < 1440 else f'{m // 1440}일 전'))


def _pc(c, x, y, label, col, home=True):
    """A small PC picture: house roof for home, tall block for work, with a screen."""
    if home:
        c.create_polygon(x - px(34), y - px(14), x, y - px(42), x + px(34), y - px(14), fill='#2a3242', outline=col, width=2)
    else:
        c.create_rectangle(x - px(26), y - px(46), x + px(26), y - px(14), fill='#2a3242', outline=col, width=2)
        for i in range(3):
            c.create_rectangle(x - px(18) + i * px(13), y - px(38), x - px(10) + i * px(13), y - px(30), fill=col,
                               outline='')
    c.create_rectangle(x - px(30), y - px(10), x + px(30), y + px(26), fill='#10141c', outline=col, width=2)
    c.create_rectangle(x - px(8), y + px(26), x + px(8), y + px(32), fill=col, outline='')
    c.create_text(x, y + px(8), text=label, fill=COLORS['fg'], font=FONT_B)


def _cloud(c, x, y, col, text):
    for dx, dy, r in ((-22, 4, 18), (0, -8, 24), (24, 4, 18)):
        c.create_oval(x + px(dx) - px(r), y + px(dy) - px(r), x + px(dx) + px(r), y + px(dy) + px(r), fill='#1d2533',
                      outline=col, width=2)
    c.create_rectangle(x - px(40), y + px(2), x + px(40), y + px(22), fill='#1d2533', outline='')
    c.create_text(x, y + px(6), text=text, fill=col, font=SMALL)


class SyncPanel(ttk.LabelFrame):
    """Settings section: picture of the two PCs + buttons + conflict choices."""

    def __init__(self, parent, app):
        super().__init__(parent, text='집·회사 같이 쓰기 (내 GitHub 개인 저장소에 장비·빌드 저장)', padding=6)
        self.app = app
        self.c = tk.Canvas(self, height=px(120), bg=BG, highlightthickness=0)
        self.c.pack(fill='x')
        row = ttk.Frame(self)
        row.pack(fill='x', pady=(4, 0))
        self.b_setup = button(row, '연결하기 (3단계)', lambda: SetupWindow(self, app))
        self.b_setup.pack(side='left')
        self.b_now = button(row, '⟳ 지금 맞추기', lambda: app_sync(app, quiet=False))
        self.b_now.pack(side='left', padx=6)
        self.b_off = button(row, '연결 끊기', self.disconnect)
        self.b_off.pack(side='right')
        # which PC this is, changeable without connecting again (user 2026-12-28: the work PC was still asking
        # "both changed" - it had been connected as 집)
        self.dev = tk.StringVar(value=sync.config().get('device') or '집')
        drow = ttk.Frame(self)
        drow.pack(fill='x', pady=(4, 0))
        ttk.Label(drow, text='이 PC:').pack(side='left')
        for v, t in (('집', '집 (저장·올리기)'), ('회사', '회사 (받아서 보기만)')):
            ttk.Radiobutton(drow, text=t, value=v, variable=self.dev, command=self.set_device).pack(side='left', padx=6)
        self.box = ttk.Frame(self)
        self.box.pack(fill='x')
        self.c.bind('<Configure>', lambda _e: self.redraw())
        app.sync_panel = self

    def set_device(self):
        c = sync.config()
        c['device'] = self.dev.get()
        if sync.receive_only(c):
            c['conflicts'] = {}                    # the work PC takes home's side: nothing left to ask
        sync.save_config(c)
        self.redraw()
        if sync.ready():
            app_sync(self.app, quiet=False)

    def disconnect(self):
        from ..win import secret
        c = sync.config()
        c['on'] = False
        sync.save_config(c)
        secret.clear()
        self.redraw()

    def redraw(self):
        c = self.c
        c.delete('all')
        w = max(c.winfo_width(), px(500))
        conf = sync.config()
        if hasattr(self, 'dev') and self.dev.get() != (conf.get('device') or '집'):
            self.dev.set(conf.get('device') or '집')
        on = sync.ready()
        err = conf.get('last_error')
        col = COLORS['bad'] if err else (COLORS['good'] if on else '#4a5568')
        me = conf.get('device') or '집'
        other = conf.get('other') or ('회사' if me == '집' else '집')
        y = px(64)
        _pc(c, px(70), y, me, col, home=(me != '회사'))
        _pc(c, w - px(70), y, other, col if conf.get('other') else '#4a5568', home=(me == '회사'))
        _cloud(c, w / 2, y - px(10), col, '개인 저장소' if on else '연결 안 됨')
        ro = sync.receive_only(conf)            # work PC: home's things only come down (user 2026-12-28)
        for x0, x1 in ((px(110), w / 2 - px(50)), (w / 2 + px(50), w - px(110))):
            c.create_line(x0, y - px(4), x1, y - px(4), fill=col, width=3, arrow='first' if ro else 'both',
                          dash=() if on else (4, 4))
        if on:
            msg = f'마지막 맞춤: {_ago(conf.get("last"))}'
            if ro:
                msg = '이 PC는 받기만 (집 것을 보여주고 올리지 않아요) · ' + msg
            if conf.get('other_at'):
                msg += f' · {other}에서 올린 것: {_ago(conf.get("other_at"))}'
        else:
            msg = '"연결하기"를 누르면 3단계로 안내해요. 한 번만 하면 돼요 (PC마다).'
        if err:
            msg = '⚠ ' + err
        c.create_text(w / 2, px(110), text=msg, fill=COLORS['bad'] if err else COLORS['dim'], font=SMALL)
        self.b_now.state(['!disabled'] if on else ['disabled'])
        self.b_off.state(['!disabled'] if on else ['disabled'])
        self._conflicts(conf)

    def _conflicts(self, conf):
        for wdg in self.box.winfo_children():
            wdg.destroy()
        box = conf.get('conflicts') or {}
        if not box:
            return
        n = len([k for k in box if not (k.startswith('gear/') and sync.twin(k) in box)])
        ttk.Label(self.box, text=f'⚠ 양쪽 PC에서 둘 다 바뀐 것 {n}개: 어느 쪽을 쓸지 골라 주세요 (고르기 전엔 각자 자기 것 · '
                                  '안 고른 쪽도 이 PC에 따로 보관)',
                  foreground=COLORS['warn']).pack(anchor='w', pady=(6, 2))
        local = sync.collect(self.app.state.settings)
        shown = [k for k in box if not (k.startswith('gear/') and sync.twin(k) in box)]   # one row per item
        for key in shown[:8]:
            item = box[key]
            r = ttk.Frame(self.box)
            r.pack(fill='x', pady=1)
            mine = local.get(key)
            ttk.Label(r, text=sync.label(key), width=24).pack(side='left')
            button(r, f'이 PC 것: {_short(mine)}',
                   lambda k=key: self._pick(k, 'mine')).pack(side='left', padx=2)
            button(r, f'{item.get("by") or "다른 PC"} 것: {_short(item.get("remote"))}',
                   lambda k=key: self._pick(k, 'theirs')).pack(side='left', padx=2)

    def _pick(self, key, use):
        sync.resolve(key, use, self.app.state.settings)
        app_sync(self.app, quiet=True)
        self.redraw()


def _short(v) -> str:
    if v is None:
        return '없음 (지움)'
    if isinstance(v, str) and '\n' in v:            # an item copy: its name line
        lines = [x for x in v.splitlines() if x.strip()]
        return (lines[2] if len(lines) > 2 else lines[-1])[:18]
    if isinstance(v, dict):
        if v.get('name'):
            return str(v['name'])[:18]
        if isinstance(v.get('meta'), dict):
            return str(v['meta'].get('name') or '빌드')[:18]
        return '바뀐 내용'
    return str(v)[:18]


class SetupWindow(tk.Toplevel):
    """The 3 steps as numbered circles, one button each."""

    def __init__(self, parent, app):
        super().__init__(parent)
        self.app = app
        self.title('집·회사 같이 쓰기 연결')
        self.configure(bg=BG)
        self.transient(parent.winfo_toplevel())
        conf = sync.config()
        self.device = tk.StringVar(value=conf.get('device') or '집')
        self.repo = tk.StringVar(value=conf.get('repo') or sync.default_repo())
        self.key = tk.StringVar(value='')
        pad = dict(padx=px(14), pady=px(6))
        top = tk.Frame(self, bg=BG)
        top.pack(fill='x', **pad)
        tk.Label(top, text='이 PC는:', bg=BG, fg=COLORS['fg'], font=FONT_B).pack(side='left')
        for v, t in (('집', '집 (저장·올리기)'), ('회사', '회사 (받아서 보기만)')):
            ttk.Radiobutton(top, text=t, value=v, variable=self.device).pack(side='left', padx=6)
        self._step(1, '개인 저장소 만들기 (한 번만, 집이든 회사든 한 곳에서)',
                   '열리는 GitHub 화면에서 "Private"가 골라져 있는지 보고 맨 아래 "Create repository"만 누르면 돼요. '
                   '이미 만들었으면 건너뛰어요.', '저장소 만들기 화면 열기', lambda: webbrowser.open(REPO_NEW))
        self._step(2, '이 PC용 열쇠 만들기 (PC마다 하나)',
                   '열리는 화면에서 "Repository access" → "Only select repositories" → poe2-coach-sync 고르기. '
                   '권한은 이미 채워져 있어요 (집: Read and write, 회사: Read-only). 맨 아래 "Generate token" → 나온 열쇠(github_pat_...) 복사.',
                   '열쇠 만들기 화면 열기', lambda: webbrowser.open(key_url(self.device.get())))
        f = self._step(3, '열쇠 붙여넣고 확인', '저장소 주소는 미리 채워 뒀어요 (다른 이름으로 만들었으면 고치기). '
                       '열쇠만 붙여넣어요. 열쇠는 이 PC에만 잠가서 저장되고 어디에도 올라가지 않아요.', None, None)
        g = tk.Frame(f, bg=PANEL)
        g.pack(fill='x', pady=(4, 0))
        tk.Label(g, text='저장소', bg=PANEL, fg=COLORS['fg']).grid(row=0, column=0, sticky='w')
        ttk.Entry(g, textvariable=self.repo, width=44).grid(row=0, column=1, sticky='we', padx=4, pady=2)
        tk.Label(g, text='열쇠', bg=PANEL, fg=COLORS['fg']).grid(row=1, column=0, sticky='w')
        ttk.Entry(g, textvariable=self.key, width=44, show='•').grid(row=1, column=1, sticky='we', padx=4, pady=2)
        self.ok = button(g, '연결 확인', self.connect)
        self.ok.grid(row=0, column=2, rowspan=2, padx=6)
        # a link to the private repo itself (user 2026-12-28: "링크를 줘야": see it exists / was made Private)
        self.repo_link = tk.Label(g, text='', bg=PANEL, fg=COLORS['blue'], cursor='hand2', font=SMALL)
        self.repo_link.grid(row=2, column=1, sticky='w', padx=4)
        self.repo_link.bind('<Button-1>', lambda _e: self.open_repo())
        self.repo.trace_add('write', lambda *_a: self._show_link())
        self._show_link()
        self.msg = tk.Label(self, text='', bg=BG, fg=COLORS['dim'], font=SMALL, wraplength=px(560), justify='left')
        self.msg.pack(fill='x', **pad)
        tk.Label(self, text='※ 지켜 주는 건 "Private" 저장소뿐이에요. 파일은 압축만 되고 암호는 안 걸려요. 지난 기록도 '
                 '저장소에 남아요. 저장소를 공개로 바꾸면 코치가 맞추기를 멈추고 같이 쓰기를 꺼요. 열쇠는 이 PC에만 있어요.',
                 bg=BG, fg=COLORS['warn'], font=SMALL, wraplength=px(560), justify='left').pack(fill='x', **pad)

    def _step(self, n, title, note, btn, cmd):
        f = tk.Frame(self, bg=PANEL, padx=px(10), pady=px(8))
        f.pack(fill='x', padx=px(14), pady=px(4))
        c = tk.Canvas(f, width=px(40), height=px(40), bg=PANEL, highlightthickness=0)
        c.pack(side='left', anchor='n')
        c.create_oval(px(4), px(4), px(36), px(36), fill=COLORS['gold'], outline='')
        c.create_text(px(20), px(20), text=str(n), fill='#10141c', font=FONT_B)
        body = tk.Frame(f, bg=PANEL)
        body.pack(side='left', fill='x', expand=True, padx=px(8))
        tk.Label(body, text=title, bg=PANEL, fg=COLORS['gold'], font=FONT_B, anchor='w').pack(fill='x')
        tk.Label(body, text=note, bg=PANEL, fg=COLORS['dim'], font=SMALL, anchor='w', justify='left',
                 wraplength=px(470)).pack(fill='x')
        if btn:
            button(body, btn, cmd).pack(anchor='w', pady=(4, 0))
        return body

    def repo_url(self):
        repo = sync.clean_repo(self.repo.get())
        return f'https://github.com/{repo}' if repo else ''

    def _show_link(self):
        url = self.repo_url()
        self.repo_link.configure(text=('🔗 ' + url.replace('https://', '') + ' 열기 (Private인지 확인)') if url else '')

    def open_repo(self):
        url = self.repo_url()
        if url:
            webbrowser.open(url)

    def connect(self):
        repo = sync.clean_repo(self.repo.get())
        key = self.key.get().strip()
        if not repo:
            self.msg.configure(text='저장소 주소를 "내아이디/poe2-coach-sync" 모양으로 넣어 주세요.', fg=COLORS['bad'])
            return
        if not key:
            self.msg.configure(text='열쇠를 붙여넣어 주세요.', fg=COLORS['bad'])
            return
        device = self.device.get()
        self.ok.state(['disabled'])
        self.msg.configure(text='확인 중...', fg=COLORS['dim'])

        def work():
            sync.check_repo(repo, key, write=(device != '회사'))
            return True

        def done(_r):
            from ..win import secret
            secret.save(key)
            c = sync.config()
            c.update(repo=repo, device=self.device.get(), on=True, last_error='')
            sync.save_config(c)
            self.key.set('')
            self.msg.configure(text='연결됐어요. 지금 한 번 맞춰요.', fg=COLORS['good'])
            app_sync(self.app, quiet=False)
            self.after(1500, self.destroy)

        def fail(m):
            self.ok.state(['!disabled'])
            self.msg.configure(text=f'연결 못 했어요: {m}', fg=COLORS['bad'])
        run_bg(self, work, done, fail=fail)


# ------------------------------------------------------------------ the runner (app)
def app_sync(app, quiet=True):
    """One sync in the background. Applies what the other PC changed and tells the player in one line."""
    if not sync.ready() or getattr(app, '_sync_busy', False):
        return
    app._sync_busy = True
    st = app.state

    def done(res):
        app._sync_busy = False
        app._sync_fp = sync.fingerprint(st.settings)
        got = res.get('got') or []
        if got:
            kinds = sorted({sync.GROUP_KR.get(k.split('/')[0], '') for k in got} - {''})
            st.status(f'{res.get("other") or "다른 PC"}에서 바꾼 것 받음: {", ".join(kinds)}')
            refresh_after(app, got)
        elif not quiet:
            st.status('집·회사 맞춤 완료' + (' (보낸 것 있음)' if res.get('sent') else ''))
        if res.get('conflicts'):
            st.status(f'⚠ 양쪽에서 둘 다 바뀐 것 {len(res["conflicts"])}개: 설정 → 일반 → 집·회사 같이 쓰기에서 골라 주세요')
        _panel(app)

    def fail(msg):
        app._sync_busy = False
        c = sync.config()
        c['last_error'] = str(msg)[:120]
        sync.save_config(c)
        if not quiet:
            st.status(f'맞추기 실패: {msg}')
        _panel(app)
    run_bg(app.root, lambda: sync.run(st.settings), done, fail=fail, busy='집·회사 맞추는 중...' if not quiet else '')


def _panel(app):
    p = getattr(app, 'sync_panel', None)
    if p is not None:
        try:
            p.redraw()
        except tk.TclError:
            pass


def refresh_after(app, keys):
    """Screens that show synced data read it again (gear, builds, my tree)."""
    groups = {k.split('/')[0] for k in keys}
    pages = getattr(app, 'pages', {})
    try:
        if groups & {'gear', 'cgear', 'win'} and '아이템 평가' in pages and hasattr(pages['아이템 평가'], 'reload_gear'):
            pages['아이템 평가'].reload_gear()
        if groups & {'gear', 'cgear'} and '빌드' in pages and hasattr(pages['빌드'], 'open_saved') \
                and app.state.settings.use_my_gear:
            from .. import builds_store
            cur = builds_store.current()                  # the open build gets the gear that just came in
            if cur:
                pages['빌드'].open_saved(cur['id'], auto_calc=True)
        if groups & {'build', 'build_current'} and '빌드' in pages and hasattr(pages['빌드'], 'fill_saved'):
            pages['빌드'].fill_saved()
        if groups & {'lib', 'libinfo'}:
            lib = getattr(pages.get('빌드'), '_library', None)
            if lib is not None and lib.winfo_exists():
                lib.sc.redraw()
        if 'set' in groups and '빌드' in pages and hasattr(pages['빌드'], 'set_char_level'):
            lv = getattr(app.state.settings, 'char_level', 0)
            if lv:
                pages['빌드'].set_char_level(lv, source='다른 PC')
    except Exception as exc:
        print(f'[sync] refresh: {type(exc).__name__}', flush=True)


def saved_here(app, what='빌드'):
    """A build or guide file was just saved on this PC: send it to the player's private repo now, or say that it
    stays on this PC only and where to turn the GitHub save on (user 2026-12-24: loaded build files go to GitHub)."""
    if app is not None and sync.ready():
        app_sync(app, quiet=False)
        return f'{what} 저장 · 내 개인 GitHub 저장소에도 보내요'
    msg = f'{what}은 이 PC에만 저장됐어요 · GitHub에도 저장하려면 설정 → 일반 → 집·회사 같이 쓰기'
    try:
        app.state.status(msg)
    except Exception:                                   # noqa: BLE001
        pass
    return msg


def schedule(app, first_ms=6000, every_ms=5 * 60 * 1000):
    """Sync a few seconds after start, then every 5 minutes (network only; nothing on screen is read)."""
    def tick():
        try:
            if sync.ready():
                app_sync(app, quiet=True)
        finally:
            app.root.after(every_ms, tick)
    app.root.after(first_ms, tick)
