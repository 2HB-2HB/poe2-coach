"""설정과 도움말 탭."""
from __future__ import annotations

import tkinter as tk
from tkinter import ttk, filedialog, messagebox

import sys

from .. import VERSION, paths
from ..win import winapi
from .common import TextBox, button, DEFAULT_HOTKEYS, FONT_B

HOTKEY_KO = {'item': '복사한 아이템 평가', 'craft': '복사한 아이템을 제작 코치로', 'ocr': '화면 글자 읽기(OCR, 예비용)',
             'overlay': '화살표 다시 보이기', 'realign': '화살표 맞추기: 마우스 올린 노드 표시',
             'card_close': '게임 위 카드·화살표 닫기', 'level': '캐릭터 레벨 읽기(화면)',
             'tree_read': '내 패시브 트리 읽기(화면)'}

HELP = f"""POE2 코치 {VERSION} 사용법

1) 빌드 탭: PoB2에서 빌드 코드를 복사해 붙여 넣고 "빌드 불러오기".
2) 게임에서 아이템에 마우스를 올리고 Ctrl+Alt+C(옵션 등급 포함 복사) → Ctrl+Alt+I를 누르면
   아이템 평가 탭에 바로 나와요. 제작 중이면 Ctrl+Alt+K로 제작 코치로 보내요.
3) 제작 코치: 원하는 옵션을 고르면 "지금 할 일"(어떤 오브·에센스·징조를 쓸지)과 확률이 나와요.
   오브를 쓴 뒤 다시 복사하고 Ctrl+Alt+K를 누르면 다음 할 일이 바로 나와요.
4) 패시브 길: 목표 노드를 고르고 "게임 위에 화살표 표시" → 직업 초상화 한가운데, 테두리의 ✕ 시작 노드를 차례로 클릭
   → 앱이 화면을 보고 자동으로 맞춰요 (어긋나면 끌기/방향키/휠로 고치고 Enter).
   그 뒤에는 화살표가 클릭을 통과시키니 그대로 게임에서 찍으면 돼요. Ctrl+Alt+O로 다시 보이기,
   트리를 움직였으면 Ctrl+Alt+L로 다시 맞추기. 게임 위 카드·화살표는 Ctrl+Alt+X로 바로 닫혀요.
   ※ 단축키는 모두 이 탭 위쪽에서 바꿀 수 있어요 (저장하면 바로 적용).
※ 빌드는 저장돼서 켤 때 자동으로 불러와요. Ctrl+Alt+J = 화면에서 캐릭터 레벨 읽기, Ctrl+Alt+T = 내 트리 읽기,
   아이템 평가 탭 "등록 모드" = 장비창에서 복사한 아이템을 내 장비로 저장.
5) 아틀라스: 한 번 찍어서 저장해 두면 다음부터 기준 2곳만 찍으면 화살표가 나와요.

안전 원칙 (계정 보호)
- 게임에 키보드/마우스 입력을 절대 보내지 않아요. 노드를 대신 찍거나 오브를 대신 쓰지 않아요.
- 게임 메모리, 게임 파일, 네트워크 패킷을 읽지 않아요.
- 클립보드/화면은 내가 단축키를 누른 그 순간 한 번만 읽어요.
- 인터넷은 버튼을 누를 때만 써요 (PoB2 받기, 트리 받기, 시세). 예외: 켤 때 GitHub에서 새 버전이 있는지만 확인해요
  (설정에서 끌 수 있고, 받는 건 내가 "지금 업데이트"를 눌렀을 때만).

미확인 표시
- 확률은 대략값이에요 (게임의 실제 옵션 가중치가 공개되지 않아서 "붙을 수 있는 옵션 수"로 계산).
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


class SettingsPage(ttk.Frame):
    title = '설정·도움말'
    icon = 'settings'

    def __init__(self, parent, state):
        super().__init__(parent, padding=10)
        self.state = state
        s = state.settings
        f = ttk.LabelFrame(self, text='PoB2 계산 엔진', padding=6)
        f.pack(fill='x')
        self.pob = tk.StringVar(value=s.pob_dir)
        ttk.Label(f, text='PoB2 폴더 (비워 두면 같이 들어 있는 공식 v0.26.0 사용):').pack(anchor='w')
        r = ttk.Frame(f)
        r.pack(fill='x')
        ttk.Entry(r, textvariable=self.pob, width=70).pack(side='left')
        button(r, '찾아보기', self.pick_pob).pack(side='left', padx=4)
        h = ttk.LabelFrame(self, text='단축키 (저장하면 바로 적용돼요)', padding=6)
        h.pack(fill='x', pady=6)
        ttk.Label(h, text='"키 누르기"를 누르고 원하는 조합(예: Ctrl+Alt+K)을 누르거나, 칸에 직접 적으세요. '
                          'Ctrl/Alt/Shift 중 하나 이상 + 글자·숫자·F1~F12.', foreground='#9a978f').pack(anchor='w')
        self.hk = {}
        for k in DEFAULT_HOTKEYS:
            row = ttk.Frame(h)
            row.pack(fill='x', pady=1)
            ttk.Label(row, text=HOTKEY_KO[k], width=28).pack(side='left')
            v = tk.StringVar(value=s.hotkeys.get(k, DEFAULT_HOTKEYS[k]))
            ttk.Entry(row, textvariable=v, width=16).pack(side='left')
            button(row, '키 누르기', lambda v=v: self.capture(v)).pack(side='left', padx=4)
            self.hk[k] = v
        button(h, '단축키 기본값으로', self.reset_hotkeys).pack(anchor='w', pady=(4, 0))
        o = ttk.LabelFrame(self, text='게임 위 표시', padding=6)
        o.pack(fill='x')
        ttk.Label(o, text='화살표가 보이는 시간(초):').pack(side='left')
        self.secs = tk.IntVar(value=s.overlay_seconds)
        ttk.Spinbox(o, from_=3, to=120, width=5, textvariable=self.secs).pack(side='left', padx=4)
        self.card = tk.BooleanVar(value=s.advice_card)
        ttk.Checkbutton(o, text='단축키로 읽은 결과를 마우스 옆 작은 카드로도 보여주기', variable=self.card).pack(side='left',
                                                                                              padx=12)
        u = ttk.LabelFrame(self, text=f'업데이트 (지금 {VERSION})', padding=6)
        u.pack(fill='x', pady=(6, 0))
        self.auto_update = tk.BooleanVar(value=s.auto_update)
        ttk.Checkbutton(u, text='켤 때마다 새 버전 확인하기 (받기 전에 먼저 물어봐요)',
                        variable=self.auto_update).pack(side='left')
        button(u, '지금 확인', self.check_update).pack(side='left', padx=12)
        button(self, '저장', self.save).pack(anchor='w', pady=6)
        ttk.Label(self, text=f'설정·기록 폴더: {paths.user_dir()}', foreground='#9a978f').pack(anchor='w')
        ttk.Label(self, text='도움말', font=FONT_B).pack(anchor='w', pady=(8, 0))
        t = TextBox(self, height=18)
        t.pack(fill='both', expand=True)
        t.set(HELP)

    def check_update(self):
        if self.state.app:
            from .updater import check_now
            check_now(self.state.app, quiet=False)

    def pick_pob(self):
        d = filedialog.askdirectory(parent=self, title='PoB2 폴더 (src 폴더가 들어 있는 곳)')
        if d:
            self.pob.set(d)

    def capture(self, var):
        """Small window that records the next key combination pressed in it (only inside this app)."""
        win = tk.Toplevel(self)
        win.title('단축키 입력')
        win.transient(self.winfo_toplevel())
        ttk.Label(win, text='원하는 단축키 조합을 누르세요 (Esc: 취소)', padding=20).pack()
        win.grab_set()
        win.focus_force()

        def on_key(e):
            if e.keysym == 'Escape':
                win.destroy()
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
        combos = {k: normalize_combo(v.get()) for k, v in self.hk.items()}
        bad = [HOTKEY_KO[k] for k, c in combos.items() if not c]
        if bad:
            messagebox.showwarning('설정', '단축키를 읽지 못했어요: ' + ', '.join(bad) +
                                   '\nCtrl/Alt/Shift 중 하나 이상과 글자·숫자·F키를 같이 써 주세요. (예: Ctrl+Alt+K)', parent=self)
            return
        seen = {}
        for k, c in combos.items():
            if c in seen:
                messagebox.showwarning('설정', f'"{HOTKEY_KO[seen[c]]}"와 "{HOTKEY_KO[k]}"가 같은 단축키({c})예요.',
                                       parent=self)
                return
            seen[c] = k
        for k, c in combos.items():
            self.hk[k].set(c)
        s.pob_dir = self.pob.get().strip()
        s.hotkeys = combos
        s.overlay_seconds = int(self.secs.get())
        s.advice_card = bool(self.card.get())
        s.auto_update = bool(self.auto_update.get())
        if s.auto_update:
            s.skip_version = ''
        s.save()
        failed = self.state.app.apply_hotkeys() if self.state.app else []
        if failed:
            messagebox.showwarning('설정', '저장했지만 이 단축키는 다른 프로그램이 쓰고 있어서 등록이 안 됐어요: '
                                   + ', '.join(failed) + '\n다른 조합으로 바꿔 주세요.', parent=self)
        else:
            messagebox.showinfo('설정', '저장했고 단축키도 바로 적용했어요.', parent=self)
