"""Which support gems can support a skill, the way PoB2 decides it (calcLib.canGrantedEffectSupportActiveSkill).

Data: data/gem_fit.json from tools/gem_fit_data.py (PoB2 skill files): skill types of every skill, and for every
support its require / exclude type expressions (postfix with AND / OR / NOT) and the types it adds.
"""
from __future__ import annotations

from functools import lru_cache

from .. import datastore

MAX_SUPPORTS = 5          # POE2: a skill gem gets up to 5 support sockets (Jeweller's Orbs add them)


@lru_cache(maxsize=1)
def _fit():
    try:
        return datastore.load('gem_fit.json')['skills']
    except (OSError, KeyError, ValueError):
        return {}


@lru_cache(maxsize=1)
def _gems():
    return [g for g in datastore.pob_items()['gems'] if g.get('gameId')]


@lru_cache(maxsize=1)
def _by_game_id():
    out = {}
    for g in _gems():
        out.setdefault(g['gameId'], g)
    return out


def gem_data(gem_id: str = '', name: str = ''):
    """pob_items entry of a gem in a build (by gemId, else by name)."""
    g = _by_game_id().get(gem_id or '')
    if g:
        return g
    for g in _gems():
        if g['name'] == name:
            return g
    return None


def effect_id(gem: dict | None) -> str:
    return (gem or {}).get('grantedEffectId') or ''


def colour(gem: dict | None) -> str:
    """'str' / 'dex' / 'int' / '' from the gem's attribute split (red / green / blue in game)."""
    if not gem:
        return ''
    vals = {k: int(gem.get(k) or 0) for k in ('str', 'dex', 'int')}
    best = max(vals, key=vals.get)
    return best if vals[best] > 0 else ''


def _match(expr, types, minion=None) -> bool:
    stack = []
    for t in expr:
        if t == 'OR':
            other = stack.pop() if stack else False
            if stack:
                stack[-1] = stack[-1] or other
            else:
                stack.append(other)
        elif t == 'AND':
            other = stack.pop() if stack else False
            if stack:
                stack[-1] = stack[-1] and other
            else:
                stack.append(False)
        elif t == 'NOT':
            if stack:
                stack[-1] = not stack[-1]
        else:
            stack.append(t in types or bool(minion and t in minion))
    return any(stack)


def skill_types(active_effect: str, support_effects=()) -> set:
    fit = _fit()
    types = set(fit.get(active_effect, {}).get('types') or ())
    for s in support_effects:                       # other supports can add types (e.g. make it a trap)
        types |= set(fit.get(s, {}).get('add') or ())
    return types


def can_support(support_effect: str, active_effect: str, other_supports=()) -> bool | None:
    """True/False like PoB2; None when either effect is unknown (no data: don't hide the gem)."""
    fit = _fit()
    sup, act = fit.get(support_effect), fit.get(active_effect)
    if not sup or not act or not sup.get('support'):
        return None
    if act.get('no_support'):
        return False
    types = skill_types(active_effect, [s for s in other_supports if s != support_effect])
    minion = None if sup.get('ignore_minion') else set(act.get('minion') or ())
    if sup.get('exclude') and _match(sup['exclude'], types):
        return False
    return not sup.get('require') or _match(sup['require'], types, minion)


def supports_for(active_effect: str, other_supports=()) -> list:
    """Support gems (pob_items entries, one per name) that fit the skill, by name."""
    out, seen = [], set()
    for g in _gems():
        if not g.get('support') or g['name'] in seen:
            continue
        ok = can_support(effect_id(g), active_effect, other_supports)
        if ok is False:
            continue
        seen.add(g['name'])
        out.append(g)
    return out


def families(effect: str) -> list:
    return list((_fit().get(effect) or {}).get('family') or ())


def is_lineage(effect: str) -> bool:
    return bool((_fit().get(effect) or {}).get('lineage'))


def same_skill_clash(support_effect: str, other_supports=()) -> str | None:
    """Why this support can't share a skill with the others (None = no clash known), PoB2 addBestSupport rules:
    the same gem twice, or two gems of one family ("Rapid Attacks I" + "Rapid Attacks II"). Different skills may
    use the same support (1.0: no character-wide limit)."""
    mine = set(families(support_effect))
    for o in other_supports:
        if not o:
            continue
        if o == support_effect:
            return 'same'
        if mine & set(families(o)):
            return 'family'
        e, oe = _fit().get(support_effect) or {}, _fit().get(o) or {}
        if e.get('plus_of') == o or oe.get('plus_of') == support_effect:
            return 'family'
    return None
