"""Which ordinary bases refuse modifiers that other bases of the same class take (PoB2 1.0.1 spawn tags), and do our recipes point at such a base?

    python compare/base_blocks.py --pob <PathOfBuilding-PoE2>/src [--out compare/results_base_blocks.json]"""
import argparse
import json
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE.parent / 'tests')]
from pob_check import Checker, class_bases, load        # noqa: E402
from pob_engine import Engine                           # noqa: E402

ap = argparse.ArgumentParser()
ap.add_argument('--pob', required=True)
ap.add_argument('--out')
a = ap.parse_args()
ck = Checker(Engine(a.pob))
G = load('mod_groups.json')
blocked, fam = {}, {}
for c in G['classes']:
    bs = [b for b in class_bases(c, ck.bases) if not (b['tags'] or {}).get('not_for_sale')]
    for b in bs:
        fam[b['name']] = set(ck.families(b['name']))
    every = set().union(*(fam[b['name']] for b in bs)) if bs else set()
    x = {b['name']: sorted(g for g, _s in every - fam[b['name']]) for b in bs if every - fam[b['name']]}
    if x:
        blocked[c] = x
hit, opt, warn = [], [], {}
for r in load('recipes.json')['recipes']:
    if not r['applicable']:
        continue
    cand = {b['name']: b['class'] for b in r.get('base_candidates', [])}
    for kind, ts, out in (('target', r['targets'], hit), ('optional', r.get('optional_targets') or [], opt)):
        for t in ts:
            if t['source'] != 'normal':
                continue
            for n, c in cand.items():
                g = (t.get('group_by_class') or {}).get(c) or t.get('group')
                if g and (g, t['side']) not in fam.get(n, {(g, t['side'])}):
                    out.append([r['id'], n, t['key']])
    # bases of the class that are not in the list and would refuse a target
    no = sorted({b for c in r['classes'] for b, gs in blocked.get(c, {}).items() if b not in cand and {t.get('group') for t in r['targets'] if t['source'] == 'normal'} & set(gs)})
    if no:
        warn[r['id']] = no
out = {'pob': ck.e.version, 'bases_that_refuse': blocked, 'recipes_with_a_wrong_base': hit, 'recipes_with_a_wrong_optional': opt, 'recipes_that_need_a_warning': warn}
if a.out:
    Path(a.out).write_text(json.dumps(out, ensure_ascii=False, indent=1) + '\n', encoding='utf-8')
print({k: len(v) if k != 'pob' else v for k, v in out.items()})
for c, x in blocked.items():
    print(c, {k: len(v) for k, v in x.items()})
print('wrong base', hit[:20])
print('wrong optional', opt[:20])
print('warn', list(warn.items())[:4])
