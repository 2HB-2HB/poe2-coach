"""Korean item copy -> English item copy (offline, data from tools/build_data.py).

The game's Korean client copies item text in Korean. Path of Building only reads English,
so every line is translated through exact templates. Lines that cannot be translated are
kept in `unknown_lines` (shown as 미확인 in the app); the PoB2 comparison refuses to run
while any unknown line remains, so a wrong number is never computed silently.
"""
from __future__ import annotations

import re
from dataclasses import dataclass, field
from decimal import Decimal
from functools import lru_cache

from .. import datastore
from ..textutil import clean

N = r'[+-]?[0-9]{1,7}(?:\.[0-9]{1,4})?'
NUMBER = re.compile(N)
SEPARATOR = re.compile(r'^-{4,}$')
HEAD = re.compile(r'^(?:아이템\s+)?희귀도\s*:\s*(\S+)$')
CLASS_HEAD = re.compile(r'^(?:아이템\s*(?:종류|분류)|Item Class)\s*:\s*(.+)$', re.I)
RARITY = {'일반': 'Normal', '마법': 'Magic', '희귀': 'Rare', '고유': 'Unique', '화폐': 'Currency',
          '젬': 'Gem', '퀘스트': 'Quest'}
LABELS = {
    '레벨': 'Level', '아이템 레벨': 'Item Level', '힘': 'Str', '민첩': 'Dex', '지능': 'Int',
    '퀄리티': 'Quality', '품질': 'Quality', '홈': 'Sockets', '소켓': 'Sockets',
    '물리 피해': 'Physical Damage', '원소 피해': 'Elemental Damage', '카오스 피해': 'Chaos Damage',
    '화염 피해': 'Fire Damage', '냉기 피해': 'Cold Damage', '번개 피해': 'Lightning Damage',
    '치명타 확률': 'Critical Hit Chance', '치명타 명중 확률': 'Critical Hit Chance',
    '초당 공격 횟수': 'Attacks per Second', '무기 범위': 'Weapon Range', '재장전 시간': 'Reload Time',
    '방어도': 'Armour', '회피': 'Evasion Rating', '회피 등급': 'Evasion Rating', '회피율': 'Evasion Rating',
    '에너지 보호막': 'Energy Shield', '막기 확률': 'Block Chance', '정신력': 'Spirit', '호신부 슬롯': 'Charm Slots',
    '중첩 개수': 'Stack Size',
}
MARKS = {'고정': 'implicit', '고정 속성': 'implicit', '인챈트': 'enchant', '룬': 'rune', '분열': 'fractured',
         '분열됨': 'fractured', '제작': 'crafted', '제작됨': 'crafted', '훼손': 'desecrated', '훼손됨': 'desecrated', '훼손된': 'desecrated',
         '모독': 'desecrated', '모독됨': 'desecrated', '모독된': 'desecrated',
         '타락 고정': 'implicit', 'implicit': 'implicit', 'rune': 'rune', 'enchant': 'enchant'}
FLAGS = {'타락': 'Corrupted', '타락됨': 'Corrupted', '복제': 'Mirrored', '복제됨': 'Mirrored',
         '신성화': 'Sanctified', '신성화됨': 'Sanctified', '이중 타락': 'Twice Corrupted',
         '미확인': 'Unidentified', '미확인 상태': 'Unidentified', '감정되지 않음': 'Unidentified',
         '수정 불가': 'Unmodifiable'}
IGNORED = re.compile(r'^(활 장착 시에만 장착할 수 있습니다\.?|.*우클릭.*|.*클릭하여.*|.*장착 시 사용.*|.*소켓에 장착.*)$')
AFFIX = re.compile(
    r'^\{\s*(?:(?P<plain>고정|타락 고정|룬|인챈트|분열|제작|훼손|훼손된|모독|모독된|고유) 속성 부여'
    r'|(?P<des>(?:훼손|모독)(?:된|됨)?\s*)?(?P<side>접두(?:어|사)|접미(?:어|사)) 속성 부여(?:\s*"(?P<name>[^"{}]*)")?(?:\s*\((?:등급|티어): (?P<tier>\d+)\))?)'
    r'(?P<rest>[^{}]*)\}$')
ROLL = re.compile(r'(?P<value>' + N + r')\((?P<low>' + N + r')\s*[-~]\s*(?P<high>' + N + r')\)')
# hand-checked extras (the 0.4.6 catalog had these)
EXTRA_RULES = {
    '물리 피해 #% 증가': '#% increased Physical Damage', '물리 피해 #% 감소': '#% reduced Physical Damage',
    '최대 생명력 #': '# to maximum Life', '최대 마나 #': '# to maximum Mana',
    '힘 #': '# to Strength', '지능 #': '# to Intelligence', '민첩 #': '# to Dexterity',
    '처치한 적 하나당 생명력 # 획득': 'Gain # Life per Enemy Killed',
}


class KoreanItemError(ValueError):
    pass


@dataclass
class Translation:
    english: str
    language: str
    translated: int = 0
    unknown_lines: list = field(default_factory=list)
    notes: list = field(default_factory=list)
    # every line of a Korean copy as the player sees it: (Korean line, kind, in_calc) with kind 'base' (armour,
    # damage...), 'implicit' / 'rune' / 'enchant' / 'crafted' / 'fractured' / 'desecrated' / '' (other mods);
    # in_calc False = no English for it, so PoB never sees it (2.7.2: shown anyway, nothing dropped silently)
    shown: list = field(default_factory=list)


def is_korean(text: str) -> bool:
    return isinstance(text, str) and any(HEAD.fullmatch(clean(l)) for l in text.splitlines()[:6])


@lru_cache(maxsize=1)
def tables():
    names = datastore.ko_names()
    stats = {}
    for src, dest in {**datastore.tablet_stats(), **datastore.ko_stats(), **EXTRA_RULES}.items():
        stats[clean(src).replace('+#', '#')] = dest
    # unique-only lines (poe2db us/kr pairs, English -> Korean): used the other way round when nothing else knows
    # the Korean line, e.g. "자수정의 유산" (Mage's Blood) was dropped from registered gear before 2.7.2
    seen, clash = {}, set()
    for en, ko in (datastore.load('unique_lines_ko.json') or {}).items():
        if not isinstance(ko, str) or not isinstance(en, str) or re.search(r'[가-힣]', en) or not re.search(r'[가-힣]', ko):
            continue
        key = clean(re.sub(r'#\d', '#', ko)).replace('+#', '#')
        if key in seen and seen[key] != en:
            clash.add(key)
        seen[key] = en
    for key, en in seen.items():
        if key not in clash and en.count('#') == key.count('#'):
            stats.setdefault(key, en)
    affix = {}
    pob = datastore.pob_items()
    en_affix = {m['id']: m.get('affix') for m in pob['mods']}
    for mod_id, ko in pob.get('affix_ko', {}).items():
        en = en_affix.get(mod_id)
        if en:
            affix.setdefault(ko, set()).add(en)
    bases = dict(names['bases'])
    for en, ko in datastore.poe2db_bases().items():           # 1.0 bases the translation data lacks
        bases.setdefault(ko, en)
    return {'stats': stats, 'bases': bases, 'classes': names['classes'],
            'uniques': names['uniques'], 'gems': datastore.gem_aliases(),
            'affix': {k: next(iter(v)) for k, v in affix.items() if len(v) == 1}}


@lru_cache(maxsize=2)
def _literal_templates(keys):
    """Templates that contain fixed numbers, e.g. '민첩 10당 번개 피해 #~# 추가'."""
    entries = {}
    for key in keys:
        if '#' in key and NUMBER.search(key):
            parts = key.split('#')
            pattern = re.compile(''.join(re.escape(x) + (f'({N})' if i < len(parts) - 1 else '')
                                         for i, x in enumerate(parts)))
            entries.setdefault(NUMBER.sub('#', key), []).append((key, pattern))
    return entries


def _named(raw, table):
    return table.get(raw) or (raw if raw in table.values() else None)


def translate_stat(line: str, table=None):
    """One Korean modifier line -> English line, or None."""
    table = table or tables()['stats']
    mark = ''
    m = re.search(r'\s+\(([^()]+)\)$', line)
    if m and MARKS.get(m.group(1).casefold()):
        mark = ' (' + MARKS[m.group(1).casefold()] + ')'
        line = line[:m.start()]
    line = re.sub(r'(?<=\d)\s*[~-]\s*(?=\d)', '~', line)
    if '#' not in line and line in table:
        return table[line] + mark
    values = NUMBER.findall(line)
    if not values:
        return None
    key = NUMBER.sub('#', line)
    text = table.get(key)
    if not text and re.search(r'#\s+초', key):        # "+0.1 초" / NBSP: the game writes "+0.1초" (poe2db 12/30)
        key = re.sub(r'#\s+초', '#초', key)
        text = table.get(key)
    if text and re.search(r'(?<!additional) seconds to ', text) and len(values) == 1 and not values[0].startswith(('+', '-')):
        return None                                   # "Spells have # seconds to Total Cast Time": PoB2 needs the sign
    fixed = [(src, table[src], mm.groups()) for src, pattern in _literal_templates(tuple(table)).get(key, [])
             if (mm := pattern.fullmatch(line)) and table[src]]
    if fixed:
        if text or len(fixed) != 1:
            return None
        key, text, values = fixed[0]
        values = list(values)
    if not text or text.count('#') != len(values) or len(values) > 3:
        return None
    if len(values) == 2 and '#~#' in key and '# to #' in text:
        if values[0].startswith(('-', '+')) or values[1].startswith(('-', '+')):
            return None
        if Decimal(values[0]) > Decimal(values[1]):
            return None
    if len(values) == 1:
        v = values[0]
        if v.startswith('-') and re.search(r'증가|감소', key):
            return None
        if text.startswith(('# to ', '#% to ')) and not v.startswith(('+', '-')):
            values = ['+' + v]
    it = iter(values)
    return re.sub('#', lambda _: next(it), text) + mark


def _rolled(line):
    """Advanced copy '19(16-22)' -> '19' (checks the value is inside the shown range)."""
    def actual(match):
        value, low, high = (Decimal(match[k]) for k in ('value', 'low', 'high'))
        if low > high:
            low, high = high, low
        if not low <= value <= high:
            raise KoreanItemError('고급 옵션의 실제 수치가 표시 범위와 맞지 않아요.')
        return match['value']
    return ROLL.sub(actual, line)


def _requirements(body):
    parts = []
    for text in re.split(r'[,，]', body.removesuffix(' 필요')):
        text = text.strip()
        if not text:
            continue
        m = re.fullmatch(r'(레벨|힘|민첩|지능)\s*:?\s*([0-9]{1,4})', text) or \
            re.fullmatch(r'([0-9]{1,4})\s*(레벨|힘|민첩|지능)', text)
        if not m:
            return None
        a, b = m.groups()
        label, value = (a, b) if not a.isdigit() else (b, a)
        parts.append((LABELS[label], value))
    return parts


def _metadata(line):
    label, colon, tail = line.partition(':')
    if not colon:
        return None
    label, tail = label.strip(), tail.strip()
    if label in ('요구 사항', '요구사항', '요구 조건', '요구조건'):
        req = _requirements(tail) if tail else []
        if req is None:
            return None
        return ['Requirements:'] + [f'{k}: {v}' for k, v in req]
    name = LABELS.get(label)
    if name is None:
        return None
    tail = re.sub(r'\s*\((?:증가|증폭|증가함|augmented)\)$', ' (augmented)', tail)
    tail = re.sub(r'(?<=\d)\s*~\s*(?=\d)', '-', tail)
    return [f'{name}: {tail}']


def translate(text: str) -> Translation:
    if not is_korean(text):
        return Translation(text, 'en')
    if len(text) > 40_000:
        raise KoreanItemError('아이템 복사본이 너무 길어요. 아이템 하나만 복사하세요.')
    t = tables()
    raw = [clean(s) for s in text.replace('﻿', '').splitlines() if clean(s)]
    header = [(i, HEAD.fullmatch(x)) for i, x in enumerate(raw) if HEAD.fullmatch(x)]
    if len(header) != 1:
        raise KoreanItemError('아이템 한 개만 복사하세요. (희귀도 줄이 여러 개예요)')
    idx, m = header[0]
    rarity = RARITY.get(m.group(1))
    if not rarity:
        raise KoreanItemError('지원하지 않는 희귀도예요: ' + m.group(1))
    out = []
    notes = []
    unknown = []
    if idx:
        cm = CLASS_HEAD.fullmatch(raw[0])
        if idx != 1 or not cm:
            raise KoreanItemError('아이템 종류 줄을 확인하세요.')
        cls = _named(cm.group(1), t['classes'])
        if cls:
            out.append('Item Class: ' + cls)
        else:
            notes.append('아이템 종류 미등록: ' + cm.group(1))
    out.append('Rarity: ' + rarity)
    boundary = next((i for i in range(idx + 1, len(raw)) if SEPARATOR.fullmatch(raw[i])), len(raw))
    names = raw[idx + 1:boundary]
    if not names:
        raise KoreanItemError('아이템 이름이 없어요. 아이템 전체를 복사하세요.')
    base = _named(names[-1], t['bases'])
    if rarity == 'Magic' and not base:
        hits = {(k, v) for k, v in t['bases'].items() if re.search(r'(?<!\S)' + re.escape(k) + r'(?!\S)', names[0])}
        hits = {h for h in hits if not any(h != o and h[0] in o[0] for o in hits)}
        if len(hits) == 1:
            base = next(iter(hits))[1]
    if rarity in ('Currency', 'Gem'):
        en = _named(names[0], t['gems']) or _named(names[0], t['bases'])
        clash = datastore.gem_name_clashes().get(names[0]) if not en else None
        if clash:                          # two gems share this Korean name: only the grade line can tell them
            en = datastore.gem_by_grade(names[0], '\n'.join(raw))
            if not en:
                notes.append(f'이름 확인 필요: {names[0]} ({" / ".join(clash)})')
        out.append(en or names[0])
        if not en and not clash:
            notes.append('이름 미등록: ' + names[0])
        base = en or names[0]
    elif not base:
        raise KoreanItemError('미등록 장비 베이스: ' + names[-1][:80])
    elif rarity == 'Rare':
        out.append(names[0] if len(names) > 1 else 'Coach Candidate')   # the rare's own (random) name, shown as is
        out.append(base)
    elif rarity == 'Unique':
        unique = _named(names[0], t['uniques'])
        out.append(unique or 'Unknown Unique')
        if not unique:
            notes.append('고유 아이템 이름 미등록: ' + names[0])
        out.append(base)
    else:
        out.append(base)
    translated = 0
    shown = []
    affix_kind = None
    req_pending = False
    section = 0
    sections = {}                                   # section number -> [all its lines, its unknown lines]
    for line in raw[boundary:]:
        if SEPARATOR.fullmatch(line):
            section += 1
            affix_kind = None
            req_pending = False
            out.append('--------')
            continue
        am = AFFIX.fullmatch(line)
        if am:
            if am.group('side'):
                side = 'Prefix' if am.group('side').startswith('접두') else 'Suffix'
                name = am.group('name') or ''
                en_name = t['affix'].get(clean(name), name)
                tier = am.group('tier')
                rest = am.group('rest') or ''
                extra = ' — Fractured' if '분열' in rest else ''
                if am.group('des') or '훼손' in rest or '모독' in rest:
                    extra += ' — Desecrated'
                out.append(f'{{ {side} Modifier "{en_name}"' + (f' (Tier: {tier})' if tier else '') + extra + ' }')
                affix_kind = 'explicit'
            else:
                kind = MARKS.get(am.group('plain'), 'explicit')
                label = {'implicit': 'Implicit', 'rune': 'Rune', 'enchant': 'Enchant', 'fractured': 'Fractured',
                         'crafted': 'Crafted', 'desecrated': 'Desecrated'}.get(kind, 'Unique')
                out.append(f'{{ {label} Modifier }}')
                affix_kind = kind
            req_pending = False
            continue
        meta = _metadata(line)
        if meta is not None:
            if meta[0] == 'Requirements:':
                req_pending = True
            elif meta[0].split(':')[0] in SHOWN_BASE:
                shown.append((line, 'base', True))
            out.extend(meta)
            continue
        if req_pending:
            req = _requirements(line)
            if req is not None:
                out.extend(f'{k}: {v}' for k, v in req)
                continue
            req_pending = False
        if line in FLAGS:
            out.append(FLAGS[line])
            continue
        if IGNORED.fullmatch(line):
            continue
        sec = sections.setdefault(section, [0, []])
        sec[0] += 1
        mk = re.search(r'\s+\(([^()]+)\)$', line)
        kind = MARKS.get(mk.group(1).casefold(), '') if mk else ''
        kind = kind or (affix_kind if affix_kind not in (None, 'explicit') else '')
        try:
            source = _rolled(line) if affix_kind else line
        except KoreanItemError:
            unknown.append(line)
            sec[1].append(line)
            shown.append((line, kind, False))
            continue
        stat = translate_stat(source, t['stats'])
        shown.append((line, kind, stat is not None))
        if stat is not None:
            if affix_kind in ('implicit', 'rune', 'enchant') and not stat.endswith(')'):
                stat += f' ({affix_kind})'
            out.append(stat)
            translated += 1
        else:
            unknown.append(line)
            sec[1].append(line)
            out.append('# 미확인: ' + line)
    kept = _not_description(rarity, sections, unknown, section)
    flavour = set(unknown) - set(kept)                  # a unique's story text / a currency's how-to: not a mod
    shown = [x for x in shown if not (not x[2] and x[0] in flavour)]
    unknown = kept
    if not unknown:
        out = [ln for ln in out if not ln.startswith('# 미확인:')]
    return Translation('\n'.join(out), 'ko', translated, unknown, notes, shown)


SHOWN_BASE = ('Quality', 'Armour', 'Evasion Rating', 'Evasion', 'Energy Shield', 'Ward', 'Block chance',
              'Chance to Block', 'Block Chance', 'Spirit', 'Physical Damage', 'Elemental Damage', 'Fire Damage', 'Cold Damage',
              'Lightning Damage', 'Chaos Damage', 'Critical Hit Chance', 'Attacks per Second', 'Reload Time',
              'Charm Slots', 'Limited to', 'Radius')


def _not_description(rarity, sections, unknown, last):
    """Unread lines that are only description, not mods (home test 1.0.52): a currency's how-to-use text and a
    unique's flavour text (its last block, none of it a stat) must not make the coach say "판단 보류"."""
    if rarity in ('Currency', 'Gem'):
        return []
    if rarity == 'Unique' and last in sections:
        total, bad = sections[last]
        if bad and len(bad) == total:
            return [ln for ln in unknown if ln not in bad]
    return unknown


def strip_unknown(english: str) -> str:
    """Remove '# 미확인:' placeholder lines (used when the user chooses to ignore them)."""
    return '\n'.join(l for l in english.splitlines() if not l.startswith('# 미확인:'))
