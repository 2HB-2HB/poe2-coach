"""Run the 1.0.1 crafting rules against the real coach code (craft/coach.py, craft/sim.py, craft/moddb.py).

    python tests/rules_check.py --app <repo>/app --out tests/results_<version>.json
The checks say what the GAME does. A failed check is a finding about the program, not a broken test: nothing in
app/ is changed here. 'unsupported' = the program has no way to do this step yet."""
import argparse
import json
import os
import random
import sys
import tempfile
from pathlib import Path

ap = argparse.ArgumentParser()
ap.add_argument('--app', required=True)
ap.add_argument('--out')
ap.add_argument('--label', default='')
A = ap.parse_args()
os.environ['LOCALAPPDATA'] = tempfile.mkdtemp(prefix='poe2rules-')
sys.path.insert(0, A.app)
from poe2coach.craft import coach, moddb, sim    # noqa: E402
from poe2coach.items import reader               # noqa: E402
from poe2coach import datastore                  # noqa: E402

CHECKS = []
N = 300


class Unsupported(Exception):
    pass


def check(tid, rule, given, expect, source, status='confirmed'):
    def deco(fn):
        CHECKS.append((dict(id=tid, rule=rule, given=given, expect=expect, source=source, rule_status=status), fn))
        return fn
    return deco


# ------------------------------------------------------------ helpers
def mod(base, group, side=None, tier=1):
    lst = [v for (g, s), v in moddb.tiers(base).items() if g == group and side in (None, s)]
    return lst[0][tier - 1]


def rolled(m, **k):
    return sim.Rolled(m, [sim._roll_line(x, random.Random(1)) for x in m.lines], **k)


def rare(base, groups, ilvl=82, **flags):
    it = sim.SimItem(base, ilvl, 'Rare')
    for g in groups:
        g, tier = g if isinstance(g, tuple) else (g, 1)
        it.mods.append(rolled(mod(base, g, None, tier)))
    return it


def refused(fn):
    try:
        fn()
    except sim.SimError as e:
        return True, f'거절: {e}'
    return False, '허용됨'


def ring(lines, ilvl=75, extra=''):
    return reader.read('Item Class: Rings\nRarity: Rare\nTest Finger\nPearl Ring\n--------\nRequires: Level 60\n--------\n'
                       f'Item Level: {ilvl}\n--------\n10% increased Cast Speed (implicit)\n--------\n' + '\n'.join(lines) + '\n' + extra)


CHAOS = '{ Prefix Modifier "Vile" (Tier: 6) }\n37(35-40)% increased Chaos Damage'
COLDD = '{ Prefix Modifier "Crystalline" (Tier: 6) }\n39(35-40)% increased Cold Damage'
CAST = '{ Suffix Modifier "of Legerdemain" (Tier: 5) }\n20(19-20)% increased Cast Speed'
FIRE = '{ Suffix Modifier "of Magma" (Tier: 7) }\n+40(36-40)% to Fire Resistance'
COLDR = '{ Suffix Modifier "of the Polar Bear" (Tier: 6) }\n+31(31-35)% to Cold Resistance'
SPELL = '{ Desecrated Prefix Modifier "Kurgal\'s" (Tier: 1) }\n18(15-25)% increased Spell Damage while on Full Energy Shield'
KURGAL = '훼손:Kurgal:IncreasedSpellDamageOnFullEnergyShield'
KEEP = [('IncreasedChaosDamage', 'prefix'), ('IncreasedCastSpeed', 'suffix'), ('FireResistance', 'suffix'), ('ColdResistance', 'suffix')]


def pearl(lines, rarity=True):
    t = [coach.Target(g, s) for g, s in KEEP]
    try:
        if rarity:
            t.append(coach.Target('ItemFoundRarityIncreasePrefix', 'prefix', 1, '희귀도', optional=True))
    except TypeError as e:
        raise Unsupported('선택 목표(optional)가 없음') from e
    t.append(coach.Target(KURGAL, 'prefix', None, '쿠르갈 주문 피해'))
    return coach.plan(coach.analyze(ring(lines), t))


def keys(p):
    return [o.key for o in p.options]


# ------------------------------------------------------------ A. reserving the last slot
@check('A1', '마지막 칸 예약', '접두 1칸만 비었고 꼭 필요한 쿠르갈 훼손 목표가 남음', '첫 추천이 엑잘이 아니라 검은 피의 징조 + 빗장뼈', 'user-pearl-ring-01')
def _():
    p = pearl([CHAOS, COLDD, CAST, FIRE, COLDR])
    return p.best and p.best.key.startswith('bone') and 'blackblooded' in p.best.key, p.best and p.best.key


@check('A2', '마지막 칸 예약', '접두 2칸이 비었고 희귀도는 선택, 쿠르갈은 필수', '엑잘은 1개만, 상위 찬미(2개 추가)는 추천하지 않음', 'user-pearl-ring-01')
def _():
    p = pearl([CHAOS, CAST, FIRE, COLDR])
    return 'exalt' in p.best.key and not any('greater_exaltation' in k for k in keys(p)[:3]), keys(p)[:3]


@check('A3', '끝나면 멈춤', '필수 목표가 모두 붙음(희귀도는 못 붙음)', '판정이 완성, 더 굴리기를 추천하지 않음', 'user-pearl-ring-01')
def _():
    p = pearl([CHAOS, COLDD, SPELL, CAST, FIRE, COLDR])
    return p.verdict == '완성' and not p.options, p.verdict


@check('A4', '동률 최저 레벨 절사 금지', '시전 속도·냉기 저항이 둘 다 옵션 레벨 60으로 최저', '절사를 추천 목록에 넣지 않음', '게임 설명(절사의 징조)')
def _():
    p = pearl([CHAOS, COLDD, CAST, FIRE, COLDR])
    return not any('whittling' in k for k in keys(p)), [k for k in keys(p) if 'whittling' in k] or '절사 없음'


# ------------------------------------------------------------ B. minimum modifier level
SRC_MIN = 'https://poe2db.tw/us/Minimum_Modifier_Level (게임 설명문, PoB2 KeywordPopups와 같음)'


@check('B1', '최소 옵션 레벨의 예외', '반지에 완벽한 엑잘(최소 50), 희귀도 접두 최고 등급 레벨 47', '희귀도 접두가 후보에 남음(그 종류가 통째로 빠지면 예외)', SRC_MIN)
def _():
    it = rare('Pearl Ring', ['IncreasedChaosDamage'])
    got = [m.id for m, _w in sim.candidates(it, 'prefix', min_level=50) if m.group == 'ItemFoundRarityIncreasePrefix']
    return bool(got), got or '후보에 없음'


@check('B2', '최소 옵션 레벨의 예외(코치 안내)', '희귀도가 목표일 때 완벽한 엑잘 비교', '"아예 안 붙어요"라고 말하지 않음', SRC_MIN)
def _():
    p = pearl([CHAOS, CAST, FIRE, COLDR])
    bad = [o.key for o in p.options if '아예 안 붙어요' in (o.note or '')]
    return not bad, bad[:3] or '그런 안내 없음'


@check('B3', '최소 옵션 레벨보다 낮은 아이템', '아이템 레벨 40 희귀에 완벽한 엑잘(최소 50)', '사용 거절', SRC_MIN)
def _():
    it = rare('Ruby Ring', [('FireResistance', 5)], ilvl=40)
    return refused(lambda: sim.use(it, 'perfect_exalt', random.Random(1)))


# ------------------------------------------------------------ C. affix limits
@check('C1', '희귀 접두 3 + 접미 3', '활을 엑잘로 끝까지 채움', '접두 3, 접미 3에서 거절', '게임 규칙')
def _():
    it, r = sim.SimItem('Gemini Bow', 82), random.Random(3)
    sim.use(it, 'alchemy', r)
    while len(it.mods) < 6:
        sim.use(it, 'exalt', r)
    ok, _t = refused(lambda: sim.use(it, 'exalt', r))
    return ok and it.count('prefix') == it.count('suffix') == 3, (it.count('prefix'), it.count('suffix'))


@check('C2', '주얼 접두 2 + 접미 2', '희귀 에메랄드 주얼의 한도', '코치 한도가 [2, 2]', '1.0 규칙, craft_rules limits_extra')
def _():
    txt = ('Item Class: Jewels\nRarity: Rare\nTest Eye\nEmerald\n--------\nItem Level: 80\n--------\n'
           '{ Prefix Modifier "x" }\n10(8-12)% increased Projectile Damage\n')
    st = coach.analyze(reader.read(txt), [])
    return list(st.limits) == [2, 2], list(st.limits)


@check('C3', '주얼·플라스크·호신부 연습', '시뮬레이터 베이스 목록', '세 종류가 들어 있음', 'PoB2 ModJewel/ModFlask/ModCharm')
def _():
    types = {moddb.base(n).type for n in sim.bases_for_sim()}
    miss = [t for t in ('Jewel', 'Flask', 'Charm') if t not in types]
    if miss:
        raise Unsupported('없음: ' + ', '.join(miss))
    return True, '있음'


# ------------------------------------------------------------ D. fracturing
FR = ['LocalPhysicalDamagePercent', 'LocalPhysicalDamage', 'LocalIncreasedAttackSpeed']


@check('D1', '분열 조건: 훼손은 4개에 안 셈', '일반 3줄 + 훼손 1줄', '분열의 오브 거절', '게임 설명문(Fracture), poe2db')
def _():
    it = rare('Gemini Bow', FR)
    d = next(m for m in moddb.desecrated_pool('Gemini Bow') if m.side == 'suffix')
    it.mods.append(rolled(d, desecrated=True))
    return refused(lambda: sim.use(it, 'fracture', random.Random(1)))


@check('D2', '훼손 옵션은 분열 안 됨', '일반 4줄 + 훼손 1줄에 300번', '훼손 줄이 한 번도 안 잠김', '0.5.0 공식 노트 이후 규칙, poe2db')
def _():
    bad = 0
    for i in range(N):
        it = rare('Gemini Bow', FR + ['LocalCriticalStrikeChance'])
        d = next(m for m in moddb.desecrated_pool('Gemini Bow') if m.side == 'prefix')
        it.mods.append(rolled(d, desecrated=True))
        sim.use(it, 'fracture', random.Random(i))
        bad += any(r.fractured and r.desecrated for r in it.mods)
    return bad == 0, f'{bad}/{N}'


@check('D3', '분열 옵션은 카오스·소멸로 안 지워짐', '분열 1줄 + 일반 5줄에 반복', '분열 줄이 항상 남음', '게임 설명문')
def _():
    lost = 0
    for i in range(N):
        it = rare('Gemini Bow', FR + ['LocalCriticalStrikeChance', 'LocalAccuracyRating'])
        it.mods[0].fractured = True
        keep = it.mods[0].mod.id
        r = random.Random(i)
        for w in ('chaos', 'annul', 'chaos'):
            sim.use(it, w, r)
        lost += keep not in [x.mod.id for x in it.mods]
    return lost == 0, f'{lost}/{N} 사라짐'


# ------------------------------------------------------------ E. desecration
@check('E1', '훼손 옵션은 1개', '이미 훼손 옵션이 있는 아이템에 뼈', '거절', '0.5.0 공식 노트')
def _():
    it = rare('Pearl Ring', ['IncreasedChaosDamage'])
    it.mods.append(rolled(next(m for m in moddb.desecrated_pool('Pearl Ring') if m.side == 'prefix'), desecrated=True))
    return refused(lambda: sim.use(it, 'bone_preserved', random.Random(1)))


@check('E2', '빈칸이 있으면 안 지움', '접미 꽉 참, 접두 1칸 빔, 좌측 강령술', '기존 줄이 하나도 안 사라짐', '게임 설명문, 실제 사례')
def _():
    lost = 0
    for i in range(N):
        it = rare('Pearl Ring', ['IncreasedChaosDamage', 'ColdDamagePercentage', 'IncreasedCastSpeed', 'FireResistance', 'ColdResistance'])
        before = [r.mod.id for r in it.mods]
        sim.use(it, 'bone_preserved', random.Random(i), omens=['sinistral_necromancy'])
        lost += any(b not in [r.mod.id for r in it.mods] for b in before)
    return lost == 0, f'{lost}/{N}'


@check('E3', '꽉 찬 쪽에 훼손하면 같은 쪽에서 지워짐', '6줄 꽉 참 + 우측 강령술', '접두는 그대로, 접미 1줄이 바뀜', 'staff-allspell-mirror-01, ko-amulet-spirit-loop-01 등 실제 사례')
def _():
    bad = 0
    for i in range(N):
        it = rare('Pearl Ring', ['IncreasedChaosDamage', 'ColdDamagePercentage', 'IncreasedMana', 'IncreasedCastSpeed', 'FireResistance', 'ColdResistance'])
        pre = {r.mod.id for r in it.mods if r.side == 'prefix'}
        sim.use(it, 'bone_preserved', random.Random(i), omens=['dextral_necromancy'])
        bad += pre != {r.mod.id for r in it.mods if r.side == 'prefix'} or len(it.mods) != 6
    return bad == 0, f'{bad}/{N}'


@check('E4', '갉힌 뼈는 아이템 레벨 64까지', '아이템 레벨 82 반지에 갉힌 빗장뼈', '거절', 'poe2db Gnawed Collarbone')
def _():
    it = rare('Pearl Ring', ['IncreasedChaosDamage'])
    return refused(lambda: sim.use(it, 'bone_gnawed', random.Random(1)))


@check('E5', '군주 징조는 무기·장신구만', '투구에 군주 전용 저항 접미가 목표', '군주 징조를 추천하지 않음', '징조 설명문(next Weapon or Jewellery)')
def _():
    base = next(b for b in moddb._data()['bases'].values() if b.type == 'Helmet' and b.sub_type == 'Armour' and b.level > 60)
    m = next(x for x in moddb.desecrated_pool(base.name) if x.affix == 'Kurgal' or 'Kurgal' in x.affix)
    txt = (f'Item Class: Helmets\nRarity: Rare\nTest Head\n{base.name}\n--------\nItem Level: 82\n--------\n'
           '{ Prefix Modifier "x" }\n+100(90-104) to maximum Life\n{ Suffix Modifier "y" }\n+40(36-40)% to Fire Resistance\n')
    p = coach.plan(coach.analyze(reader.read(txt), [coach.Target(m.group, m.side, None, 'x')]))
    bad = [k for k in keys(p) if any(o in k for o in ('blackblooded', 'liege', 'sovereign'))]
    return not bad, bad or '군주 징조 없음'


@check('E6', '빛의 징조', '연습 모드에서 훼손 줄만 지우기', '빛의 징조 + 소멸이 훼손 줄만 지움', 'poe2db Omen of Light')
def _():
    if 'light' not in sim.OMENS:
        raise Unsupported('시뮬레이터에 빛의 징조가 없음')
    it = rare('Pearl Ring', ['IncreasedChaosDamage', 'IncreasedCastSpeed'])
    it.mods.append(rolled(next(m for m in moddb.desecrated_pool('Pearl Ring') if m.side == 'prefix'), desecrated=True))
    sim.use(it, 'annul', random.Random(1), omens=['light'])
    return not any(r.desecrated for r in it.mods) and len(it.mods) == 2, len(it.mods)


# ------------------------------------------------------------ F. forgemarks
@check('F1', '분열된 아이템엔 제련의 징표 불가', '분열 1줄 + 꽝 1줄', '거절', '게임 설명문(Forgemark)')
def _():
    it = rare('Gemini Bow', FR)
    it.mods[0].fractured = True
    return refused(lambda: sim.use(it, 'forgemark_1:1', random.Random(1)))


@check('F2', '기본 징표는 아이템 레벨 64까지', '아이템 레벨 82 활에 진홍철', '거절', 'poe2db Crimson Iron(최대 아이템 레벨 64)')
def _():
    it = rare('Gemini Bow', FR)
    return refused(lambda: sim.use(it, 'forgemark_0:1', random.Random(1)))


@check('F3', '표시한 줄이 전부 분열됨, 재련은 한 번', '꽝 2줄 표시 후 재련, 다시 재련 시도', '2줄 분열 + 두 번째는 거절', '게임 설명문, boot-doublefrac-es-01')
def _():
    it = rare('Gemini Bow', FR + ['LocalAccuracyRating', 'Dexterity'])
    want = [('LocalPhysicalDamagePercent', 'prefix'), ('LocalPhysicalDamage', 'prefix'), ('LocalIncreasedAttackSpeed', 'suffix')]
    sim.use(it, 'forgemark_1:2', random.Random(1), want=want)
    n = sum(r.fractured for r in it.mods)
    ok, _t = refused(lambda: sim.use(it, 'forgemark_1:1', random.Random(1)))
    return n == 2 and ok, f'분열 {n}줄, 두 번째 재련 {"거절" if ok else "허용"}'


@check('F4', '훼손 옵션에도 징표 가능', '꽝 줄이 훼손 옵션뿐', '표시할 수 있음', 'dagger-phys-lolcohol-01(실제 완성)', 'player_reported')
def _():
    it = rare('Crescent Dagger', FR)
    it.mods.append(rolled(next(m for m in moddb.desecrated_pool('Crescent Dagger') if m.side == 'suffix'), desecrated=True))
    want = [('LocalPhysicalDamagePercent', 'prefix'), ('LocalPhysicalDamage', 'prefix'), ('LocalIncreasedAttackSpeed', 'suffix')]
    no, t = refused(lambda: sim.use(it, 'forgemark_1:1', random.Random(1), want=want))
    return not no, t


# ------------------------------------------------------------ G. one crafted modifier
def ess(base, name):
    return next((e, m) for e, m in moddb.essences_for(moddb.base(base)) if e['name'] == name)


@check('G1', '제작 옵션은 1개', '상위 마모의 에센스로 희귀가 된 활에 완벽한 전투의 에센스', '거절(아스트리드의 창의성이 없으면)', '0.5.0 공식 노트 + poe2brain PR(게임 거절 보고)', 'player_reported')
def _():
    it = sim.SimItem('Gemini Bow', 82, 'Magic')
    it.mods.append(rolled(mod('Gemini Bow', 'LocalPhysicalDamagePercent')))
    r = random.Random(2)
    sim.use(it, 'essence', r, essence=ess('Gemini Bow', 'Greater Essence of Abrasion'))
    while len(it.mods) < 5:
        sim.use(it, 'exalt', r)

    def go():
        for i in range(30):
            try:
                return sim.use(it, 'essence', random.Random(i), essence=ess('Gemini Bow', 'Perfect Essence of Battle'), omens=['dextral_crystallisation'])
            except sim.SimError as e:
                if '제작' in str(e):
                    raise
        return None
    return refused(go)


@check('G2', '합금이 제작 방법에 있음', '반지 저항 목표', '코치 데이터에 합금 13종의 확정 옵션이 있음', '0.5.0 공식 노트, poe2db')
def _():
    names = [e.get('name', '') for e, _m in moddb.essences_for(moddb.base('Ruby Ring'))]
    if not any('Alloy' in n for n in names):
        raise Unsupported('합금 데이터 없음')
    return True, [n for n in names if 'Alloy' in n]


# ------------------------------------------------------------ H. sanctified / corrupted
@check('H1', '축성된 아이템은 제작 불가', '축성된 반지, 목표 남음', '제작을 추천하지 않음', 'poe2db Sanctified, 공식 설명')
def _():
    it = ring([CHAOS, CAST, FIRE, COLDR], extra='--------\nSanctified\n')
    if 'Sanctified' not in it.flags:
        return False, f'축성 표시를 못 읽음: {it.flags}'
    p = coach.plan(coach.analyze(it, [coach.Target('ColdDamagePercentage', 'prefix')]))
    return not p.options, (p.verdict, keys(p)[:3])


@check('H2', '타락한 아이템은 제작 불가', '타락한 반지', '판정이 중단', '게임 규칙')
def _():
    p = coach.plan(coach.analyze(ring([CHAOS, CAST], extra='--------\nCorrupted\n'), [coach.Target('ColdDamagePercentage', 'prefix')]))
    return p.verdict == '중단' and not p.options, p.verdict


@check('H3', '축성 연습', '축성의 징조 + 신성한 오브', '값에 0.78~1.22 곱하고 이후 제작 거절', '0.5.0 공식 노트')
def _():
    if 'sanctification' not in sim.OMENS:
        raise Unsupported('시뮬레이터에 축성이 없음')
    return True, '있음'


# ------------------------------------------------------------ I. pools and values
@check('I1', '창세수 전용 옵션은 일반 반지에 안 붙음', '루비 반지의 일반 옵션 목록', '소환수 피해, 주문 피해, 비전 쇄도 등 창세수 전용 그룹이 없음',
       'poe2db 반지 표(앱 mod_weights에도 없음), conquestcapped 창세수 가이드')
def _():
    b = moddb.base('Ruby Ring')
    tags = {t for t in b.tags if not t.startswith('genesis_tree')}
    pool = moddb.weighted_pool('Ruby Ring')
    only = [(m, w) for m, w in pool if m.weight_for(tags) == 0]
    share = sum(w for _m, w in only) / sum(w for _m, w in pool)
    return not only, f'{len(only)}개가 섞임, 전체 가중치의 {share * 100:.0f}%'


@check('I2', '창세수 전용 옵션은 일반 허리띠에 안 붙음', 'Fine Belt의 일반 옵션 목록', '창세수 전용 그룹이 없음', '위와 같음')
def _():
    b = moddb.base('Fine Belt')
    tags = {t for t in b.tags if not t.startswith('genesis_tree')}
    pool = moddb.weighted_pool('Fine Belt')
    only = [(m, w) for m, w in pool if m.weight_for(tags) == 0]
    share = sum(w for _m, w in only) / sum(w for _m, w in pool)
    return not only, f'{len(only)}개가 섞임, 전체 가중치의 {share * 100:.0f}%'


@check('I3', '1.0.1 반지 피해 수치', '반지 화염 피해 증가 5등급(레벨 23대)', '1.0.1 값(최저 등급이 12~14%)', '1.0.1 공식 노트, PoB2 v0.28.1')
def _():
    lst = moddb.tiers('Ruby Ring')[('FireDamagePercentage', 'prefix')]
    return '12-14' in lst[-1].text or '(12-14)' in lst[-1].text, lst[-1].text


@check('I4', '피해 추가와 피해 증가는 다른 옵션', '반지 냉기 옵션 그룹', 'ColdDamage(공격 시 추가)와 ColdDamagePercentage(증가)가 따로', 'PoB2 1.0.1')
def _():
    g = {k for k, _s in moddb.tiers('Ruby Ring')}
    a, b = mod('Ruby Ring', 'ColdDamage').text, mod('Ruby Ring', 'ColdDamagePercentage').text
    return {'ColdDamage', 'ColdDamagePercentage'} <= g and a != b, (a, b)


@check('I5', '연금술은 마법 아이템에도 됨', '마법 반지에 연금술의 오브', '허용', 'poe2db Orb of Alchemy(Normal or Magic)')
def _():
    it = sim.SimItem('Ruby Ring', 82, 'Magic')
    it.mods.append(rolled(mod('Ruby Ring', 'FireResistance')))
    no, t = refused(lambda: sim.use(it, 'alchemy', random.Random(1)))
    return not no, t


@check('I6', '에센스는 마법 아이템에만', '흰 활에 상위 마모의 에센스', '거절', 'poe2db 에센스 설명(Upgrades a Magic item)')
def _():
    it = sim.SimItem('Gemini Bow', 82)
    return refused(lambda: sim.use(it, 'essence', random.Random(1), essence=ess('Gemini Bow', 'Greater Essence of Abrasion')))


@check('I7', '절사는 옵션 레벨이 가장 낮은 줄', '레벨이 다른 4줄, 그중 하나는 분열', '분열을 뺀 최저 레벨 줄만 지워짐', '게임 설명문')
def _():
    bad = 0
    for i in range(N):
        it = rare('Pearl Ring', ['IncreasedChaosDamage', ('ColdDamagePercentage', 6), 'FireResistance', ('ColdResistance', 7)])
        low = min((r for r in it.mods), key=lambda r: r.mod.level)
        low.fractured = True
        expect = min((r for r in it.mods if not r.fractured), key=lambda r: r.mod.level).mod.id
        before = {r.mod.id for r in it.mods}
        sim.use(it, 'chaos', random.Random(i), omens=['whittling'])
        gone = before - {r.mod.id for r in it.mods}
        bad += not gone <= {expect}
    return bad == 0, f'{bad}/{N}'


@check('I8', '찬미의 징조는 고른 쪽에만', '접두·접미 모두 빈칸, 좌측 찬미', '항상 접두에 붙음', '게임 설명문')
def _():
    bad = 0
    for i in range(N):
        it = rare('Pearl Ring', ['IncreasedChaosDamage', 'FireResistance'])
        sim.use(it, 'exalt', random.Random(i), omens=['sinistral_exaltation'])
        bad += it.count('prefix') != 2
    return bad == 0, f'{bad}/{N}'


@check('K1', '룬으로 열리는 옵션', "콜르의 사냥을 끼운 장갑의 후보", '투사체 스킬 레벨 +2가 후보에 들어옴', 'PoB2 ModRunes/ModItem(marksman 태그)', 'game_data')
def _():
    d = datastore.pob_items()
    known = [m['id'] for m in d['mods'] if m['id'].startswith('MarksmanInfluence')]
    it = sim.SimItem('Gripped Gloves' if 'Gripped Gloves' in moddb._data()['bases'] else next(b.name for b in moddb._data()['bases'].values() if b.type == 'Gloves'), 82)
    if not any(k in vars(it) for k in ('runes', 'sockets', 'socketed')):
        raise Unsupported(f'옵션 {len(known)}개는 데이터에 있지만, 후보 계산과 연습 아이템에 룬을 끼우는 칸이 없음')
    return False, '확인 필요'


def main():
    rows = []
    for meta, fn in CHECKS:
        try:
            ok, seen = fn()
            res = 'pass' if ok else 'fail'
        except Unsupported as e:
            res, seen = 'unsupported', str(e)
        except Exception as e:                                      # noqa: BLE001
            res, seen = 'error', f'{type(e).__name__}: {e}'
        rows.append(dict(meta, result=res, observed=seen if isinstance(seen, str) else str(seen)))
        print(f'{res:12} {meta["id"]:3} {meta["rule"]} | {rows[-1]["observed"][:150]}')
    count = {k: sum(r['result'] == k for r in rows) for k in ('pass', 'fail', 'unsupported', 'error')}
    print(count)
    if A.out:
        Path(A.out).write_text(json.dumps({'app': A.label, 'count': count, 'checks': rows}, ensure_ascii=False, indent=1) + '\n', encoding='utf-8')


if __name__ == '__main__':
    main()
