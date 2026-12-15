"""Modifier database for crafting: which mods can roll on a base, their tiers and weights.

Data comes from the official Path of Building 2 source (Data/ModItem.lua, Data/Bases, Data/Essence.lua),
dumped by tools/dump_pob_data.lua. Spawn weights follow the game rule: the first tag in a mod's
weight list that the base has decides the weight (0 = cannot roll).
"""
from __future__ import annotations

import re
from dataclasses import dataclass
from functools import lru_cache

from .. import datastore
from ..textutil import clean, template, NUMBER_RE

SHIELD_KEYS = {'Armour': 'TowerShield', 'Evasion': 'Buckler', 'Armour/Energy Shield': 'CrestShield',
               'Armour/Evasion': 'Targe'}


@dataclass(frozen=True)
class ModDef:
    id: str
    type: str            # 'Prefix' / 'Suffix'
    affix: str
    lines: tuple
    level: int
    group: str
    weights: tuple       # ((tag, weight), ...)
    tags: tuple
    hashes: tuple

    @property
    def side(self):
        return 'prefix' if self.type == 'Prefix' else 'suffix'

    def weight_for(self, base_tags) -> int:
        for tag, w in self.weights:
            if tag in base_tags:
                return int(w)
        return 0

    @property
    def text(self):
        return ' / '.join(self.lines)


@dataclass(frozen=True)
class BaseDef:
    id: str
    name: str
    type: str
    sub_type: str | None
    tags: frozenset
    implicit: str | None
    level: int

    @property
    def essence_key(self):
        if self.type == 'Shield':
            return SHIELD_KEYS.get(self.sub_type or '', 'TowerShield')
        if self.type == 'Staff' and self.sub_type == 'Warstaff':
            return 'Warstaff'
        if self.type == 'Trap':
            return 'TrapTool'
        return self.type


@lru_cache(maxsize=1)
def _data():
    p = datastore.pob_items()
    mods = []
    for m in p['mods']:
        if m['table'] != 'ModItem' or m.get('type') not in ('Prefix', 'Suffix'):
            continue
        mods.append(ModDef(m['id'], m['type'], m.get('affix') or '', tuple(m['lines']), int(m.get('level') or 1),
                           m.get('group') or m['id'], tuple((k, v) for k, v in m['weights']),
                           tuple(m.get('tags') or ()), tuple(m.get('hashes') or ())))
    all_mods = {m['id']: m for m in p['mods']}
    bases = {}
    for b in p['bases']:
        bases[b['name']] = BaseDef(b['id'], b['name'], b['type'], b.get('subType'), frozenset(b['tags']),
                                   b.get('implicit'), int(b.get('level') or 1))
    return {'mods': mods, 'bases': bases, 'all_mods': all_mods, 'essences': p['essences'],
            'affix_ko': p.get('affix_ko', {})}


def base(name: str) -> BaseDef | None:
    return _data()['bases'].get(name)


def mod_by_id(mod_id: str):
    for m in _data()['mods']:
        if m.id == mod_id:
            return m
    raw = _data()['all_mods'].get(mod_id)
    if raw:
        return ModDef(raw['id'], raw.get('type') or '', raw.get('affix') or '', tuple(raw['lines']),
                      int(raw.get('level') or 1), raw.get('group') or raw['id'], (), tuple(raw.get('tags') or ()),
                      tuple(raw.get('hashes') or ()))
    return None


def pool(b: BaseDef) -> list:
    """Every prefix/suffix that can ever roll on this base (any item level)."""
    return [m for m, _ in weighted_pool(b.name)]


@lru_cache(maxsize=256)
def weighted_pool(base_name: str) -> tuple:
    b = base(base_name)
    if not b:
        return ()
    return tuple((m, m.weight_for(b.tags)) for m in _data()['mods'] if m.weight_for(b.tags) > 0)


@lru_cache(maxsize=256)
def tiers(base_name: str) -> dict:
    """(group, side) -> list of ModDef sorted best first (tier 1 = highest level)."""
    b = base(base_name)
    out = {}
    if not b:
        return out
    for m in pool(b):
        out.setdefault((m.group, m.side), []).append(m)
    for k in out:
        out[k].sort(key=lambda m: -m.level)
    return out


def tier_of(base_name: str, m: ModDef) -> int | None:
    lst = tiers(base_name).get((m.group, m.side))
    if not lst:
        return None
    for i, x in enumerate(lst, 1):
        if x.id == m.id:
            return i
    return None


def ko_line(line: str) -> str:
    """Korean display of one English mod line (numbers or ranges kept); English if unknown."""
    key = template(line)
    ko = datastore.en_to_ko_stats().get(key) or datastore.en_to_ko_stats_folded().get(key.casefold())
    if not ko:
        return line
    vals = iter(re.findall(r'[+-]?\(-?[\d.]+-[\d.]+\)|[+-]?[\d.]+', line))
    return re.sub('#', lambda _: next(vals, '#'), ko)


def ko_mod_text(m: ModDef) -> str:
    """Korean display of a mod's line(s) with ranges: '힘 +(5-8)'."""
    return ' / '.join(ko_line(line) for line in m.lines)


def affix_name_ko(m: ModDef) -> str:
    return _data()['affix_ko'].get(m.id, m.affix)


# ---------------------------------------------------------------- matching existing lines to mods

def _value_in(line_template_vals, mod_line):
    """Does a rolled line fit the numeric ranges of a mod line?"""
    ranges = re.findall(r'\((-?[\d.]+)-(-?[\d.]+)\)|(-?\d+(?:\.\d+)?)', mod_line)
    if len(ranges) != len(line_template_vals):
        return False
    for (lo, hi, fixed), v in zip(ranges, line_template_vals):
        if fixed:
            if abs(float(fixed) - abs(v)) > 1e-6 and abs(float(fixed) - v) > 1e-6:
                return False
        else:
            lo, hi = sorted((float(lo), float(hi)))
            if not (lo - 1e-6 <= abs(v) <= hi + 1e-6 or lo - 1e-6 <= v <= hi + 1e-6):
                return False
    return True


def match_line(base_name: str, line: str, side: str | None = None, affix_name: str | None = None):
    """Find the ModDef for one rolled line of an item on this base. Returns (ModDef, exact) or (None, False)."""
    b = base(base_name)
    if not b:
        return None, False
    t = template(line).casefold()
    vals = [float(x) for x in NUMBER_RE.findall(line)]
    candidates = []
    for m in pool(b):
        if side and m.side != side:
            continue
        for ml in m.lines:
            if template(ml).casefold() == t:
                candidates.append((m, ml))
    if affix_name:
        named = [c for c in candidates if clean(c[0].affix).casefold() == clean(affix_name).casefold()]
        if named:
            candidates = named
    fitting = [c for c in candidates if _value_in(vals, c[1])]
    if len(fitting) >= 1:
        # several tiers can overlap at the edges; take the highest level that fits
        fitting.sort(key=lambda c: -c[0].level)
        return fitting[0][0], len({c[0].group for c in fitting}) == 1
    if candidates:
        candidates.sort(key=lambda c: -c[0].level)
        return candidates[0][0], False
    return None, False


def essences_for(b: BaseDef):
    """Essences that can be used on this base: [(essence dict, ModDef)]."""
    key = b.essence_key
    out = []
    for e in _data()['essences']:
        for slot, mod_id in e['mods']:
            if slot == key:
                m = mod_by_id(mod_id)
                if m:
                    out.append((e, m))
    return out
