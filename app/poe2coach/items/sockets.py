"""Sockets of an item and what sits in them, for the item pictures (user 2026-12-22: "보석이 박힌게 보였으면해").

A copied item says how many sockets it has ("홈: S S" / "Sockets: S S") and lists what the socketed runes give,
marked "(rune)", but not the runes' names. The name is found from the line: data/runes.json (Path of Building 2's
ModRunes, game data) lists each rune / soul core's line per item kind. Two of the same rune show as one line with
the value doubled, so the line is also tried with its numbers halved (thirds ...). A line no rune explains is a
socket shown filled but unnamed (never guessed).
"""
from __future__ import annotations

import json
import re
from functools import lru_cache
from pathlib import Path

DATA = Path(__file__).resolve().parents[1] / 'data' / 'runes.json'
NUM = re.compile(r'\d+(?:\.\d+)?')

# item class (copied text, English after translation) -> rune data groups, most specific first
GROUPS = {
    'Body Armours': ('body armour', 'armour'), 'Helmets': ('helmet', 'armour'), 'Gloves': ('gloves', 'armour'),
    'Boots': ('boots', 'armour'), 'Shields': ('tower shield', 'crest shield', 'targe', 'buckler', 'armour'),
    'Bucklers': ('buckler', 'armour'), 'Foci': ('focus', 'caster'),
    'Bows': ('bow', 'weapon'), 'Crossbows': ('crossbow', 'weapon'), 'Quarterstaves': ('quarterstaff', 'weapon'),
    'Spears': ('spear', 'weapon'), 'Daggers': ('dagger', 'weapon'), 'Talismans': ('talisman', 'weapon'),
    'One Hand Maces': ('one hand mace', 'weapon'), 'Two Hand Maces': ('two hand mace', 'weapon'),
    'One Hand Swords': ('one hand sword', 'sword', 'weapon'), 'Two Hand Swords': ('two hand sword', 'sword', 'weapon'),
    'Wands': ('wand', 'caster'), 'Staves': ('staff', 'caster'), 'Sceptres': ('sceptre', 'caster'),
}


@lru_cache(maxsize=1)
def runes() -> dict:
    try:
        return json.loads(DATA.read_text(encoding='utf-8'))
    except (OSError, ValueError):
        return {}


def _norm(s: str) -> str:
    return re.sub(r'\s+', ' ', (s or '').strip()).casefold()


@lru_cache(maxsize=64)
def _index(groups: tuple) -> dict:
    """line (casefolded) -> rune name for these groups; Rune before Soul Core, earlier group first."""
    out = {}
    order = sorted(runes().items(), key=lambda kv: kv[1].get('type') != 'Rune')
    for g in groups:
        for name, d in order:
            for line in (d.get('lines') or {}).get(g, []):
                out.setdefault(_norm(line), name)
    return out


def _scaled(line: str, k: int):
    bad = False

    def div(m):
        nonlocal bad
        v = float(m.group(0)) / k
        if abs(v - round(v)) > 1e-6:
            bad = True
        return str(int(round(v)))
    out = NUM.sub(div, line)
    return None if bad else out


def socket_count(item) -> int:
    s = str((getattr(item, 'properties', None) or {}).get('Sockets') or '')
    return len(s.split())


def socketed(item) -> list:
    """One entry per socket, left to right: a rune / soul core name, '' for filled but unknown, None for empty."""
    n = socket_count(item)
    lines = [m.text for m in getattr(item, 'mods', []) if getattr(m, 'kind', '') == 'rune']
    groups = GROUPS.get(getattr(item, 'item_class', '') or '', ('armour', 'weapon', 'caster'))
    idx = _index(tuple(groups))
    got = []
    for line in lines:
        name = idx.get(_norm(line))
        count = 1
        if not name:
            for k in range(2, max(2, n) + 1):
                s = _scaled(line, k)
                if s and idx.get(_norm(s)):
                    name, count = idx[_norm(s)], k
                    break
        got += [name or ''] * count
    n = n or len(got)
    return (got + [None] * n)[:n]
