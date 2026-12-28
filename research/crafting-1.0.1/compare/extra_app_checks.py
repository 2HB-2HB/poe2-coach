"""Checks added while the two studies were compared (the first 37 are in tests/rules_check.py and are not changed here).

    python compare/extra_app_checks.py --app <repo>/app --pob <PathOfBuilding-PoE2>/src --label "2.6.1 (02a6fa0)" --out compare/results_app_extra_2.6.1.json"""
import json
import re
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / 'tests'))
args = sys.argv[1:]
pob = args[args.index('--pob') + 1]
i = args.index('--pob')
sys.argv = [sys.argv[0]] + args[:i] + args[i + 2:]
import rules_check as rc        # noqa: E402

rc.CHECKS.clear()
check, sim, moddb, random = rc.check, rc.sim, rc.moddb, rc.random


def bow():
    return rc.rare('Gemini Bow', ['LocalPhysicalDamagePercent', 'LocalPhysicalDamage', 'LocalIncreasedPhysicalDamagePercentAndAccuracyRating', 'LocalIncreasedAttackSpeed', 'LocalCriticalStrikeChance', 'LocalCriticalStrikeMultiplier'])


@check('X1', '붙을 쪽이 꽉 차면 그 쪽에서만 지움', '접두 3 + 접미 3인 활에 완벽한 전투의 에센스(접미), 징조 없음', '접미 하나가 바뀌고 접두는 그대로', 'https://mobalytics.gg/poe-2/guides/essences', 'guide')
def _():
    n = {'ok': 0, 'prefix_lost': 0, 'refused': 0}
    for k in range(300):
        it = bow()
        try:
            sim.use(it, 'essence', random.Random(k), essence=rc.ess('Gemini Bow', 'Perfect Essence of Battle'))
            n['ok' if sum(r.side == 'prefix' for r in it.mods) == 3 else 'prefix_lost'] += 1
        except sim.SimError as e:
            n['refused'] += 1
            n['why'] = str(e)
    return n['ok'] == 300, n


@check('X2', '균열의 에센스가 제작 칸을 씀', '균열의 에센스를 쓴 반지에 다른 제작 옵션(완벽한 에센스)', '두 번째는 거절', 'https://poe2db.tw/us/Crafted_Modifiers', 'game_text')
def _():
    names = [e['name'] for e, _m in moddb.essences_for(moddb.base('Ruby Ring')) if sim.is_perfect(e)]
    other = [x for x in names if x != 'Essence of the Breach']
    if 'Essence of the Breach' not in names:
        raise rc.Unsupported('반지에 균열의 에센스가 없음')
    got = {}
    for name in other:
        for k in range(40):
            it = rc.rare('Ruby Ring', ['IncreasedLife', 'FireResistance', 'ColdResistance'])
            try:
                sim.use(it, 'essence', random.Random(k), essence=rc.ess('Ruby Ring', 'Essence of the Breach'))
                sim.use(it, 'essence', random.Random(k), essence=rc.ess('Ruby Ring', name))
                got[name] = '허용됨'
                break
            except sim.SimError as e:
                got[name] = f'거절: {e}'
    return not any(v == '허용됨' for v in got.values()), got


@check('X3', '베이스마다 막힌 스킬 레벨 옵션', '완드·지팡이 베이스 전부의 일반 옵션 묶음', 'PoB2 1.0.1과 같음', 'PoB2 Data/Bases 태그', 'game_data')
def _():
    from pob_engine import Engine
    e = Engine(pob)
    bad, n = {}, 0
    for b in moddb._data()['bases'].values():
        if b.type not in ('Wand', 'Staff'):
            continue
        p = e.pool(b.name)
        if not p:
            continue
        n += 1
        mine = {m.group for m, _w in sim.candidates(sim.SimItem(b.name, 100, 'Rare'), 'prefix')}
        real = {m['group'] for m in p['normal'] if m['type'] == 'Prefix'}
        if mine != real:
            bad[b.name] = [sorted(mine - real), sorted(real - mine)]
    return not bad, bad or f'{n}개 베이스 모두 같음'


@check('X4', '마법 아이템에 연금술을 쓰면 옛 옵션은 없어짐', '마법 반지에 연금술의 오브', '되고, 옛 옵션을 잃는다고 알림', 'https://conquestcapped.com/guides/path-of-exile-2/crafting/', 'guide')
def _():
    it = sim.SimItem('Ruby Ring', 82, 'Magic')
    it.mods.append(rc.rolled(rc.mod('Ruby Ring', 'FireResistance')))
    no, why = rc.refused(lambda: sim.use(it, 'alchemy', random.Random(1)))
    return not no, why


@check('X5', '마지막 칸을 없애는 두 줄 엑잘', '접두 2칸이 비고 쿠르갈 훼손이 필수일 때 추천 목록 전체', '상위 찬미(2개 추가)가 목록에 없거나 "이 칸이 없어진다"고 알림', 'user-pearl-ring-01', 'confirmed')
def _():
    p = rc.pearl([rc.CHAOS, rc.CAST, rc.FIRE, rc.COLDR])
    two = [(n + 1, o.key, '남겨요' in (o.note or '')) for n, o in enumerate(p.options) if 'greater_exaltation' in o.key]
    return all(w for _n, _k, w in two), two


@check('X6', '옵션 수치가 1.0.1인지', '앱 옵션 데이터 전체를 PoB2 1.0.1과 비교', '글과 레벨이 모두 같음', 'PoB2 v0.28.1', 'game_data')
def _():
    from pob_engine import Engine
    from pob_check import Checker
    ck = Checker(Engine(pob))
    num = lambda s: re.findall(r'\d+(?:\.\d+)?', s)      # noqa: E731
    diff, gone, n = [], [], 0
    for m in datastore_mods():
        if m['table'] in ('ModRunes', 'ModCorrupted'):      # not loaded by our checker
            continue
        q = ck.m(m['id'])
        if not q:
            gone.append(m['id'])
            continue
        n += 1
        if int(m.get('level') or 0) != int(q['level'] or 0) or num(' '.join(m['lines'])) != num(' '.join(q['lines'])):
            diff.append(m['id'])
    return not diff and not gone, {'compared': n, 'different': len(diff), 'not_in_1.0.1': len(gone), 'examples': diff + gone}


def datastore_mods():
    return rc.datastore.pob_items()['mods']


if __name__ == '__main__':
    rc.main()
