"""Bring app/poe2coach/data/pob_items.json up to a newer PoB2 engine without changing what the crafting coach
relies on.

    luajit tools/dump_pob_data.lua <pob2>/src /tmp/dump.json
    python tools/merge_pob_dump.py /tmp/dump.json [--write]

Mods: new ids added; existing ids take the new lines/hashes/group/tags/weights/level (table kept: PoB lists a
few flask/charm ids in both tables and the order is random). Essences: mod lists replaced. Gems: new ones added,
tags and attribute split updated (type kept). Bases: only new bases whose item type the app already knows (PoB2
v0.28 renamed Shield -> Buckler/Targe/... and Staff/Warstaff -> Quarterstaff internally; the craft data keeps the
old names, so base types stay as they are).
2026-12-31, PoB2 v0.26.0 -> v0.28.0: 35 mods added, 6 unique lines changed, 7 essences (trap tools), 2 gems.
"""
import json
import sys
from pathlib import Path

DATA = Path(__file__).resolve().parents[1] / 'app' / 'poe2coach' / 'data' / 'pob_items.json'
MOD_FIELDS = ('lines', 'hashes', 'group', 'tags', 'weights', 'level', 'affix', 'type')
GEM_FIELDS = ('tags', 'str', 'dex', 'int')


def merge(data, new):
    report = {'mods_added': [], 'mods_changed': [], 'essences': [], 'gems_added': [], 'gems_changed': [],
              'bases_added': [], 'bases_skipped': []}
    by = {m['id']: m for m in data['mods']}
    for m in new['mods']:
        old = by.get(m['id'])
        if old is None:
            data['mods'].append(m)
            report['mods_added'].append(m['id'])
            continue
        diff = {f: m.get(f) for f in MOD_FIELDS if f in m and old.get(f) != m.get(f)}
        if diff:
            old.update(diff)
            report['mods_changed'].append(m['id'])
    ess = {e['id']: e for e in data['essences']}
    for e in new['essences']:
        if e['id'] in ess and ess[e['id']].get('mods') != e.get('mods'):
            ess[e['id']]['mods'] = e['mods']
            report['essences'].append(e['id'])
    gems = {g['id']: g for g in data['gems']}
    for g in new['gems']:
        old = gems.get(g['id'])
        if old is None:
            data['gems'].append(g)
            report['gems_added'].append(g['id'])
            continue
        diff = {f: g.get(f) for f in GEM_FIELDS if old.get(f) != g.get(f)}
        if diff:
            old.update(diff)
            report['gems_changed'].append(g['id'])
    types = {b.get('type') for b in data['bases']}
    have = {b['id'] for b in data['bases']}
    for b in new['bases']:
        if b['id'] in have:
            continue
        if b.get('type') in types:
            data['bases'].append(b)
            report['bases_added'].append(b['id'])
        else:
            report['bases_skipped'].append(f"{b['id']} ({b.get('type')})")
    for k in ('mods', 'gems', 'bases'):
        data[k].sort(key=lambda x: x['id'])
    return report


def main(argv):
    new = json.loads(Path(argv[0]).read_text(encoding='utf-8'))
    data = json.loads(DATA.read_text(encoding='utf-8'))
    report = merge(data, new)
    print(json.dumps({k: (len(v), v[:8]) for k, v in report.items()}, ensure_ascii=False, indent=1))
    if '--write' in argv:
        DATA.write_text(json.dumps(data, ensure_ascii=False, separators=(',', ':'), sort_keys=True), encoding='utf-8')
        print('written', DATA)


if __name__ == '__main__':
    main(sys.argv[1:])
