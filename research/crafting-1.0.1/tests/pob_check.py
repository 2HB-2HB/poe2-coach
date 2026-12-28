"""Test 1: every recipe and every recorded case against the real Path of Building 2 engine (data 1.0.1).

    python -m pip install lupa
    python tests/pob_check.py --pob <PathOfBuilding-PoE2>/src [--out tests/results_pob.json]

Checks per recipe and per candidate base: base exists, each target can spawn there (genesis-tree tags removed), side, group clash,
number of accepted tiers, lowest accepted modifier level, printed values, item level, prefix/suffix room, rune-only / desecrated /
essence targets in the right table; then the finished item is written as game text and pasted into PoB2.
"""
import argparse
import json
import re
import sys
from collections import Counter, defaultdict
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
D = HERE.parent / 'data'
SUB = {'str': 'Armour', 'dex': 'Evasion', 'int': 'Energy Shield', 'str_dex': 'Armour/Evasion', 'str_int': 'Armour/Energy Shield', 'dex_int': 'Evasion/Energy Shield'}
TYPE = {'bow': 'Bow', 'crossbow': 'Crossbow', 'trap': 'Trap', 'dagger': 'Dagger', 'one_hand_sword': 'One Hand Sword', 'two_hand_sword': 'Two Hand Sword',
        'one_hand_mace': 'One Hand Mace', 'two_hand_mace': 'Two Hand Mace', 'spear': 'Spear', 'quarterstaff': 'Quarterstaff', 'talisman': 'Talisman', 'wand': 'Wand',
        'staff': 'Staff', 'sceptre': 'Sceptre', 'quiver': 'Quiver', 'focus': 'Focus', 'ring': 'Ring', 'amulet': 'Amulet', 'belt': 'Belt', 'tower_shield': 'Tower Shield',
        'buckler': 'Buckler', 'targe': 'Targe', 'crest_shield': 'Crest Shield', 'charm': 'Charm', 'ruby': 'Jewel', 'emerald': 'Jewel', 'sapphire': 'Jewel',
        'life_flask': 'Flask', 'mana_flask': 'Flask'}
RUNE_TAG = {"Kolr's Hunt": 'marksman', "Katla's Gloom": 'decay', "Uhtred's Sidereus": 'chronomancy', "Vorana's Carnage": 'berserking', "Medved's Tending": 'soul', "Thrud's Might": 'destruction'}
LORD_TAG = {'Amanamu': 'amanamu_mod', 'Kurgal': 'kurgal_mod', 'Ulaman': 'ulaman_mod'}
CUR_MIN = {'Greater Orb of Transmutation': 44, 'Greater Orb of Augmentation': 44, 'Perfect Orb of Transmutation': 70, 'Perfect Orb of Augmentation': 70,
           'Greater Regal Orb': 35, 'Perfect Regal Orb': 50, 'Greater Exalted Orb': 35, 'Perfect Exalted Orb': 50, 'Greater Chaos Orb': 35, 'Perfect Chaos Orb': 50}


def nums(s):
    return sorted(re.findall(r'\d+(?:\.\d+)?', s.replace('1초마다', '').replace('1회당', '')))


def class_bases(cls, bases):
    for s in ('body_armour', 'helmet', 'gloves', 'boots'):
        if cls.startswith(s):
            return [b for b in bases if b['type'] == s.replace('_', ' ').title() and b.get('subType') == SUB[cls[len(s) + 1:]]]
    if cls in ('ruby', 'emerald', 'sapphire'):
        return [b for b in bases if b['name'].lower() == cls]
    if cls.endswith('_flask'):
        return [b for b in bases if b['type'] == 'Flask' and b.get('subType') == cls.split('_')[0].title()]
    return [b for b in bases if b['type'] == TYPE[cls]]


class Checker:
    def __init__(self, engine):
        self.e = engine
        self.bases = [b for b in engine.bases() if not b['hidden']]
        self.names = {b['name']: b for b in self.bases}
        self.unique_only = {b['name'] for b in engine.bases() if b['hidden']} - set(self.names)
        self.ess = {x['name']: set(x['mods'].values()) if x['mods'] else set() for x in engine.essences()}
        self.mods = {}

    def families(self, base, extra=()):
        out = defaultdict(list)
        for m in self.e.pool(base, extra)['normal']:
            out[(m['group'], m['type'].lower())].append(m)
        for v in out.values():
            v.sort(key=lambda m: -m['level'])
        return out

    def recipe(self, r, paste=True):
        """-> list of (kind, detail)"""
        bad = []
        if not r['applicable']:
            return bad
        say = lambda k, d: bad.append((k, d))                                   # noqa: E731
        il = r['start']['item_level_min']
        lim = 1 if r['slot'] in ('flask', 'charm') else 2 if r['slot'] == 'jewel' else 3
        if lim != r['affix_plan']['limit_each_side']:
            say('limit', f'{r["affix_plan"]["limit_each_side"]} written, {lim} in game')
        side = Counter(t['side'] for t in r['targets'])
        if max(side.values()) > lim or set(side) - {'prefix', 'suffix'}:
            say('too_many_on_a_side', dict(side))
        for k in ('desecrated', 'crafted'):
            if sum(t['source'] == k for t in r['targets']) > 1:
                say(f'two_{k}', '')
        for k, v in r['cost'].get('materials_one_pass', {}).items():
            if CUR_MIN.get(k, 0) > il:
                say('item_level_below_currency', f'{k} needs {CUR_MIN[k]}, item level {il}')
        cand = [(b['name'], b['class']) for b in r.get('base_candidates', [])]
        have = {c for _b, c in cand}
        for c in r['classes']:
            if c not in have:
                bs = [b for b in class_bases(c, self.bases) if not (b['tags'] or {}).get('not_for_sale')]
                if bs:
                    cand.append((max(bs, key=lambda b: (b['level'], b['name']))['name'], c))
                else:
                    say('no_base', c)
        for name, cls in cand:
            b = self.names.get(name)
            if not b:
                say('unique_only_base' if name in self.unique_only else 'unknown_base', name)
                continue
            if b not in class_bases(cls, self.bases):
                say('base_of_other_class', f'{name}: {b["type"]}/{b.get("subType")} is not {cls}')
            for c in r.get('base_candidates', []):
                if c['name'] == name and c['base_level'] != b['level']:
                    say('base_level', f'{name}: {c["base_level"]} written, {b["level"]} in PoB')
            fam, used, item = self.families(name), Counter(), []
            for t in r['targets']:
                what = f'{name}: {t["key"]}'
                if t['source'] in ('normal', 'rune_unlocked'):
                    g = (t.get('group_by_class') or {}).get(cls) or t.get('group')
                    if t.get('group_by_class') and cls not in t['group_by_class']:
                        say('target_missing_for_class', what)
                        continue
                    pool = fam
                    if t['source'] == 'rune_unlocked':
                        tag = RUNE_TAG.get(t['rune'])
                        if tag is None or (g, t['side']) in fam:
                            say('rune_not_needed_or_unknown', what)
                        pool = self.families(name, (tag,)) if tag else fam
                    tiers = pool.get((g, t['side']))
                    if not tiers:
                        other = [s for (x, s) in pool if x == g]
                        raw = {m for m in self.e.pool(name)['raw']}
                        gen = [m for m in raw if self.m(m)['group'] == g]
                        say('wrong_side' if other else 'genesis_only' if gen else 'cannot_spawn', what)
                        continue
                    n = int(re.search(r'(\d+)등급$', t['accept_tiers'])[1])
                    if len(tiers) != t['tiers_total'] and not t.get('group_by_class'):
                        say('tier_count', f'{what}: {t["tiers_total"]} written, {len(tiers)} in PoB')
                    if n > len(tiers):
                        say('accepts_missing_tier', f'{what}: 1~{n} of {len(tiers)}')
                        continue
                    low = tiers[n - 1]
                    if not t.get('group_by_class'):
                        lo = min(m['level'] for m in tiers[:n])
                        if lo != t['min_mod_level'] or tiers[0]['level'] != t['top_mod_level']:
                            say('mod_level', f'{what}: {t["min_mod_level"]}/{t["top_mod_level"]} written, {lo}/{tiers[0]["level"]} in PoB')
                        if nums(' '.join(low['lines'])) != nums(t['ko']) or nums(' '.join(tiers[0]['lines'])) != nums(t['best_ko']):
                            say('values', f'{what}: "{t["ko"]}" vs {low["lines"]} / "{t["best_ko"]}" vs {tiers[0]["lines"]}')
                    if low['level'] > il:
                        say('item_level_below_mod', f'{what}: needs {low["level"]}, item level {il}')
                    used[g] += 1
                    best = next((m for m in tiers[:n] if m['level'] <= r['start']['item_level_ideal']), low)
                    item.append({'id': best['id'], 'side': t['side'], 'rune': t['source'] == 'rune_unlocked'})
                elif t['source'] == 'desecrated':
                    hit = next((m for m in self.e.pool(name)['desecrated'] if m['id'] == t['mod_id']), None)
                    if not hit:
                        say('desecrated_cannot_spawn', what)
                        continue
                    if hit['type'].lower() != t['side']:
                        say('wrong_side', what)
                    if t.get('lord') and LORD_TAG[t['lord']] not in hit['tags']:
                        say('wrong_lord', what)
                    if hit['level'] > il:
                        say('item_level_below_mod', f'{what}: needs {hit["level"]}, item level {il}')
                    used[hit['group']] += 1
                    item.append({'id': hit['id'], 'side': t['side'], 'flag': 'Desecrated'})
                else:
                    ids = self.ess.get(t['currency'])
                    if ids is None:
                        item.append({'side': t['side'], 'flag': 'Crafted', 'affix': '', 'lines': [t['en']]})      # alloys are not in PoB2
                        self.not_in_pob.add(t['currency'])
                    else:
                        m = next((self.m(i) for i in ids if self.m(i) and nums(' '.join(self.m(i)['lines'])) == nums(t['en'])), None)
                        if not m:
                            say('essence_values', f'{what}: {t["en"]}')
                            continue
                        if m['type'] and m['type'].lower() != t['side']:
                            say('wrong_side', what)
                        used[m['group']] += 1
                        item.append({'id': m['id'], 'side': t['side'], 'flag': 'Crafted'})
            for g, k in used.items():
                if k > 1:
                    say('same_group_twice', f'{name}: {g}')
            if paste and item:
                rar = 'MAGIC' if lim == 1 else 'RARE'
                p = self.e.paste(name, item, rar, r['start']['item_level_ideal'])
                if 'error' in p:
                    say('paste_failed', f'{name}: {p["error"]}')
                    continue
                self.pasted += 1
                if len(p['prefix']) > p['prefixLimit'] or len(p['suffix']) > p['suffixLimit'] or side['prefix'] > p['prefixLimit'] or side['suffix'] > p['suffixLimit']:
                    say('paste_over_limit', f'{name}: {dict(side)} vs {p["prefixLimit"]}+{p["suffixLimit"]}')
                lost = [w for w in p['want'] if w not in p['lines']]
                if lost:
                    say('paste_line_lost', f'{name}: {lost}')
                if not p['modlist']:
                    say('paste_calc_error', name)
                got = [self.m(i) for i in p['prefix'] + p['suffix']]           # PoB finds a mod by side + affix name, and some mods share one: compare those
                for m in item:
                    if m.get('id') and not m.get('flag') and not m['rune'] and (self.m(m['id'])['type'], self.m(m['id'])['affix']) not in [(x['type'], x['affix']) for x in got if x]:
                        say('paste_other_mod', f'{name}: {m["id"]} -> {p["prefix"] + p["suffix"]}')
                self.uncounted.update(re.sub(r'\d+(\.\d+)?', '#', x) for x in p['unread'])
        return bad

    def m(self, mid):
        if mid not in self.mods:
            self.mods[mid] = self.e.mod(mid)
        return self.mods[mid]

    not_in_pob, uncounted, pasted = set(), Counter(), 0

    def pools(self, groups):
        """our per-class pool list against every base of that class"""
        bad, n = [], 0
        for c, d in groups['classes'].items():
            ours = {i for v in d['pool'].values() for i in v}
            bs = [b for b in class_bases(c, self.bases) if not (b['tags'] or {}).get('not_for_sale') and not (b['tags'] or {}).get('demigods')]
            if not bs:
                bad.append(('class_without_base', c))
            seen = set()
            for b in bs:
                n += 1
                p = self.e.pool(b['name'])
                pob = {m['id'] for m in p['normal']}
                seen |= pob
                if pob - ours:
                    bad.append(('mod_missing_in_ours', f'{c} / {b["name"]}: {sorted(pob - ours)[:4]} ({len(pob - ours)})'))
                if ours - pob:
                    bad.append(('mod_not_on_this_base', f'{c} / {b["name"]}: {sorted(ours - pob)[:4]} ({len(ours - pob)})'))
                des = {m['id'] for m in p['desecrated']}
                if des - set(d['desecrated']):
                    bad.append(('desecrated_missing_in_ours', f'{c} / {b["name"]}: {sorted(des - set(d["desecrated"]))[:4]} ({len(des - set(d["desecrated"]))})'))
                if {m['id'] for m in p['blood']} != set(d['bloodmark']):
                    bad.append(('bloodmark_differs', f'{c} / {b["name"]}'))
            if ours - seen:
                bad.append(('mod_on_no_base', f'{c}: {sorted(ours - seen)[:5]}'))
        for i, m in groups['mods'].items():
            x = self.m(i)
            if not x:
                bad.append(('unknown_mod', i))
            elif (x['type'].lower(), x['group'], x['level']) != (m['side'], m['group'], m['level']) or [l.replace('\n', ' / ') for l in x['lines']] != m['en']:
                bad.append(('mod_text', i))
        return bad, n


def load(n):
    return json.loads((D / n).read_text(encoding='utf-8'))


if __name__ == '__main__':
    ap = argparse.ArgumentParser()
    ap.add_argument('--pob', required=True)
    ap.add_argument('--out')
    a = ap.parse_args()
    from pob_engine import Engine
    ck = Checker(Engine(a.pob))
    R = load('recipes.json')['recipes']
    res = {r['id']: ck.recipe(r) for r in R}
    rows = [(k, *x) for k, v in res.items() for x in v]
    pbad, nb = ck.pools(load('mod_groups.json'))
    print('PoB', ck.e.version, '| recipes', len(R), 'applicable', sum(r['applicable'] for r in R), 'with a problem', sum(bool(v) for v in res.values()), '| finished items pasted', ck.pasted)
    for k, n in Counter(x[1] for x in rows).most_common():
        print(' ', k, n, '| e.g.', next((x[0], x[2]) for x in rows if x[1] == k))
    print('pools: bases', nb, 'problems', len(pbad), Counter(k for k, _d in pbad))
    seen = Counter()
    for k, d in pbad:
        seen[k] += 1
        if seen[k] <= 6:
            print('  ', k, d)
    print('not in PoB data:', sorted(ck.not_in_pob)); print('read but not used in PoB maths:', len(ck.uncounted), ck.uncounted.most_common(8))
    if a.out:
        Path(a.out).write_text(json.dumps({'pob': ck.e.version, 'recipes': len(R), 'pasted_items': ck.pasted, 'problems': rows, 'pool_problems': pbad,
                                           'not_in_pob': sorted(ck.not_in_pob), 'read_but_not_calculated': dict(ck.uncounted)}, ensure_ascii=False, indent=1) + '\n', encoding='utf-8')
