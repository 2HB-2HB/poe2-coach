"""Shared UI state, settings and small widgets."""
from __future__ import annotations

import json
import queue
import sys
import threading
import tkinter as tk
import traceback
from dataclasses import dataclass, field, asdict
from pathlib import Path
from tkinter import ttk

from .. import paths

FONT = ('Malgun Gothic', 10)
FONT_B = ('Malgun Gothic', 10, 'bold')
FONT_BIG = ('Malgun Gothic', 13, 'bold')
# how much the window size grows the UI (1280x800 = 1.0). Letters grow through tk scaling; numbers given in plain
# pixels (row heights, panel widths, drawn tables) go through px() so they grow with them (set by App at start)
UI = {'scale': 1.0}


def px(n) -> int:
    return int(round(n * UI['scale']))


COLORS = {'bg': '#141923', 'panel': '#1b2230', 'fg': '#e8e6e3', 'dim': '#a7b0bf', 'gold': '#e8b64c',
          'good': '#6fd08c', 'bad': '#ef6b6b', 'warn': '#f0c060', 'blue': '#7fb8ff', 'input': '#1f2738',
          'line': '#303b4e', 'button': '#263042', 'button_hi': '#33405a'}

DEFAULT_HOTKEYS = {
    # the four everyday keys (bare F-keys are only taken while POE2 is the window in front)
    'smart': 'F6',               # one screenshot: passive node under the mouse / re-line the arrows / level
    'item': 'F7',                # item under the mouse: copy once, evaluation + price card
    'craft': 'F10',              # item under the mouse: copy once, crafting coach card (user: price and craft = separate keys)
    'toggle': 'F9',              # (F8 is POE2's own screenshot key) close the in-game card/arrows, or show the arrows again when nothing is up
    # one key per job again (user 2026-12-21: don't squeeze everything into F6). All rebindable in Settings.
    'tree_read': 'Shift+F6',     # read the allocated passive nodes from the open tree (screen picture)
    'realign': 'Ctrl+F6',        # mark the hovered passive node / line the arrows up again
    'level': 'Alt+F6',           # read the character level from the screen (character panel / select screen)
    'ocr': 'Ctrl+F7',            # OCR fallback: read the screen around the mouse once
    'overlay': 'Shift+F9',       # show the route overlay again (same alignment, no read)
    'map_toggle': 'Ctrl+F9',     # map run log: start a map / end it (no screen read)
    # not bound by default
    'copied': '',                # (old F7) the copied item: crafting coach when it is being crafted, else evaluation
    'card_close': '',            # close the in-game card / arrows right away (F9 already does)
}

# Defaults before 1.0.13. A saved key equal to its old default is moved to the new default on load;
# a key the player changed themselves is kept.
OLD_DEFAULT_HOTKEYS = {
    'item': 'Ctrl+Alt+I', 'craft': 'Ctrl+Alt+K', 'ocr': 'Ctrl+Alt+P', 'overlay': 'Ctrl+Alt+O',
    'realign': 'Ctrl+Alt+L', 'card_close': 'Ctrl+Alt+X', 'level': 'Ctrl+Alt+J', 'tree_read': 'Ctrl+Alt+T',
}

LAYOUT4_KEYS = ('tree_read', 'realign', 'level', 'ocr', 'overlay', 'map_toggle')

HOTKEY_SHORT = {'smart': '화면 읽기', 'copied': '아이템(자동 판단)', 'toggle': '닫기/화살표', 'item': '시세·평가',
                'craft': '제작 코치', 'ocr': '글자 읽기',
                'overlay': '화살표', 'realign': '노드 표시', 'card_close': '닫기', 'level': '레벨',
                'tree_read': '트리 읽기', 'map_toggle': '맵 시작/끝'}


def migrate_hotkeys(saved: dict | None) -> dict:
    """Saved hotkeys -> full dict with the current defaults; old untouched defaults become the new ones."""
    hk = dict(DEFAULT_HOTKEYS)
    saved = dict(saved or {})
    old_layout = saved and 'smart' not in saved
    for k, v in saved.items():
        if k not in hk:
            continue
        if old_layout and OLD_DEFAULT_HOTKEYS.get(k) == v:
            continue                       # never changed by the player: take the new default
        hk[k] = v or ''
    # a key the player chose themselves wins over a new default that happens to be the same key
    mine = {v for k, v in saved.items() if v and hk.get(k) == v and not (old_layout and OLD_DEFAULT_HOTKEYS.get(k) == v)}
    for k, v in hk.items():
        if v in mine and saved.get(k) != v:
            hk[k] = ''
    return hk


def hotkey_for(settings, *names) -> str:
    """First bound key among names ('' if none), e.g. hotkey_for(s, 'smart', 'realign')."""
    for n in names:
        v = (settings.hotkeys or {}).get(n, '')
        if v:
            return v
    return ''


def hotkey_sheet(settings) -> list:
    """[(key, what)] for every bound key, everyday keys first."""
    return [(v, HOTKEY_SHORT.get(k, k)) for k, v in (settings.hotkeys or {}).items() if v]


@dataclass
class Settings:
    league: str = 'Standard'
    league_auto: bool = True            # follow poe.ninja's current trade league (the season), not Standard
    korean_trade: bool = True
    trade_profile: str = 'normal'       # price tab "similar listings": loose / normal / strict (prices.PROFILES)
    market_slot: str = ''               # price list: last slot picked (투구, 장갑 ...); '' = all
    tips_done: list = field(default_factory=list)   # old (before 1.8.1): ticks of no character; moved only on request
    tips_done_by: dict = field(default_factory=dict)  # 팁 탭: {build profile id: ['area|reward', ...]} (review 2026-12-22)
    tips_hide_optional: bool = False   # 팁 탭 막별 지도: 선택(곁길) 숨기기 (부캐 액트런, user 2026-12-24)
    tips_act: int = 1                  # 팁 탭 막별 지도: 보고 있는 장 (review 8796a8f)
    tips_follow: bool = True           # 게임 로그의 지금 지역을 따라 장을 옮길지 (장 탭을 누르면 꺼짐)
    trade_lookup: bool = True           # F7 on a rare/magic: one trade search + one fetch (asking prices)
    pob_dir: str = ''
    luajit: str = ''
    hotkeys: dict = field(default_factory=lambda: dict(DEFAULT_HOTKEYS))
    overlay_seconds: int = 15
    ocr_language: str = 'ko-KR'
    ocr_engine: str = 'compare'     # direct WinRT OCR; 'compare' also times PowerShell on the same picture
    advice_card: bool = True
    reward_tags: bool = True          # F6 on a reward list: price tag beside each row
    last_build_code: str = ''
    passive_goal: list = field(default_factory=list)
    route_points: int = 8
    auto_update: bool = True
    craft_budget: str = 'auto'          # auto (by char level) / low / normal / max
    craft_owned: list | None = None     # keys of omens/currencies the player has; None = not told
    skip_version: str = ''
    update_tries: dict = field(default_factory=dict)   # version -> times the small (app zip) update was tried
    char_level: int = 0                 # character level read from the game (0 = not known)
    use_my_gear: bool = False           # put my registered gear into every build/stage automatically
    nav_order: list | None = None       # left menu page order (user drags / right-click); None = default
    nav_groups: list | None = None      # left menu group order (names); None = default
    nav_closed: list = field(default_factory=list)   # folded groups, kept after a restart
    nav_folded: bool = False            # whole menu folded to icons, kept after a restart
    # F6 reading of the game's passive tree (Settings > 게임 위 표시 can turn it off). Works at ONE fixed in-game
    # zoom (snap.FIXED_SCALE_1440, user 2026-12-21: "무조건 이 배율 고정")
    passive_read: bool = True
    tree_show: str = 'guide'            # passive tree view: guide (build plan only) / both / mine
    tree_order: bool = True             # passive tree: show the take order (numbers, branch colours, list)
    pob_latest: str = ''                # newest official PoB2 tag seen on GitHub (checked at most once a day)
    pob_latest_day: str = ''
    build_sheet_open: bool = True       # build tab: the detailed stat table (공격·방어·자원·능력치) unfolded
    build_is_mine: bool = False         # the loaded build is my own character (not a guide / reference build)
    overlay_steps: int = 3              # passive arrows: how many next nodes to show
    show_guide_diff: bool = False       # passive arrows: grey X on taken nodes the guide does not have
    send_copy: bool = True              # F7 sends one Ctrl+C to the game first (one action per key press)
    restore_clipboard: bool = False     # read my old clipboard before F7's copy and put it back (= a 2nd read)
    hotkey_layout: int = 4               # 2 = toggle moved off F8; 3 = F7 price / F10 craft split; 4 = own key per job
    fkeys_always: bool = False          # take bare F-keys all the time (if the game is never detected)
    update_silently: bool = False       # install a found update by itself (only while the game is not in front)
    close_to_tray: bool = True          # the window's X hides the coach to the tray (hotkeys keep working)
    minimize_to_tray: bool = True       # minimising also goes to the tray instead of the taskbar
    start_in_tray: bool = False         # start hidden in the tray
    tray_tip_shown: bool = False        # the one-time "still running in the tray" balloon was shown
    tree_draw: str = 'picture'          # passive tree: 'picture' = one Pillow image (fast), 'canvas' = old items
    follow_mouse: bool = False          # passive arrows follow tree drags / wheel (mouse watched only, off by default)
    wheel_samples: list = field(default_factory=list)   # learned per-notch zoom estimates (from F6 realigns)
    save_captures: bool = True          # keep each F6 picture + what was read (user_dir/captures, newest 20)
    client_log: bool = True             # read the game's Client.txt (read only; user turned it on by default 2026-12-20)
    window_ratio: int = 0               # 0 = 1280x800 (user 2026-12-21), else % of the screen, 100 = maximised
    window_v: int = 0                   # 2 = one size list (1.5.6)
    ui_state: dict = field(default_factory=dict)    # how every screen was left (ui/ui_state.py)
    window_res: str = ''                # chosen window size '1440x900' (letters grow with it); '' = auto
    window_geom: str = ''               # last window size/place 'WxH+X+Y' (user drags it; kept across restarts)
    ui_zoom: int = 100                  # old (1.4.8-1.5.5) letter size, no longer used
    market_favs: list = field(default_factory=list)   # 시세표 starred item ids
    market_sort: str = 'stock'          # 시세표 sort choice
    client_log_default: int = 1         # 1 = the on-by-default switch was applied to this settings file once
    client_log_path: str = ''           # '' = find it automatically
    client_log_maps: bool = True        # with the log on: start / end the map record by itself
    client_log_name: str = ''           # my character's name in the log ('' = taken from the first level-up)

    @classmethod
    def load(cls):
        p = paths.settings_file()
        try:
            data = json.loads(p.read_text(encoding='utf-8'))
            s = cls(**{k: v for k, v in data.items() if k in cls.__dataclass_fields__})
            s.hotkeys = migrate_hotkeys(s.hotkeys)
            if 'league_auto' not in data:
                # old files: the untouched default 'Standard' follows the season; a league someone typed stays
                s.league_auto = (s.league or 'Standard').strip().casefold() == 'standard'
            s.hotkey_layout = int(data.get('hotkey_layout', 0) or 0)
            if s.hotkey_layout < 2:
                if s.hotkeys.get('toggle') == 'F8' and 'F9' not in s.hotkeys.values():
                    s.hotkeys['toggle'] = 'F9'          # F8 = the game's screenshot key: move the untouched default
                s.hotkey_layout = 2
            if s.hotkey_layout < 3:
                hk = s.hotkeys
                used = set(v for v in hk.values() if v)
                if hk.get('copied') == 'F7' and not hk.get('item') and not hk.get('craft') and 'F10' not in used:
                    hk.update(copied='', item='F7', craft='F10')     # untouched smart F7 -> price F7 + craft F10
                s.hotkey_layout = 3
            if s.hotkey_layout < 4:
                hk = s.hotkeys
                for k in LAYOUT4_KEYS:          # empty before 1.4.5 because there was no default: give one now
                    used = set(v for v in hk.values() if v)
                    if not hk.get(k) and DEFAULT_HOTKEYS[k] not in used:
                        hk[k] = DEFAULT_HOTKEYS[k]
                s.hotkey_layout = 4
            if int(data.get('client_log_default', 0) or 0) < 1:
                s.client_log = True                     # user 2026-12-20: game log reading on by default (once)
                s.client_log_default = 1
            return s
        except (OSError, ValueError, TypeError):
            return cls()

    def save(self):
        p = paths.settings_file()
        tmp = p.with_suffix('.tmp')
        tmp.write_text(json.dumps(asdict(self), ensure_ascii=False, indent=1), encoding='utf-8')
        tmp.replace(p)


def bundled_pob() -> Path:
    """PoB2 engine shipped next to the app (packaging puts it in <install>/pob2)."""
    here = Path(sys.executable).resolve().parent
    for cand in (paths.PACKAGE.parent.parent / 'pob2', paths.PACKAGE.parent / 'pob2', here.parent / 'pob2', here / 'pob2'):
        if (cand / 'src' / 'HeadlessWrapper.lua').is_file():
            return cand
    return paths.pob_dir()


def previous_pob(bundled: Path) -> Path | None:
    """The engine the installer replaced (it renames <install>/pob2 to pob2.prev during an update): the way back
    if the new engine misbehaves on this PC (설정 → 정보 → "이전 엔진으로")."""
    prev = bundled.with_name('pob2.prev')
    return prev if whole_engine(prev) else None


# the files the installer's IsWholeEngine checks before it keeps, restores or promotes an engine folder: the app
# offers a way back only under the same rule (review 16037d8)
ENGINE_FILES = ('src/HeadlessWrapper.lua', 'src/Modules/CalcOffence.lua')


def whole_engine(folder: Path) -> bool:
    return all((folder / f).is_file() for f in ENGINE_FILES)


def pick_pob_why(chosen: str, bundled: Path, luajit=None, own: Path | None = None) -> tuple:
    """(folder to calculate with, why) where why is '' (as chosen / bundled), 'broken' (the chosen folder fails
    the engine check), 'older' (the app's own download is older than the bundled engine) or 'no_bundled' (the
    bundled engine fails the check). One function for the choice and the reason shown (review 2e87e50)."""
    from ..engine.pob import Engine, EngineError, newer
    if not chosen:
        return bundled, ''
    mine = Path(chosen)
    try:
        if mine.resolve() == bundled.resolve():
            return bundled, ''
        is_own = own is not None and mine.resolve() == Path(own).resolve()
    except OSError:
        is_own = False

    def ok(root):
        try:
            Engine(root, luajit).check()
            return True
        except (EngineError, OSError):
            return False
    if not ok(mine):
        return (bundled, 'broken') if ok(bundled) else (mine, '')
    if is_own and ok(bundled) and newer(Engine(bundled).version(), Engine(mine).version()):
        return bundled, 'older'
    return mine, ''


def pick_pob(chosen: str, bundled: Path, luajit=None, own: Path | None = None) -> Path:
    """Which PoB2 folder to calculate with. A folder picked in settings wins while it works. The app's own download
    folder (`own`, filled by "새 버전 확인·받기") gives way to a newer bundled engine: without that an engine
    downloaded before 2.9.5 would keep the old v0.26/0.27 numbers after the 1.0.1 installer update."""
    return pick_pob_why(chosen, bundled, luajit, own)[0]


def engine_note(chosen: str, bundled: Path, luajit=None, own: Path | None = None) -> str:
    """What the settings page says about the engine: the folder and version really used (pick_pob), and why it is
    not the saved folder when they differ (review ae3ea53)."""
    from ..engine.pob import Engine
    used, why = pick_pob_why(chosen, bundled, luajit, own)
    ver = Engine(used).version()
    prev = previous_pob(bundled)

    def same(a, b):
        try:
            return Path(a).resolve() == Path(b).resolve()
        except OSError:
            return False
    if why == 'older':
        return (f'내장 엔진 사용 중 (공식 PoB2 {ver}) · 받아 둔 엔진({Engine(Path(chosen)).version()})보다 설치된 엔진이 '
                '새것이라서 설정 폴더 대신 써요')
    if why == 'broken':
        return f'내장 엔진 사용 중 (공식 PoB2 {ver}) · 설정 폴더의 엔진이 쓸 수 없는 상태라서 설정 폴더 대신 써요'
    if same(used, bundled):
        return f'내장 엔진 사용 중 (공식 PoB2 {ver})'
    if prev is not None and same(used, prev):
        return f'이전 엔진 사용 중 (공식 PoB2 {ver}) · "내장 엔진으로"를 누르면 새 엔진'
    return f'사용자 PoB2 폴더 사용 중 (PoB2 {ver}): {used}'


def bundled_tree() -> Path:
    cand = paths.DATA / 'tree-1.0.0.json'
    return cand if cand.is_file() else paths.tree_file()


class AppState:
    """What every page shares: settings, the loaded build, the engine, the passive tree."""

    def __init__(self, root):
        self.root = root
        self.settings = Settings.load()
        self.build_xml: bytes | None = None
        self.build = None               # BuildSummary
        self.build_stats = None         # engine eval result for the loaded build
        self.tree = None
        self.listeners = []
        self.status_var = tk.StringVar(value='준비됨')
        self.app = None                 # set by App (for page switching)
        self.extra_guides = []          # guides made from loaded .build files
        self.tree_from_screen = False   # passives replaced by what was read off the game screen
        self.zone = ''                  # campaign area id from the game log (Client.txt), '' = unknown
        self.zone_level = 0
        self.stage_delta = None         # guide builds: what changed from the stage before (set by the build page)
        self.engine_ok = None           # PoB2 engine: None = not checked yet, True / False
        self.gear_put = 0               # how many of my registered gear slots went into the build

    # ---- engine
    def engine(self):
        from ..engine.pob import Engine
        luajit = Path(self.settings.luajit) if self.settings.luajit else None
        return Engine(pick_pob(self.settings.pob_dir, bundled_pob(), luajit, own=paths.pob_dir()), luajit)

    # ---- tree
    def get_tree(self):
        if self.tree is None:
            from ..passive import tree as T
            p = bundled_tree()
            self.tree = T.load(p) if p.is_file() else T.download(paths.tree_file())
        return self.tree

    # ---- build
    def claim_character(self, summary):
        """My own build is in use: its class/ascendancy is the character whose level and gear are used."""
        if summary is not None and getattr(summary, 'class_name', '') and self.settings.build_is_mine:
            # only my own character's build moves the character in use (review 8371c88): a guide / someone
            # else's build is looked at without taking over any character's level or gear
            from .. import gear_store, chars
            key = gear_store.char_key(summary.class_name, getattr(summary, 'ascendancy', ''))
            old = gear_store.owner()
            if key.endswith('/'):                # an early stage before the ascendancy: the same character as
                if old and old.split('/', 1)[0] == summary.class_name:   # the one in use, or the only one of it
                    key = old
                else:
                    key = chars.find(summary.class_name) or key
            try:
                lv = chars.switch(old, key, self.settings.char_level)     # also notes this character's build
                if key != old and lv != self.settings.char_level:      # another character: its own level
                    self.settings.char_level = lv
                    self.settings.save()
                    page = (getattr(self.app, 'pages', None) or {}).get('빌드') if self.app else None
                    if page is not None and hasattr(page, 'char_level'):
                        page.char_level.set(lv)
                        if hasattr(page, '_level_note'):
                            page._level_note()
            except Exception:
                traceback.print_exc()
            gear_store.set_owner(key)

    def set_build(self, xml, summary, gear=True, from_screen=False, delta=None, build_id=None):
        """build_id = the saved build this xml is (its skill weapon-set choices apply); None = the current saved
        build. A caller loading a build that isn't saved yet passes '' so no other build's choices are used."""
        self.gear_put = 0
        self.gear_slots = []                   # which slots hold MY registered gear (the rest = the build's own items)
        self.gear_partial = {}                 # {slot: untranslated lines} of the gear in THIS calculation (review 4aacdae)
        self.stage_delta = delta
        self.claim_character(summary)
        self.target_xml = xml                  # the build as loaded, before my gear: the target (목표 vs 내 것)
        if gear and self.settings.use_my_gear and xml:
            try:
                from .. import gear_store
                from ..build import pob_code
                xml, put, _bad = gear_store.apply(xml)
                if put:
                    summary = pob_code.summary(xml)
                    self.gear_put = len(put) if hasattr(put, '__len__') else int(put)
                    self.gear_slots = list(put) if hasattr(put, '__iter__') else []
                    # only the slots this xml really holds: loose jewels / skipped slots never count
                    self.gear_partial = gear_store.partial(set(self.gear_slots)) if self.gear_slots else {}
            except Exception:
                traceback.print_exc()
        self.skill_sets = {}                   # my weapon-set choice per skill of this build (none = the build's own)
        if xml:
            try:
                from .. import builds_store, skill_sets
                from ..build import pob_code
                if build_id is None:
                    cur = builds_store.current()
                    build_id = cur['id'] if cur else ''
                choices = skill_sets.load(build_id) if build_id else {}
                groups = skill_sets.for_groups(choices, pob_code.skill_keys(xml)) if choices else {}
                if groups:                     # only skills this xml really has (review 9e3e310)
                    xml = pob_code.with_skill_sets(xml, choices)
                    summary = pob_code.summary(xml)
                    self.skill_sets = groups
            except Exception:
                traceback.print_exc()
        self.tree_from_screen = from_screen
        self.build_xml, self.build, self.build_stats = xml, summary, None
        for fn in list(self.listeners):
            try:
                fn()
            except Exception:
                traceback.print_exc()

    def notify(self):
        for fn in list(self.listeners):
            try:
                fn()
            except Exception:
                traceback.print_exc()

    def header(self) -> str:
        """The line on top of every tab: whose build · league · can it calculate."""
        if not self.build_xml:
            who = '빌드 없음 (빌드 탭에서 불러오기)'
        else:
            who = ('내 빌드' if self.settings.build_is_mine else '참고 빌드') + \
                (f' · {self.build.class_name}' if self.build and getattr(self.build, 'class_name', '') else '')
        calc = {True: '계산 가능', False: '계산 엔진 미연결', None: '계산 엔진 확인 중'}[self.engine_ok]
        lv = f' · 내 레벨 {self.settings.char_level}' if self.settings.char_level else ''
        return f'{who} · 리그 {self.settings.league}{lv} · {calc}'

    def build_from_file(self) -> bool:
        """The build came from game .build files (a guide's stages): its gear has no mod values and its passives
        are the guide's, whatever the "내 캐릭터" tick says (home 1.8.9)."""
        page = self.app.pages.get('빌드') if getattr(self, 'app', None) and getattr(self.app, 'pages', None) else None
        return bool(getattr(page, 'game_builds', None))

    def gear_is_mine(self) -> bool:
        """The build's own items are my character's: ticked as mine AND not from a guide build file."""
        return bool(self.settings.build_is_mine) and not self.build_from_file()

    def input_summary(self) -> str:
        """Where the numbers come from: '빌드: 참고 빌드 · 패시브: 화면에서 읽은 일부 · 장비: 내 장비 3칸 + 빌드 장비'.
        Only registered gear, a screen read, or my own PoB code count as mine; a .build file never does."""
        if not self.build_xml:
            return ''
        file = self.build_from_file()
        who = '내 캐릭터' if self.settings.build_is_mine else '참고 빌드(가이드·남의 빌드)'
        if self.tree_from_screen:
            tree = '화면에서 읽은 일부'
        elif file:
            tree = '빌드 파일(가이드 단계)'
        else:
            tree = '내 캐릭터' if self.settings.build_is_mine else '참고 빌드'
        rest = '빌드 파일 장비(옵션 수치 없음)' if file else ('내 캐릭터 장비' if self.gear_is_mine() else '빌드 장비')
        if self.gear_put:
            gear = f'내 장비 {self.gear_put}칸 + 나머지는 {rest}'
            n = sum((getattr(self, 'gear_partial', None) or {}).values())
            if n:
                gear += f' (미번역 {n}줄 제외)'
        else:
            gear = rest if (file or self.gear_is_mine()) else '참고 빌드 장비'
        return f'계산 입력 · 빌드: {who} · 패시브: {tree} · 장비: {gear}'

    def on_build(self, fn):
        self.listeners.append(fn)

    def status(self, text):
        self.status_var.set(text)


_results = queue.Queue()


def run_bg(root, work, done, fail=None, state: AppState | None = None, busy='계산 중...', alive=None):
    """Run `work()` on a thread; done(result) or fail(message) is called later on the Tk thread.

    Worker threads never touch Tk: they put the outcome in a queue that pump_results() drains.
    """
    if state:
        state.status(busy)
    fail = fail or _default_fail(root)

    def target():
        try:
            res = work()
        except Exception as exc:          # shown to the user in plain words
            msg = str(exc) or exc.__class__.__name__
            traceback.print_exc()
            _results.put(lambda: (state and (alive is None or alive()) and state.status('오류'), fail(msg)))
            return
        # alive() False = a newer request owns the status line: a late answer must not write '완료' over it
        _results.put(lambda: (state and (alive is None or alive()) and state.status('완료'), done(res)))

    threading.Thread(target=target, daemon=True).start()


def pump_results():
    """Call the finished callbacks (Tk thread only)."""
    while True:
        try:
            fn = _results.get_nowait()
        except queue.Empty:
            return
        try:
            fn()
        except Exception:
            traceback.print_exc()


def _default_fail(root):
    from tkinter import messagebox
    return lambda msg: messagebox.showwarning('POE2 코치', msg, parent=root)


class TextBox(ttk.Frame):
    """Scrollable Text with simple tags (gold, good, bad, warn, dim, big, bold)."""

    def __init__(self, parent, height=10, readonly=True, **kw):
        super().__init__(parent)
        self.readonly = readonly
        self.text = tk.Text(self, height=height, wrap='word', bg=COLORS['input'], fg=COLORS['fg'],
                            insertbackground=COLORS['fg'], relief='flat', font=FONT, padx=8, pady=6, **kw)
        sb = ttk.Scrollbar(self, orient='vertical', command=self.text.yview)
        self.text.configure(yscrollcommand=sb.set)
        self.text.pack(side='left', fill='both', expand=True)
        sb.pack(side='right', fill='y')
        for tag, opts in {'gold': {'foreground': COLORS['gold']}, 'good': {'foreground': COLORS['good']},
                          'bad': {'foreground': COLORS['bad']}, 'warn': {'foreground': COLORS['warn']},
                          'dim': {'foreground': COLORS['dim']}, 'blue': {'foreground': COLORS['blue']},
                          'big': {'font': FONT_BIG}, 'bold': {'font': FONT_B}}.items():
            self.text.tag_configure(tag, **opts)
        if readonly:
            self.text.configure(state='disabled')

    def clear(self):
        self.text.configure(state='normal')
        self.text.delete('1.0', 'end')
        if self.readonly:
            self.text.configure(state='disabled')

    def write(self, s, *tags):
        self.text.configure(state='normal')
        self.text.insert('end', s, tuple(t for t in tags if t))
        if self.readonly:
            self.text.configure(state='disabled')

    def line(self, s='', *tags):
        self.write(s + '\n', *tags)

    def get(self):
        return self.text.get('1.0', 'end').strip()

    def set(self, s):
        self.clear()
        self.write(s)


def fit_scroll(cv):
    """Scroll region for a canvas holding a frame: never shorter than the canvas itself. Tk lets a region that
    is shorter than the window be dragged down (big empty gap on top, user report 2026-12-19), so a short
    page is pinned to the top and can't move."""
    try:
        bb = cv.bbox('all') or (0, 0, 1, 1)
        h = max(bb[3], cv.winfo_height())
        cv.configure(scrollregion=(0, 0, max(bb[2], cv.winfo_width()), h))
        if bb[3] <= cv.winfo_height():
            cv.yview_moveto(0)
    except tk.TclError:
        pass


def scroll_wheel(cv, e):
    """Mouse wheel on a fit_scroll canvas: nothing when everything already fits."""
    try:
        bb = cv.bbox('all')
        if not bb or bb[3] <= cv.winfo_height():
            return
    except tk.TclError:
        return
    cv.yview_scroll(-1 if (getattr(e, 'delta', 0) > 0 or getattr(e, 'num', 0) == 4) else 1, 'units')


def side_panel(parent, width=320, title=''):
    """A right-hand panel that scrolls when the window is short and folds away (▶) to give the room back.
    Returns (outer, inner): pack `outer`, put widgets in `inner`."""
    width = px(width)
    outer = ttk.Frame(parent, width=width)
    bar = ttk.Frame(outer)
    bar.pack(fill='x')
    cv = tk.Canvas(outer, highlightthickness=0, bg=COLORS['bg'], width=width - 18)
    sb = ttk.Scrollbar(outer, orient='vertical', command=cv.yview)
    cv.configure(yscrollcommand=sb.set)
    inner = ttk.Frame(cv, padding=(8, 4, 4, 8))
    wid = cv.create_window(0, 0, window=inner, anchor='nw')
    inner.bind('<Configure>', lambda _e: fit_scroll(cv))
    cv.bind('<Configure>', lambda e: (cv.itemconfigure(wid, width=e.width), fit_scroll(cv)))
    sb.pack(side='right', fill='y')
    cv.pack(side='left', fill='both', expand=True)
    state = {'open': True}

    def wheel(e):
        if state.get('over'):
            scroll_wheel(cv, e)
    outer.bind('<Enter>', lambda _e: state.update(over=True))
    outer.bind('<Leave>', lambda _e: state.update(over=False))
    outer.bind_all('<MouseWheel>', wheel, add='+')
    outer.bind_all('<Button-4>', wheel, add='+')
    outer.bind_all('<Button-5>', wheel, add='+')

    def toggle():
        state['open'] = not state['open']
        if state['open']:
            sb.pack(side='right', fill='y')
            cv.pack(side='left', fill='both', expand=True)
            outer.configure(width=width)
            btn.configure(text='패널 접기 ▶')
        else:
            cv.pack_forget()
            sb.pack_forget()
            outer.configure(width=30)
            btn.configure(text='◀')
    btn = ttk.Button(bar, text='패널 접기 ▶', command=toggle)
    btn.pack(side='right')
    if title:
        ttk.Label(bar, text=title, font=FONT_B).pack(side='left', padx=6)
    outer.pack_propagate(False)
    outer.toggle = toggle
    return outer, inner


def button(parent, text, cmd, **kw):
    return ttk.Button(parent, text=text, command=cmd, **kw)


def fmt(v, digits=1):
    if v is None:
        return '-'
    if isinstance(v, float):
        if abs(v) >= 1000:
            return f'{v:,.0f}'
        return f'{v:,.{digits}f}'.rstrip('0').rstrip('.')
    return str(v)


def signed_pct(p):
    if p is None:
        return ''
    return f'{p:+.1f}%'


class FlowFrame(ttk.Frame):
    """A toolbar row that wraps its widgets onto more lines when the window is narrow (nothing gets cut).
    Children are packed as usual; on resize they are placed left to right in creation order, wrapping."""

    def __init__(self, parent, gap=4, **kw):
        super().__init__(parent, **kw)
        self.gap = gap
        self._flow_width = None
        self.bind('<Configure>', self._reflow, add='+')
        self.after_idle(self._first)

    def _first(self):
        # packed children decide the first height; switch to placed children right away
        try:
            kids = self._kids()
            h = max([w.winfo_reqheight() for w in kids] or [24]) + 4
            self.configure(height=h)
            self.pack_propagate(False)
            self._reflow(force=True)
        except tk.TclError:
            pass

    def _kids(self):
        return [w for w in self.winfo_children() if w.winfo_manager() in ('pack', 'place')]

    def _reflow(self, e=None, force=False):
        width = self.winfo_width()
        if width <= 1 or (width == self._flow_width and not force):
            return
        self._flow_width = width
        kids = self._kids()
        x = y = line_h = 0
        for w in kids:
            if w.winfo_manager() == 'pack':
                w.pack_forget()
            ww, wh = w.winfo_reqwidth(), w.winfo_reqheight()
            if x and x + ww > width:
                x, y, line_h = 0, y + line_h + 2, 0
            w.place(x=x, y=y + 1)
            x += ww + self.gap
            line_h = max(line_h, wh)
        self.pack_propagate(False)
        self.configure(height=y + line_h + 4)


def place_tip(tip, canvas, x, y, gap=18):
    """Put a hover card next to the mouse but never under it: a card under the pointer takes the pointer
    from the canvas (Leave), hides, comes back on the next move and so blinks (user report, atlas tree)."""
    if not tip.winfo_ismapped():
        tip.update_idletasks()
    w, h = tip.winfo_reqwidth(), tip.winfo_reqheight()
    cw, ch = canvas.winfo_width(), canvas.winfo_height()
    if x + gap + w <= cw:
        px = x + gap
    elif x - gap - w >= 0:
        px = x - gap - w
    else:                                              # no room at either side: above or below the pointer
        px = max(0, min(x - w // 2, cw - w))
    py = min(max(0, y + 14), max(0, ch - h))
    if px <= x <= px + w and py <= y <= py + h:        # still under the pointer: above or below it, on the
        if y - gap - h >= 0:                           # roomier side, even if a bit of the card is cut off
            py = y - gap - h
        elif ch - y >= y:
            py = y + gap
        else:
            py = y - gap - h
    old = getattr(tip, '_at', None)
    if old != (px, py):
        tip.place(x=px, y=py)
        tip._at = (px, py)
    tip.lift()


def tree_search_box(win, canvas, var, go):
    """Search box on the tree itself, top-left corner of the canvas (user 2026-12-20: not in the side panel; where the how-to hint was).
    Enter / 찾기 = go(); pressing again with the same text moves to the next hit. No emoji (Windows drew a box)."""
    box = tk.Frame(win, bg='#1e2530', padx=6, pady=4)
    tk.Label(box, text='노드 찾기', bg='#1e2530', fg='#8e9aab', font=FONT).pack(side='left')
    e = tk.Entry(box, textvariable=var, width=22, bg=COLORS['input'], fg='#e8edf3', insertbackground='#e8edf3',
                 relief='flat', font=FONT)
    e.pack(side='left', padx=(6, 4), ipady=2)
    e.bind('<Return>', lambda _e: go())
    e.bind('<Escape>', lambda _e: var.set(''))
    button(box, '찾기', go).pack(side='left')
    box.place(in_=canvas, x=8, y=8)
    return e


def tree_note(win, canvas, var):
    """Short message line under the search box (found / not found / why a click did nothing). Hidden while
    empty: no standing how-to hint (user 2026-12-20)."""
    lab = tk.Label(win, textvariable=var, bg='#1e2530', fg='#e8edf3', font=FONT, anchor='w', justify='left',
                   wraplength=px(700), padx=6, pady=2)

    def show(*_a):
        text = var.get()
        if text:
            lab.place(in_=canvas, x=8, y=46)
            lab.lift()
            lab.after(8000, lambda: var.get() == text and var.set(''))     # goes away by itself
        else:
            lab.place_forget()
    var.trace_add('write', show)
    show()
    return lab


def next_hit(owner, q, hits):
    """Same text again -> the next hit (wraps); new text -> the first. Returns the index to show."""
    if getattr(owner, '_find_q', None) == q and getattr(owner, '_find_n', 0) == len(hits) and hits:
        owner._find_i = (owner._find_i + 1) % len(hits)
    else:
        owner._find_q, owner._find_n, owner._find_i = q, len(hits), 0
    return owner._find_i


def pointer_left(canvas, tip) -> bool:
    """True when the mouse really left the canvas (not just moved onto the hover card)."""
    try:
        w = canvas.winfo_containing(*canvas.winfo_pointerxy())
    except (tk.TclError, KeyError):
        return True
    while w is not None:
        if w in (canvas, tip):
            return False
        w = w.master
    return True


def widen_comboboxes():
    """Every ttk.Combobox opens its list as wide as its longest entry (user: recipe names were cut off).
    Done once at start: a postcommand gives each box its own style with a matching popdown postoffset."""
    from tkinter import font as tkfont
    if getattr(ttk.Combobox, '_widened', False):
        return
    orig = ttk.Combobox.__init__

    def init(self, master=None, **kw):
        user_post = kw.pop('postcommand', None)
        orig(self, master, **kw)

        def post():
            if user_post:
                user_post()
            try:
                f = tkfont.nametofont('TkDefaultFont')
                vals = [str(v) for v in (self.cget('values') or ())]
                need = max([f.measure(v) for v in vals] + [0]) + 36
                extra = max(0, need - self.winfo_width())
                room = self.winfo_screenwidth() - self.winfo_rootx() - self.winfo_width() - 8
                extra = max(0, min(extra, room))
                base = self.cget('style') or 'TCombobox'
                base = base.split('.', 1)[1] if base.startswith('W') and '.' in base else base
                name = f'W{int(extra)}.{base}'
                ttk.Style(self).configure(name, postoffset=(0, 0, int(extra), 0))
                self.configure(style=name)
            except tk.TclError:
                pass
        self.configure(postcommand=post)
    ttk.Combobox.__init__ = init
    ttk.Combobox._widened = True
