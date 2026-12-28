"""The player's own gems, registered by copying each one in game (user 2026-12-28 "내 젬을 등록하고싶어").

Kept apart from the build's gems: the build is the target, these are what I have. One file per character, next to
its gear file (gear.json -> gems.json, gear_<slug>.json -> gems_<slug>.json), synced as cgem/<character>/<gem>.
{"<English gem name>": {"text": copied text, "name": Korean name, "level": n, "quality": n, "support": bool,
"saved": unix time}}. Level/quality None = the copy didn't say (shown as "확인 필요", never guessed).
"""
from __future__ import annotations

import json
import re
import time

from . import gear_store


class NotAGem(ValueError):
    pass


def file_for(key=None):
    f = gear_store.file_for(key) if key else gear_store.file_for(gear_store.owner())
    return f.with_name('gems' + f.name[len('gear'):])


def load(key=None) -> dict:
    try:
        d = json.loads(file_for(key).read_text(encoding='utf-8'))
        return {k: v for k, v in d.items() if isinstance(v, dict) and isinstance(v.get('text'), str)}
    except (OSError, ValueError):
        return {}


def save(d, key=None):
    p = file_for(key)
    tmp = p.with_suffix('.tmp')
    tmp.write_text(json.dumps(d, ensure_ascii=False, indent=1), encoding='utf-8')
    tmp.replace(p)


def owners() -> list:
    """Every character key with a gem file on this PC."""
    from . import chars
    keys = []
    for k in [gear_store.first_owner()] + list(chars.load()):
        if k and k != '/' and k not in keys and file_for(k).exists():
            keys.append(k)
    return keys


def parse(text: str) -> dict:
    """{'en', 'name', 'level', 'quality', 'support'} from a copied gem (Korean or English game copy)."""
    from .items import korean
    raw = (text or '').replace('\r', '')
    if re.search(r'[가-힣]', raw):
        tr = korean.translate(raw)
        eng, notes = tr.english, list(tr.notes)
    else:
        eng, notes = raw, []
    lines = [x.strip() for x in eng.split('\n')]
    if not any(re.fullmatch(r'Rarity:\s*Gem', x, re.I) for x in lines):
        raise NotAGem('젬이 아니에요')
    i = next(i for i, x in enumerate(lines) if re.fullmatch(r'Rarity:\s*Gem', x, re.I))
    en = lines[i + 1] if i + 1 < len(lines) else ''
    if not en or any(n.startswith(('이름 미등록', '이름 확인 필요')) for n in notes) or re.search(r'[가-힣]', en):
        raise NotAGem('젬 이름을 알 수 없어요' + (f' ({notes[0]})' if notes else ''))
    lv = next((int(m.group(1)) for x in lines for m in [re.match(r'Level:\s*(\d+)', x)] if m), None)
    q = next((int(m.group(1)) for x in lines for m in [re.match(r'Quality:\s*\+?(\d+)%', x)] if m), None)
    cls = next((x.split(':', 1)[1].strip() for x in lines if x.startswith('Item Class:')), '')
    from . import datastore
    return {'en': en, 'name': datastore.gem_names_now().get(en, en), 'level': lv, 'quality': q,
            'support': 'Support' in cls}


def put(text: str) -> dict:
    info = parse(text)
    d = load()
    d[info['en']] = {'text': text, 'name': info['name'], 'level': info['level'], 'quality': info['quality'],
                     'support': info['support'], 'saved': int(time.time())}
    save(d)
    return dict(info)


def remove(en: str):
    d = load()
    d.pop(en, None)
    save(d)
