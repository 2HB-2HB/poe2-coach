"""설정과 도움말 탭."""
from __future__ import annotations

import tkinter as tk
from tkinter import ttk, filedialog, messagebox

import sys
from pathlib import Path

from .. import VERSION, paths
from ..win import winapi
from .common import (px, TextBox, button, DEFAULT_HOTKEYS, FONT, FONT_B, COLORS, fit_scroll, scroll_wheel, bundled_pob,
                     previous_pob, engine_note)

HOTKEY_KO = {'smart': '★ 화면 읽기 (알아서: 노드·화살표·레벨·보상 목록)', 'item': '★ 아이템 시세·평가',
             'craft': '★ 아이템 제작 코치', 'toggle': '★ 닫기 / 화살표 다시 보기',
             'tree_read': '★ 내 패시브 트리 읽기 (화면)', 'realign': '★ 노드 표시·화살표 다시 맞추기',
             'level': '★ 캐릭터 레벨 읽기', 'ocr': '★ 화면 글자 읽기 (OCR)',
             'overlay': '★ 화살표 다시 보이기', 'map_toggle': '★ 맵 기록: 맵 시작/끝',
             'copied': '아이템 (제작 중이면 제작, 아니면 시세)', 'card_close': '카드·화살표 닫기만'}
MAIN_KEYS = ('smart', 'item', 'craft', 'toggle', 'tree_read', 'realign', 'level', 'ocr', 'overlay', 'map_toggle')
EXTRA_NOTE = '아래는 따로 쓰고 싶을 때만 키를 넣으세요 (비워 두면 안 씀).'

HELP = f"""POE2 코치 {VERSION} 사용법

기능마다 키가 따로 있어요 (기본값, 설정 > 단축키에서 전부 바꿀 수 있어요)
  F6 화면 읽기 : 누를 때 화면을 딱 한 번 읽어요 (키를 안 누르면 절대 안 읽어요).
             · 패시브 트리: 노드에 마우스 올리고 F6 (노드 3개) = 화살표 맞추기
             · 트리를 옮기거나 확대했으면 F6 한 번 = 화살표 다시 맞추기 (못 맞추면 노드 3개 다시)
             · 캐릭터 창(C)을 연 채로 F6 = 레벨·전직·능력치 읽기 (캐릭터 선택 화면은 레벨 숫자에 마우스)
  F7 시세  : 아이템에 마우스 올리고 F7 (앱이 게임에 Ctrl+C를 한 번 보내 복사하고, 클립보드를 한 번 읽어요. 화폐도 돼요)
             = 시세 카드 + 아이템 평가 + 획득 기록.
  F10 제작 : 만들고 있는 아이템에 마우스 올리고 F10 = 제작 코치 "지금 할 일" 카드 (복사·읽기는 F7과 똑같이 한 번).
             · F10은 옵션 등급까지 보려고 Ctrl+Alt+C를 한 번 보내요. 자동 복사를 끄면(설정) 직접 복사한 뒤 F7/F10.
  F9 닫기  : 게임 위 카드·화살표 닫기. 아무것도 안 떠 있으면 화살표 다시 보기(화면은 안 읽어요).
  Shift+F6 트리 읽기 · Ctrl+F6 노드 표시/화살표 맞추기 · Alt+F6 레벨 읽기 · Ctrl+F7 글자 읽기
  Shift+F9 화살표 다시 보기 · Ctrl+F9 맵 시작/끝 (F6 하나로도 알아서 골라요. 어느 키든 한 번 = 한 번만 읽기)
  ※ F8은 게임 스크린샷 키라서 비워 뒀어요.
  ※ 같은 자리에서 같은 키를 한 번 더 누르면 카드가 닫혀요.
  ※ F키(Ctrl·Shift·Alt+F키 포함)는 게임 창이 앞에 있을 때만 앱이 가져가요 (다른 프로그램에서는 원래대로 동작).
  ※ 읽을 게 없을 때 F6을 누르면 게임 위에 단축키 목록이 떠요. 앱 아래 상태줄에도 늘 보여요.

1) 빌드 탭: PoB2 빌드 코드나 게임 빌드 플래너 파일을 불러와요. 한 번 불러오면 저장돼서 켤 때 자동으로 열려요.
2) 아이템 평가: 위 F7 방법. "등록 모드"를 켜고 장비창 아이템에 F7 하면 내 장비로 저장돼요.
   시세 탭 "맵 기록": 맵 시작/끝을 누르면 그 사이에 F7로 본 아이템 시세가 맵 수익으로 쌓여요 (맵당·시간당).
3) 제작 코치: 원하는 옵션을 고르면 "지금 할 일"(어떤 오브·에센스·징조를 쓸지)과 확률이 나와요.
   오브를 쓴 뒤 다시 F10을 누르면 다음 할 일이 바로 나와요. "여기서 멈출까?"로 그냥 끼기/계속/사기 비교.
4) 패시브 길: 목표 노드를 고르고 "게임 위에 화살표 표시" → 게임 트리에서 노드 3개에 마우스 올리고 F6씩
   → 화살표가 떠요. 트리를 옮기거나 확대하면 F6 한 번으로 다시 맞춰요 (저절로 따라가지는 않아요: 계정 보호).
   화살표는 다음 3칸만(설정에서 바꿈). "가이드와 다름" 회색 X는 설정에서 켜요.
   내 트리 읽기: "게임 트리 읽기 시작" 버튼 → 맞추고 Enter → 게임에서 F6 한 번.
5) 아틀라스: 한 번 찍어서 저장해 두면 다음부터 기준 2곳만 찍으면 화살표가 나와요.

안전 원칙 (계정 보호)
- 게임에 보내는 입력은 딱 하나: F7을 누르면 Ctrl+C, F10을 누르면 Ctrl+Alt+C 한 번 (재시도 없음, 설정에서 끌 수 있어요).
  노드를 대신 찍거나 오브를 대신 쓰는 일은 절대 없어요.
- 게임 메모리, 게임 파일, 네트워크 패킷을 읽지 않아요.
- 클립보드/화면은 내가 단축키를 누른 그 순간 한 번만 읽어요 (GGG 정책: 키 한 번 = 읽기 한 번).
  키를 안 누르면 화면을 절대 다시 읽지 않아요. 화면 읽기 한 번에 찍은 사진 한 장으로 글자 읽기와 트리 맞추기를 같이 해요.
  화면은 F6(게임 창이 앞에 있을 때)으로만 찍어요. 앱의 맞추기 화면에서 Enter·더블클릭해도 화면을 안 찍어요.
- 인터넷은 버튼을 누를 때만 써요 (PoB2 받기, 트리 받기, 시세). 예외: 켤 때 GitHub에서 새 버전이 있는지만 확인해요
  (설정에서 끌 수 있고, 받는 건 내가 "지금 업데이트"를 눌렀을 때만).

미확인 표시
- 제작 확률: poe2db.tw에 실린 옵션별 가중치로 낸 추정값이에요 (공식 수치 아님). 데이터가 없는 베이스·훼손 후보는
  "붙을 수 있는 옵션 수"로 낸 대략값이라고 따로 표시해요.
- 번역 못 한 옵션은 "미확인"으로 표시하고 계산에서 빼요.
"""


def normalize_combo(text):
    """' ctrl + alt + k ' -> 'Ctrl+Alt+K'; '' if it is not a usable hotkey."""
    try:
        mods, vk = winapi.parse_combo(text or '')
    except ValueError:
        return ''
    parts = [n for bit, n in ((winapi.MOD_CONTROL, 'Ctrl'), (winapi.MOD_ALT, 'Alt'), (winapi.MOD_SHIFT, 'Shift'))
             if mods & bit]
    key = f'F{vk - 0x6F}' if 0x70 <= vk <= 0x7B else chr(vk)
    return '+'.join(parts + [key])


def combo_from_event(e):
    """Tk key event -> 'Ctrl+Alt+K' (None while only modifier keys are down)."""
    key = e.keysym
    if len(key) == 1 and key.isalnum():
        key = key.upper()
    elif key.startswith('F') and key[1:].isdigit() and 1 <= int(key[1:]) <= 12:
        pass
    elif e.keycode and 0x30 <= e.keycode <= 0x5A and sys.platform == 'win32':
        key = chr(e.keycode)                   # Ctrl+Alt+letter on Windows can give odd keysyms
    else:
        return None
    alt = bool(e.state & 0x20000) if sys.platform == 'win32' else bool(e.state & 0x8)
    parts = (['Ctrl'] if e.state & 0x4 else []) + (['Alt'] if alt else []) + (['Shift'] if e.state & 0x1 else [])
    return normalize_combo('+'.join(parts + [key])) or None


def no_tab_stops(w):
    """Settings: Tab never walks through the switches and buttons, and a click leaves no dotted focus ring
    (user ask 2026-12-19). ttk widgets take focus on click only when takefocus allows it."""
    try:
        if not isinstance(w, (tk.Text, ttk.Entry, tk.Entry, ttk.Combobox)):
            w.configure(takefocus=0)
    except tk.TclError:
        pass
    for c in w.winfo_children():
        no_tab_stops(c)


class Toggle(tk.Frame):
    """One on/off setting: a smooth switch + 켬/끔 right before the short name (+ grey note), so the eye does not
    travel across the window (review 2026-12-19). Mouse click on the switch or the name flips it (no Tab stop
    or focus outline: user ask 2026-12-19)."""
    TW, TH = 38, 20
    ON, OFF = '#3f9e95', '#3a4252'          # muted teal / grey (review: low saturation)
    _pics = {}

    def __init__(self, parent, var, text, note='', command=None):
        super().__init__(parent, bg=COLORS['bg'])
        self.var, self.command = var, command
        self.sw = tk.Canvas(self, width=self.TW + 4, height=self.TH + 4, bg=COLORS['bg'], highlightthickness=0,
                            takefocus=0, cursor='hand2')
        self.sw.pack(side='left', anchor='n', pady=(1, 0))
        self.state_lab = tk.Label(self, text='', width=2, bg=COLORS['bg'], fg=COLORS['dim'], font=FONT, anchor='w')
        self.state_lab.pack(side='left', anchor='n', padx=(4, 10))
        left = tk.Frame(self, bg=COLORS['bg'])
        left.pack(side='left', fill='x', expand=True)
        name = tk.Label(left, text=text, bg=COLORS['bg'], fg=COLORS['fg'], font=FONT, anchor='w', justify='left',
                        wraplength=px(640), cursor='hand2')
        name.pack(fill='x')
        if note:
            tk.Label(left, text=note, bg=COLORS['bg'], fg='#a3acba', font=(FONT[0], FONT[1] - 1), anchor='w',
                     justify='left', wraplength=px(640)).pack(fill='x')
        for w in (self.sw, name, self.state_lab):
            w.bind('<Button-1>', lambda _e: self.flip())
        for key in ('<space>', '<Return>'):
            self.sw.bind(key, lambda _e: (self.flip(), 'break')[1])
        var.trace_add('write', lambda *_a: self.draw())
        self.draw()

    def flip(self):
        self.var.set(not bool(self.var.get()))
        if self.command:
            self.command()

    def _picture(self, on):
        """Anti-aliased capsule + round knob (drawn 4x, scaled down once), cached; None without Pillow."""
        key = (on, COLORS['bg'], self._root().winfo_id())     # one picture per Tk root (tests make several)
        if key in Toggle._pics:
            return Toggle._pics[key]
        try:
            from PIL import Image, ImageDraw, ImageTk
        except Exception:                               # noqa: BLE001
            Toggle._pics[key] = None
            return None
        k, w, h, pad = 4, self.TW, self.TH, 3
        im = Image.new('RGBA', (w * k, h * k), (0, 0, 0, 0))
        d = ImageDraw.Draw(im)
        d.rounded_rectangle((0, 0, w * k - 1, h * k - 1), radius=h * k // 2, fill=self.ON if on else self.OFF)
        r = h - 2 * pad
        x = w - pad - r if on else pad
        d.ellipse((x * k, pad * k, (x + r) * k - 1, (pad + r) * k - 1), fill='#ffffff' if on else '#aab2bf')
        im = im.resize((w, h), Image.LANCZOS)
        pic = ImageTk.PhotoImage(im, master=self._root())
        Toggle._pics[key] = pic
        return pic

    def draw(self):
        c, on = self.sw, bool(self.var.get())
        c.delete('all')
        pic = self._picture(on)
        if pic is not None:
            c.create_image(2, 2, image=pic, anchor='nw')
        else:
            w, h = self.TW, self.TH
            track = self.ON if on else self.OFF
            c.create_oval(2, 2, 2 + h, 2 + h, fill=track, outline=track)
            c.create_oval(2 + w - h, 2, 2 + w, 2 + h, fill=track, outline=track)
            c.create_rectangle(2 + h / 2, 2, 2 + w - h / 2, 2 + h, fill=track, outline=track)
            x = 2 + w - h + 3 if on else 5
            c.create_oval(x, 5, x + h - 6, h - 1, fill='#ffffff' if on else '#aab2bf', outline='')
        self.state_lab.configure(text='켬' if on else '끔', fg=COLORS['fg'] if on else COLORS['dim'])


def toggle(parent, var, text, note='', command=None):
    t = Toggle(parent, var, text, note, command)
    t.pack(fill='x', pady=3)
    return t


class SettingsPage(ttk.Frame):
    title = '설정·도움말'
    icon = 'settings'

    def __init__(self, parent, state):
        super().__init__(parent, padding=0)
        self.state = state
        # scrollable: the page is taller than the window on smaller screens (the save button must stay reachable)
        cv = tk.Canvas(self, highlightthickness=0, bg=COLORS['bg'])
        sb = ttk.Scrollbar(self, orient='vertical', command=cv.yview)
        cv.configure(yscrollcommand=sb.set)
        sb.pack(side='right', fill='y')
        cv.pack(side='left', fill='both', expand=True)
        body = ttk.Frame(cv, padding=10)
        win_id = cv.create_window(0, 0, window=body, anchor='nw')
        body.bind('<Configure>', lambda _e: fit_scroll(cv))
        cv.bind('<Configure>', lambda e: (cv.itemconfigure(win_id, width=e.width), fit_scroll(cv)))
        self._cv = cv

        def wheel(e):
            if str(e.widget).startswith(str(self)) and not isinstance(e.widget, tk.Text):
                scroll_wheel(cv, e)
        self.bind_all('<MouseWheel>', wheel, add='+')
        self.bind_all('<Button-4>', wheel, add='+')
        self.bind_all('<Button-5>', wheel, add='+')
        self.body = body
        s = state.settings
        # top: version, and the save bar that only shows while something is changed and not saved
        top = ttk.Frame(body)
        top.pack(fill='x', pady=(0, 6))
        ttk.Label(top, text=f'POE2 코치 {VERSION}', font=FONT_B).pack(side='left')
        button(top, '사용법 보기', self.show_help).pack(side='left', padx=10)
        self.saved_note = ttk.Label(top, text='', foreground=COLORS['good'])
        self.saved_note.pack(side='right', padx=8)
        self.dirty_bar = ttk.Frame(top)
        ttk.Label(self.dirty_bar, text='저장 안 한 변경이 있어요', foreground=COLORS['warn']).pack(side='left', padx=6)
        button(self.dirty_bar, '되돌리기', self.revert).pack(side='left', padx=2)
        button(self.dirty_bar, '💾 저장', self.save).pack(side='left', padx=2)
        self.tabs = ttk.Notebook(body, style='Sub.TNotebook')
        self.tabs.pack(fill='both', expand=True)
        self.tabs.bind('<<NotebookTabChanged>>', lambda _e: (cv.yview_moveto(0), self.after_idle(lambda: fit_scroll(cv))))
        tab_keys, tab_over, tab_gen, tab_info = (ttk.Frame(self.tabs, padding=8) for _ in range(4))
        self.tabs.add(tab_keys, text='단축키')
        self.tabs.add(tab_over, text='게임 위 표시')
        self.tabs.add(tab_gen, text='일반')
        self.tabs.add(tab_info, text='정보·진단')

        # ---------------------------------------------------------------- 단축키
        ttk.Label(tab_keys, text='키 칸을 누르고 원하는 키를 누르면 바뀌어요 (Esc: 취소). F1~F12는 혼자, 글자·숫자는 '
                                 'Ctrl/Alt/Shift와 같이 (예: Ctrl+Alt+K). 저장하면 바로 적용돼요.',
                  foreground='#9a978f', wraplength=px(900)).pack(anchor='w')
        self.hk = {}
        main = ttk.Frame(tab_keys)
        main.pack(fill='x', pady=(6, 0))
        adv = ttk.Frame(tab_keys)
        rows = {}
        for k in DEFAULT_HOTKEYS:
            v = tk.StringVar(value=s.hotkeys.get(k, DEFAULT_HOTKEYS[k]))
            self.hk[k] = v
            # one grid per list: the name column is as wide as its longest name (a fixed width in characters cut
            # the long Korean names under the key box, home check 2026-12-21)
            box = main if k in MAIN_KEYS else adv
            i = rows[box] = rows.get(box, -1) + 1
            ttk.Label(box, text=HOTKEY_KO[k], font=FONT_B if k in MAIN_KEYS else None).grid(
                row=i, column=0, sticky='w', padx=(0, 10), pady=2)
            kb = tk.Label(box, textvariable=v, width=14, bg=COLORS['input'], fg=COLORS['gold'], font=FONT_B,
                          relief='flat', cursor='hand2', takefocus=0, highlightthickness=1,
                          highlightbackground=COLORS['line'], highlightcolor=COLORS['line'])
            kb.grid(row=i, column=1, sticky='w', pady=2)
            for ev in ('<Button-1>', '<Return>', '<space>'):
                kb.bind(ev, lambda _e, v=v, k=k: self.capture(v, k))
            ttk.Label(box, text=' ← 눌러서 바꾸기', foreground='#9a978f').grid(row=i, column=2, sticky='w')
            x = ttk.Button(box, text='비우기', command=lambda v=v: v.set(''))
            if k not in MAIN_KEYS:
                x.grid(row=i, column=3, sticky='w', padx=6)
            self.hk_status = getattr(self, 'hk_status', {})
            st = ttk.Label(box, text='', foreground=COLORS['warn'])
            st.grid(row=i, column=4, sticky='w', padx=6)
            self.hk_status[k] = st
        self.adv_shown = tk.BooleanVar(value=any(s.hotkeys.get(k) for k in DEFAULT_HOTKEYS if k not in MAIN_KEYS))
        self.adv_head = tk.Label(tab_keys, text='', bg=COLORS['bg'], fg=COLORS['fg'], font=FONT_B, cursor='hand2',
                                 takefocus=0, highlightthickness=0, anchor='w')
        self.adv_head.pack(anchor='w', pady=(10, 0))
        for ev in ('<Button-1>', '<space>', '<Return>'):
            self.adv_head.bind(ev, lambda _e: (self.adv_shown.set(not self.adv_shown.get()), self._show_adv(adv)))
        self._show_adv(adv)
        button(tab_keys, '단축키 기본값으로', self.reset_hotkeys).pack(side='bottom', anchor='w', pady=(8, 0))
        fk = ttk.Frame(tab_keys)
        fk.pack(side='bottom', fill='x', pady=(8, 0))
        self.fkeys_always = tk.BooleanVar(value=s.fkeys_always)
        toggle(fk, self.fkeys_always, 'F키를 항상 잡아 두기',
               '게임 창을 못 찾아서 F키가 안 될 때만. 켜면 다른 프로그램에서도 그 F키가 코치로 가요 (저장하면 적용)')

        # ---------------------------------------------------------------- 게임 위 표시
        o = ttk.Frame(tab_over)
        o.pack(fill='x')
        ttk.Label(o, text='화살표가 보이는 시간(초):').pack(side='left')
        self.secs = tk.IntVar(value=s.overlay_seconds)
        ttk.Spinbox(o, from_=3, to=120, width=5, textvariable=self.secs).pack(side='left', padx=4)
        ttk.Label(o, text='  화살표 노드 수:').pack(side='left')
        self.steps = tk.IntVar(value=s.overlay_steps or 3)
        ttk.Spinbox(o, from_=1, to=8, width=4, textvariable=self.steps).pack(side='left', padx=4)
        self.diff = tk.BooleanVar(value=s.show_guide_diff)
        self.card = tk.BooleanVar(value=s.advice_card)
        self.reward_tags = tk.BooleanVar(value=s.reward_tags)
        self.send_copy = tk.BooleanVar(value=s.send_copy)
        self.restore_clip = tk.BooleanVar(value=s.restore_clipboard)
        self.trade_lookup = tk.BooleanVar(value=s.trade_lookup)
        self.follow = tk.BooleanVar(value=s.follow_mouse)
        self.passive_read = tk.BooleanVar(value=s.passive_read)
        tk.Frame(tab_over, height=6, bg=COLORS['bg']).pack()
        for var, text, note in ((self.card, '마우스 옆에 결과 카드 표시', '단축키로 읽은 결과를 작은 카드로'),
                                (self.diff, '가이드와 다른 노드를 회색 X로', ''),
                                (self.reward_tags, '보상 목록 줄마다 시세 띄우기', 'F6. 제일 비싼 줄은 금색 테두리'),
                                (self.passive_read, '패시브 트리 화면 읽기',
                                 '트리 창을 열고 확대·축소는 그대로 둔 채 F6 한 번. 배율을 바꾸면 잘못 읽어요'),
                                (self.send_copy, '아이템 복사 키 자동으로 보내기',
                                 'F7은 Ctrl+C, F10은 Ctrl+Alt+C를 한 번 보내요. 끄면 직접 복사한 뒤 키를 눌러요'),
                                (self.restore_clip, '복사 전 내 클립보드 돌려놓기', '클립보드를 한 번 더 읽어서 기본은 끔'),
                                (self.trade_lookup, 'F7 희귀·마법 아이템 거래소 시세 찾기',
                                 '누를 때 검색 1번, 5초에 한 번까지'),
                                (self.follow, '패시브 화살표가 트리 끌기·휠을 따라가기',
                                 '마우스 움직임만 보고(입력은 그대로 게임으로) 화살표를 옮겨요. 화면은 안 읽어요. 휠 배율은 '
                                 '휠 뒤 F6 두 번으로 배워요')):
            toggle(tab_over, var, text, note)

        # ---------------------------------------------------------------- 일반
        from .sync_view import SyncPanel
        SyncPanel(tab_gen, state.app).pack(fill='x', pady=(0, 8))
        tr = ttk.LabelFrame(tab_gen, text='시작·트레이 (작업 표시줄 오른쪽 아래 아이콘)', padding=6)
        tr.pack(fill='x')
        self.close_tray = tk.BooleanVar(value=s.close_to_tray)
        self.min_tray = tk.BooleanVar(value=s.minimize_to_tray)
        self.start_tray = tk.BooleanVar(value=s.start_in_tray)
        xr = ttk.Frame(tr)
        xr.pack(fill='x', pady=(0, 4))
        ttk.Label(xr, text='창 X 버튼을 누르면:').pack(side='left')
        ttk.Radiobutton(xr, text='트레이로 보내기', value=True, variable=self.close_tray).pack(side='left', padx=8)
        ttk.Radiobutton(xr, text='종료', value=False, variable=self.close_tray).pack(side='left')
        ttk.Label(tr, text='트레이로 보냈을 때 끄려면 트레이 아이콘 오른쪽 클릭 → 종료', foreground='#a3acba'
                  ).pack(anchor='w')
        toggle(tr, self.min_tray, '최소화 시 트레이로')
        toggle(tr, self.start_tray, '켤 때 트레이에 숨긴 채로 시작')
        lg = ttk.LabelFrame(tab_gen, text='게임 로그 읽기 (Client.txt, 파일만 읽음)', padding=6)
        lg.pack(fill='x', pady=(8, 0))
        self.clog = tk.BooleanVar(value=s.client_log)
        self.clog_maps = tk.BooleanVar(value=s.client_log_maps)
        self.clog_path = tk.StringVar(value=s.client_log_path)
        self.clog_name = tk.StringVar(value=s.client_log_name)
        toggle(lg, self.clog, '게임 로그 읽기',
               '켜면 게임이 남기는 Client.txt의 새 줄만 읽어요 (게임에 아무것도 안 보내요). 지역이 바뀌면 팁 탭 지도 '
               '갱신, 레벨업 자동 인식, 맵 시간·사망 기록. 게임 설정 파일(언어·해상도·창 모드)도 읽어서 글자 인식 언어를 맞춰요')
        toggle(lg, self.clog_maps, '맵 기록 자동 시작·끝', '새 맵에 들어가면 시작, 다른 맵이나 맵 밖 지역으로 가면 끝 '
               '(은신처·마을 왕복은 같은 맵)')
        pr = ttk.Frame(lg)
        pr.pack(fill='x', pady=(4, 0))
        ttk.Label(pr, text='파일:').pack(side='left')
        ttk.Entry(pr, textvariable=self.clog_path, width=48).pack(side='left', padx=4, fill='x', expand=True)
        button(pr, '자동 찾기', self.find_client_log).pack(side='left', padx=(4, 0))
        button(pr, '직접 고르기', self.pick_client_log).pack(side='left', padx=4)
        nr = ttk.Frame(lg)
        nr.pack(fill='x', pady=(4, 0))
        ttk.Label(nr, text='내 캐릭터 이름:').pack(side='left')
        ttk.Entry(nr, textvariable=self.clog_name, width=20).pack(side='left', padx=4)
        ttk.Label(nr, text='비우면 첫 레벨업 줄에서 가져와요 (파티원 레벨업과 구분용)', foreground='#a3acba').pack(side='left')
        self.clog_note = ttk.Label(lg, text='', foreground='#a3acba')
        self.clog_note.pack(anchor='w', pady=(2, 0))
        sz = ttk.LabelFrame(tab_gen, text='창 크기 (글씨·화면도 같이 커져요 · 아래 상태줄 오른쪽 ⤢ 버튼으로도 바꿔요)', padding=6)
        sz.pack(fill='x', pady=(8, 0))
        from .app import SIZES, sizes_for, size_text
        r1 = ttk.Frame(sz)
        r1.pack(fill='x')
        ttk.Label(r1, text='모니터 해상도 고르듯이 (다시 켜면 적용):').pack(side='left')
        for wh in sizes_for(self.winfo_toplevel()):
            ttk.Button(r1, text=size_text(wh) + (' (최소)' if wh == SIZES[0] else ''),
                       command=lambda wh=wh: state.app and state.app.set_size(wh)).pack(side='left', padx=2)
        ttk.Label(sz, text='창 모서리를 끌어서 더 크게 해도 돼요 (끈 크기·최대화는 다음에 그대로 열려요). 1280x800보다 작게는 안 줄어요.',
                  foreground='#a3acba').pack(anchor='w', pady=(4, 0))
        mk = ttk.LabelFrame(tab_gen, text='시세 기록 (시세표의 하루·한 달 흐름)', padding=6)
        mk.pack(fill='x', pady=(8, 0))
        self.mk_note = ttk.Label(mk, text='', foreground='#a3acba')
        self.mk_note.pack(side='left')
        ttk.Button(mk, text='시세 기록 지우기', command=self.clear_market).pack(side='right')
        self._market_size()
        self.bind('<Map>', lambda _e: self._market_size(), add='+')
        mo = ttk.LabelFrame(tab_gen, text='왼쪽 메뉴 순서 (바로 적용, 저장 필요 없음)', padding=6)
        mo.pack(fill='x', pady=(8, 0))
        ttk.Label(mo, text='메뉴 이름을 마우스로 끌어서 옮기거나, 오른쪽 클릭 → 위로/아래로.').pack(side='left')
        ttk.Button(mo, text='기본 순서로', command=lambda: state.app and state.app.nav.reset_order()).pack(side='right')

        # ---------------------------------------------------------------- 정보·진단
        u = ttk.LabelFrame(tab_info, text=f'업데이트 (지금 {VERSION})', padding=6)
        u.pack(fill='x')
        self.auto_update = tk.BooleanVar(value=s.auto_update)
        self.update_silently = tk.BooleanVar(value=s.update_silently)
        toggle(u, self.auto_update, '새 버전 자동 확인', '켤 때 + 켜져 있는 동안 15분마다')
        toggle(u, self.update_silently, '새 버전 묻지 않고 설치', '게임이 앞에 없을 때만 설치해요')
        button(u, '🔄 지금 업데이트 확인', self.check_update).pack(anchor='w', pady=(4, 0))
        ad = ttk.LabelFrame(tab_info, text='권한·게임 연결', padding=6)
        ad.pack(fill='x', pady=(8, 0))
        r = ttk.Frame(ad)
        r.pack(fill='x')
        button(r, '🩺 게임 연결 진단', self.open_diag).pack(side='left')
        button(r, '🖼 마지막 F6 보기', self.open_captures).pack(side='left', padx=(8, 0))
        if winapi.IS_WIN and not winapi.is_elevated():
            button(r, '🛡 관리자 권한으로 다시 켜기', self.relaunch_admin).pack(side='left', padx=8)
        self.save_caps = tk.BooleanVar(value=s.save_captures)
        toggle(ad, self.save_caps, 'F6 기록 남기기',
               'F6 때 찍은 화면 한 장과 읽은 내용을 이 PC의 기록 폴더(captures)에 최근 20개씩 저장. 인식이 틀렸을 때 '
               '"마지막 F6 보기"로 확인하거나 폴더를 보내 주세요')
        self.admin_always = tk.BooleanVar(value=winapi.runas_admin_flag())
        toggle(ad, self.admin_always, '코치를 항상 관리자 권한으로 켜기',
               '게임이 관리자 권한일 때 필요. 저장 없이 바로 적용, 다음에 켤 때부터 Windows가 물어봐요',
               command=self.toggle_admin_flag)
        f = ttk.LabelFrame(tab_info, text='PoB2 계산 엔진', padding=6)
        f.pack(fill='x', pady=(8, 0))
        self.pob = tk.StringVar(value=s.pob_dir)
        self.pob_note = tk.StringVar()
        r = ttk.Frame(f)
        r.pack(fill='x')
        b1 = button(r, '내장 엔진으로', lambda: self.pob.set(''))
        b1.pack(side='right')
        prev = previous_pob(bundled_pob())
        if prev is not None:                   # the engine before the last installer update: the way back
            button(r, '이전 엔진으로', lambda: self.pob.set(str(prev))).pack(side='right', padx=(8, 0))
        b2 = button(r, '변경', self.pick_pob)
        b2.pack(side='right', padx=8)
        pn = ttk.Label(r, textvariable=self.pob_note, justify='left')      # long paths wrap, buttons stay
        pn.pack(side='left', fill='x', expand=True)
        r.bind('<Configure>', lambda e: pn.configure(
            wraplength=max(px(200), e.width - b1.winfo_reqwidth() - b2.winfo_reqwidth() - px(40))), add='+')
        self.pob.trace_add('write', lambda *_a: self._pob_text())
        self._pob_text()
        # the build tab hides its engine line when the newest PoB2 works: check / update from here then
        er = ttk.Frame(f)
        er.pack(fill='x', pady=(6, 0))

        def build_page():
            app = getattr(self.state, 'app', None)
            return (getattr(app, 'pages', None) or {}).get('빌드') if app else None

        def run(name):
            pg = build_page()
            if pg is not None and hasattr(pg, name):
                getattr(pg, name)()
        button(er, '엔진 확인', lambda: run('check_engine')).pack(side='right')
        button(er, '새 버전 확인·받기', lambda: run('update_engine')).pack(side='right', padx=8)
        def status_line():                     # the build page exists once every page is made
            pg = build_page()
            if pg is not None and hasattr(pg, 'engine_var'):
                ttk.Label(er, textvariable=pg.engine_var, justify='left', wraplength=px(700)).pack(
                    side='left', fill='x', expand=True)
        self.after(300, status_line)
        ttk.Label(tab_info, text=f'설정·기록 폴더: {paths.user_dir()}', foreground='#9a978f').pack(anchor='w', pady=(8, 0))

        # unsaved-changes tracking (menu order and the admin box apply at once and are not counted)
        self._tracked = [self.pob, self.secs, self.steps, self.diff, self.card, self.reward_tags, self.passive_read, self.send_copy,
                         self.restore_clip, self.trade_lookup, self.fkeys_always, self.close_tray, self.min_tray,
                         self.start_tray, self.auto_update, self.update_silently, self.clog, self.clog_maps,
                         self.clog_path, self.clog_name, self.save_caps, self.follow] + list(self.hk.values())
        self._saved_values = self._values()
        no_tab_stops(self)
        for v in self._tracked:
            v.trace_add('write', lambda *_a: self._check_dirty())

    # ------------------------------------------------------------------ helpers (1.0.93 layout)
    def _values(self):
        out = []
        for v in self._tracked:
            try:
                out.append(v.get())
            except (tk.TclError, ValueError):
                out.append(None)
        return out

    def _check_dirty(self):
        dirty = self._values() != self._saved_values
        if dirty and not self.dirty_bar.winfo_ismapped():
            self.dirty_bar.pack(side='right')
        elif not dirty:
            self.dirty_bar.pack_forget()
        self._mark_dupes()

    def _mark_dupes(self):
        seen = {}
        for k, v in self.hk.items():
            c = normalize_combo(v.get()) if v.get().strip() else ''
            self.hk_status[k].configure(text='')
            if c and c in seen:
                self.hk_status[k].configure(text=f'⚠ {HOTKEY_KO[seen[c]].lstrip("★ ")}와 겹쳐요')
            elif c:
                seen[c] = k

    def revert(self):
        for v, val in zip(self._tracked, self._saved_values):
            if val is not None:
                v.set(val)
        self._check_dirty()

    def _market_size(self):
        from ..market import board
        b = board.storage()
        mb = lambda n: f'{n / 1048576:.1f}MB'      # noqa: E731
        self.mk_note.configure(text=f'기록 {mb(b["history"])} · 1시간 사본 {mb(b["cache"])} · 아이콘 {mb(b["icons"])}  '
                                    f'(시간별 48시간 + 하루 1개씩 90일만 두고 오래된 건 저절로 지워요)')

    def clear_market(self):
        from ..market import board
        board.clear_storage()
        app = self.state.app
        if app is not None and '시세' in app.pages:
            app.pages['시세'].board.hist = {}
        self._market_size()
        self.state.status('시세 기록을 지웠어요 (다음에 시세표를 열면 새로 받아요).')

    def _show_adv(self, adv):
        open_ = self.adv_shown.get()
        self.adv_head.configure(text=('▼' if open_ else '▶') + ' 고급 단축키 (따로 쓰고 싶을 때만, 비워 두면 안 씀)')
        if open_:
            adv.pack(fill='x', pady=(4, 0), after=self.adv_head)
        else:
            adv.pack_forget()

    def _pob_text(self):
        # the engine really used for this folder choice (saved or not yet), not just the saved path (review ae3ea53)
        try:
            lj = self.state.settings.luajit
            self.pob_note.set(engine_note(self.pob.get().strip(), bundled_pob(), Path(lj) if lj else None,
                                          own=paths.pob_dir()))
        except Exception:
            d = self.pob.get().strip()
            self.pob_note.set(f'사용자 PoB2 폴더: {d}' if d else '내장 엔진')

    def show_help(self):
        win = tk.Toplevel(self)
        win.title('POE2 코치 사용법')
        win.geometry('900x640')
        t = TextBox(win, height=30)
        t.pack(fill='both', expand=True, padx=8, pady=8)
        t.set(HELP)

    def open_diag(self):
        from .diag_window import DiagWindow
        if self.state.app:
            DiagWindow(self.state.app)

    def relaunch_admin(self):
        if self.state.app:
            self.state.app.relaunch_as_admin()

    def toggle_admin_flag(self):
        ok = winapi.set_runas_admin_flag(bool(self.admin_always.get()))
        if not ok:
            self.admin_always.set(winapi.runas_admin_flag())
            messagebox.showwarning('설정', '설치된 코치에서만 바꿀 수 있어요.', parent=self)
        elif self.admin_always.get():
            messagebox.showinfo('설정', '다음부터 코치를 켤 때 Windows가 관리자 권한을 물어봐요 (예를 누르세요).\n'
                                '지금 바로 바꾸려면 "관리자 권한으로 다시 켜기"를 누르세요.', parent=self)

    def check_update(self):
        if self.state.app:
            from .updater import check_now
            check_now(self.state.app, quiet=False)

    def pick_pob(self):
        d = filedialog.askdirectory(parent=self, title='PoB2 폴더 (src 폴더가 들어 있는 곳)')
        if d:
            self.pob.set(d)

    def capture(self, var, key=None):
        """Small window that records the next key combination pressed in it (only inside this app)."""
        if key in getattr(self, 'hk_status', {}):
            self.hk_status[key].configure(text='키를 누르는 중… (Esc: 취소)')
        win = tk.Toplevel(self)
        win.title('단축키 입력')
        win.transient(self.winfo_toplevel())
        ttk.Label(win, text='원하는 단축키 조합을 누르세요 (Esc: 취소)', padding=20).pack()
        win.grab_set()
        win.focus_force()

        def on_key(e):
            if e.keysym == 'Escape':
                win.destroy()
                self._check_dirty() if hasattr(self, '_tracked') else None
                return
            combo = combo_from_event(e)
            if combo:
                var.set(combo)
                win.destroy()
        win.bind('<KeyPress>', on_key)

    def reset_hotkeys(self):
        for k, v in self.hk.items():
            v.set(DEFAULT_HOTKEYS[k])

    def save(self):
        s = self.state.settings
        combos = {k: normalize_combo(v.get()) if v.get().strip() else '' for k, v in self.hk.items()}
        bad = [k for k, c in combos.items() if not c and self.hk[k].get().strip()]
        if bad:
            for k in bad:
                self.hk_status[k].configure(text='⚠ 못 읽는 키 (F1~F12 혼자, 글자는 Ctrl/Alt/Shift와 같이)')
            self._note('저장 안 됨: 단축키 탭의 ⚠ 줄을 고쳐 줘', COLORS['bad'])
            self.tabs.select(0)
            return
        if not combos.get('smart') and not combos.get('item'):
            if not messagebox.askyesno('설정', '"읽기" 키가 비어 있어요. 게임에서 아이템·노드·레벨을 읽을 키가 없어져요.\n'
                                       '그래도 저장할까요?', parent=self):
                return
        seen = {}
        for k, c in combos.items():
            if not c:
                continue
            if c in seen:
                self._mark_dupes()
                self._note('저장 안 됨: 겹치는 단축키가 있어요 (⚠ 줄)', COLORS['bad'])
                self.tabs.select(0)
                return
            seen[c] = k
        for k, c in combos.items():
            self.hk[k].set(c)
        keys_changed = any(c != normalize_combo(s.hotkeys.get(k, DEFAULT_HOTKEYS[k]) or '') for k, c in combos.items()) or bool(self.fkeys_always.get()) != bool(s.fkeys_always)
        s.pob_dir = self.pob.get().strip()
        s.hotkeys = combos
        s.overlay_seconds = int(self.secs.get())
        s.advice_card = bool(self.card.get())
        s.reward_tags = bool(self.reward_tags.get())
        s.passive_read = bool(self.passive_read.get())
        s.overlay_steps = max(1, min(8, int(self.steps.get() or 3)))
        s.show_guide_diff = bool(self.diff.get())
        s.send_copy = bool(self.send_copy.get())
        s.restore_clipboard = bool(self.restore_clip.get())
        s.trade_lookup = bool(self.trade_lookup.get())
        s.fkeys_always = bool(self.fkeys_always.get())
        s.close_to_tray = bool(self.close_tray.get())
        s.minimize_to_tray = bool(self.min_tray.get())
        s.start_in_tray = bool(self.start_tray.get())
        s.auto_update = bool(self.auto_update.get())
        s.update_silently = bool(self.update_silently.get())
        if s.auto_update:
            s.skip_version = ''
        log_changed = (bool(self.clog.get()), self.clog_path.get().strip()) != (s.client_log, s.client_log_path)
        s.save_captures = bool(self.save_caps.get())
        s.follow_mouse = bool(self.follow.get())
        s.client_log = bool(self.clog.get())
        s.client_log_maps = bool(self.clog_maps.get())
        s.client_log_path = self.clog_path.get().strip()
        s.client_log_name = self.clog_name.get().strip()
        s.save()
        if log_changed and self.state.app:
            used = self.state.app.start_client_log()
            gc = getattr(self.state.app, 'game_config', None) or {}
            extra = (f' · 게임 설정: {gc.get("language", "?")} · {gc.get("width", "?")}x{gc.get("height", "?")} · '
                     f'{gc.get("mode", "?")}') if (used and gc) else ''
            self.clog_note.configure(text=(f'읽는 중: {used}{extra}' if used else
                                           ('파일을 못 찾았어요: 직접 골라 주세요' if s.client_log else '꺼짐')))
        self._saved_values = self._values()
        self._check_dirty()
        # keys are registered again only when a key (or the F-key mode) changed (review 2026-12-19)
        failed = self.state.app.apply_hotkeys() if (self.state.app and keys_changed) else []
        if failed:
            for k, c in combos.items():
                if c and c in failed:
                    self.hk_status[k].configure(text='⚠ 다른 프로그램이 쓰는 키라 등록 못 했어요')
            self._note('저장 완료 · 일부 단축키 등록 실패 (⚠ 줄)', COLORS['warn'])
        else:
            self._note('저장 완료 · 단축키 적용됨' if (self.state.app and keys_changed) else '저장 완료', COLORS['good'])

    def open_captures(self):
        from .capture_view import open_view
        open_view(self.winfo_toplevel())

    def find_client_log(self):
        from .. import client_log
        found = client_log.find_logs()
        if found:
            self.clog_path.set(str(found[0]))
            self.clog_note.configure(text=f'찾았어요 ({len(found)}개 중 최근 것). 저장하면 적용돼요.')
        else:
            self.clog_note.configure(text='자동으로 못 찾았어요. 게임 폴더의 logs\\Client.txt (카카오는 KakaoClient.txt)를 '
                                          '직접 골라 주세요.')

    def pick_client_log(self):
        from tkinter import filedialog
        p = filedialog.askopenfilename(parent=self, title='게임 로그 파일 고르기',
                                       filetypes=[('게임 로그', '*Client.txt'), ('텍스트', '*.txt')])
        if p:
            self.clog_path.set(p)

    def _note(self, text, colour):
        """Short result beside the save area instead of a pop-up; fades after a few seconds."""
        self.saved_note.configure(text=text, foreground=colour)
        if getattr(self, '_note_job', None):
            self.after_cancel(self._note_job)
        self._note_job = self.after(5000, lambda: self.saved_note.configure(text=''))
