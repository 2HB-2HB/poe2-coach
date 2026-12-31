"""The player's own equipped gear, registered by copying each slot in game (kept across updates).

gear.json = {"<PoB slot>": {"text": copied item text, "name": short Korean name, "saved": unix time}}
"""
from __future__ import annotations

import json
import re
import time

from . import paths


DEFAULT = 'gear.json'
_OWNER = None              # character key 'Class/Ascendancy' of the build in use; None = not known yet


def _owners_file():
    return paths.user_dir() / 'gear_owners.json'


def first_owner():
    """The character that owns the old single gear.json (the first one seen after 2.1.6). None = nobody yet."""
    try:
        return json.loads(_owners_file().read_text(encoding='utf-8')).get('default_owner') or None
    except (OSError, ValueError, AttributeError):
        return None


def char_key(class_name, ascendancy) -> str:
    asc = '' if (ascendancy or '') in ('', 'None') else ascendancy
    return f'{class_name or ""}/{asc}'


def set_owner(key):
    """Each character keeps its own registered gear (home 2026-12-24: an alt must not get the Ranger's gear).
    The first character seen keeps the old gear.json, so nothing registered before is lost."""
    global _OWNER
    if not key or key == '/':
        return
    first = first_owner()
    took_asc = bool(_OWNER and _OWNER.endswith('/') and key.startswith(_OWNER) and key != _OWNER)
    if first is None:
        legacy = paths.user_dir() / DEFAULT
        backup = paths.user_dir() / 'gear.before-2.1.7.json'
        if legacy.exists() and not backup.exists():
            try:
                import shutil
                shutil.copyfile(legacy, backup)               # untouched copy of the one shared gear file
            except OSError:
                pass
    if first is None or (took_asc and first == _OWNER):     # same character, now with its ascendancy
        p = _owners_file()
        tmp = p.with_suffix('.tmp')
        tmp.write_text(json.dumps({'default_owner': key}, ensure_ascii=False), encoding='utf-8')
        tmp.replace(p)
    elif took_asc:
        old_file = _file()
        _OWNER = key
        new_file = _file()
        if old_file.exists() and not new_file.exists():
            try:
                old_file.replace(new_file)
            except OSError:
                pass
    _OWNER = key


def set_first_owner(key):
    """Say whose the old gear.json is without switching the character in use (sync on a fresh PC)."""
    if not key or key == '/' or first_owner():
        return
    p = _owners_file()
    tmp = p.with_suffix('.tmp')
    tmp.write_text(json.dumps({'default_owner': key}, ensure_ascii=False), encoding='utf-8')
    tmp.replace(p)


def owner():
    return _OWNER


def claim_default(key=None):
    """Fix a wrong first owner: the character in use (or key) takes the old gear.json. Its own separate file, if
    any, is kept as gear_<slug>.before-claim.json; nothing is deleted. Returns the new first owner."""
    global _OWNER
    key = key or _OWNER
    if not key:
        return first_owner()
    keep, _OWNER = _OWNER, key
    own = _file()
    if own.name != DEFAULT and own.exists():
        try:
            own.replace(own.with_name(own.stem + '.before-claim.json'))
        except OSError:
            pass
    _OWNER = keep
    p = _owners_file()
    tmp = p.with_suffix('.tmp')
    tmp.write_text(json.dumps({'default_owner': key}, ensure_ascii=False), encoding='utf-8')
    tmp.replace(p)
    return key


def _file(name=None):
    first = first_owner()
    if name == DEFAULT or _OWNER is None or first is None or _OWNER == first:
        return paths.user_dir() / DEFAULT
    import re
    slug = re.sub(r'[^A-Za-z0-9]+', '_', _OWNER).strip('_').lower() or 'other'
    return paths.user_dir() / f'gear_{slug}.json'


def load(name=None) -> dict:
    """name=DEFAULT reads the first character's gear.json whatever character is in use (sync only moves that one)."""
    try:
        d = json.loads(_file(name).read_text(encoding='utf-8'))
        return {k: v for k, v in d.items() if isinstance(v, dict) and isinstance(v.get('text'), str)}
    except (OSError, ValueError):
        return {}


def all_texts() -> set:
    """Every registered item text of every character (gear.json and gear_<slug>.json), backups left out."""
    out = set()
    for f in paths.user_dir().glob('gear*.json'):
        if '.before' in f.name:
            continue
        try:
            d = json.loads(f.read_text(encoding='utf-8'))
        except (OSError, ValueError):
            continue
        if isinstance(d, dict):
            out.update(v['text'] for v in d.values() if isinstance(v, dict) and isinstance(v.get('text'), str))
    return out


def file_for(key):
    """The gear file of character key 'Class/Asc' on THIS PC (gear.json for the first owner)."""
    global _OWNER
    keep, _OWNER = _OWNER, key
    try:
        return _file()
    finally:
        _OWNER = keep


def load_for(key) -> dict:
    try:
        d = json.loads(file_for(key).read_text(encoding='utf-8'))
        return {k: v for k, v in d.items() if isinstance(v, dict) and isinstance(v.get('text'), str)}
    except (OSError, ValueError):
        return {}


def save_for(key, d):
    p = file_for(key)
    tmp = p.with_suffix('.tmp')
    tmp.write_text(json.dumps(d, ensure_ascii=False, indent=1), encoding='utf-8')
    tmp.replace(p)


def owners_with_gear() -> list:
    """Every character key with a gear file on this PC: the first owner (gear.json) and the ones in
    characters.json whose own gear_<slug>.json exists."""
    from . import chars
    keys = []
    first = first_owner()
    if first:
        keys.append(first)
    for k in chars.load():
        if k and k != '/' and k not in keys and file_for(k).exists():
            keys.append(k)
    return keys


def _save(d, name=None):
    p = _file(name)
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


JEWEL = re.compile(r'^Jewel (\d+)$')          # a registered jewel in passive-tree socket <node id>
JEWEL_LOOSE = re.compile(r'^Jewel \?(\d+)$')   # registered, no socket in the tree yet (kept, not calculated)


def is_jewel_slot(slot) -> bool:
    return bool(JEWEL.match(slot or '') or JEWEL_LOOSE.match(slot or ''))


def jewel_slot(sockets, text, this_round, build_names=None) -> str:
    """Where a copied jewel goes: the socket where the build has a jewel of the same name (unique / radius jewels
    keep their spot), else the first socket without a registered jewel, else a loose 'Jewel ?n' kept for later
    (a registered jewel is replaced only by a same-name copy in the build's spot for it). sockets = [node id] in tree order, build_names = {node id: jewel name}."""
    from .items import reader
    d = load()
    name = ''
    try:
        it = reader.read(text)
        name = (it.name or '').strip()
    except Exception:
        pass
    for nid, bname in (build_names or {}).items():
        if name and bname and bname == name and str(nid) in [str(x) for x in sockets]:
            return f'Jewel {nid}'
    for nid in sockets:
        key = f'Jewel {nid}'
        if key not in this_round and key not in d:
            return key
    # every socket already holds a registered jewel: never overwrite one silently (review 2026-12-29 08:20: after
    # the register toggle or a restart, B replaced A in Jewel 100). Kept loose; the player moves or removes it.
    n = 1
    while f'Jewel ?{n}' in d or f'Jewel ?{n}' in this_round:
        n += 1
    return f'Jewel ?{n}'


def apply(xml: bytes, skip=()):
    """The build with my registered gear in its slots. Returns (xml, slots put, slots that could not be read).
    Jewels go into their tree sockets (only sockets the build has taken; a loose jewel is kept, not calculated).
    skip = slots left as the build has them (목표 vs 내 것: "what if I took the build's item here")."""
    from .build import pob_code
    from .items import reader
    put, jewels, bad = {}, {}, []
    taken = set()
    try:
        taken = set(pob_code.summary(xml).nodes)
    except Exception:
        pass
    for slot, v in load().items():
        if slot in skip:
            continue
        try:
            text = reader.english_for_pob(reader.read(v['text']))
        except Exception:
            bad.append(slot)
            continue
        m = JEWEL.match(slot)
        if m:
            if m.group(1) in taken:
                jewels[m.group(1)] = text
            continue
        if JEWEL_LOOSE.match(slot):
            continue
        put[slot] = text
    if not put and not jewels:
        return xml, [], bad
    if put:
        xml = pob_code.with_items(xml, put)
    if jewels:
        xml = pob_code.with_jewels(xml, jewels)
    return xml, list(put) + [f'Jewel {n}' for n in jewels], bad


def unread_lines(text: str) -> int:
    """Mod lines of a registered Korean copy the coach could not translate: left out of the PoB2 calculation, so
    numbers with this item are a reference only (review 2026-12-29 07:47)."""
    from .items import korean
    if not korean.is_korean(text or ''):
        return 0
    try:
        return len(korean.translate(text).unknown_lines)
    except Exception:
        return 0


def unread_detail(slots=None) -> dict:
    """{slot: [untranslated Korean lines]} of my registered gear, for the "which lines?" list (home 2.9.5: the build
    tab said 미번역 55줄 and nobody could tell which). Shown in the app only, never logged."""
    from .items import korean
    out = {}
    for slot, v in load().items():
        if slots is not None and slot not in slots:
            continue
        text = v.get('text', '')
        if not korean.is_korean(text or ''):
            continue
        try:
            lines = list(korean.translate(text).unknown_lines)
        except Exception:
            continue
        if lines:
            out[slot] = lines
    return out


def partial(slots=None) -> dict:
    """{slot: untranslated line count} of my registered gear (only slots with some)."""
    out = {}
    for slot, v in load().items():
        if slots is not None and slot not in slots:
            continue
        n = unread_lines(v.get('text', ''))
        if n:
            out[slot] = n
    return out
