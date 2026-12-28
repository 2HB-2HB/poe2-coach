"""Run the 15 methods of round 6: step checker (believing the captions / not believing them), one rule off at a time, broken methods, PoB2 data.

    python round6/run_sim.py [--pob <PathOfBuilding-PoE2>/src] [--out round6/results_sim.json]

Without --pob the PoB part is skipped. The counts of runs are NOT odds: wanted modifiers are taken on purpose now and then (see sim_core.py)."""
import argparse
import json
import random
import sys
from collections import Counter
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE), str(HERE.parent / 'tests')]
import plans                                      # noqa: E402
from sim_core import DISTRUST, MODS, RULES, Item, Refused, Stop          # noqa: E402

RUNS = 600


def run(plan, distrust=(), runs=RUNS, broken=None, keep=0):
    """-> refusals, issues, planned stops, finished runs, rules used, finished items"""
    _, _, cls, il, fn = plan
    ref, iss, stop, done, used, items = Counter(), Counter(), Counter(), 0, set(), []
    for s in range(runs):
        it = Item(cls, il, random.Random(s), distrust)
        if broken:
            broken(it)
        try:
            fn(it)
            done += 1
            if len(items) < keep:
                items.append(it)
        except Stop as e:
            stop[str(e)] += 1
        except Refused as e:
            ref[str(e)] += 1
        used |= it.used
        iss.update(' '.join(map(str, i[:2])) for i in it.issues)
    return ref, iss, stop, done, used, items


def variants():
    for p in plans.PLANS:
        yield p, 'written', p
        if p[:2] in plans.FIXED and plans.FIXED[p[:2]]:
            yield p, 'corrected', (*p[:4], plans.FIXED[p[:2]])


def final(p):
    f = plans.FIXED.get(p[:2], p[4])
    return f and (*p[:4], f)


def steps():
    rows = []
    for p, which, q in variants():
        ref, iss, stop, done, used, _ = run(q)
        r2, i2, _s, _d, _u, _i = run(q, DISTRUST)
        need = sorted(k[5:] for k in r2 if k.startswith('rule:'))
        # a rule can also be needed without a refusal: distrusting it lets the item lose something
        need = sorted(set(need) | (used & set(DISTRUST)))
        rows.append({'method': p[0], 'case': p[1], 'text': which, 'ok_if_captions_are_right': not ref and not iss and done > 0,
                     'ok_with_independent_rules_only': not r2 and not i2 and not need, 'needs_unconfirmed_rules': need,
                     'independent_rules_used': sorted(used - set(DISTRUST)), 'refused': dict(ref), 'issues': dict(iss), 'planned_stops': sorted(stop)})
    return rows


def ablation():
    out = {}
    for r in RULES:
        hit = {}
        for q in filter(None, map(final, plans.PLANS)):
            ref, iss, stop, _d, used, _ = run(q, (r,), 200)
            if r in used and (ref or iss):
                hit.setdefault(q[0], set()).update([*ref, *iss])
        out[r] = {'basis': RULES[r][0], 'text': RULES[r][1], 'for': RULES[r][2], 'against': RULES[r][3], 'methods_that_stop': {k: sorted(v) for k, v in hit.items()}}
    return out


# ---- broken on purpose: (what, method, case start, how, text that has to appear)
def patch(name, f):
    """replace a step: f(item, original step, *arguments)"""
    def go(it):
        old = getattr(it, name)
        setattr(it, name, lambda *a, **k: f(it, old, *a, **k))
    return go


def once(name, f):
    """run f(item) just before the first call of that step"""
    def go(it):
        old, state = getattr(it, name), []

        def new(*a, **k):
            if not state:
                state.append(1)
                f(it)
            return old(*a, **k)
        setattr(it, name, new)
    return go


def after(name, f):
    def go(it):
        old = getattr(it, name)

        def new(*a, **k):
            x = old(*a, **k)
            f(it, x)
            return x
        setattr(it, name, new)
    return go


def arg(name, **over):
    return patch(name, lambda it, old, *a, **k: old(*a, **{**k, **over}))


def unmarked(it, side=None):
    return next(m for m in it.mods if not m['mark'] and not m['frac'] and side in (None, m['side']))


BROKEN = [
    ('분열의 오브 뒤에 징표를 찍음', 'V01', '양손검, 제련 징표 2개', after('fracture', lambda it, x: it.mark(unmarked(it))), 'mark on an item with a fractured modifier'),
    ('분열의 오브를 두 번', 'V01', '양손검, 제련 징표 2개', after('fracture', lambda it, x: it.fracture()), 'has a fractured modifier'),
    ('세 줄에서 분열의 오브', 'V01', '양손검, 제련 징표 2개', once('fracture', lambda it: it.mods.remove(it.on('suffix')[-1])), 'fracturing orb needs 4'),
    ('재련을 두 번', 'V01', '양손검, 제련 징표 2개', after('reforge', lambda it, x: type(it).reforge(it)), 'reforge without a mark'),
    ('레벨 82에 기본 징표', 'V01', '양손검, 제련 징표 2개', patch('mark', lambda it, old, m, grade='Greater', kind='forge': old(m, 'Basic', kind)), 'basic mark above item level 64'),
    ('피의 징표를 접두에', 'V01', '양손검, 제련 1개 + 피 약병 1개', once('mark', lambda it: type(it).mark(it, it.on('prefix')[0], 'Greater', 'blood')), 'suffix only'),
    ('피의 징표 두 개', 'V01', '양손검, 제련 1개 + 피 약병 1개', patch('mark', lambda it, old, m, grade='Greater', kind='forge': old(m, grade, 'blood')), 'one bloodmark'),
    ('지킬 줄에 징표', 'V01', '양손검, 제련 징표 2개', once('mark', lambda it: type(it).mark(it, next(m for m in it.mods if m['key']))), 'marked_a_wanted_line'),
    ('훼손 위에 또 훼손', 'V02', '무기 접미', after('reveal', lambda it, x: None if x[1] else it.bone('Preserved', 'suffix')), 'second desecrated modifier'),
    ('목걸이에 없는 합금', 'V02', '목걸이 접두(정신력)', patch('essence', lambda it, old, n, *a, **k: old('Protective Alloy', *a, **k)), 'does nothing on amulet'),
    ('장갑 접미를 접두에 붙는 합금으로 지움', 'V02', '장갑 접미', patch('essence', lambda it, old, n, *a, **k: old('Sovereign Alloy', *a, **k)), 'undeclared_loss Sovereign Alloy'),
    ('제작 옵션을 하나 더 얹음', 'V02', '무기 접미', after('essence', lambda it, x: type(it).essence(it, 'Prismatic Alloy')), 'second crafted modifier'),
    ('공개 안 한 줄에 징표', 'V07', '장화', after('bone', lambda it, x: it.mark(x)), 'unrevealed'),
    ('꽝마다 바로 재련', 'V07', '장화', after('mark', lambda it, x: it.reforge()), 'mark on an item with a fractured modifier'),
    ('레벨 82에 갉아먹힌 뼈', 'V07', '장화', patch('bone', lambda it, old, kind='Preserved', *a, **k: old('Gnawed', *a, **k)), 'gnawed bone above item level 64'),
    ('뼈 없이 공개', 'V07', '장화', once('bone', lambda it: it.reveal()), 'nothing to reveal'),
    ('말소의 징조를 빼먹음', 'V03', '+4 목걸이 접두', arg('orb', erase=None), 'undeclared_loss chaos'),
    ('절사의 징조를 빼먹음', 'V04', '단검 접미', arg('orb', whittle=False), 'undeclared_loss chaos'),
    ('희귀로 만든 뒤 상위 에센스', 'V06', '양손검 마법 단계', once('essence', lambda it: it.orb('regal')), 'essence: item is Rare, needs Magic'),
    ('레벨 82 베이스에 등급 상승 징표', 'V08', '집중구 레벨 33', lambda it: setattr(it, 'ilvl', 82), 'upgrading mark above item level 35'),
    ('최고 등급 줄에 등급 상승 징표', 'V08', '집중구 레벨 33', once('mark', lambda it: type(it).mark(it, it.get('GlobalIncreaseSpellSkillGemLevel'), 'Greater', 'up')), 'cannot be upgraded'),
    ('레벨 35에 완벽한 엑잘', 'V08', '셉터 레벨 35', patch('orb', lambda it, old, kind, grade='', *a, **k: old(kind, 'Perfect', *a, **k)), 'currency needs item level 50'),
    ('심연의 에센스 없이 다섯 줄을 분열', 'V09', '단검 접두 3 + 접미 2', lambda it: (setattr(it, 'essence', lambda *a, **k: None), setattr(it, 'bone', lambda *a, **k: None)), 'fracture_with_more_than_4'),
    ('심연의 에센스를 좋은 접두 쪽에', 'V09', '단검 접두 3 + 접미 2', patch('essence', lambda it, old, n, c=None, *a, **k: old(n, 'prefix', *a, **k)), 'undeclared_loss Essence of the Abyss'),
    ('아스트리드 룬 없이 두 번째 제작 옵션', 'V10', '지팡이 + 천공의 합금', lambda it: setattr(it, 'astrid', lambda: None), 'second crafted modifier'),
    ('결정화의 징조를 빼먹음', 'V10', '지팡이 + 천공의 합금', patch('essence', lambda it, old, n, c=None, *a, **k: old(n, None, *a, **k)), 'undeclared_loss Celestial Alloy'),
    ('접미를 안 채우고 뼈', 'V11', '장화', once('bone', lambda it: [it.mods.remove(m) for m in it.on('suffix')[1:]]), 'bone went to a suffix'),
    ('결정화의 징조 방향이 반대', 'V12', '+3 근접 목걸이', patch('essence', lambda it, old, n, c=None, *a, **k: old(n, 'suffix', *a, **k)), 'undeclared_loss Essence of the Breach'),
    ('바꿀 저항이 없는데 유동체', 'V13', '벨트, 저항 한 줄', after('flux', lambda it, x: type(it).flux(it)), 'flux has no resistance to change'),
    ('같은 종류 줄이 있는 베이스에 에센스', 'V14', '덫, 접미 없는 마법 베이스', once('essence', lambda it: (it.mods.clear(), it.buy('LocalPhysicalDamage'))), 'the item already has LocalPhysicalDamage'),
    ('덫에 아스트리드 룬을 안 끼움', 'V14', '덫, 접미 없는 마법 베이스', lambda it: setattr(it, 'astrid', lambda: None), 'second crafted modifier'),
    ('소켓 없는 벨트에 룬', 'V15', '유산 벨트', once('reforge', lambda it: it.astrid()), 'no augment socket'),
    ('타락시킨 뒤 계속 만듦', 'V11', '단검', once('bone', lambda it: setattr(it, 'corrupted', True)), 'corrupted'),
]
WRONG_TEXT = [('V04', '단검 접미'), ('V05', '활 셋째 접두'), ('V09', '단검 접두 2 + 접미 3'), ('V13', '벨트, 저항 두 줄'), ('V15', '유산 벨트')]     # our own mistakes


def selftest():
    P, rows = {p[:2]: p for p in plans.PLANS}, []
    for what, v, case, how, expect in BROKEN:
        q = final(P[v, case])
        seen = lambda r: sorted({x for x in [*r[0], *r[1]] if expect in x})                    # noqa: E731
        try:
            r = run(q, runs=400, broken=how)
            hit = seen(r)
        except Exception as e:                                                             # a crash is not a catch
            hit = []
            print('crash', what, repr(e))
        rows.append({'broken': what, 'method': v, 'expected': expect, 'caught': bool(hit), 'unbroken_is_quiet': not seen(run(q, runs=400))})
    return rows


# ---- PoB2
def pob(path):
    from pob_check import Checker, class_bases, nums
    from pob_engine import Engine
    ck = Checker(Engine(path))
    rows, not_in, total = [], set(), 0
    for p in plans.PLANS:
        q = final(p)
        if not q:
            continue
        cls, il, bad = q[2], q[3], Counter()
        items = run(q, runs=400, keep=60)[5]
        bs = [b for b in class_bases(cls, ck.bases) if not (b['tags'] or {}).get('not_for_sale') and b['level'] <= il]
        base = max(bs, key=lambda b: (b['level'], b['name']))
        pool = ck.e.pool(base['name'])
        ids = {k: {m['id'] for m in pool[k]} for k in ('normal', 'desecrated', 'blood')}
        if any('socket' in i.log for i in items) and not base['sockets']:
            bad['no augment socket on ' + base['name']] += 1
        names = {}
        for it in items:
            out, want = [], Counter()
            for m in it.mods:
                if m['hidden'] or m['abyss']:
                    not_in.add('Essence of the Abyss' if m['abyss'] else 'unrevealed desecrated modifier')
                    continue
                want[m['side']] += 1
                x = next((c for c in it.c['crafted'] if c['name'] == m['id']), None)
                if x:
                    src = ck.ess.get(m['id'])
                    hit = src and next((ck.m(i) for i in src if ck.m(i) and nums(' '.join(ck.m(i)['lines'])) == nums(' '.join(x['en']))), None)
                    if hit:
                        names[m['id']] = 'PoB'
                        if hit['type'] and hit['type'].lower() != m['side']:
                            bad[f'{m["id"]}: wrong side'] += 1
                        out.append({'id': hit['id'], 'side': m['side'], 'flag': 'Crafted'})
                    else:
                        if src:
                            bad[f'{m["id"]}: PoB has no such line'] += 1
                        not_in.add(m['id'])
                        out.append({'side': m['side'], 'flag': 'Crafted', 'affix': '', 'lines': '; '.join(x['en']).split('; ')})
                    continue
                y = ck.m(m['id'])
                kind = 'blood' if m['group'] == 'Bloodmark' else 'normal' if m['id'] in ids['normal'] else 'desecrated'
                if m['id'] not in ids[kind] or (kind == 'desecrated' and not (m['des'] or m['frac'])):
                    bad[f'{m["id"]} cannot be on {base["name"]}'] += 1
                if y['type'].lower() != m['side']:
                    bad[f'{m["id"]}: wrong side'] += 1
                if y['level'] > il and not {'upgrade_past_item_level'} & it.used and kind != 'blood':
                    bad[f'{m["id"]}: level {y["level"]} above item level {il}'] += 1
                out.append({'id': m['id'], 'side': m['side'], **({'flag': 'Desecrated'} if m['des'] else {})})
            r = ck.e.paste(base['name'], out, 'RARE', il)
            total += 1
            if 'error' in r:
                bad['paste: ' + r['error']] += 1
                continue
            if max(want.values()) > 3 or len(r['prefix']) > r['prefixLimit'] or len(r['suffix']) > r['suffixLimit']:
                bad['too many modifiers on one side'] += 1
            for w in r['want']:
                if w not in r['lines']:
                    bad['line lost: ' + w] += 1
            if not r['modlist']:
                bad['calculation error'] += 1
        rows.append({'method': p[0], 'case': p[1], 'base': base['name'], 'items_pasted': len(items), 'essences_found': sorted(names), 'problems': dict(bad)})
    return {'version': ck.e.version, 'items_pasted': total, 'rows': rows, 'not_in_pob_data': sorted(not_in)}


if __name__ == '__main__':
    ap = argparse.ArgumentParser()
    ap.add_argument('--pob')
    ap.add_argument('--out')
    a = ap.parse_args()
    S, A, B = steps(), ablation(), selftest()
    out = {'note': 'run counts are not odds', 'runs_per_plan': RUNS, 'steps': S, 'rules': A, 'broken_on_purpose': B}
    for r in S:
        print(r['method'], r['case'], r['text'], '|', 'ok' if r['ok_if_captions_are_right'] else 'PROBLEM', '|', 'independent' if r['ok_with_independent_rules_only'] else r['needs_unconfirmed_rules'], r['refused'] or '', r['issues'] or '')
    for k, v in A.items():
        print(f'{v["basis"]:12} {k}: {sorted(v["methods_that_stop"])}')
    miss = [r['broken'] for r in B if not r['caught'] or not r['unbroken_is_quiet']]
    print('broken on purpose:', len(B), 'caught', sum(r['caught'] for r in B), 'quiet when unbroken', sum(r['unbroken_is_quiet'] for r in B), miss)
    wrong = {(r['method'], r['case']) for r in S if r['text'] == 'written' and not r['ok_if_captions_are_right']}
    left = [r for r in S if not r['ok_if_captions_are_right'] and (r['text'] == 'corrected' or (r['method'], r['case']) not in WRONG_TEXT)]
    print('own mistakes found:', sorted(wrong), '| still wrong after correction:', len(left))
    fail = bool(miss or left or wrong != set(WRONG_TEXT))
    if a.pob:
        out['pob'] = pob(a.pob)
        n = sum(bool(r['problems']) for r in out['pob']['rows'])
        print('PoB', out['pob']['version'], 'items pasted', out['pob']['items_pasted'], 'rows with a problem', n, [(r['method'], r['case'], r['problems']) for r in out['pob']['rows'] if r['problems']])
        print('not in PoB data:', out['pob']['not_in_pob_data'])
        fail |= bool(n)
    if a.out:
        Path(a.out).write_text(json.dumps(out, ensure_ascii=False, indent=1) + '\n', encoding='utf-8')
    sys.exit(fail)
