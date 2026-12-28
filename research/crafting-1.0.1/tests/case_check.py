"""Recorded 1.0.x cases: (1) are the printed value ranges in the PoB2 1.0.1 tables, on the side the case says; (2) do the written steps break a known rule.

    python tests/case_check.py --pob <PathOfBuilding-PoE2>/src [--out tests/results_cases.json]

(1) is a loose match (one shared word + both ends of the range), so it finds outdated numbers and wrong sides, not everything.
(2) reads the currency names only. What a reader already recorded in `rule_violations` is counted apart.
"""
import argparse
import json
import re
import sys
from collections import defaultdict
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import pob_check as pc                          # noqa: E402
from step_sim import CAT                        # noqa: E402

SPLIT = {'body_armour', 'helmet', 'gloves', 'boots'}
MANY = {'shield': ['tower_shield', 'buckler', 'targe', 'crest_shield'], 'jewel': ['ruby', 'emerald', 'sapphire'], 'flask': ['life_flask', 'mana_flask']}
RUNE = {'boots': ['chronomancy'], 'gloves': ['marksman', 'decay'], 'helmet': ['berserking'], 'body': ['soul']}
STOP = {'with', 'from', 'this', 'your', 'source', 'base', 'essence', 'desecrated', 'fractured', 'crafted', 'perfect', 'greater', 'alloy', 'shown', 'two', 'hand', 'values', 'global'}
SAME = {'resistances': 'resistance', 'minions': 'minion', 'spells': 'spell'}


def is10(c):
    return str(c['source'].get('patch_checked') or c['source'].get('patch') or '').startswith('1.0')


def ranges(s):
    return [tuple(map(float, x)) for x in re.findall(r'(\d+(?:\.\d+)?)\s*[-–—]\s*(\d+(?:\.\d+)?)', s)]


def words(s):
    return {SAME.get(x, x) for x in set(re.findall(r'[a-z]{4,}', s.lower())) - STOP}


class Ranges:
    def __init__(self, engine, groups):
        self.e, self.G, self.ck, self.cache = engine, groups, pc.Checker(engine), {}

    def classes(self, s):
        return [c for c in self.G if c.startswith(s + '_')] if s in SPLIT else MANY.get(s, [s] if s in self.G else [])

    def rows(self, c):
        if c not in self.cache:
            seen, gen = {}, {}
            for b in pc.class_bases(c, self.ck.bases):
                if (b['tags'] or {}).get('not_for_sale'):
                    continue
                p = self.e.pool(b['name'])
                for m in p['normal'] + p['desecrated'] + p['blood']:
                    seen[m['id']] = m
                for tag in RUNE.get(c.split('_')[0], ['destruction']):
                    seen.update((m['id'], m) for m in self.e.pool(b['name'], (tag,))['normal'])
                gen.update((i, self.ck.m(i)) for i in p['raw'] if i not in seen)
            crafted = [{'type': x['side'] or 'any', 'group': x['name'], 'lines': x['en']} for x in self.G[c]['crafted']]
            self.cache[c] = (list(seen.values()) + crafted, list(gen.values()))
        return self.cache[c]

    def sides(self, t, rows):
        fam = defaultdict(list)
        for m in rows:
            if words(t['mod']) & words(' '.join(m['lines'])):
                fam[(m['group'], m['type'].lower())].append(' '.join(m['lines']))
        out = set()
        for (_g, side), lines in fam.items():
            r = [x for s in lines for x in ranges(s)] + [(float(x),) * 2 for s in lines for x in re.findall(r'(?<![\d(.-])(\d+)%?(?! *-)', s)]
            for a, b in ranges(t['range']):
                if (any(x[0] == a for x in r) and any(x[1] == b for x in r)) or (
                        re.search('example|shown', t['range']) and any(x[0] <= a <= x[1] for x in r) and any(x[0] <= b <= x[1] for x in r)):
                    out.add(side)
        return out

    def check(self, c):
        cl = [x for s in c['slots_expanded'] for x in self.classes(s)]
        if not cl or len(c['slots']) > 3:
            return
        for t in c['targets']:
            side = (t.get('side') or '').split(' ')[0]
            if side not in ('prefix', 'suffix') or not ranges(t.get('range') or ''):
                continue
            hit = self.sides(t, [m for x in cl for m in self.rows(x)[0]])
            gen = self.sides(t, [m for x in cl for m in self.rows(x)[1]]) if side not in hit else set()
            yield 'ok' if {side, 'any'} & hit else 'genesis' if side in gen else 'side' if hit | gen else 'range', f'{t["mod"][:70]} | {side} | {t["range"][:60]}'


KIND = {'Iron': {'weapon'}, 'Hide': {'armour', 'belt'}, 'Gold': {'jewellery'}}
BASIC = ('Crimson Iron', 'Scarlet Hide', 'Vermilion Gold')
CRAFTED = re.compile(r'(Perfect|Greater) Essence|Alloy|Essence of (the Breach|the Abyss|Horror|Hysteria|Insanity|Delirium)|Liquid')
BONES = {'Jawbone': {'weapon'}, 'Rib': {'armour'}, 'Collarbone': {'jewellery', 'belt'}, 'Cranium': {'jewel'}}


def rules(c):
    """-> texts of broken rules, from the currency names in order"""
    cats = {CAT.get(s, 'weapon' if 'weapon' in s else s) for s in c['slots']}
    il = c['start'].get('item_level_min') or 0
    frac = done = False
    crafted, astrid = [], any("Astrid" in x for s in c['steps'] for x in s['currency'])
    for s in c['steps']:
        for x in s['currency']:
            if ' or ' in x or ',' in x or '/' in x or '(' in x:
                continue                                              # a choice or a remark, not one currency
            for k, v in KIND.items():
                if re.search(rf'(Sanguine|Sovereign|Crimson|Incurable|Undying|Scarlet|Auric|Eternal|Vermilion) {k}', x):
                    if len(cats) == 1 and not cats & v:
                        yield f'step {s["n"]}: {x} does not fit {c["slots"]}'
                    if frac:
                        yield f'step {s["n"]}: {x} after a Fracturing Orb'
                    if x.startswith(BASIC) and il > 64:
                        yield f'step {s["n"]}: {x} above item level 64'
            for k, v in BONES.items():
                if x.endswith(k) and len(cats) == 1 and not cats & v:
                    yield f'step {s["n"]}: {x} does not fit {c["slots"]}'
            if done and x not in ("Architect's Orb",) and not re.search('Orb of Sacrifice|Rune|Infuser|Jeweller|Vaal|Flux|Quality|Crystallised', x):
                yield f'step {s["n"]}: {x} after {done}'
            if CRAFTED.search(x):
                crafted.append((s['n'], x))
        frac = frac or 'Fracturing Orb' in s['currency']
        done = done or ('the Vaal Orb' if 'Vaal Orb' in s['currency'] else 'Sanctification' if any('Sanctification' in o for o in s['omens']) else False)
        if any('Necromancy' not in o and re.search(r'(Sovereign|Liege|Blackblooded)', o) for o in s['omens']) and cats <= {'armour'}:
            yield f'step {s["n"]}: lord omen on armour'
    if len({n for n, _x in crafted}) > 1 and len({x for _n, x in crafted}) > 1 and not astrid:
        yield 'two crafted modifiers: ' + ', '.join(f'{n} {x}' for n, x in crafted)


if __name__ == '__main__':
    ap = argparse.ArgumentParser()
    ap.add_argument('--pob', required=True)
    ap.add_argument('--out')
    a = ap.parse_args()
    from pob_engine import Engine
    C = [c for c in pc.load('cases.json')['cases'] if is10(c)]
    rg = Ranges(Engine(a.pob), pc.load('mod_groups.json')['classes'])
    n, left = defaultdict(int), []
    for c in C:
        for k, d in rg.check(c):
            n[k] += 1
            if k in ('side', 'range'):
                left.append((c['id'], k, d))
    print('1.0.x cases', len(C), '| target ranges', sum(n.values()), dict(n))
    for x in left:
        print('  ', *x, sep=' | ')
    known = {c['id'] for c in C if c['verification']['rule_violations']}
    broke = {c['id']: list(rules(c)) for c in C}
    broke = {k: v for k, v in broke.items() if v}
    new = {k: v for k, v in broke.items() if k not in known}
    print('step rules: cases already recorded with a broken rule', len(known), '| flagged here', len(broke), '| not recorded before', len(new))
    for k, v in new.items():
        print('  ', k, v)
    if a.out:
        Path(a.out).write_text(json.dumps({'cases': len(C), 'ranges': dict(n), 'ranges_to_read': left, 'rules_flagged': broke, 'rules_recorded': sorted(known)}, ensure_ascii=False, indent=1) + '\n', encoding='utf-8')
