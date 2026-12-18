"""설정과 도움말 탭."""
from __future__ import annotations

import tkinter as tk
from tkinter import ttk, filedialog, messagebox

import sys

from .. import VERSION, paths
from ..win import winapi
from .common import TextBox, button, DEFAULT_HOTKEYS, FONT_B, COLORS

HOTKEY_KO = {'smart': '★ 화면 읽기 (노드·다시 맞추기·레벨)', 'item': '★ 아이템 시세·평가',
             'craft': '★ 아이템 제작 코치', 'toggle': '★ 닫기 / 화살표 다시 보기',
             'copied': '아이템 (제작 중이면 제작, 아니면 시세)', 'ocr': '화면 글자 읽기만(OCR)',
             'overlay': '화살표 다시 보이기만', 'realign': '노드 표시·다시 맞추기만',
             'card_close': '카드·화살표 닫기만', 'level': '캐릭터 레벨 읽기만',
             'tree_read': '내 패시브 트리 읽기(화면)', 'map_toggle': '맵 기록: 맵 시작/끝'}
EXTRA_NOTE = '아래는 따로 쓰고 싶을 때만 키를 넣으세요 (비워 두면 안 씀). 위 4개로 다 돼요.'

HELP = f"""POE2 코치 {VERSION} 사용법

게임에서 쓰는 키는 4개예요 (기본값, 위에서 바꿀 수 있어요)
  F6 화면 읽기 : 누를 때 화면을 딱 한 번 읽어요 (키를 안 누르면 절대 안 읽어요).
             · 패시브 트리: 노드에 마우스 올리고 F6 (노드 3개) = 화살표 맞추기
             · 트리를 옮기거나 확대했으면 F6 한 번 = 화살표 다시 맞추기 (못 맞추면 노드 3개 다시)
             · 캐릭터 창(C)·캐릭터 선택 화면: 레벨 숫자에 마우스 올리고 F6 = 레벨 읽기
  F7 시세  : 아이템에 마우스 올리고 F7 (앱이 게임에 Ctrl+C를 한 번 보내 복사하고, 클립보드를 한 번 읽어요. 화폐도 돼요)
             = 시세 카드 + 아이템 평가 + 획득 기록.
  F10 제작 : 만들고 있는 아이템에 마우스 올리고 F10 = 제작 코치 "지금 할 일" 카드 (복사·읽기는 F7과 똑같이 한 번).
             · F10은 옵션 등급까지 보려고 Ctrl+Alt+C를 한 번 보내요. 자동 복사를 끄면(설정) 직접 복사한 뒤 F7/F10.
  F9 닫기  : 게임 위 카드·화살표 닫기. 아무것도 안 떠 있으면 화살표 다시 보기(화면은 안 읽어요).
  ※ 같은 자리에서 같은 키를 한 번 더 누르면 카드가 닫혀요.
  ※ F키는 게임 창이 앞에 있을 때만 앱이 가져가요 (다른 프로그램에서는 원래대로 동작).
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
        body.bind('<Configure>', lambda _e: cv.configure(scrollregion=cv.bbox('all')))
        cv.bind('<Configure>', lambda e: cv.itemconfigure(win_id, width=e.width))

        def wheel(e):
            if str(e.widget).startswith(str(self)) and not isinstance(e.widget, tk.Text):
                cv.yview_scroll(-1 if (getattr(e, 'delta', 0) > 0 or getattr(e, 'num', 0) == 4) else 1, 'units')
        self.bind_all('<MouseWheel>', wheel, add='+')
        self.bind_all('<Button-4>', wheel, add='+')
        self.bind_all('<Button-5>', wheel, add='+')
        self.body = body
        s = state.settings
        top = ttk.Frame(body)
        top.pack(fill='x', pady=(0, 6))
        ttk.Label(top, text=f'POE2 코치 {VERSION}', font=FONT_B).pack(side='left')
        button(top, '🔄 업데이트 확인', self.check_update).pack(side='left', padx=10)
        button(top, '💾 설정 저장', self.save).pack(side='left', padx=4)
        button(top, '🩺 게임 연결 진단', self.open_diag).pack(side='left', padx=4)
        if winapi.IS_WIN and not winapi.is_elevated():
            button(top, '🛡 관리자 권한으로 다시 켜기', self.relaunch_admin).pack(side='left', padx=10)
        self.admin_always = tk.BooleanVar(value=winapi.runas_admin_flag())
        ttk.Checkbutton(top, text='코치를 항상 관리자 권한으로 켜기 (게임이 관리자 권한일 때 필요)',
                        variable=self.admin_always, command=self.toggle_admin_flag).pack(side='left', padx=6)
        f = ttk.LabelFrame(body, text='PoB2 계산 엔진', padding=6)
        f.pack(fill='x')
        self.pob = tk.StringVar(value=s.pob_dir)
        ttk.Label(f, text='PoB2 폴더 (비워 두면 같이 들어 있는 공식 v0.26.0 사용):').pack(anchor='w')
        r = ttk.Frame(f)
        r.pack(fill='x')
        ttk.Entry(r, textvariable=self.pob, width=70).pack(side='left')
        button(r, '찾아보기', self.pick_pob).pack(side='left', padx=4)
        h = ttk.LabelFrame(body, text='단축키 (저장하면 바로 적용돼요)', padding=6)
        h.pack(fill='x', pady=6)
        ttk.Label(h, text='"키 누르기"를 누르고 원하는 키를 누르거나 칸에 직접 적으세요. F1~F12는 혼자 써도 되고, '
                          '글자·숫자는 Ctrl/Alt/Shift와 같이 (예: Ctrl+Alt+K). 칸을 비우면 그 기능은 키 없이 써요.',
                  foreground='#9a978f').pack(anchor='w')
        self.hk = {}
        for k in DEFAULT_HOTKEYS:
            if k == 'copied':
                ttk.Label(h, text=EXTRA_NOTE, foreground='#9a978f').pack(anchor='w', pady=(6, 0))
            row = ttk.Frame(h)
            row.pack(fill='x', pady=1)
            ttk.Label(row, text=HOTKEY_KO[k], width=28).pack(side='left')
            v = tk.StringVar(value=s.hotkeys.get(k, DEFAULT_HOTKEYS[k]))
            ttk.Entry(row, textvariable=v, width=16).pack(side='left')
            button(row, '키 누르기', lambda v=v: self.capture(v)).pack(side='left', padx=4)
            self.hk[k] = v
        button(h, '단축키 기본값으로', self.reset_hotkeys).pack(anchor='w', pady=(4, 0))
        o = ttk.LabelFrame(body, text='게임 위 표시', padding=6)
        o.pack(fill='x')
        ttk.Label(o, text='화살표가 보이는 시간(초):').pack(side='left')
        self.secs = tk.IntVar(value=s.overlay_seconds)
        ttk.Spinbox(o, from_=3, to=120, width=5, textvariable=self.secs).pack(side='left', padx=4)
        ttk.Label(o, text='  화살표 노드 수:').pack(side='left')
        self.steps = tk.IntVar(value=s.overlay_steps or 3)
        ttk.Spinbox(o, from_=1, to=8, width=4, textvariable=self.steps).pack(side='left', padx=4)
        self.diff = tk.BooleanVar(value=s.show_guide_diff)
        ttk.Checkbutton(o, text='가이드와 다른 노드를 회색 X로', variable=self.diff).pack(side='left', padx=8)
        self.card = tk.BooleanVar(value=s.advice_card)
        ttk.Checkbutton(o, text='단축키로 읽은 결과를 마우스 옆 작은 카드로도 보여주기', variable=self.card).pack(side='left',
                                                                                              padx=12)
        rt = ttk.Frame(body)
        rt.pack(fill='x', pady=(4, 0))
        self.reward_tags = tk.BooleanVar(value=s.reward_tags)
        ttk.Checkbutton(rt, text='보상 목록에서 F6: 줄마다 옆에 시세 띄우기 (제일 비싼 줄은 금색 테두리)',
                        variable=self.reward_tags).pack(side='left')
        cp = ttk.Frame(body)
        cp.pack(fill='x', pady=(4, 0))
        self.send_copy = tk.BooleanVar(value=s.send_copy)
        ttk.Checkbutton(cp, text='F7(시세)은 Ctrl+C, F10(제작)은 Ctrl+Alt+C를 한 번 보내서 복사 (끄면 직접 복사 후 키)',
                        variable=self.send_copy).pack(side='left')
        self.restore_clip = tk.BooleanVar(value=s.restore_clipboard)
        ttk.Checkbutton(cp, text='복사 전 내 클립보드를 기억했다가 돌려놓기 (클립보드를 한 번 더 읽어서 기본은 꺼짐)',
                        variable=self.restore_clip).pack(side='left', padx=12)
        tl = ttk.Frame(body)
        tl.pack(fill='x', pady=(2, 0))
        self.trade_lookup = tk.BooleanVar(value=s.trade_lookup)
        ttk.Checkbutton(tl, text='F7 희귀·마법 아이템: 거래소에서 비슷한 매물 가격을 한 번 찾아 카드에 보여주기 '
                                 '(누를 때 검색 1번, 5초에 한 번까지)', variable=self.trade_lookup).pack(side='left')
        tr = ttk.LabelFrame(body, text='트레이 (작업 표시줄 오른쪽 아래 아이콘)', padding=6)
        tr.pack(fill='x', pady=(6, 0))
        self.close_tray = tk.BooleanVar(value=s.close_to_tray)
        ttk.Checkbutton(tr, text='창 X를 누르면 끄지 않고 트레이로 (끄려면 트레이 아이콘 오른쪽 클릭 → 종료)',
                        variable=self.close_tray).pack(side='left')
        self.min_tray = tk.BooleanVar(value=s.minimize_to_tray)
        ttk.Checkbutton(tr, text='최소화하면 트레이로', variable=self.min_tray).pack(side='left', padx=12)
        fk = ttk.Frame(body)
        fk.pack(fill='x', pady=(4, 0))
        self.fkeys_always = tk.BooleanVar(value=s.fkeys_always)
        ttk.Checkbutton(fk, text='F키를 항상 잡아 두기 (게임 창을 못 찾아서 F키가 안 될 때만 켜세요. 켜면 다른 프로그램에서도 그 F키가 코치로 가요)',
                        variable=self.fkeys_always).pack(side='left')
        self.start_tray = tk.BooleanVar(value=s.start_in_tray)
        ttk.Checkbutton(tr, text='켤 때 트레이에 숨긴 채로 시작', variable=self.start_tray).pack(side='left', padx=12)
        mo = ttk.LabelFrame(body, text='왼쪽 메뉴 순서', padding=6)
        mo.pack(fill='x', pady=(6, 0))
        ttk.Label(mo, text='메뉴 이름을 마우스로 끌어서 위아래로 옮기거나, 오른쪽 클릭 → 위로/아래로. 바꾼 순서는 바로 저장돼요.'
                  ).pack(side='left')
        ttk.Button(mo, text='기본 순서로', command=lambda: state.app and state.app.nav.reset_order()).pack(side='right')
        u = ttk.LabelFrame(body, text=f'업데이트 (지금 {VERSION})', padding=6)
        u.pack(fill='x', pady=(6, 0))
        self.auto_update = tk.BooleanVar(value=s.auto_update)
        ttk.Checkbutton(u, text='새 버전 확인하기 (켤 때 + 켜져 있는 동안 15분마다)',
                        variable=self.auto_update).pack(side='left')
        self.update_silently = tk.BooleanVar(value=s.update_silently)
        ttk.Checkbutton(u, text='새 버전은 묻지 않고 알아서 설치 (게임이 앞에 없을 때만)',
                        variable=self.update_silently).pack(side='left', padx=12)
        button(u, '🔄 업데이트 확인', self.check_update).pack(side='left', padx=12)
        button(body, '저장', self.save).pack(anchor='w', pady=6)
        ttk.Label(body, text=f'설정·기록 폴더: {paths.user_dir()}', foreground='#9a978f').pack(anchor='w')
        ttk.Label(body, text='도움말', font=FONT_B).pack(anchor='w', pady=(8, 0))
        t = TextBox(body, height=18)
        t.pack(fill='both', expand=True)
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
        combos = {k: normalize_combo(v.get()) if v.get().strip() else '' for k, v in self.hk.items()}
        bad = [HOTKEY_KO[k] for k, c in combos.items() if not c and self.hk[k].get().strip()]
        if bad:
            messagebox.showwarning('설정', '단축키를 읽지 못했어요: ' + ', '.join(bad) +
                                   '\nF1~F12는 혼자, 글자·숫자는 Ctrl/Alt/Shift와 같이 써 주세요. (예: F6, Ctrl+Alt+K)\n'
                                   '안 쓰려면 칸을 비워 두세요.', parent=self)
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
        s.reward_tags = bool(self.reward_tags.get())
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
        s.save()
        failed = self.state.app.apply_hotkeys() if self.state.app else []
        if failed:
            messagebox.showwarning('설정', '저장했지만 이 단축키는 다른 프로그램이 쓰고 있어서 등록이 안 됐어요: '
                                   + ', '.join(failed) + '\n다른 조합으로 바꿔 주세요.', parent=self)
        else:
            messagebox.showinfo('설정', '저장했고 단축키도 바로 적용했어요.', parent=self)
