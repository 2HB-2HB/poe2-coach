"""Leveling guides: tips tied to a level range, shown for the character's current level.

Sources:
  * built-in guides in data/guides/*.json (none ship in the public build),
  * the player's own guides in %LOCALAPPDATA%/POE2Coach/guides/*.json (made from pasted text or imported
    from a guide .json file),
  * the notes the build author wrote inside the PoB2 code (<Notes>).
"""
from __future__ import annotations

import json
import re
import xml.etree.ElementTree as ET
from dataclasses import dataclass, field
from pathlib import Path

from .paths import DATA, user_dir


@dataclass
class Tip:
    min: int
    max: int
    kind: str
    text: str
    when: str = ''
    gems: tuple = ()           # English gem names (first = the skill) when known, for icons
    item: str = ''             # English item base / unique name when known, for its picture


@dataclass
class Guide:
    id: str
    title: str
    tips: list
    author: str = ''
    url: str = ''
    game_version: str = ''
    note: str = ''
    builtin: bool = False
    path: Path | None = None

    def for_level(self, level: int, ahead: int = 5):
        """(now, soon, always): tips for this level, tips coming within `ahead` levels, all-game tips."""
        now, soon, always = [], [], []
        for t in self.tips:
            if t.min <= 1 and t.max >= 100:
                always.append(t)
            elif t.min <= level <= t.max:
                now.append(t)
            elif level < t.min <= level + ahead:
                soon.append(t)
        soon.sort(key=lambda t: t.min)
        return now, soon, always


def _from_dict(d, builtin=False, path=None) -> Guide:
    tips = [Tip(int(t.get('min', 1)), int(t.get('max', 100)), str(t.get('kind', '')), str(t['text']),
                str(t.get('when', '')), tuple(t.get('gems') or ()), str(t.get('item') or ''))
            for t in d.get('tips', []) if t.get('text')]
    return Guide(str(d.get('id') or d.get('title')), str(d.get('title', '가이드')), tips, str(d.get('author', '')),
                 str(d.get('url', '')), str(d.get('game_version', '')), str(d.get('note', '')), builtin, path)


def user_folder() -> Path:
    p = user_dir() / 'guides'
    p.mkdir(parents=True, exist_ok=True)
    return p


def load_all() -> list:
    out = []
    for folder, builtin in ((DATA / 'guides', True), (user_folder(), False)):
        for p in sorted(folder.glob('*.json')):
            try:
                out.append(_from_dict(json.loads(p.read_text(encoding='utf-8')), builtin, p))
            except (ValueError, KeyError, TypeError):
                continue
    return out


LINE = re.compile(r'^\s*(?:(\d{1,3})\s*(?:[-~]|to)\s*(\d{1,3})|(\d{1,3})\s*\+?|항상|always)\s*(?:레벨|lv\.?|level)?\s*[:：]\s*(.+)$',
                  re.I)


def parse_text(text: str):
    """Turn pasted lines into tips. Formats: '1-12: 내용', '31: 내용', '31+: 내용', '항상: 내용'.

    Lines without a level are attached to the previous tip's range (or 'always')."""
    tips, last = [], (1, 100)
    for raw in (text or '').splitlines():
        line = raw.strip()
        if not line:
            continue
        m = LINE.match(line)
        if m:
            if m.group(1):
                a, b = int(m.group(1)), int(m.group(2))
            elif m.group(3):
                a = int(m.group(3))
                b = 100 if line.split(':')[0].strip().endswith('+') else a
            else:
                a, b = 1, 100
            last = (min(a, b), max(a, b))
            tips.append(Tip(last[0], last[1], '', m.group(4).strip()))
        else:
            tips.append(Tip(last[0], last[1], '', line.lstrip('-•* ')))
    return tips


def save_user(title: str, text: str, url: str = '') -> Path:
    tips = parse_text(text)
    if not tips:
        raise ValueError('팁을 하나도 읽지 못했어요. 예: "1-12: 내용" 처럼 한 줄에 하나씩 적어 주세요.')
    safe = re.sub(r'[^\w가-힣 -]', '_', title.strip())[:60] or 'guide'
    path = user_folder() / f'{safe}.json'
    data = {'id': safe, 'title': title.strip() or safe, 'author': '직접 입력', 'url': url,
            'tips': [t.__dict__ for t in tips]}
    path.write_text(json.dumps(data, ensure_ascii=False, indent=1), encoding='utf-8')
    return path


def import_file(src) -> Path:
    """Copy a guide .json file (e.g. one shared privately) into the user's guides folder.

    The user folder survives app updates, so the guide stays after updating."""
    src = Path(src)
    try:
        data = json.loads(src.read_text(encoding='utf-8'))
        g = _from_dict(data)
    except (OSError, ValueError, KeyError, TypeError) as exc:
        raise ValueError(f'가이드 파일을 읽지 못했어요: {exc}') from exc
    if not g.tips:
        raise ValueError('이 파일에는 팁이 하나도 없어요.')
    safe = re.sub(r'[^\w가-힣 .-]', '_', src.stem)[:60] or 'guide'
    dest = user_folder() / f'{safe}.json'
    dest.write_text(json.dumps(data, ensure_ascii=False, indent=1), encoding='utf-8')
    return dest


COLOR = re.compile(r'\^(x[0-9A-Fa-f]{6}|[0-9])')


def pob_notes(xml: bytes) -> str:
    """The author's notes inside a PoB2 build, without PoB's colour codes."""
    try:
        node = ET.fromstring(xml).find('Notes')
    except ET.ParseError:
        return ''
    text = (node.text or '') if node is not None else ''
    lines = [COLOR.sub('', ln).rstrip() for ln in text.strip().splitlines()]
    return '\n'.join(ln.strip() for ln in lines).strip()
