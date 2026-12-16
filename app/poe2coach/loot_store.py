"""획득 기록 + 맵 기록 (all local, user_dir/loot.json).

Loot: every item checked with the copy key (F7) is noted with the price found then (or none).
Maps: the player presses "맵 시작" / "맵 끝" (button or optional hotkey); loot noted in between belongs to that map.
Profit per hour = Σ(loot − cost, jackpots excluded) ÷ Σ minutes × 60 (endgame research run-log rule).
"""
from __future__ import annotations

import json
import time

from . import paths

MAX_LOOT = 2000


def _file():
    return paths.user_dir() / 'loot.json'


def load() -> dict:
    try:
        d = json.loads(_file().read_text(encoding='utf-8'))
    except (OSError, ValueError):
        d = {}
    d.setdefault('loot', [])
    d.setdefault('maps', [])
    return d


def _save(d):
    p = _file()
    tmp = p.with_suffix('.tmp')
    tmp.write_text(json.dumps(d, ensure_ascii=False, indent=0), encoding='utf-8')
    tmp.replace(p)


def current_map(d=None):
    d = d or load()
    return d['maps'][-1] if d['maps'] and not d['maps'][-1].get('end') else None


def add_loot(name, kind, value=None, unit='', source='', now=None) -> dict:
    d = load()
    e = {'t': now or time.time(), 'name': name, 'kind': kind, 'value': value, 'unit': unit, 'source': source}
    m = current_map(d)
    if m:
        e['map'] = m['id']
    d['loot'].append(e)
    d['loot'] = d['loot'][-MAX_LOOT:]
    _save(d)
    return e


def start_map(tier=0, cost=0.0, strategy='', now=None) -> dict:
    d = load()
    m = current_map(d)
    if m:                                   # forgot to end the last one: close it now
        m['end'] = now or time.time()
    m = {'id': int((now or time.time()) * 1000), 'start': now or time.time(), 'end': None, 'tier': int(tier or 0),
         'cost': float(cost or 0), 'strategy': strategy, 'failed': False, 'back': 0, 'jackpot': False}
    d['maps'].append(m)
    _save(d)
    return m


def end_map(failed=False, back=0, jackpot=False, now=None):
    d = load()
    m = current_map(d)
    if not m:
        return None
    m.update(end=now or time.time(), failed=bool(failed), back=int(back or 0), jackpot=bool(jackpot))
    _save(d)
    return m


def map_value(d, m) -> float:
    return sum(e['value'] or 0 for e in d['loot'] if e.get('map') == m['id'] and isinstance(e.get('value'), (int, float)))


def summary(last=10) -> dict:
    """Last `last` finished maps: count, minutes, profit/hour (same unit as the prices), waystones back, by tier."""
    d = load()
    done = [m for m in d['maps'] if m.get('end')][-last:]
    if not done:
        return {'maps': 0}
    mins = sum((m['end'] - m['start']) / 60 for m in done if not m.get('jackpot'))
    profit = sum(map_value(d, m) - m.get('cost', 0) for m in done if not m.get('jackpot'))
    tiers = {}
    for m in done:
        t = tiers.setdefault(m.get('tier', 0), {'n': 0, 'failed': 0})
        t['n'] += 1
        t['failed'] += 1 if m.get('failed') else 0
    unpriced = sum(1 for e in d['loot'] if e.get('map') in {m['id'] for m in done} and e.get('value') is None)
    return {'maps': len(done), 'minutes': mins, 'profit': profit,
            'per_hour': (profit / mins * 60) if mins > 0 else None,
            'back': sum(m.get('back', 0) for m in done), 'tiers': tiers, 'unpriced': unpriced}
