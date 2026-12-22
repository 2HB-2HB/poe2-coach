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


_PRESS = object()


def map_at_press():
    """Id of the map running when the key was pressed (None = no map). Give it to add_loot so a price that
    comes back after the next map started still belongs to the map it was found in (review 2026-12-17)."""
    m = current_map()
    return m['id'] if m else None


def add_loot(name, kind, value=None, unit='', source='', now=None, league='', map_id=_PRESS) -> dict:
    """league = the league the price was asked for at the key press (a late answer keeps its own league).
    map_id = map_at_press() taken at the key press; left out = the map running now."""
    d = load()
    e = {'t': now or time.time(), 'name': name, 'kind': kind, 'value': value, 'unit': unit, 'source': source,
         'league': league or ''}
    if map_id is _PRESS:
        m = current_map(d)
        map_id = m['id'] if m else None
    if map_id is not None:
        e['map'] = map_id
    d['loot'].append(e)
    d['loot'] = d['loot'][-MAX_LOOT:]
    _save(d)
    return e


def _profile():
    """The build profile (= character) in use, so one character's maps never count for another (review 2026-12-23)."""
    try:
        from . import builds_store
        cur = builds_store.current()
        return cur['id'] if cur else ''
    except Exception:
        return ''


def start_map(tier=0, cost=0.0, strategy='', now=None, league='', unit='', source='', profile=None) -> dict:
    d = load()
    m = current_map(d)
    if m:                                   # forgot to end the last one: close it now, result unknown
        m['end'] = now or time.time()
        m['auto_closed'] = True
    m = {'id': int((now or time.time()) * 1000), 'start': now or time.time(), 'end': None, 'tier': int(tier or 0),
         'cost': float(cost or 0), 'strategy': strategy, 'failed': False, 'back': 0, 'jackpot': False,
         'league': league or '', 'unit': unit or '', 'deaths': 0, 'source': source or '',
         'profile': _profile() if profile is None else profile}
    d['maps'].append(m)
    _save(d)
    return m


def end_map(failed=False, back=0, jackpot=False, now=None, confirmed=False):
    """confirmed = the player filled in the result (failed / waystones back) by hand; a map closed by the game
    log alone has an unknown result and never counts as a clean run."""
    d = load()
    m = current_map(d)
    if not m:
        return None
    m.update(end=now or time.time(), failed=bool(failed), back=int(back or 0), jackpot=bool(jackpot),
             confirmed=bool(confirmed))
    _save(d)
    return m


def add_death(now=None):
    """One death in the map running now (game log). None when no map runs."""
    d = load()
    m = current_map(d)
    if not m:
        return None
    m['deaths'] = int(m.get('deaths', 0)) + 1
    _save(d)
    return m


def _counts(e, m):
    """A loot value belongs in this map's sum: a number, same league as the map, same unit as the map.
    Old records without league/unit keep working among themselves (nothing is deleted or re-read)."""
    if e.get('map') != m['id'] or not isinstance(e.get('value'), (int, float)):
        return False
    if m.get('league') and e.get('league') and e['league'] != m['league']:
        return False
    if m.get('unit') and e.get('unit') and e['unit'] != m['unit']:
        return False
    return True


def map_value(d, m) -> float:
    return sum(e['value'] for e in d['loot'] if _counts(e, m))


def summary(last=10, league=None) -> dict:
    """Last `last` finished maps of this league: count, minutes, profit/hour (map unit), waystones back, by tier.
    Maps of another league, or old ones saved without a league, are not mixed in; they are counted apart."""
    d = load()
    finished = [m for m in d['maps'] if m.get('end')]
    other = 0
    if league:
        other = sum(1 for m in finished if m.get('league') != league)
        finished = [m for m in finished if m.get('league') == league]
    done = finished[-last:]
    if not done:
        return {'maps': 0, 'other_maps': other}
    mins = sum((m['end'] - m['start']) / 60 for m in done if not m.get('jackpot'))
    profit = sum(map_value(d, m) - m.get('cost', 0) for m in done if not m.get('jackpot'))
    tiers = {}
    for m in done:
        t = tiers.setdefault(m.get('tier', 0), {'n': 0, 'failed': 0})
        t['n'] += 1
        t['failed'] += 1 if m.get('failed') else 0
    ids = {m['id']: m for m in done}
    unpriced = sum(1 for e in d['loot'] if e.get('map') in ids and e.get('value') is None)
    mismatched = sum(1 for e in d['loot'] if e.get('map') in ids and isinstance(e.get('value'), (int, float))
                     and not _counts(e, ids[e['map']]))
    return {'maps': len(done), 'minutes': mins, 'profit': profit, 'other_maps': other, 'mismatched': mismatched,
            'per_hour': (profit / mins * 60) if mins > 0 else None,
            'back': sum(m.get('back', 0) for m in done), 'tiers': tiers, 'unpriced': unpriced,
            'deaths': sum(m.get('deaths', 0) for m in done),
            'avg_minutes': (sum((m['end'] - m['start']) / 60 for m in done) / len(done))}
