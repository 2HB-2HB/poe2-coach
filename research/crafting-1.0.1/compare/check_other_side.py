"""Check the other frozen catalogue (branch docs/coach-review, commit c65e98c) with the real PoB2 1.0.1 code and with our own data.

    git archive c65e98c docs/coach-review | tar -x -C <dir>
    python compare/check_other_side.py --other <dir>/docs/coach-review/crafting-1.0.1 --pob <PathOfBuilding-PoE2>/src [--out compare/results_other_side.json]

Compares: modifier ids, sides, groups, levels, the pool of each base, the 88 target sets that carry ids, essence results, bloodmarks, desecrated lists."""
import argparse
import json
import sys
from collections import Counter
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE.parent / 'tests')]
from pob_check import Checker, class_bases, load, nums        # noqa: E402,F401
from pob_engine import Engine                                 # noqa: E402

ap = argparse.ArgumentParser()
ap.add_argument('--other', required=True)
ap.add_argument('--pob', required=True)
ap.add_argument('--out')
a = ap.parse_args()
O = Path(a.other)
j = lambda n: json.loads((O / n).read_text(encoding='utf-8'))      # noqa: E731
ck = Checker(Engine(a.pob))
G = load('mod_groups.json')
b4, b5, s6, e6, c6 = j('base-mod-index-04.json'), j('base-mod-index-05.json'), j('special-mod-index-06.json'), j('essence-rune-index-06.json'), j('special-base-candidates-06.json')
out = {'pob': ck.e.version, 'other_commit': 'c65e98c'}

# 1. single modifiers: side, group, level against PoB
rows = [(x['id'], x['side'], x['group'], x['ilvl']) for x in b4['modEntries'].values()] + [(x['id'], x['side'], x['group'], x['level']) for x in b5['mod_index']]
bad, seen = [], set()
for i, s, g, lv in rows:
    m = ck.m(i)
    seen.add(i)
    if not m:
        bad.append((i, 'not in PoB'))
    elif ((m['type'] or '').lower(), m['group'], m['level']) != ((s or '').lower(), g, lv):
        bad.append((i, [s, g, lv], [m['type'], m['group'], m['level']]))
ours = set(G['mods'])
out['modifiers'] = {'checked': len(seen), 'different': bad, 'also_in_our_list': len(seen & ours), 'not_in_our_list': sorted(seen - ours)}

# 2. pool of each base
pools = []
for name, ids, kind in [(p['name'], {x.split(':')[1] for x in p['eligibleIds']}, '04') for p in b4['baseProfiles'].values()] + [(p['name'], set(p['modIds']), '05') for p in b5['profiles']]:
    q = ck.e.pool(name)
    if not q:
        pools.append({'base': name, 'round': kind, 'problem': 'base not in PoB'})
        continue
    pob = {m['id'] for m in q['normal']}
    b = ck.names.get(name) or next((x for x in ck.e.bases() if x['name'] == name), None)
    cls = [c for c in G['classes'] if b and any(x['name'] == name for x in class_bases(c, ck.bases))]
    mine = {i for v in G['classes'][cls[0]]['pool'].values() for i in v} if cls else None
    pools.append({'base': name, 'round': kind, 'theirs': len(ids), 'pob': len(pob), 'missing': sorted(pob - ids), 'extra': sorted(ids - pob),
                  'our_class': cls[0] if cls else None, 'ours_extra': sorted(mine - pob) if mine else None, 'ours_missing': sorted(pob - mine) if mine else None})
out['pools'] = pools

# 3. the 88 target sets
res = []
for r in b5['route_candidates']:
    q, p, used, side = ck.e.pool(r['base']), [], Counter(), Counter()
    if not q:
        res.append({'role': r['role'], 'budget': r['budget'], 'problems': ['base not in PoB']})
        continue
    ok = {m['id']: m for m in q['normal']}
    lim = 2 if 'Time-Lost' in r['base'] or r['base'] == 'Diamond' else 3
    items = []
    for t in r['target_ids']:
        m = ck.m(t)
        if t not in ok:
            p.append(f'{t} cannot appear on {r["base"]}')
        if m:
            used[m['group']] += 1
            side[m['type']] += 1
            if m['level'] > r['modifier_threshold_ilvl']:
                p.append(f'{t} needs item level {m["level"]}, written {r["modifier_threshold_ilvl"]}')
            items.append({'id': t, 'side': m['type'].lower()})
    p += [f'same group twice: {g}' for g, n in used.items() if n > 1] + [f'{n} {s}' for s, n in side.items() if n > lim]
    x = ck.e.paste(r['base'], items, 'RARE', 82)
    if 'error' in x or [w for w in x['want'] if w not in x['lines']]:
        p.append('PoB does not read the finished item')
    base = next(b for b in ck.e.bases() if b['name'] == r['base'])
    res.append({'role': r['role'], 'budget': r['budget'], 'base': r['base'], 'base_level': base['level'], 'item_level': r['modifier_threshold_ilvl'], 'problems': p})
out['target_sets'] = res

# 4. essences: what each gives per item class
ess, diff = {x['name']: x['mods'] or {} for x in ck.e.essences()}, []
for e in e6['essences']:
    m = ess.get(e['name'])
    if m is None:
        diff.append((e['name'], 'not in PoB'))
    elif m != e['mods']:
        diff.append((e['name'], {k: (e['mods'].get(k), m.get(k)) for k in set(m) | set(e['mods']) if e['mods'].get(k) != m.get(k)}))
out['essences'] = {'theirs': len(e6['essences']), 'different': diff}

# 5. special pools per base
sp = []
for p in c6['profiles']:
    q = ck.e.pool(p['name'])
    if not q:
        continue
    mine = {m['id'] for m in q['desecrated']}
    lords = {i for v in p['veiled_candidates_by_lord'].values() for s in v.values() for i in s}
    blood = set(p['bloodmark_candidates'])
    b = {m['id'] for m in q['blood']}
    if lords - mine or blood != b:
        sp.append({'base': p['name'], 'desecrated_only_theirs': sorted(lords - mine), 'blood_only_theirs': sorted(blood - b), 'blood_only_pob': sorted(b - blood)})
out['special_pools'] = {'bases': len(c6['profiles']), 'different': sp}

print('modifiers', out['modifiers']['checked'], 'different', len(bad), bad[:5], '| not in our list', len(out['modifiers']['not_in_our_list']), out['modifiers']['not_in_our_list'][:12])
for p in pools:
    print(p['base'], p.get('problem') or (p['theirs'], p['pob'], 'missing', len(p['missing']), p['missing'][:3], 'extra', len(p['extra']), p['extra'][:3], '| ours', p['our_class'], 'extra', len(p['ours_extra'] or []), 'missing', len(p['ours_missing'] or [])))
print('target sets', len(res), 'with a problem', sum(bool(r['problems']) for r in res))
for r in res:
    if r['problems'] or r.get('base_level', 0) > r.get('item_level', 99):
        print('  ', r)
print('essences', len(e6['essences']), 'different', len(diff), diff[:6])
print('special pools', len(sp), sp[:6])
if a.out:
    Path(a.out).write_text(json.dumps(out, ensure_ascii=False, indent=1) + '\n', encoding='utf-8')
