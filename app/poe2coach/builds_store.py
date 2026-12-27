"""Saved builds in the user data folder (kept across updates): PoB codes and game .build file sets.

builds/index.json = {"current": id, "items": [{"id", "name", "kind", "stage", "saved"}]}
builds/<id>.json  = {"kind": "code", "code": "..."} or {"kind": "files", "files": [{"name", "text"}]}
"""
from __future__ import annotations

import hashlib
import json
import re
import time
from pathlib import Path

from . import paths

MAX_ITEMS = 30          # only a hint for the list's look; nothing is deleted past it


def folder() -> Path:
    p = paths.user_dir() / 'builds'
    p.mkdir(parents=True, exist_ok=True)
    return p


def _write(path: Path, data):
    tmp = path.with_suffix('.tmp')
    tmp.write_text(json.dumps(data, ensure_ascii=False, indent=1), encoding='utf-8')
    tmp.replace(path)


def index() -> dict:
    try:
        d = json.loads((folder() / 'index.json').read_text(encoding='utf-8'))
        if isinstance(d, dict) and isinstance(d.get('items'), list):
            d['items'] = [i for i in d['items'] if isinstance(i, dict) and isinstance(i.get('id'), str)
                          and re.fullmatch(r'[0-9a-f]{12}', i['id'])]
            return d
    except (OSError, ValueError):
        pass
    return {'current': None, 'items': []}


def _save_index(d):
    _write(folder() / 'index.json', d)


def items():
    return index()['items']


def current():
    d = index()
    return next((i for i in d['items'] if i['id'] == d.get('current')), None)


def _add(kind, payload, name, stage=0):
    raw = json.dumps(payload, ensure_ascii=False, sort_keys=True).encode('utf-8')
    bid = hashlib.sha1(raw).hexdigest()[:12]
    _write(folder() / f'{bid}.json', dict(payload, kind=kind))
    d = index()
    old = next((i for i in d['items'] if i['id'] == bid), None)
    keep = {}
    if old:
        d['items'].remove(old)
        stage = old.get('stage', stage)
        name = old.get('name') or name
        keep = {k: v for k, v in old.items() if k in ('stage_title', 'stage_key', 'mine')}
    d['items'].insert(0, dict(keep, id=bid, name=name, kind=kind, stage=stage, saved=int(time.time())))
    # no cap: saved builds are the user's own records and are only removed by the user (review 6253168)
    d['current'] = bid
    _save_index(d)
    return bid


def save_code(code: str, name: str) -> str:
    return _add('code', {'code': code.strip()}, name)


def save_files(files, name: str) -> str:
    """files = [(file name, text)]"""
    return _add('files', {'files': [{'name': Path(n).name, 'text': t} for n, t in files]}, name)


def load(bid: str):
    if not re.fullmatch(r'[0-9a-f]{12}', bid or ''):
        return None
    try:
        return json.loads((folder() / f'{bid}.json').read_text(encoding='utf-8'))
    except (OSError, ValueError):
        return None


def set_current(bid, stage=None, title=None, key=None):
    """key = content key of the picked .build stage (two stages can share a title)."""
    d = index()
    for i in d['items']:
        if i['id'] == bid:
            d['current'] = bid
            if stage is not None:
                i['stage'] = int(stage)
                if title:
                    i['stage_title'] = title
                if key:
                    i['stage_key'] = key
                else:
                    i.pop('stage_key', None)
    _save_index(d)


def set_mine(bid, mine: bool):
    """Whether this saved build is the player's own character (per build, not one global switch)."""
    d = index()
    for i in d['items']:
        if i['id'] == bid:
            i['mine'] = bool(mine)
    _save_index(d)


def rename(bid, name):
    d = index()
    for i in d['items']:
        if i['id'] == bid and name.strip():
            i['name'] = name.strip()[:60]
    _save_index(d)


def delete(bid):
    d = index()
    d['items'] = [i for i in d['items'] if i['id'] != bid]
    if d.get('current') == bid:
        d['current'] = d['items'][0]['id'] if d['items'] else None
    _save_index(d)
    try:
        (folder() / f'{bid}.json').unlink()
    except OSError:
        pass


# ------------------------------------------------------------------ stage for a character level

def range_from_title(title: str):
    """'Levels 15 to 27' / '레벨 15-27' / '1-14 · ...' -> (15, 27); '레벨 60+' -> (60, 100); else None."""
    title = re.sub(r'^\s*\d+\.\s+', '', title or '')          # PoB list number '3. Levels 28 to 40'
    nums = [int(n) for n in re.findall(r'\d+', title) if 1 <= int(n) <= 100]
    if re.search(r'\d+\s*\+', title) and nums:
        return nums[0], 100
    if len(nums) >= 2:
        return min(nums[:2]), max(nums[:2])
    return None


def stage_for_level(ranges, level):
    """Index of the stage whose (lo, hi) holds the level (narrowest wins); else the last one already started."""
    if not ranges or not level:
        return None
    best = None
    for i, r in enumerate(ranges):
        if r and r[0] <= level <= r[1]:
            width = r[1] - r[0]
            if best is None or width < best[0]:
                best = (width, i)
    if best:
        return best[1]
    started = [i for i, r in enumerate(ranges) if r and r[0] <= level]
    return started[-1] if started else None


# ------------------------------------------------------------------ character level from OCR text

_SKIP_BEFORE = ('요구', '필요', '아이템', '젬', '스킬', '지역', '몬스터', '최소', 'requires', 'item', 'gem', 'area',
                'monster', 'skill', 'req')


def level_from_text(text: str, class_words=()):
    """Character level from OCR text of the character panel / select screen. None if not sure."""
    if not text:
        return None
    found = []
    for m in re.finditer(r'(?:레벨|Level|Lv\.?|LV)\s*[:：]?\s*(\d{1,3})', text, re.I):
        lv = int(m.group(1))
        if not 1 <= lv <= 100:
            continue
        before = text[max(0, m.start() - 8):m.start()].casefold().replace(' ', '')
        if any(w in before for w in _SKIP_BEFORE):
            continue
        after = text[m.end():m.end() + 14]
        score = 2 if any(c and c in after for c in class_words) else 1
        found.append((score, lv))
    if not found:
        return None
    top = max(s for s, _ in found)
    levels = [lv for s, lv in found if s == top]
    return max(set(levels), key=levels.count)


# ------------------------------------------------------------------ which character is on screen
_ASC = None
CLASS_KR = {'Marauder': '머라우더', 'Witch': '위치', 'Ranger': '레인저', 'Duelist': '듀얼리스트', 'Shadow': '쉐도우',
            'Templar': '템플러', 'Warrior': '워리어', 'Sorceress': '소서리스', 'Huntress': '헌트리스',
            'Mercenary': '머서너리', 'Monk': '몽크', 'Druid': '드루이드'}


def ascendancies() -> dict:
    """English ascendancy -> {'kr': game Korean name, 'class': base class} (poe2db kr/us, game text)."""
    global _ASC
    if _ASC is None:
        try:
            _ASC = json.loads((paths.DATA / 'ascendancy_ko.json').read_text(encoding='utf-8'))['ascendancies']
        except (OSError, ValueError, KeyError):
            _ASC = {}
    return _ASC


def asc_kr(name: str) -> str:
    return (ascendancies().get(name or '') or {}).get('kr') or (name or '')


def who_from_text(text: str):
    """{'class': 'Shadow', 'asc': 'Infiltrator' or None} from the words right after "레벨 62" / "Level 62" on the
    character panel or select screen ("레벨 62 인필트레이터"). None when no class/ascendancy word sits there:
    never a guess (home 2026-12-24: an alt's level went onto the Ranger build)."""
    found = _who_found(text)
    if len(found) != 1:                          # nothing, or two different characters on one screen: unsure
        return None
    cls, asc = found.pop()
    return {'class': cls, 'asc': asc}


def who_clash(text: str) -> bool:
    """The text can't say whose level it is, as opposed to simply naming nobody (reviews e8bbcff, 8994562):
    two different characters after "레벨 N" lines, one character with two different levels, or a character whose
    "레벨 N" disagrees with the level the text as a whole reads (unnamed "레벨 40" lines outvoting "레벨 83 X")."""
    pairs = _who_levels(text)
    ids = {hit for _lv, hit in pairs}
    if len(ids) > 1:
        return True
    if not ids:
        return False
    levels = {lv for lv, _hit in pairs}
    return len(levels) > 1 or level_from_text(text) not in levels


def level_fits(text: str, lv) -> bool:
    """The level about to be written is the one printed next to the character's name (when a name is there at
    all): "레벨 40 …레인저" picked by class-word weight must not pass when the named line says 83 (review ea42512)."""
    levels = {lv2 for lv2, _hit in _who_levels(text)}
    return not levels or lv in levels


def _who_found(text: str) -> set:
    return {hit for _lv, hit in _who_levels(text)}


def _who_levels(text: str) -> list:
    """[(level, (class, asc))] for each "레벨 N <name>" in the text (level None when out of 1..100)."""
    if not text:
        return []
    words = []                                   # (squashed word, class, asc)
    for en, v in ascendancies().items():
        words += [(v['kr'].replace(' ', ''), v['class'], en), (en.replace(' ', '').casefold(), v['class'], en)]
    for en, kr in CLASS_KR.items():
        words += [(kr, en, None), (en.casefold(), en, None)]
    words.sort(key=lambda w: -len(w[0]))         # longest first: 위치헌터 before 위치
    found = []
    for m in re.finditer(r'(?:레벨|Level|Lv\.?|LV)\s*[:：]?\s*(\d{1,3})', text, re.I):
        lv = int(m.group(1))
        before = text[max(0, m.start() - 8):m.start()].casefold().replace(' ', '')
        if any(w in before for w in _SKIP_BEFORE):
            continue                              # "요구 레벨 40 …": not the character's level line
        after = re.sub(r'\s+', '', text[m.end():m.end() + 30]).casefold()
        hit = next(((cls, asc) for w, cls, asc in words if w and after.startswith(w)), None)
        if hit is None:
            hit = _near_word(after, words)        # one OCR slip in a long name ("애컬라이트오브차을라")
        if hit is None:
            hit = _jamo_word(after, words)        # long names, letters garbled ("0H걸라이트오브자을라", home 12-27)
        if hit is None and len(after) >= 5:       # the text ends inside a long name (crop edge): one name fits
            cut = {(cls, asc) for w, cls, asc in words if len(w) > len(after) and w.startswith(after)}
            hit = cut.pop() if len(cut) == 1 else None
        if hit:
            found.append((lv if 1 <= lv <= 100 else None, hit))
    return found


def _slips(a: str, b: str) -> int:
    """Edit distance (small strings only)."""
    prev = list(range(len(b) + 1))
    for i, ca in enumerate(a, 1):
        cur = [i]
        for j, cb in enumerate(b, 1):
            cur.append(min(prev[j] + 1, cur[j - 1] + 1, prev[j - 1] + (ca != cb)))
        prev = cur
    return prev[-1]


def _near_word(after: str, words):
    """The class/ascendancy whose name starts `after` with one slip (two for 9+ letters); names of 5+ letters only,
    and only when exactly one character fits (never a guess between two)."""
    best = {}
    for w, cls, asc in words:
        if len(w) < 5:
            continue
        allow = 2 if len(w) >= 9 else 1
        d = min(_slips(after[:len(w) + k], w) for k in (-1, 0, 1) if len(w) + k > 0)
        if d <= allow:
            key = (cls, asc)
            best[key] = min(d, best.get(key, 99))
    if not best:
        return None
    top = min(best.values())
    hits = [k for k, d in best.items() if d == top]
    return hits[0] if len(hits) == 1 else None


_CHO = 'ㄱㄲㄴㄷㄸㄹㅁㅂㅃㅅㅆㅇㅈㅉㅊㅋㅌㅍㅎ'
_JUNG = 'ㅏㅐㅑㅒㅓㅔㅕㅖㅗㅘㅙㅚㅛㅜㅝㅞㅟㅠㅡㅢㅣ'
_JONG = ' ㄱㄲㄳㄴㄵㄶㄷㄹㄺㄻㄼㄽㄾㄿㅀㅁㅂㅄㅅㅆㅇㅈㅊㅋㅌㅍㅎ'
_LOOKS = {'0': 'ㅇ', 'o': 'ㅇ', 'O': 'ㅇ', 'H': 'ㅐ', 'h': 'ㅐ'}     # Windows OCR: "애" -> "0H"


def _jamo(s: str) -> str:
    out = []
    for ch in s:
        c = ord(ch) - 0xAC00
        if 0 <= c < 11172:
            out += [_CHO[c // 588], _JUNG[(c % 588) // 28]] + ([_JONG[c % 28]] if c % 28 else [])
        else:
            out.append(_LOOKS.get(ch, ch))
    return ''.join(out)


def _jamo_word(after: str, words):
    """A long Korean class/ascendancy name (12+ letter parts) read with a few wrong parts (ㅋ/ㄱ, ㅊ/ㅈ, ㅠ/ㅡ):
    at most 15% of its parts differ, and the next-best name is clearly further. None when unsure."""
    a = _jamo(after)
    scored = {}
    for w, cls, asc in words:
        jw = _jamo(w)
        if len(jw) < 12 or not re.search('[가-힣]', w):
            continue
        d = min(_slips(a[:len(jw) + k], jw) for k in (-2, -1, 0, 1, 2))
        key = (cls, asc)
        scored[key] = min(d / len(jw), scored.get(key, 9))
    if not scored:
        return None
    ranked = sorted(scored.items(), key=lambda kv: kv[1])
    best, d1 = ranked[0]
    d2 = ranked[1][1] if len(ranked) > 1 else 9
    return best if d1 <= 0.15 and d2 - d1 >= 0.2 else None


def other_character(who, build) -> bool:
    """True only when the screen surely shows another class/ascendancy than the loaded build."""
    if not who or build is None:
        return False
    cls = (getattr(build, 'class_name', '') or '').strip()
    asc = (getattr(build, 'ascendancy', '') or '').strip()
    if cls and who['class'] and cls.casefold() != who['class'].casefold():
        return True
    return bool(asc and asc != 'None' and who.get('asc') and asc.casefold() != who['asc'].casefold())
