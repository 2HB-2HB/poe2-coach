"""One record per character (class/ascendancy of the build in use): its level (home 2026-12-24: an alt's level
went onto the Ranger build). Gear lives in gear_store per the same key; passive reads, tips ticks and maps are
already kept per build profile.

characters.json = {"<Class/Ascendancy>": {"level": n, "seen": unix time}}
"""
from __future__ import annotations

import json
import time

from . import paths


def _file():
    return paths.user_dir() / 'characters.json'


def load() -> dict:
    try:
        d = json.loads(_file().read_text(encoding='utf-8'))
        return {k: v for k, v in d.items() if isinstance(v, dict)} if isinstance(d, dict) else {}
    except (OSError, ValueError):
        return {}


def _save(d):
    p = _file()
    tmp = p.with_suffix('.tmp')
    tmp.write_text(json.dumps(d, ensure_ascii=False, indent=1), encoding='utf-8')
    tmp.replace(p)


def level_of(key):
    v = load().get(key or '')
    return int(v.get('level') or 0) if v else None


def set_level(key, level):
    if not key or key == '/':
        return
    d = load()
    d.setdefault(key, {})['level'] = int(level or 0)
    d[key]['seen'] = int(time.time())
    b = _current_build()
    if b and d[key].get('build') is None:
        d[key]['build'] = b
    _save(d)


def _current_build():
    try:
        from . import builds_store
        return builds_store.index().get('current')
    except Exception:
        return None


def switch(old_key, new_key, level_now: int) -> int:
    """The character in use changes: return the new one's level. Levels are written only by set_level (typed,
    F6, game log), never on a switch, so a late switch can't copy one character's level onto another. A character
    never seen before starts unknown (0), except the very first one, which keeps the level the app had."""
    d = load()
    if new_key not in d and old_key and old_key.endswith('/') and new_key.startswith(old_key) and old_key in d:
        d[new_key] = d.pop(old_key)                     # the same character just took its ascendancy
    if not d and new_key:                               # first character after the update: adopt the old level
        d[new_key] = {'level': int(level_now or 0)}
    rec = d.setdefault(new_key, {'level': 0})
    rec['seen'] = int(time.time())
    b = _current_build()
    if b:
        rec['build'] = b                                # the saved build this character used last
    _save(d)
    return int(rec.get('level') or 0)


def set_stats(key, level, stats: dict):
    """The game's character window as read by F6 (char_panel.read): kept on this character's record with the time.
    A character seen for the first time gets a record (level too) but no build: it is picked in the build tab."""
    if not key or key == '/' or not stats:
        return
    d = load()
    rec = d.setdefault(key, {})
    rec['level'] = int(level or rec.get('level') or 0)
    rec['stats'] = dict(stats, at=int(time.time()), level=int(level or 0))
    rec.setdefault('seen', int(time.time()))
    _save(d)


def stats_of(key):
    return (load().get(key or '') or {}).get('stats')


def find(cls, asc=None):
    """The record key for a character seen on screen: exact class/ascendancy, or the only one of that class."""
    d = load()
    if asc and f'{cls}/{asc}' in d:
        return f'{cls}/{asc}'
    keys = [k for k in d if k.split('/', 1)[0] == cls and (not asc or k.split('/', 1)[1] in ('', asc))]
    return keys[0] if len(keys) == 1 else None


def build_of(key):
    return (load().get(key or '') or {}).get('build')


def known() -> list:
    """[(key, level)] newest first, for the character picker."""
    return sorted(((k, int(v.get('level') or 0), v.get('seen', 0)) for k, v in load().items()),
                  key=lambda r: -r[2])
