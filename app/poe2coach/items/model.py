"""Item model and parser for English item text (as the game's Ctrl+C / Ctrl+Alt+C copies it).

Korean copies are first turned into English text by items.korean.translate().
"""
from __future__ import annotations

import re
from dataclasses import dataclass, field

from ..textutil import clean

SEPARATOR = re.compile(r'^-{4,}$')
KIND_MARK = re.compile(r'\s+\((implicit|enchant|rune|fractured|crafted|desecrated)\)$', re.I)
BRACE = re.compile(
    r'^\{\s*(?:(?P<pre>Desecrated|Fractured|Crafted)\s+(?=Prefix|Suffix|Crafted|Fractured))?(?:(?P<pre2>Crafted|Fractured)\s+(?=Prefix|Suffix))?(?P<kind>Prefix|Suffix|Implicit|Unique|Corrupted|Desecrated|Rune|Enchant|Fractured|Crafted)?\s*'
    r'(?:Modifier)?\s*(?:"(?P<name>[^"]*)")?\s*(?:\((?:Tier|Rank):\s*(?P<tier>\d+)\))?(?P<rest>[^}]*)\}$', re.I)
PROPERTY = re.compile(r'^([A-Za-z][A-Za-z \']+):\s*(.*)$')
PROPERTY_NAMES = {
    'Item Class', 'Rarity', 'Item Level', 'Quality', 'Sockets', 'Physical Damage', 'Elemental Damage',
    'Chaos Damage', 'Fire Damage', 'Cold Damage', 'Lightning Damage', 'Critical Hit Chance',
    'Attacks per Second', 'Weapon Range', 'Reload Time', 'Armour', 'Evasion Rating', 'Energy Shield',
    'Block Chance', 'Spirit', 'Charm Slots', 'Level', 'Str', 'Dex', 'Int', 'Requirements', 'Requires',
    'Limited to', 'Radius', 'Stack Size', 'Runic Ward',
}
FLAGS = {'Corrupted', 'Twice Corrupted', 'Mirrored', 'Unidentified', 'Sanctified', 'Unmodifiable', 'Split'}


@dataclass
class Mod:
    text: str
    kind: str = 'explicit'          # explicit / implicit / rune / enchant / fractured / crafted / desecrated
    affix: str | None = None        # 'prefix' / 'suffix' when the advanced copy says so
    affix_name: str | None = None
    tier: int | None = None
    crafted: bool = False           # a crafted line (essence, alloy, Breach); a Breach line is fractured too

    @property
    def label(self):
        if self.affix == 'prefix':
            return '접두'
        if self.affix == 'suffix':
            return '접미'
        return {'implicit': '고정', 'rune': '룬', 'enchant': '인챈트', 'fractured': '분열',
                'crafted': '제작', 'desecrated': '훼손'}.get(self.kind, '옵션')


@dataclass
class Item:
    raw: str
    item_class: str = ''
    rarity: str = ''
    name: str = ''
    base: str = ''
    item_level: int | None = None
    quality: int | None = None
    requirements: dict = field(default_factory=dict)
    properties: dict = field(default_factory=dict)
    mods: list = field(default_factory=list)
    flags: set = field(default_factory=set)
    advanced: bool = False          # copied with Ctrl+Alt+C (affix headers present)
    language: str = 'en'
    unknown_lines: list = field(default_factory=list)   # Korean lines that could not be translated

    @property
    def explicit(self):
        return [m for m in self.mods if m.kind in ('explicit', 'fractured', 'crafted', 'desecrated')]

    @property
    def implicit(self):
        return [m for m in self.mods if m.kind == 'implicit']

    def affix_count(self, which):
        return sum(1 for m in self.mods if m.affix == which)

    @property
    def corrupted(self):
        return bool(self.flags & {'Corrupted', 'Twice Corrupted'})

    @property
    def is_equipment(self):
        return self.rarity in ('Normal', 'Magic', 'Rare', 'Unique') and bool(self.base)


def _requirements(line, item):
    m = re.match(r'^Requires:?\s*(.*)$', line)
    if not m:
        return False
    body = m.group(1)
    lvl = re.search(r'Level\s*(\d+)', body)
    if lvl:
        item.requirements['Level'] = int(lvl.group(1))
    for value, stat in re.findall(r'(\d+)\s*(?:\(\w+\)\s*)?(Str|Dex|Int)\b', body):
        item.requirements[stat] = int(value)
    return True


def parse(text: str, *, language='en') -> Item:
    """Parse an English item copy. Raises ValueError when it is not an item copy."""
    if not isinstance(text, str) or not text.strip():
        raise ValueError('아이템 복사본이 비어 있어요.')
    raw_lines = [clean(l) for l in text.replace('﻿', '').splitlines()]
    lines = [l for l in raw_lines if l]
    item = Item(raw='\n'.join(lines), language=language)
    i = 0
    if lines and lines[0].startswith('Item Class:'):
        item.item_class = lines[0].split(':', 1)[1].strip()
        i = 1
    if i >= len(lines) or not lines[i].startswith('Rarity:'):
        raise ValueError('게임에서 Ctrl+C로 복사한 아이템 전체가 필요해요. (희귀도 줄이 없어요)')
    item.rarity = lines[i].split(':', 1)[1].strip()
    i += 1
    names = []
    while i < len(lines) and not SEPARATOR.match(lines[i]):
        names.append(lines[i])
        i += 1
    if not names:
        raise ValueError('아이템 이름 줄을 찾지 못했어요.')
    if item.rarity in ('Rare', 'Unique') and len(names) >= 2:
        item.name, item.base = names[0], names[1]
    else:
        item.name = item.base = names[-1]
    pending = None          # (kind, affix, name, tier) from the last brace header
    in_requirements = False
    for line in lines[i:]:
        if SEPARATOR.match(line):
            pending = None
            in_requirements = False
            continue
        if line in FLAGS:
            item.flags.add(line)
            continue
        if line == 'Requirements:':
            in_requirements = True
            continue
        if _requirements(line, item):
            continue
        b = BRACE.match(line)
        if b:
            item.advanced = True
            kind = (b.group('kind') or '').lower()
            affix = kind if kind in ('prefix', 'suffix') else None
            mod_kind = {'implicit': 'implicit', 'rune': 'rune', 'enchant': 'enchant', 'fractured': 'fractured',
                        'crafted': 'crafted', 'desecrated': 'desecrated'}.get(kind, 'explicit')
            rest = b.group('rest') or ''
            if 'Fractured' in rest:
                mod_kind = 'fractured'
            if 'Desecrated' in rest or (b.group('pre') or '').lower() == 'desecrated':
                mod_kind = 'desecrated'
            elif (b.group('pre') or '').lower() == 'fractured':
                mod_kind = 'fractured'
            pres = {(b.group('pre') or '').lower(), (b.group('pre2') or '').lower()}
            if 'fractured' in pres and mod_kind != 'desecrated':
                mod_kind = 'fractured'
            crafted = kind == 'crafted' or 'crafted' in pres or 'Crafted' in rest
            if mod_kind == 'explicit' and crafted:
                mod_kind = 'crafted'
            pending = (mod_kind, affix, b.group('name'), int(b.group('tier')) if b.group('tier') else None, crafted)
            continue
        p = PROPERTY.match(line)
        if p and p.group(1).strip() in PROPERTY_NAMES:
            key, value = p.group(1).strip(), p.group(2).strip()
            if in_requirements and key in ('Level', 'Str', 'Dex', 'Int'):
                num = re.match(r'\d+', value)
                if num:
                    item.requirements[key] = int(num.group())
                continue
            if key == 'Item Level':
                item.item_level = int(re.match(r'\d+', value).group()) if re.match(r'\d+', value) else None
            elif key == 'Quality':
                q = re.search(r'\d+', value)
                item.quality = int(q.group()) if q else None
            else:
                item.properties[key] = value
            continue
        in_requirements = False
        text_line = line
        kind = 'explicit'
        m = KIND_MARK.search(text_line)
        crafted = False
        if m:
            kind = m.group(1).lower()
            text_line = text_line[:m.start()]
            crafted = kind == 'crafted'
        affix = name = tier = None
        if pending:
            crafted = crafted or pending[4]
            if kind == 'explicit' or (kind == 'crafted' and pending[0] == 'fractured'):
                kind = pending[0]       # a fractured crafted line (Breach) stays fractured, crafted kept below
            affix, name, tier = pending[1], pending[2], pending[3]
            # a hybrid modifier has several lines under one header: same affix, count once
            if any(x.affix_name == name and x.affix == affix and x.tier == tier and name for x in item.mods):
                affix_dupe = True
            else:
                affix_dupe = False
            mod = Mod(re.sub(r'(?<=\d)\((-?[\d.]+)-(-?[\d.]+)\)', '', text_line), kind,
                      None if affix_dupe else affix, name, tier, crafted)
        else:
            mod = Mod(text_line, kind, crafted=crafted)
        # "(implicit)" lines in a normal copy come before the first separator of mods
        item.mods.append(mod)
    return item


def roll_ranges(line: str):
    """'Adds 1(1-2) to 19(16-22) Lightning' -> [(1,1,2),(19,16,22)] for advanced copies."""
    return [(float(v), float(a), float(b)) for v, a, b in
            re.findall(r'(-?[\d.]+)\((-?[\d.]+)-(-?[\d.]+)\)', line)]
