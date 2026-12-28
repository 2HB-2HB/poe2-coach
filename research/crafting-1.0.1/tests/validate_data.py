"""Check this folder's own data: structure, affix limits, order of steps, item levels, sources. Exit code 1 on any problem.

    python tests/validate_data.py"""
import json
import re
import sys
from collections import Counter
from pathlib import Path

D = Path(__file__).resolve().parents[1] / 'data'


def load(n):
    return json.loads((D / n).read_text(encoding='utf-8'))


bad = []
mods, tpl, R, cases, rules = load('mod_groups.json'), load('templates.json'), load('recipes.json')['recipes'], load('cases.json')['cases'], load('rules.json')['rules']
T, C = {t['id'] for t in tpl['templates']}, {c['id'] for c in cases}
STATUS = {'confirmed', 'corrected', 'contradicted', 'single_read', 'user_report'}
for c in cases:
    if c['evidence'] not in ('real_craft', 'author_guide', 'simulation', 'theory'):
        bad.append((c['id'], 'evidence'))
    if c['verification']['status'] not in STATUS:
        bad.append((c['id'], 'status'))
    if not c['source'].get('url') and c['verification']['status'] != 'user_report':
        bad.append((c['id'], 'no source'))
for t in tpl['templates']:
    for i in t['evidence_cases']:
        if i not in C:
            bad.append((t['id'], f'unknown case {i}'))
if len({r['id'] for r in R}) != len(R):
    bad.append(('recipes', 'duplicate ids'))
by = Counter((r['slot'], r['purpose']) for r in R)
bad += [(k, 'not 4 levels') for k, v in by.items() if v != 4]
CUR = {'Greater Exalted Orb': 35, 'Perfect Exalted Orb': 50, 'Greater Regal Orb': 35, 'Perfect Regal Orb': 50, 'Greater Chaos Orb': 35, 'Greater Orb of Transmutation': 44,
       'Greater Orb of Augmentation': 44, 'Perfect Orb of Transmutation': 70, 'Perfect Orb of Augmentation': 70}
for r in R:
    if not r['applicable']:
        continue
    say = lambda m: bad.append((r['id'], m))                       # noqa: E731
    side = Counter(t['side'] for t in r['targets'])
    lim = r['affix_plan']['limit_each_side']
    if max(side.values()) > lim or set(side) - {'prefix', 'suffix'}:
        say(f'sides {dict(side)}')
    src = Counter(t['source'] for t in r['targets'])
    if src['desecrated'] > 1 or src['crafted'] > 1:
        say('two desecrated/crafted')
    groups = [t.get('group') for t in r['targets'] if t.get('group')]
    if len(groups) != len(set(groups)):
        say('same group twice')
    route = r['route']
    for t in route + [x for a in r.get('alternative_routes', []) for x in a['route']]:
        if t not in T:
            say(f'unknown template {t}')
    if 'T02_essence_to_rare' in route and ('T06_crafted_finish' in route or 'T14_breach_quality' in route):
        say('greater essence and another crafted mod')
    if 'T09_fracture_lock' in route and any(x.startswith(('T10', 'T11')) for x in route[route.index('T09_fracture_lock'):]):
        say('mark after fracture')
    if 'T18_divine_sanctify' in route and route[-1] != 'T18_divine_sanctify':
        say('step after sanctify')
    if src['rune_unlocked'] and [x for x in route if not x.startswith('T24')][0] != 'T25_rune_first':
        say('rune not first')
    il = r['start']['item_level_min']
    if any((t.get('min_mod_level') or 1) > il for t in r['targets']):
        say('item level below a target')
    first = [x for x in route if not x.startswith('T25')][0]
    used = set(r['cost']['materials_one_pass'])
    if any(CUR.get(k, 0) > il for k in used):
        say(f'item level {il} too low for {[k for k in used if CUR.get(k, 0) > il]}')
    if first.startswith('T24') and len(r['start']['keep_mods']) > 2:
        say('magic item keeps more than 2')
    if r['slot'] in ('body_armour', 'helmet', 'gloves', 'boots', 'shield', 'focus', 'sceptre') and r['params'].get('lord_omen'):
        say('lord omen on armour/sceptre')
    if r['affix_plan'].get('reserve_last'):
        rest = side[r['affix_plan']['reserve_last']]
        if rest > lim:
            say('no room to reserve')
    for t in r['targets']:
        if t['source'] == 'normal' and not t.get('group_by_class') and not any(k.startswith(t['group'] + '|') for k in mods['classes'][r['classes'][0]]['pool']):
            say(f'{t["group"]} not in pool')
    for k in ('real_craft', 'author_guide', 'simulation', 'theory'):
        for i in r.get('evidence', {}).get(k, []):
            if i not in C:
                say(f'unknown case {i}')
    if r.get('odds') is not None:
        say('odds without a published source')
METHODS = load('methods.json')['methods']
for m in METHODS:
    for t in m['templates']:
        if t not in T:
            bad.append((m['id'], f'unknown template {t}'))
    if m['scope'] == 'gear' and not m['templates']:
        bad.append((m['id'], 'gear method without a template'))
    for i in m['had_cases_before']:
        if i not in C:
            bad.append((m['id'], f'unknown case {i}'))
    if not m['sources'] or any(not x['url'].startswith('https://') for x in m['sources']):
        bad.append((m['id'], 'source link'))
    if m['status'] == 'added' and not any(x['reread'] for x in m['sources']):
        bad.append((m['id'], 'added without rereading a source'))
for t in tpl['templates']:                                         # a mark is never placed after a fracture, a crafted mod never twice
    if t['uses_crafted_slot'] > 1 and t['id'] != 'T23_astrid_double_crafted':
        bad.append((t['id'], 'two crafted mods'))
    if t['id'].startswith(('T10', 'T11', 'T26', 'T35', 'T36')) and t['needs'].get('fractured_mods_max') != 0:
        bad.append((t['id'], 'mark needs an unfractured item'))
RESG = {'FireResistance', 'ColdResistance', 'LightningResistance', 'ChaosResistance'}
for r in R:
    for a in r.get('alternative_routes', []) if r['applicable'] else []:
        if 'T27_flux_resistance' in a['route'] and not any(t.get('group') in RESG for t in r['targets']):
            bad.append((r['id'], 'flux without a resistance target'))
        if 'T26_bulk_double_fracture' in a['route'] and sum(t['source'] == 'normal' for t in r['targets']) < 2:
            bad.append((r['id'], 'double fracture needs two normal targets'))
        if 'T26_bulk_double_fracture' in a['route'] and any(x.startswith(('T09', 'T10', 'T11')) for x in a['route']):
            bad.append((r['id'], 'second fracture step after T26'))
num = lambda t: int(re.search(r'(\d+)등급$', t['accept_tiers'])[1])        # noqa: E731
best = {}
for r in R:
    for t in r.get('targets', []) if r['applicable'] else []:
        if t.get('accept_tiers'):
            best.setdefault((r['slot'], r['purpose'], t['key']), {})[r['level']] = num(t)
for k, v in best.items():
    seq = [v[x] for x in ('low', 'mid', 'high', 'mirror') if x in v]
    if seq != sorted(seq, reverse=True):
        bad.append((k, f'cheaper level is pickier {seq}'))
blob = ' '.join(p.read_text(encoding='utf-8') for p in D.glob('*.json'))
for word in (r'/mnt/', r'/home/', r'cmsg_', r'[\w.]+@[\w.]+\.(com|net|kr)'):
    if re.search(word, blob):
        bad.append(('data', f'private pattern {word}'))
print(f'{len(R)} recipes, {len(cases)} cases, {len(rules)} rules, {len(T)} templates, {len(METHODS)} methods: {len(bad)} problems')
for k, v in Counter((str(b[1])[:60]) for b in bad).most_common(20):
    print(v, k)
for b in bad[:25]:
    print(b)
sys.exit(bool(bad))
