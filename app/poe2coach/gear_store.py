"""The player's own equipped gear, registered by copying each slot in game (kept across updates).

gear.json = {"<PoB slot>": {"text": copied item text, "name": short Korean name, "saved": unix time}}
"""
from __future__ import annotations

import json
import time

from . import paths


def _file():
    return paths.user_dir() / 'gear.json'


def load() -> dict:
    try:
        d = json.loads(_file().read_text(encoding='utf-8'))
        return {k: v for k, v in d.items() if isinstance(v, dict) and isinstance(v.get('text'), str)}
    except (OSError, ValueError):
        return {}


def _save(d):
    p = _file()
    tmp = p.with_suffix('.tmp')
    tmp.write_text(json.dumps(d, ensure_ascii=False, indent=1), encoding='utf-8')
    tmp.replace(p)


def pick_slot(candidates, this_round):
    """Which slot a copied item goes to: the first candidate not filled yet in this registering round
    (so two rings fill Ring 1 then Ring 2), else the first one."""
    for s in candidates:
        if s not in this_round:
            return s
    return candidates[0] if candidates else None


def put(slot, text, name=''):
    d = load()
    d[slot] = {'text': text, 'name': name, 'saved': int(time.time())}
    _save(d)
    return d


def remove(slot):
    d = load()
    d.pop(slot, None)
    _save(d)
    return d


def clear():
    _save({})


def apply(xml: bytes):
    """The build with my registered gear in its slots. Returns (xml, slots put, slots that could not be read)."""
    from .build import pob_code
    from .items import reader
    put, bad = {}, []
    for slot, v in load().items():
        try:
            put[slot] = reader.english_for_pob(reader.read(v['text']))
        except Exception:
            bad.append(slot)
    if not put:
        return xml, [], bad
    return pob_code.with_items(xml, put), list(put), bad
