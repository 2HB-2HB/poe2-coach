"""Main window: one tab per feature, plus the global hotkeys."""
from __future__ import annotations

import sys
import tkinter as tk
from tkinter import ttk, messagebox

from .. import APP_NAME, VERSION, paths
from ..win import winapi
from .common import AppState, COLORS, FONT, pump_results, run_bg
from .page_build import BuildPage
from .page_guide import GuidePage
from .page_item import ItemPage
from .page_craft import CraftPage
from .page_gem import GemPage
from .page_passive import PassivePage
from .page_atlas import AtlasPage
from .page_market import MarketPage
from .page_settings import SettingsPage

PAGES = [BuildPage, GuidePage, ItemPage, CraftPage, GemPage, PassivePage, AtlasPage, MarketPage, SettingsPage]


def _theme(root):
    st = ttk.Style(root)
    st.theme_use('clam')
    bg, fg, panel = COLORS['bg'], COLORS['fg'], COLORS['panel']
    root.configure(bg=bg)
    st.configure('.', background=bg, foreground=fg, fieldbackground=COLORS['input'], font=FONT)
    st.configure('TNotebook', background=bg, borderwidth=0)
    st.configure('TNotebook.Tab', background=panel, foreground=fg, padding=(12, 6))
    st.map('TNotebook.Tab', background=[('selected', '#3a3226')], foreground=[('selected', COLORS['gold'])])
    st.configure('TButton', background='#34343f', foreground=fg, padding=(8, 4))
    st.map('TButton', background=[('active', '#46465a')])
    st.configure('TLabelframe', background=bg)
    st.configure('TLabelframe.Label', background=bg, foreground=COLORS['gold'])
    st.configure('Treeview', background=COLORS['input'], fieldbackground=COLORS['input'], foreground=fg, rowheight=22)
    st.configure('Treeview.Heading', background=panel, foreground=fg)
    st.map('Treeview', background=[('selected', '#4a3f2a')])
    st.configure('TCombobox', fieldbackground=COLORS['input'], foreground=fg, background='#34343f',
                 arrowcolor=fg, selectbackground=COLORS['input'], selectforeground=fg)
    # readonly comboboxes (단계, 제작법, 예산...) were grey on light grey: keep them dark with light text
    st.map('TCombobox',
           fieldbackground=[('readonly', COLORS['input']), ('disabled', COLORS['panel'])],
           foreground=[('readonly', fg), ('disabled', COLORS['dim'])],
           background=[('readonly', '#34343f'), ('active', '#46465a')],
           selectbackground=[('readonly', COLORS['input'])],
           selectforeground=[('readonly', fg)],
           arrowcolor=[('disabled', COLORS['dim'])])
    st.configure('TSpinbox', fieldbackground=COLORS['input'], foreground=fg, arrowcolor=fg, background='#34343f')
    st.configure('TCheckbutton', background=bg, foreground=fg)
    st.map('TCheckbutton', background=[('active', bg)])
    st.configure('TEntry', fieldbackground=COLORS['input'], foreground=fg, insertcolor=fg)
    root.option_add('*TCombobox*Listbox.background', COLORS['input'])
    root.option_add('*TCombobox*Listbox.foreground', fg)
    root.option_add('*Listbox.background', COLORS['input'])
    root.option_add('*Listbox.foreground', fg)
    root.option_add('*Listbox.selectBackground', '#4a3f2a')
    root.option_add('*Font', FONT)


class App:
    def __init__(self, root: tk.Tk):
        self.root = root
        self.state = AppState(root)
        self.state.app = self
        self.active_overlay = None
        root.title(f'{APP_NAME} {VERSION}')
        root.geometry('1180x820')
        root.minsize(980, 640)
        _theme(root)
        self._icons = {}
        try:
            ico = paths.PACKAGE / 'assets' / 'poe2-coach.ico'
            if sys.platform == 'win32' and ico.is_file():
                root.iconbitmap(default=str(ico))
            png = paths.PACKAGE / 'assets' / 'poe2-coach-32.png'
            if png.is_file():
                root.iconphoto(True, tk.PhotoImage(file=str(png)))
        except tk.TclError:
            pass
        self.nb = ttk.Notebook(root)
        self.nb.pack(fill='both', expand=True)
        self.pages = {}
        for cls in PAGES:
            page = cls(self.nb, self.state)
            img = self._icon(cls.icon)
            self.nb.add(page, text=' ' + cls.title, image=img or '', compound='left')
            self.pages[cls.title] = page
        bar = ttk.Frame(root, padding=(8, 2))
        bar.pack(fill='x')
        ttk.Label(bar, textvariable=self.state.status_var, foreground=COLORS['dim']).pack(side='left')
        self.hk_label = ttk.Label(bar, text='', foreground=COLORS['dim'])
        self.hk_label.pack(side='right')
        from ..win.card import Card
        self.card = Card(root)
        self.hotkeys = None
        self.apply_hotkeys()
        root.after(80, self._poll)
        from .updater import check_on_start
        try:
            check_on_start(self)
        except Exception as exc:           # an update problem must never stop the app
            print('update check skipped:', exc)
        root.protocol('WM_DELETE_WINDOW', self.close)

    def apply_hotkeys(self):
        """(Re)register the hotkeys from settings right away. Returns the combos Windows refused."""
        if self.hotkeys:
            self.hotkeys.stop()
        self.hotkeys = winapi.Hotkeys(dict(self.state.settings.hotkeys))
        if not self.hotkeys.start():
            self.hk_label.configure(text='단축키는 Windows에서만 동작해요')
            return []
        txt = '단축키: ' + ' · '.join(self.state.settings.hotkeys.values())
        if self.hotkeys.failed:
            txt = '등록 실패한 단축키: ' + ', '.join(self.hotkeys.failed) + ' (다른 프로그램이 사용 중, 설정에서 바꾸세요)'
        self.hk_label.configure(text=txt)
        return list(self.hotkeys.failed)

    def _icon(self, name):
        p = paths.PACKAGE / 'assets' / f'{name}-18.png'
        try:
            if p.is_file():
                self._icons[name] = tk.PhotoImage(file=str(p))
                return self._icons[name]
        except tk.TclError:
            pass
        return None

    def show(self, title, payload=None):
        page = self.pages[title]
        self.nb.select(page)
        if payload is not None and hasattr(page, 'receive'):
            page.receive(payload)
        return page

    # ------------------------------------------------------------ hotkeys
    def _poll(self):
        pump_results()
        try:
            self.card.tick()
        except Exception:
            pass
        try:
            while True:
                name = self.hotkeys.events.get_nowait()
                try:
                    self.on_hotkey(name)
                except Exception as exc:           # never let a hotkey crash the app
                    self.state.status(f'단축키 처리 실패: {exc}')
        except Exception:
            pass
        self.root.after(80, self._poll)

    def on_hotkey(self, name):
        if name == 'card_close':
            self.card.hide()
            if self.active_overlay:
                self.active_overlay.hide()
            return
        if name in ('item', 'craft'):
            ctx = winapi.game_window()
            if self.card.same_spot(ctx):          # same hotkey again without moving the mouse = close
                self.card.hide()
                return
            text = winapi.read_clipboard(self.root)          # read once, right now, because the user asked
            if not text.strip():
                self.state.status('클립보드가 비어 있어요. 게임에서 먼저 Ctrl+C(또는 Ctrl+Alt+C)로 복사하세요.')
                if ctx and self.state.settings.advice_card:
                    self.card.show(ctx, [('복사된 아이템이 없어요', 'warn'),
                                         ('아이템에 마우스를 올리고 Ctrl+Alt+C 먼저 누르세요.', 'body')], 5)
                return
            if name == 'item':
                page = self.show('아이템 평가', text)
                ev = page.ev
                if page.registering.get() and ev and ev.slots and ctx and self.state.settings.advice_card:
                    slot, count = getattr(page, 'last_registered', (None, 0))
                    from ..build import pob_code
                    self.card.show(ctx, [(f'내 장비 저장: {pob_code.SLOT_KO.get(slot, slot)}', 'title'),
                                         (ev.item.name or ev.item.base or '', 'gold'),
                                         (f'지금까지 {count}칸 · 다 했으면 앱에서 "내 장비를 빌드에 적용"', 'dim')], 4)
                    return
                if ev and ctx and self.state.settings.advice_card:
                    self.card.show(ctx, item_card_rows(ev, bool(self.state.build_xml and ev.slots)))
                    if self.state.build_xml and ev.slots:
                        page.compare()                     # result comes back through card_compare()
            else:
                page = self.show('제작 코치', text)
                if ctx and self.state.settings.advice_card:
                    plan = getattr(page, 'last_plan', None)
                    a = getattr(page, 'last_short', None)
                    if not page.chosen:
                        rows = [('원하는 속성을 아직 안 골랐어요', 'title'), ('sep', 'sep'),
                                ('제작 코치 탭 왼쪽 목록에서 원하는 속성을 두 번 클릭해 고른 다음, 다시 Ctrl+Alt+K를 누르세요.', 'body')]
                    elif plan and a:
                        rows = craft_card_rows(plan, a)
                    else:
                        rows = [('아이템을 읽지 못했어요', 'warn')]
                    self.card.show(ctx, rows, 15)
        elif name == 'ocr':
            ctx = winapi.game_window()
            if not ctx:
                self.state.status('게임 창이 앞에 있고 마우스가 게임 위에 있을 때만 화면을 읽어요.')
                return
            self.state.status('화면 글자 읽는 중...')

            def work():
                return winapi.ocr(ctx, self.state.settings.ocr_language)
            run_bg(self.root, work, lambda t: self.show('아이템 평가', t), state=self.state)
        elif name == 'level':
            self.read_level()
        elif name == 'tree_read':
            self.pages['패시브 길'].read_tree_from_screen()
        elif name == 'overlay':
            if self.active_overlay and not self.active_overlay.show():
                self.active_overlay.calibrate()
        elif name == 'realign':
            pp = self.pages['패시브 길']
            if pp.marking:
                pp.mark_point()                                 # one of the 3 hovered nodes
            elif pp.overlay is not None and self.active_overlay is pp.overlay:
                pp.start_marking()
                pp.mark_point()
            elif self.active_overlay:
                self.active_overlay.calibrate(reuse=True)       # atlas: fine tuning from the last alignment

    def read_level(self):
        """Character level from the screen (character panel / character select), read once on the hotkey."""
        ctx = winapi.game_window()
        if not ctx:
            self.state.status('게임 창이 앞에 있고 마우스가 게임 위에 있을 때만 화면을 읽어요.')
            return
        from .. import builds_store
        from ..passive.tree import CLASS_KO
        words = list(CLASS_KO.values()) + list(CLASS_KO.keys())
        lang = self.state.settings.ocr_language
        self.state.status('화면에서 캐릭터 레벨 읽는 중...')

        def work():
            near = winapi.ocr(ctx, lang)
            lv = builds_store.level_from_text(near, words)
            if lv is None:
                lv = builds_store.level_from_text(winapi.ocr(ctx, lang, whole=True), words)
            return lv

        def done(lv):
            if not lv:
                msg = '레벨을 못 읽었어요. 캐릭터 창(C)이나 캐릭터 선택 화면에서 "레벨 숫자" 위에 마우스를 올리고 다시 눌러 주세요.'
                self.state.status(msg)
                if self.state.settings.advice_card:
                    self.card.show(ctx, [('레벨을 못 읽었어요', 'warn'), (msg, 'body')], 6)
                return
            title = self.pages['빌드'].set_char_level(lv, source='화면에서 읽음')
            if self.state.settings.advice_card:
                rows = [(f'캐릭터 레벨 {lv}', 'title')]
                rows.append((f'빌드 단계: {title}', 'gold') if title else ('빌드 단계는 그대로예요', 'dim'))
                rows.append(('레벨 가이드도 이 레벨로 바꿨어요', 'body'))
                self.card.show(ctx, rows, 6)
        run_bg(self.root, work, done, state=self.state, busy='화면에서 캐릭터 레벨 읽는 중...')

    def card_compare(self, res):
        """PoB2 comparison finished (item page; res None = failed): put the verdict on the card if still up."""
        if self.card.visible:
            rows = compare_rows(res) if res else [('PoB2 비교를 못 했어요 (아이템 평가 탭 참고)', 'dim')]
            self.card.rows = [r for r in self.card.rows if r[0] != 'PoB2로 비교 중...']
            self.card.update(rows or [('PoB2 비교 결과에 DPS가 없어요', 'dim')])

    def close(self):
        try:
            if self.hotkeys:
                self.hotkeys.stop()
            self.card.close()
        finally:
            self.root.destroy()


SIDE_STYLE = {'접두': 'prefix', '접미': 'suffix', '훼손': 'warn', '분열': 'gold', '제작': 'gold'}


def item_card_rows(ev, comparing):
    it = ev.item
    rows = [(ev.verdict or '아이템', 'title')]
    if comparing:
        rows.append(('PoB2로 비교 중...', 'dim'))
    rows.append(('sep', 'sep'))
    for label, ko, _en, note in ev.lines[:8]:
        if label in ('고정', '룬', '인챈트'):
            continue
        rows.append((f'{ko}' + (f'  · {note}' if note else ''), SIDE_STYLE.get(label, 'body')))
    if ev.unknown:
        rows.append((f'읽지 못한 줄 {len(ev.unknown)}개', 'warn'))
    if ev.craft_note:
        rows.append(('sep', 'sep'))
        rows.append(('제작: ' + ev.craft_note, 'dim'))
    return rows


def compare_rows(res):
    dps = next((r for r in res.get('rows', []) if r['key'] == 'CombinedDPS'), None)
    ehp = next((r for r in res.get('rows', []) if r['key'] == 'TotalEHP'), None)
    if not dps:
        return []
    a = dps['pct'] or 0
    b = (ehp['pct'] or 0) if ehp else 0
    if a > 1 and b > -3:
        head, style = '교체 추천', 'good'
    elif a < -1 and b < 1:
        head, style = '지금 장비가 더 좋아요', 'bad'
    else:
        head, style = '장단점 있음', 'warn'
    return [(f'{head}  ·  DPS {a:+.1f}%  ·  생존 {b:+.1f}%', style)]


def craft_card_rows(plan, a):
    rows = [(('지금: ' if a['uses'] else '') + a['now'], 'title')]
    if a['uses']:
        rows.append(('준비물: ' + ', '.join(a['uses']), 'blue'))
    if a['odds']:
        rows.append((a['odds'], 'body'))
    rows.append(('sep', 'sep'))
    if a['ok']:
        rows.append(('되면 → ' + a['ok'], 'good'))
    if a['fail']:
        rows.append(('안 되면 → ' + a['fail'], 'bad'))
    if not a['uses'] and a['why']:
        rows.append((a['why'], 'body'))
    if a['left']:
        rows.append(('남은 목표: ' + ', '.join(a['left'][:4]), 'dim'))
    rows.append(('오브를 쓴 뒤 다시 Ctrl+Alt+C → Ctrl+Alt+K', 'dim'))
    return rows


def main():
    winapi.set_dpi_aware()
    root = tk.Tk()
    try:
        App(root)
    except Exception as exc:
        messagebox.showerror(APP_NAME, f'시작하지 못했어요: {exc}')
        raise
    root.mainloop()
