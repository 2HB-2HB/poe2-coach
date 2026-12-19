"""Weapon damage per second shown on the item card, like the game's weapon tooltip.

A real game copy carries the final numbers (Physical Damage, Elemental Damage, Attacks per Second): those are used
as they are. A practice item has none, so the numbers are worked out from the PoB2 base damage
(data/weapon_bases.json, tools/weapon_bases.py) plus the weapon's own local mods (flat added damage, increased
physical damage, quality, increased attack speed). Those are marked as calculated.
"""
import math
import re
from dataclasses import dataclass

from .. import datastore

PAIR = re.compile(r'(\d+(?:\.\d+)?)\s*-\s*(\d+(?:\.\d+)?)')
ADDS = re.compile(r'^Adds (\d+(?:\.\d+)?) to (\d+(?:\.\d+)?) (Physical|Fire|Cold|Lightning|Chaos) Damage$')
INC_PHYS = re.compile(r'^(\d+(?:\.\d+)?)% increased Physical Damage$')
INC_SPEED = re.compile(r'^(\d+(?:\.\d+)?)% increased Attack Speed$')
ADD_CRIT = re.compile(r'^\+(\d+(?:\.\d+)?)% to Critical Hit Chance$')


@dataclass
class WeaponDps:
    phys: float
    ele: float
    chaos: float
    aps: float
    from_game: bool                  # True = numbers from the copied tooltip, False = worked out here
    hits: tuple = ()                 # (Korean kind, low, high) per damage type, like the tooltip's top lines
    crit: float | None = None        # critical hit chance %

    @property
    def total(self):
        return self.phys + self.ele + self.chaos


def _bases():
    try:
        return datastore.load('weapon_bases.json')
    except Exception:                                   # noqa: BLE001
        return {}


def _avg(text):
    pairs = PAIR.findall(text or '')
    return sum((float(a) + float(b)) / 2 for a, b in pairs)


def _num(text):
    m = re.search(r'\d+(?:\.\d+)?', text or '')
    return float(m.group()) if m else None


def from_game(item):
    p = item.properties or {}
    aps = _num(p.get('Attacks per Second'))
    if not aps or not any(k in p for k in ('Physical Damage', 'Elemental Damage', 'Fire Damage', 'Cold Damage',
                                           'Lightning Damage', 'Chaos Damage')):
        return None
    ele = sum(_avg(p.get(k)) for k in ('Elemental Damage', 'Fire Damage', 'Cold Damage', 'Lightning Damage'))
    hits = []
    for key, ko in (('Physical Damage', '물리'), ('Elemental Damage', '원소'), ('Fire Damage', '화염'),
                    ('Cold Damage', '냉기'), ('Lightning Damage', '번개'), ('Chaos Damage', '카오스')):
        for a, b in PAIR.findall(p.get(key) or ''):
            hits.append((ko, float(a), float(b)))
    return WeaponDps(_avg(p.get('Physical Damage')) * aps, ele * aps, _avg(p.get('Chaos Damage')) * aps, aps, True,
                     tuple(hits), _num(p.get('Critical Hit Chance')))


def calculate(item):
    """Worked out from the base + local mods; None for a non-weapon or an unknown base."""
    base = _bases().get(item.base or '')
    if not base:
        return None
    pmin, pmax, crit0, aps0 = base
    add = {'Physical': [0.0, 0.0], 'Fire': [0.0, 0.0], 'Cold': [0.0, 0.0], 'Lightning': [0.0, 0.0],
           'Chaos': [0.0, 0.0]}
    quality = float(item.quality or 0)                  # weapon quality: its own multiplier (PoB2 Item.lua)
    inc_phys = 0.0
    inc_speed = 0.0
    add_crit = 0.0
    for m in item.mods:
        if m.kind == 'enchant':
            continue
        for line in (m.text or '').split('\n'):
            line = line.strip()
            a = ADDS.match(line)
            if a:
                add[a.group(3)][0] += float(a.group(1))
                add[a.group(3)][1] += float(a.group(2))
                continue
            a = INC_PHYS.match(line)
            if a:
                inc_phys += float(a.group(1))
                continue
            a = INC_SPEED.match(line)
            if a:
                inc_speed += float(a.group(1))
                continue
            a = ADD_CRIT.match(line)
            if a:
                add_crit += float(a.group(1))
    # PoB2: round(base_plus_flat * (1 + inc/100) * (1 + quality/100)), each end, Lua-style rounding
    mult = (1 + inc_phys / 100) * (1 + quality / 100)
    lo, hi = _lua_round((pmin + add['Physical'][0]) * mult), _lua_round((pmax + add['Physical'][1]) * mult)
    aps = round(aps0 * (1 + inc_speed / 100), 2)
    ele = sum(sum(add[k]) / 2 for k in ('Fire', 'Cold', 'Lightning'))
    hits = [('물리', lo, hi)] if hi else []
    for k, ko in (('Fire', '화염'), ('Cold', '냉기'), ('Lightning', '번개'), ('Chaos', '카오스')):
        if add[k][1]:
            hits.append((ko, add[k][0], add[k][1]))
    return WeaponDps((lo + hi) / 2 * aps, ele * aps, sum(add['Chaos']) / 2 * aps, aps, False, tuple(hits),
                     crit0 + add_crit)


def _lua_round(x):
    return int(math.floor(x + 0.5))


def weapon_dps(item):
    """Game numbers when the copy has them, else worked out; None for anything that is not a weapon."""
    if item is None:
        return None
    return from_game(item) or calculate(item)


def line(d):
    """One Korean line for the card: 'DPS 123.4 (물리 100.0 · 원소 23.4) · 초당 공격 1.10'."""
    bits = [f'물리 {d.phys:.1f}']
    if d.ele:
        bits.append(f'원소 {d.ele:.1f}')
    if d.chaos:
        bits.append(f'카오스 {d.chaos:.1f}')
    return f'DPS {d.total:.1f}  (' + ' · '.join(bits) + f')  · 초당 공격 {d.aps:.2f}' + ('' if d.from_game else '  · 계산값')
