"""Game log reader (Client.txt), ON by default since 2026-12-20 (user's choice; was off by default 2026-12-19).

When the player turns it on in Settings, the coach only READS the game's own text log, new lines only, and sends
nothing to the game. It is a file read, not a screen or clipboard read, so the one-read-per-key-press rule does not
apply; nothing here touches the screen, the clipboard or the game's memory.

What it uses:
- 'Generating level N area "Id" with seed S' (a debug line, English in every client language): area changes,
  area level, a fresh map instance (new seed) vs. walking back into the same one through a portal.
- ': Name (Class) is now level N' (English client) and a Korean guess: character level.
- ': Name has been slain.' and Korean guesses: deaths (only the known character's when its name is known).
Chat lines are never parsed (system messages start with ': ' right after the bracket, chat lines do not) and no
line of the log is ever written to the coach's own log.
"""
from __future__ import annotations

import os
import re
import string
from dataclasses import dataclass
from pathlib import Path

LOG_NAMES = ('Client.txt', 'KakaoClient.txt')
GAME_DIRS = ('Path of Exile 2', 'PathOfExile2', 'Path of Exile2')
MAX_READ = 1 << 20                      # never more than 1 MB per poll (a huge backlog is skipped, not replayed)

AREA = re.compile(r'Generating level (\d+) area "([^"]+)"(?: with seed (\d+))?')
LEVEL_EN = re.compile(r'^: (.+?) \((.+?)\) is now level (\d+)\s*$')
# Korean client wording is not confirmed yet: '이름(클래스)이(가) 레벨 N이(가) 되었습니다' style guesses
LEVEL_KO = re.compile(r'^: (.+?)\s*\((.+?)\)\S*\s.*?(?:레벨\s*(\d+)|(\d+)\s*레벨)')
SLAIN_EN = re.compile(r'^: (.+?) has been slain\.?\s*$')
SLAIN_KO = re.compile(r'^: (\S+)\s.*(?:사망했습니다|처치당했습니다|죽었습니다)')   # name + josa, compared by prefix


@dataclass
class Event:
    kind: str                           # 'area' | 'level' | 'death'
    area: str = ''
    area_level: int = 0
    seed: str = ''
    level: int = 0
    name: str = ''


def message_of(line: str) -> str | None:
    """The text after '[INFO Client 1234] ' (None when the line has no such bracket)."""
    i = line.find('] ')
    if i < 0 or '[' not in line[:i]:
        return None
    return line[i + 2:].rstrip('\r\n')


def parse(line: str, char_name: str = '') -> Event | None:
    msg = message_of(line)
    m = AREA.match(msg or '')
    if m:                                             # the game's own debug line (a chat line starts otherwise)
        return Event('area', area=m.group(2), area_level=int(m.group(1)), seed=m.group(3) or '')
    if not msg or not msg.startswith(': '):           # chat and everything else: never read
        return None
    m = LEVEL_EN.match(msg)
    if m:
        return Event('level', level=int(m.group(3)), name=m.group(1))
    m = LEVEL_KO.match(msg)
    if m and ('되었' in msg or '올랐' in msg or '달성' in msg):
        lv = int(m.group(3) or m.group(4))
        if 1 <= lv <= 100:
            return Event('level', level=lv, name=m.group(1).strip())
    m = SLAIN_EN.match(msg) or SLAIN_KO.match(msg)
    if m:
        who = m.group(1).strip()
        if char_name and not who.startswith(char_name):
            return None
        return Event('death', name=who)
    return None


def is_map(area_id: str) -> bool:
    """Endgame map areas have ids starting with 'Map' (hideouts and towns do not)."""
    a = area_id or ''
    return a.startswith('Map') and 'Hideout' not in a and 'Town' not in a


def is_safe(area_id: str) -> bool:
    """Hideout or town: walking there and back through a portal is not a new map."""
    a = (area_id or '').casefold()
    return 'hideout' in a or 'town' in a or a.endswith('_town')


def map_tier(area_level: int) -> int:
    """Waystone tier guessed from the area level (T1 = 65 … T15 = 79, T16 = 80); 0 when not a map level."""
    return max(0, min(16, area_level - 64)) if area_level >= 65 else 0


# ---------------------------------------------------------------- finding the file
def _drives():
    if os.name != 'nt':
        return []
    return [f'{d}:\\' for d in string.ascii_uppercase if os.path.exists(f'{d}:\\')]


def _registry_dirs():
    """Install folders from the uninstall entries whose name mentions Path of Exile 2 (read-only registry)."""
    out = []
    if os.name != 'nt':
        return out
    try:
        import winreg
    except ImportError:
        return out
    roots = [(winreg.HKEY_CURRENT_USER, r'Software\Microsoft\Windows\CurrentVersion\Uninstall'),
             (winreg.HKEY_LOCAL_MACHINE, r'Software\Microsoft\Windows\CurrentVersion\Uninstall'),
             (winreg.HKEY_LOCAL_MACHINE, r'Software\WOW6432Node\Microsoft\Windows\CurrentVersion\Uninstall')]
    for hive, key in roots:
        try:
            with winreg.OpenKey(hive, key) as k:
                for i in range(winreg.QueryInfoKey(k)[0]):
                    try:
                        with winreg.OpenKey(k, winreg.EnumKey(k, i)) as sub:
                            name = str(winreg.QueryValueEx(sub, 'DisplayName')[0])
                            if 'path of exile 2' not in name.casefold() and 'pathofexile2' not in name.casefold():
                                continue
                            loc = str(winreg.QueryValueEx(sub, 'InstallLocation')[0] or '')
                            if loc:
                                out.append(Path(loc))
                    except OSError:
                        continue
        except OSError:
            continue
    return out


def _steam_libraries(drive):
    out = [Path(drive) / 'Program Files (x86)' / 'Steam', Path(drive) / 'Steam', Path(drive) / 'SteamLibrary']
    vdf = Path(drive) / 'Program Files (x86)' / 'Steam' / 'steamapps' / 'libraryfolders.vdf'
    try:
        for m in re.finditer(r'"path"\s+"([^"]+)"', vdf.read_text(encoding='utf-8', errors='ignore')):
            out.append(Path(m.group(1).replace('\\\\', '\\')))
    except OSError:
        pass
    return out


def candidate_dirs():
    """Game folders to look in: registry first, then the usual Kakao / Steam / standalone / Epic places."""
    dirs = list(_registry_dirs())
    for d in _drives():
        for lib in _steam_libraries(d):
            dirs += [lib / 'steamapps' / 'common' / g for g in GAME_DIRS]
        for parent in ('Kakao Games', 'Daum Games', 'Program Files (x86)\\Grinding Gear Games',
                       'Program Files\\Grinding Gear Games', 'Grinding Gear Games', 'Program Files\\Epic Games',
                       'Epic Games', 'Games', ''):
            dirs += [Path(d) / parent / g for g in GAME_DIRS]
    seen, out = set(), []
    for x in dirs:
        k = str(x).casefold()
        if k not in seen:
            seen.add(k)
            out.append(x)
    return out


def find_logs():
    """Existing log files, newest first."""
    found = []
    for d in candidate_dirs():
        for n in LOG_NAMES:
            p = d / 'logs' / n
            try:
                if p.is_file():
                    found.append((p.stat().st_mtime, p))
            except OSError:
                continue
    return [p for _t, p in sorted(found, key=lambda x: -x[0])]


# ---------------------------------------------------------------- reading new lines
class LogTail:
    """New complete lines of a growing file. Starts at the end (old history is not replayed). A shorter file
    (cleared or replaced) starts again from its beginning. A line cut in the middle, even inside a UTF-8 character,
    waits for the rest."""

    def __init__(self, path, from_start=False):
        self.path = Path(path)
        self.buf = b''
        try:
            self.offset = 0 if from_start else self.path.stat().st_size
        except OSError:
            self.offset = 0

    def poll(self) -> list:
        try:
            size = self.path.stat().st_size
        except OSError:
            return []
        if size < self.offset:                     # truncated or replaced
            self.offset, self.buf = 0, b''
        if size == self.offset:
            return []
        if size - self.offset > MAX_READ:          # far behind: skip to the last MB, drop the cut first line
            self.offset, self.buf = size - MAX_READ, b''
            skip_first = True
        else:
            skip_first = False
        try:
            with open(self.path, 'rb') as f:
                f.seek(self.offset)
                data = f.read(size - self.offset)
        except OSError:
            return []
        self.offset += len(data)
        data = self.buf + data
        *lines, self.buf = data.split(b'\n')
        if skip_first and lines:
            lines = lines[1:]
        return [ln.decode('utf-8', errors='replace').rstrip('\r') for ln in lines]


class MapTracker:
    """Turns area events into map start / end calls. A new map = a map area with a new seed; going to the hideout
    or town and back into the same seed is the same map; entering a different map ends the last one."""

    def __init__(self):
        self.seed = None
        self.in_map = False

    def on_area(self, ev: Event):
        """-> ('start', tier) | ('end',) | ('resume',) | None"""
        if is_map(ev.area):
            if self.seed is not None and ev.seed == self.seed:
                self.in_map = True
                return ('resume',)
            self.seed, self.in_map = ev.seed, True
            return ('start', map_tier(ev.area_level))
        self.in_map = False
        if is_safe(ev.area):
            return None
        if self.seed is not None:                  # left for a non-map, non-hideout area (campaign etc.)
            self.seed = None
            return ('end',)
        return None


# ---------------------------------------------------------------- the game's own settings file (read only)
def config_paths():
    """poe2_production_Config.ini in Documents\\My Games\\Path of Exile 2 (OneDrive Documents too)."""
    home = Path(os.path.expanduser('~'))
    docs = [home / 'Documents', home / 'OneDrive' / 'Documents', home / 'OneDrive' / '문서', home / '문서']
    out = []
    for d in docs:
        for g in ('Path of Exile 2', 'Path of Exile2'):
            p = d / 'My Games' / g / 'poe2_production_Config.ini'
            if p.is_file():
                out.append(p)
    return out


def read_game_config(path=None) -> dict:
    """{'language', 'width', 'height', 'mode', 'ui_scale'} from the game's settings file, keys guessed leniently
    (only what is found). Empty when there is no file. Read only."""
    p = Path(path) if path else next(iter(config_paths()), None)
    if not p:
        return {}
    try:
        text = p.read_text(encoding='utf-8-sig', errors='replace')
    except OSError:
        return {}
    vals = {}
    for line in text.splitlines():
        if '=' not in line or line.lstrip().startswith((';', '#', '[')):
            continue
        k, v = line.split('=', 1)
        vals[k.strip().casefold()] = v.strip()
    out = {}
    for k in ('language', 'game_language'):
        if vals.get(k):
            out['language'] = vals[k]
            break
    for k, name in (('resolution_width', 'width'), ('resolution_height', 'height')):
        try:
            out[name] = int(vals[k])
        except (KeyError, ValueError):
            pass
    if vals.get('borderless_windowed_fullscreen', '').casefold() == 'true':
        out['mode'] = '테두리 없는 창'
    elif vals.get('fullscreen', '').casefold() == 'true':
        out['mode'] = '전체 화면'
    elif 'fullscreen' in vals:
        out['mode'] = '창 모드'
    for k in ('ui_scale', 'ui_scale_factor', 'interface_scale'):
        if vals.get(k):
            out['ui_scale'] = vals[k]
            break
    return out


def ocr_language_for(game_language: str) -> str | None:
    """Windows OCR language for the game's language (None = keep the setting)."""
    g = (game_language or '').casefold()
    if g.startswith(('ko', 'kr', 'korean')):
        return 'ko-KR'
    if g.startswith(('en', 'english')):
        return 'en-US'
    return None
