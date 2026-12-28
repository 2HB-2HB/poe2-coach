"""Do the two checkers catch mistakes? Each row breaks one correct recipe on purpose and names the finding that has to appear.

    python tests/selftest.py --pob <PathOfBuilding-PoE2>/src [--out tests/results_selftest.json]
"""
import argparse
import copy
import json
import random
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import pob_check as pc                          # noqa: E402
import step_sim as ss                           # noqa: E402

TJ = pc.load('templates.json')
R = {r['id']: r for r in pc.load('recipes.json')['recipes']}
G = pc.load('mod_groups.json')
BOW, RING, AMU, BELT, HELM = 'bow.physical_attack.high', 'ring.life_res.high', 'amulet.melee_level.high', 'belt.life_res.mid', 'helmet.defence_res.mid'
T02, T03, T04, T05, T06, T07, T09, T10, T17, T18, T19 = (next(t['id'] for t in TJ['templates'] if t['id'].startswith(x + '_')) for x in 'T02 T03 T04 T05 T06 T07 T09 T10 T17 T18 T19'.split())


def tgt(r, i, **k):
    r['targets'][i].update(k)


def before(r, x, new):
    i = r['route'].index(x)
    r['route'].insert(i, new)
    r['route_steps'] = {str(int(k) + (int(k) >= i)): v for k, v in r.get('route_steps', {}).items()}


def swap(r, a, b):
    i, j = r['route'].index(a), r['route'].index(b)
    r['route'][i], r['route'][j] = r['route'][j], r['route'][i]


def extra(r, side, n):
    pool = [k.split('|')[0] for k in G['classes'][r['classes'][0]]['pool'] if k.endswith(side)]
    have = {t.get('group') for t in r['targets']}
    base = next(t for t in r['targets'] if t['source'] == 'normal')
    for g in [g for g in pool if g not in have][:n]:
        r['targets'].append({**copy.deepcopy(base), 'key': g, 'group': g, 'side': side})


POB = [   # what was broken, recipe, how, finding expected from pob_check.py
    ('고유 아이템 전용 베이스', AMU, lambda r: r['base_candidates'][0].update(name='Scarlet Pendant'), 'unique_only_base'),
    ('없는 베이스', BOW, lambda r: r['base_candidates'][0].update(name='Wooden Banana'), 'unknown_base'),
    ('다른 부위의 베이스', BOW, lambda r: r['base_candidates'][0].update(name='Gold Ring'), 'base_of_other_class'),
    ('접두·접미를 뒤바꿈', BOW, lambda r: tgt(r, 0, side='suffix'), 'wrong_side'),
    ('그 부위에 안 붙는 옵션', BOW, lambda r: tgt(r, 0, group='MovementVelocity'), 'cannot_spawn'),
    ('창세수 전용 옵션을 일반 옵션으로', BELT, lambda r: tgt(r, 0, group='MinionLife', side='prefix'), 'genesis_only'),
    ('옵션 레벨보다 낮은 아이템 레벨', BOW, lambda r: r['start'].update(item_level_min=40), 'item_level_below_mod'),
    ('재화 최소 레벨보다 낮은 아이템 레벨', BOW, lambda r: r['start'].update(item_level_min=40), 'item_level_below_currency'),
    ('한쪽에 4줄', BOW, lambda r: extra(r, 'prefix', 3), 'too_many_on_a_side'),
    ('같은 그룹 두 번', RING, lambda r: r['targets'].append(copy.deepcopy(r['targets'][0])), 'same_group_twice'),
    ('훼손 옵션 두 줄', 'bow.fire_attack.low', lambda r: r['targets'].extend([{'key': 'x', 'source': 'desecrated', 'side': 'prefix', 'mod_id': 'none', 'required': False}] * 2), 'two_desecrated'),
    ('틀린 수치', BOW, lambda r: tgt(r, 0, best_ko='물리 피해 (999-1200)% 증가'), 'values'),
    ('틀린 옵션 레벨', BOW, lambda r: tgt(r, 0, top_mod_level=12), 'mod_level'),
    ('룬 전용 옵션을 일반 옵션으로', 'gloves.projectile_level.low', lambda r: tgt(r, 0, source='normal'), 'cannot_spawn'),
    ('주얼에 6줄 한도', 'jewel.attack.mid', lambda r: r['affix_plan'].update(limit_each_side=3), 'limit'),
]
STEP = [  # what was broken, recipe, how, text expected in step_sim.py's finding
    ('분열 뒤에 제련의 징표', BOW, lambda r: r['route'].insert(r['route'].index(T07), T10), 'fractured modifier'),
    ('옵션 3개로 분열의 오브', BOW, lambda r: r['route_steps']['2'].update(fill_to_mods=3), 'needs 4 modifiers'),
    ('옵션 5개까지 채우고 분열', BOW, lambda r: r['route_steps'].pop('2'), 'fracture_with_more_than_4'),
    ('상위 에센스 뒤에 합금', 'helmet.defence_res.low', lambda r: (r['params'].update(crafted='Adaptive Alloy'), before(r, T05, T06)), 'second crafted'),
    ('희귀 아이템에 상위 에센스', 'bow.fire_attack.low', lambda r: before(r, T05, T02), 'needs Magic'),
    ('흰 아이템에 제왕의 오브', BOW, lambda r: r['route'].pop(0), 'needs Magic'),
    ('축성한 뒤에 품질', BOW, lambda r: swap(r, T17, T18), 'sanctified'),
    ('훼손 두 번', BOW, lambda r: before(r, T17, T05), 'second desecrated'),
    ('방어구에 군주 징조', HELM, lambda r: r['params'].update(lord_omen='Omen of the Sovereign'), 'lord omen'),
    ('반지에 갈비뼈', RING, lambda r: r['params'].update(bone='Preserved Rib'), 'does not fit'),
    ('허리띠에 금 징표', BELT, lambda r: r['params'].update(mark='Auric Gold'), 'does not fit'),
    ('레벨 65 이상에 갉힌 뼈', RING, lambda r: r['params'].update(bone='Gnawed Collarbone'), 'gnawed bone'),
    ('레벨 65 이상에 기본 징표', BELT, lambda r: (r['start'].update(item_level_min=70), r['params'].update(mark='Scarlet Hide')), 'basic mark'),
    ('자물쇠 건 뒤 품질 작업', BOW, lambda r: before(r, T17, T19), 'Lock'),
    ('반지에 숫돌·소켓', RING, lambda r: before(r, T18, T17), 'quality on this slot'),
    ('에센스와 같은 옵션을 이미 산 베이스', 'bow.fire_attack.mid', lambda r: r['start'].update(keep_mods=[next(t['key'] for t in r['targets'] if t.get('group') == r['params']['_essence_group'])]), 'already has a modifier of that group'),
    ('룬부터 끼우고 베이스를 삼', 'gloves.projectile_level.mid', lambda r: r['route'].insert(0, r['route'].pop(1)), 'already done on an item'),
    ('완벽한 엑잘보다 낮은 아이템 레벨', BOW, lambda r: r['start'].update(item_level_min=45), 'needs modifier level'),
    ('피의 징표를 레벨 60에', 'bow.physical_attack.mid', lambda r: next(a for a in r['alternative_routes'] if a['route'][0].startswith('T11')).pop('item_level_min'), 'item level 65'),
    ('비워 둔 칸이 있는데 카오스로 고침', BOW, lambda r: [v.pop('repair_with', None) for v in r['route_steps'].values()], 'chaos may add'),
    ('빈칸 채우는 단계를 빠뜨림(필수 옵션이 안 붙음)', BOW, lambda r: [r['route'].pop(r['route'].index(T07) + 1) for _ in range(2)], 'misses a required'),
]
TEMPLATE = [   # broken templates
    ('실패했을 때 할 일이 없음', lambda T: T[T04]['steps'][1].update(on_fail=[]), 'without a next action'),
    ('없는 템플릿으로 보냄', lambda T: T[T04]['steps'][1]['on_fail'][0].update(then='T99로'), 'unknown template'),
    ('분열 뒤에 징표로 고치라고 함', lambda T: T[T04]['steps'][1]['on_fail'][0].update(then='T10으로 징표 표시'), 'marks are impossible'),
]


if __name__ == '__main__':
    ap = argparse.ArgumentParser()
    ap.add_argument('--pob', required=True)
    ap.add_argument('--out')
    a = ap.parse_args()
    from pob_engine import Engine
    ck, rng, rows = pc.Checker(Engine(a.pob)), random.Random(7), []
    allr = copy.deepcopy(R)
    ss.prepare(list(allr.values()), G)
    T = {t['id']: t for t in TJ['templates']}
    flat = lambda x: ' '.join(map(str, x)).replace('_', ' ')                                  # noqa: E731
    clean = {}
    for name, rid, fn, want in POB:
        clean.setdefault(('pob', rid), ck.recipe(copy.deepcopy(R[rid])))
        r = copy.deepcopy(R[rid])
        fn(r)
        got = ck.recipe(r)
        rows.append(('PoB', name, want, any(k == want for k, _d in got), sorted({k for k, _d in got})))
    for name, rid, fn, want in STEP:
        clean.setdefault(('step', rid), ss.check(copy.deepcopy(allr[rid]), T, 40, rng))
        r = copy.deepcopy(allr[rid])
        fn(r)
        got = [flat(x[1:]) for x in ss.check(r, T, 40, rng)]
        rows.append(('단계', name, want, any(want.replace('_', ' ') in x for x in got), got[:3]))
    for name, fn, want in TEMPLATE:
        B = copy.deepcopy(T)
        fn(B)
        got = [flat(x) for x in ss.structure(B, TJ['recovery_table'])] + [flat(x[1:]) for x in ss.check(copy.deepcopy(allr[BOW]), B, 40, rng)]
        rows.append(('템플릿', name, want, any(want in x for x in got), got[:3]))
    ok = sum(x[3] for x in rows)
    dirty = {k: v for k, v in clean.items() if v}
    print(f'broken on purpose {len(rows)}, caught {ok}; the same recipes unbroken: {len(clean)} checked, {len(dirty)} flagged')
    for x in rows:
        print(' ', 'ok  ' if x[3] else 'MISS', *x[:3], '' if x[3] else x[4], sep=' | ')
    if dirty:
        print(dirty)
    if a.out:
        Path(a.out).write_text(json.dumps({'broken': len(rows), 'caught': ok, 'clean_flagged': len(dirty), 'rows': [dict(zip(('checker', 'mistake', 'expected', 'caught'), x)) for x in rows]}, ensure_ascii=False, indent=1) + '\n', encoding='utf-8')
    sys.exit(ok != len(rows) or bool(dirty))
