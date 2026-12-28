"""Bring mod value ranges in app/poe2coach/data/pob_items.json up to a newer PoB2 ModItem.lua.

Only the text lines of ModItem mods whose id already exists change (levels, weights, groups stay). Usage:
    python tools/patch_mod_values.py path/to/ModItem.lua [--write]
1.0.1 (2026-12-28): PoB2 cce19dd -> 22 lines (ring fire/cold/lightning/chaos damage tiers 1-4, amulet spell
damage 1-6), checked against poe2db Rings/Amulets.
"""
import json
import re
import sys
from pathlib import Path

DATA = Path(__file__).resolve().parents[1] / 'app' / 'poe2coach' / 'data' / 'pob_items.json'


def lua_lines(src: str) -> dict:
    out = {}
    for m in re.finditer(r'^\s*\["([^"]+)"\] = \{ type = "[^"]*", affix = "(?:[^"\\]|\\.)*", (.*?), statOrder', src, re.M):
        out[m.group(1)] = [s.replace('\\n', '\n') for s in re.findall(r'"((?:[^"\\]|\\.)*)"', m.group(2))]
    return out


def main(argv):
    new = lua_lines(Path(argv[0]).read_text(encoding='utf-8'))
    raw = DATA.read_text(encoding='utf-8')
    data = json.loads(raw)
    changed = []
    for v in data['mods']:
        k = v.get('id')
        if v.get('table') == 'ModItem' and k in new and new[k] != v['lines'] and len(new[k]) == len(v['lines']):
            changed.append((k, v['lines'], new[k]))
            v['lines'] = new[k]
    for k, a, b in changed:
        print(k, a, '->', b)
    print(len(changed), 'changed')
    if '--write' in argv and changed:
        DATA.write_text(json.dumps(data, ensure_ascii=False, separators=(',', ':')), encoding='utf-8')


if __name__ == '__main__':
    main(sys.argv[1:])
