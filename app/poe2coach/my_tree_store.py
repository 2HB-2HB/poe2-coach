"""My real passive tree, as read from the game screen (F6), kept across restarts. One entry per class.

Each F6 read only sees the part of the tree that is on screen, so a new read is merged into what was saved:
nodes that were on screen take the new answer (taken / not taken), nodes off screen keep the old one.
A planned ("what if") tree is stored next to it and never overwrites the real one.
"""
import json
import time
from pathlib import Path

from . import paths

FILE = 'my_tree.json'


def _path() -> Path:
    return paths.user_dir() / FILE


def _read() -> dict:
    try:
        d = json.loads(_path().read_text(encoding='utf-8'))
        if isinstance(d, dict) and isinstance(d.get('classes'), dict):
            return d
    except (OSError, ValueError):
        pass
    return {'classes': {}}


def _write(d):
    p = _path()
    tmp = p.with_suffix('.tmp')
    tmp.write_text(json.dumps(d, ensure_ascii=False, indent=1), encoding='utf-8')
    tmp.replace(p)


def _entry(d, cls):
    e = d['classes'].get((cls or '').strip())
    return e if isinstance(e, dict) else {}


def _keys(v):
    return {str(k) for k in (v or ()) if str(k).isdecimal()}


def load(cls) -> set:
    """Saved real nodes for this class (empty set if never read)."""
    return _keys(_entry(_read(), cls).get('nodes'))


def info(cls) -> dict:
    e = _entry(_read(), cls)
    return {'nodes': len(_keys(e.get('nodes'))), 'updated': e.get('updated'), 'reads': e.get('reads', 0),
            'edited': e.get('edited', False)}


def merge(old, taken, visible=()) -> set:
    """old saved nodes + one screen read. visible = nodes that were on screen in that read (their old state is
    replaced by the read); a read that found nothing changes nothing (a failed read must not wipe the tree)."""
    old, taken, visible = _keys(old), _keys(taken), _keys(visible)
    if not taken:
        return old
    return (old - visible) | taken


def load_sets(cls):
    """My weapon-set split: {'1': nodes, '2': nodes} (the rest of my tree is shared), or None when this tree was
    never split (trees saved before 2.9.1 stay unsplit: nothing is put in a set by guessing)."""
    e = _entry(_read(), cls)
    s = e.get('sets')
    if not isinstance(s, dict):
        return None
    return {ws: _keys(s.get(ws)) for ws in ('1', '2')}


def save_sets(cls, sets):
    """Store the split (None = back to 'not split'). Only nodes of my saved tree can be in a set; a node is in
    one set at most."""
    if not cls:
        return
    d = _read()
    e = dict(_entry(d, cls))
    if sets is None:
        e.pop('sets', None)
    else:
        have = _keys(e.get('nodes'))
        one = _keys(sets.get('1')) & have
        two = (_keys(sets.get('2')) & have) - one
        e['sets'] = {'1': sorted(one, key=int), '2': sorted(two, key=int)}
    d['classes'][cls.strip()] = e
    _write(d)


def save(cls, nodes, read=True, edited=False):
    if not cls:
        return
    d = _read()
    e = dict(_entry(d, cls))
    e['nodes'] = sorted(_keys(nodes), key=int)
    if isinstance(e.get('sets'), dict):            # a refunded node leaves its weapon set too
        have = set(e['nodes'])
        e['sets'] = {ws: [n for n in _keys(e['sets'].get(ws)) if n in have] for ws in ('1', '2')}
        e['sets'] = {ws: sorted(v, key=int) for ws, v in e['sets'].items()}
    e['updated'] = int(time.time())
    if read:
        e['reads'] = int(e.get('reads', 0)) + 1
    if edited:
        e['edited'] = True
    d['classes'][cls.strip()] = e
    _write(d)


def add_read(cls, taken, visible=()) -> set:
    """Merge one F6 read into the saved tree and save. Returns the merged set."""
    merged = merge(load(cls), taken, visible)
    if _keys(taken):
        save(cls, merged)
    return merged


def clear(cls):
    """Forget the read (real) tree only. The separate plan stays (it is removed only on its own)."""
    d = _read()
    key = (cls or '').strip()
    e = d['classes'].get(key)
    if not isinstance(e, dict):
        return
    e = {k: v for k, v in e.items() if k == 'plan'}
    if e.get('plan') is None:
        d['classes'].pop(key, None)
    else:
        d['classes'][key] = e
    _write(d)


def load_plan(cls):
    """Planned tree for this class, or None when there is none."""
    e = _entry(_read(), cls)
    return _keys(e['plan']) if isinstance(e.get('plan'), list) else None


def save_plan(cls, nodes):
    if not cls:
        return
    d = _read()
    e = dict(_entry(d, cls))
    e['plan'] = sorted(_keys(nodes), key=int) if nodes is not None else None
    d['classes'][cls.strip()] = e
    _write(d)
