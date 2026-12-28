"""The 15 methods of methods.json as runnable plans. Each follows the written steps; comments give the step number.

plan(cls, ilvl) -> function(item). It returns the item when the written goal is reached, raises Stop where the text says "next base" / out of budget,
and Refused comes from sim_core when the game rules would not allow a step."""
from sim_core import FLOOR, Item, Refused, Stop

PHYS, HYB, FLAT = 'LocalPhysicalDamagePercent', 'LocalIncreasedPhysicalDamagePercentAndAccuracyRating', 'LocalPhysicalDamage'
SPEED, CRIT = 'LocalIncreasedAttackSpeed', 'LocalCriticalStrikeChance'
RES = ('FireResistance', 'ColdResistance', 'LightningResistance')
LOOP = 400
P, S = 'prefix', 'suffix'


def goal(it, ok, what):
    if not ok:
        it.issues.append(('goal_missed', what, ''))
    return it


def keep(m, on=True):
    m['key'] = on
    return m


def cycle(it, side, crafted, want, top=0, may=()):
    """V02 steps 2-4: bone (necromancy omen) <-> crafted modifier on the one free slot of that side"""
    for _ in range(LOOP):
        it.bone('Preserved', side, may)
        m, hit = it.reveal(want, top)
        if hit:
            return m
        for name in crafted:                                               # the text: refused for the same kind -> another alloy
            try:
                it.essence(name, None, may)
                break
            except Refused as e:
                if 'already has' not in str(e):
                    raise
        else:
            raise Refused('no crafted modifier of that side fits')
    raise Stop('budget')


def two_marks(it, side, want=(), grade='Greater'):
    for m in [m for m in it.on(side) if not m['key']][:2]:
        it.mark(m, grade)
    return it.reforge(want)


# ---- V01
def v01(second='forge'):
    def run(it):
        it.buy(PHYS, 75)                                                   # 1
        it.orb('regal', 'Perfect')
        while len(it.mods) < 4:
            it.orb('exalt', '', (S,) if it.room(S) else (P,))
        it.divine()                                                        # 2
        junk = sorted((m for m in it.mods if not m['key']), key=lambda m: m['side'] == P)
        if sum(m['side'] == S for m in junk) < 2:
            raise Stop('fewer than two suffixes to mark')
        it.mark(junk[0])                                                   # 3
        it.mark(junk[1], kind=second)
        if not it.fracture()['key']:                                       # 4
            raise Stop('another line was fractured')
        it.reforge()                                                       # 5
        for _ in range(LOOP):                                              # 6: prefixes with chaos / prefix exalts, annul misses
            bad = [m for m in it.on(P) if not m['key']]
            for m in bad:
                if m['group'] in (HYB, FLAT) and m['level'] >= 65:
                    keep(m)
            bad = [m for m in bad if not m['key']]
            if not bad and not it.room(P):
                break
            if bad:
                it.annul(P, may='any')
            else:
                it.orb('exalt', 'Perfect', (P,), (HYB, FLAT), 65)
        else:
            raise Stop('budget')
        if it.room(S):
            it.orb('exalt', '', (S,))
        lv = 'GlobalIncreaseMeleeSkillGemLevelWeapon' if it.cls == 'two_hand_sword' else 'GlobalIncreaseMeleeSkillGemLevel'
        if not it.has(lv):
            cycle(it, S, ('Protective Alloy', 'Prismatic Alloy'), (lv,), 81)
        return goal(it, it.has(PHYS) and it.n('frac') == 3 and it.has(lv), 'three fractured + levels')
    return run


# ---- V02 on three slots
def v02_amulet(it):
    keep(it.buy('GlobalIncreaseProjectileSkillGemLevel', 75))
    it.rarity = 'Rare'
    for _ in range(2):
        keep(it.roll([S], 0, ('AllAttributes', 'CriticalStrikeChance')))
    for _ in range(3):
        it.roll([P], 0)
    two_marks(it, P)                                                       # needs two fractured prefixes first
    if not it.has('BaseSpirit'):                                           # a mark may already have given spirit
        cycle(it, P, ('Runic Alloy', 'Sovereign Alloy', 'Perfect Essence of Enhancement'), ('BaseSpirit',), 46)
    return goal(it, it.has('BaseSpirit') and it.has('GlobalIncreaseProjectileSkillGemLevel'), 'spirit')


def v02_gloves(it):
    it.rarity = 'Rare'
    for g in ('PhysicalDamage', 'ColdDamage', 'LightningDamage'):
        it.buy(g, 60)
    for _ in range(3):
        it.roll([S], 0)
    two_marks(it, S)
    cycle(it, S, ('Perfect Essence of Opulence', 'Perfect Essence of Grounding', 'Mystic Alloy'), ('IncreasedAttackSpeed', 'CriticalStrikeChance'), 0)
    return goal(it, len(it.on(P)) == 3 and it.n('frac') == 2, 'prefixes untouched')


def v02_weapon(it):
    it.rarity = 'Rare'
    for g in (PHYS, HYB, FLAT):
        it.buy(g, 65)
    for _ in range(3):
        it.roll([S], 0)
    two_marks(it, S)
    cycle(it, S, ('Perfect Essence of Haste', 'Protective Alloy', 'Perfect Essence of Battle'), ('GlobalIncreaseMeleeSkillGemLevelWeapon', 'GlobalIncreaseMeleeSkillGemLevel', SPEED, CRIT), 0)
    return goal(it, len(it.on(P)) == 3, 'prefixes untouched')


# ---- V12, V03 (+4 amulet)
def v12(it, stop_before_cycle=False):
    lv = 'GlobalIncreaseMeleeSkillGemLevel'
    it.rarity = 'Rare'
    it.buy(lv, 75)
    keep(it.roll([S], 0, ('CriticalStrikeChance', 'ItemFoundRarityIncrease')))
    bad = it.roll([S], 0)
    for _ in range(3):
        it.roll([P], 0)
    it.annul(P)                                                            # 1 one prefix free, marks on the other two and the bad suffix
    for m in it.on(P) + [bad]:
        it.mark(m)
    it.essence('Essence of the Breach', P)                                 # 2 eats one prefix mark
    it.bone('Preserved', P)                                                # 3 bone + reveal before the reforge
    m, hit = it.reveal(('BaseSpirit',), 46, block=('IncreasedAccuracy', 'SpellDamage'))
    it.reforge()                                                           # 4
    if stop_before_cycle:
        return hit or it.has('BaseSpirit')
    goal(it, it.has('LocalMaximumQuality') and it.has(lv) and it.n('frac') == 3, 'quality +20% and two opened marks')
    return it


def v03_open_marks(it):
    """the same +4 amulet made without a mark under the essence: one prefix mark, reforge, then the Breach essence on the fractured amulet"""
    it.rarity = 'Rare'
    it.buy('GlobalIncreaseMeleeSkillGemLevel', 75)
    for _ in range(2):
        it.roll([P], 0)
    for _ in range(2):
        it.roll([S], 0)
    it.mark(it.on(P)[0])
    it.reforge()
    it.essence('Essence of the Breach', P)
    it.bone('Preserved', P)
    return it.reveal(('BaseSpirit',), 46)[1] or it.has('BaseSpirit')


def v03(it, start=lambda it: v12(it, True)):
    hit = start(it)
    for _ in range(LOOP):
        if hit:
            return goal(it, it.has('BaseSpirit') and it.has('LocalMaximumQuality'), 'spirit + quality')
        if len([m for m in it.on(P) if m['frac']]) != 2:                   # 1
            raise Stop('not two fractured lines on that side')
        new = it.orb('chaos', '', erase=P)[1]                              # 2
        if new['side'] != P:
            it.issues.append(('chaos_added_on_the_other_side', new['side'], ''))
        it.bone('Preserved', P)                                            # 3
        _, hit = it.reveal(('BaseSpirit',), 46)                            # 4
    raise Stop('budget')


# ---- V04
def v04(literal=True):
    return lambda it: _v04(it, literal)


def _v04(it, literal):
    it.rarity = 'Rare'
    for g in (PHYS, HYB, FLAT):
        it.buy(g, 65)
    it.get(PHYS)['frac'] = True
    keep(it.roll([S], 0, (SPEED,), 0))
    while it.room(S):
        it.roll([S], 0)
    for _ in range(LOOP):
        others = [m['level'] for m in it.mods if m['key'] and not m['frac']]
        des = next((m for m in it.mods if m['des']), None)
        if des:
            if des['level'] >= min(others):                                # 1 / fails_when: another line is lower -> this way is closed
                raise Stop('a wanted line has a lower level: use Omen of Light')
            x = it.orb('chaos', 'Greater', whittle=True)[0]                # 3
            if x is not des and not x['key']:
                continue
        side_junk = [m for m in it.on(S) if not m['key']]
        if it.room(S) < 1 and not side_junk:
            raise Stop('no room')
        it.bone('Preserved', S, () if literal else 'any')                  # 4
        m, hit = it.reveal((CRIT,), 59, worst=True)                        # 2 the worst of the three on a miss
        if hit:
            return goal(it, all(it.has(g) for g in (PHYS, HYB, FLAT)), 'prefixes kept')
    raise Stop('budget')


# ---- V05
def v05(literal=True):
    def run(it):
        it.rarity = 'Rare'
        it.buy(FLAT, 75)['frac'] = True                                    # 1 (prefixes first here, as in the bow video)
        it.buy(PHYS, 82)
        park = [it.buy('LifeGainedFromEnemyDeath', 77), it.buy('ManaGainedFromEnemyDeath', 78)]     # 2
        for m in park:
            keep(m, False)
        it.buy('GlobalIncreaseProjectileSkillGemLevelWeapon', 81)
        it.roll([P], 35)
        lost = 0
        for _ in range(LOOP):                                              # 3
            if it.has(HYB) and it.get(HYB)['level'] >= 81:
                break
            junk = [m for m in it.on(P) if not m['key']]
            if not literal and junk and junk[0]['level'] >= min(m['level'] for m in it.on(S)):
                x, _ = it.orb('chaos', 'Greater', want=(HYB,), top=81, erase=P, may='any')     # added step: that prefix is out of whittling's reach
                if x['key']:
                    raise Stop('the other free prefix was hit instead')
                continue
            x, new = it.orb('chaos', 'Greater', want=(HYB,), top=81, whittle=True)
            if x['side'] == S and not lost:
                lost = 1
                it.issues.append(('claim_broken', 'step 3 says only the target slot changes; a parked suffix was removed', ''))
        else:
            raise Stop('budget')
        return goal(it, it.has(HYB), 'hybrid')
    return run


# ---- V06
def v06(it):
    m = it.roll([S], 44)                                                   # 1
    it.mark(m, kind='blood')
    for _ in range(LOOP):                                                  # 2-3
        x = it.on(P)
        if x and x[0]['group'] == PHYS and x[0]['level'] >= 75:
            keep(x[0])
            break
        if x:
            y = it.annul()
            if y['mark']:
                it.issues.append(('claim_broken', 'annulment removed the bloodmark', ''))
                raise Stop('bloodmark gone')
        it.orb('augment', 'Perfect', want=(PHYS,), top=75)
    else:
        raise Stop('budget')
    it.essence('Greater Essence of Abrasion')                              # 4
    it.reforge()
    return goal(it, it.has(PHYS) and it.has(FLAT) and it.has('Bloodmark'), 'phys + flat + bloodmark')


# ---- V07
def v07(want, first='forge', full=False):
    def run(it):
        it.rarity = 'Rare'
        for g in [g for g in it.pool if it.pside[g] == P][:3]:
            keep(it.roll([P], 0))
        n = 3 if full else 1
        for _ in range(n):
            it.roll([S], 0)
        kind = first
        for _ in range(60):
            it.bone('Preserved', S, may='any' if full or not it.room(S) else ())      # 1, 3, 4
            m, hit = it.reveal(want)
            if hit:
                break
            it.mark(m, kind=kind)                                          # 2
            kind = 'forge'
        else:
            raise Stop('budget')
        if any(m['mark'] for m in it.mods):
            it.reforge()                                                   # 5
        return goal(it, it.has(*want) and len(it.on(P)) == 3, 'wanted suffix, prefixes kept')
    return run


# ---- V08
def v08_focus(it):
    it.buy('GlobalIncreaseSpellSkillGemLevel')                             # 1
    it.essence('Greater Essence of Sorcery')                               # 2
    m = it.get('FocusMoreSpellDamage')
    it.mark(m, 'Greater', 'up')
    for _ in range(12):                                                    # 3
        if not (it.room(P) or it.room(S)):
            break
        it.bone('Preserved')
        m, hit = it.reveal(('SpellCriticalStrikeChance', 'SpellCriticalStrikeMultiplier', 'IncreasedCastSpeed', 'EnergyShieldRegeneration', 'LocalIncreasedEnergyShieldAndMana'))
        if m['group'] not in it.pool or it.pool[m['group']][0] == m['id']:
            break                                                          # top tier: stays as it is, no second bone
        it.mark(m, kind='up')
    it.reforge()                                                           # 4
    while it.room(P) or it.room(S):
        it.orb('exalt', '')
    free = it.free(S)
    if free and not it.has('IncreasedCastSpeed'):                          # 5
        it.essence('Transcendent Alloy', S if it.free(S) else P, may='any')
    return goal(it, it.has('GlobalIncreaseSpellSkillGemLevel') and it.n('frac') >= 2, '+1 spells and upgraded lines')


def v08_sceptre(it):
    lv = 'GlobalIncreaseMinionSpellSkillGemLevelWeapon'
    it.buy('LocalIncreasedSpiritPercent')
    it.roll([S], 0)
    it.essence('Greater Essence of Command')                               # 2
    it.orb('exalt', '', (S,), count=it.room(S))
    it.bone('Preserved')                                                   # 3
    m, hit = it.reveal((lv,))
    if not hit:
        raise Stop('no minion levels')
    before = m['level']
    it.mark(m, kind='up')
    it.mark(it.get('AlliesInPresenceAllDamage'), kind='up') if it.get('AlliesInPresenceAllDamage')['level'] < 60 else None
    it.reforge()                                                           # 4
    return goal(it, it.get(lv)['level'] > before, 'one tier up')


# ---- V09
def v09(shape, literal=True):
    def run(it):
        it.rarity = 'Rare'
        it.buy(PHYS, 75)
        for s, n in zip((P, S), shape):
            while len(it.on(s)) < n:
                it.roll([s], 0)
        it.essence('Essence of the Abyss', S)                              # 1
        it.bone('Preserved')                                               # 2
        n = sum(not m['des'] for m in it.mods)
        goal(it, n == 4, f'{n} countable lines')
        if literal and any(m['des'] and m['side'] == P for m in it.mods):
            it.issues.append(('claim_broken', 'the hidden desecrated line landed on the prefix side', ''))
        if not it.fracture()['key']:                                       # 3
            raise Stop('another line was fractured')
        return it
    return run


# ---- V10
def v10(alloy, top, essence='Greater Essence of Seeking', frac=False):
    def run(it):
        lv = 'GlobalIncreaseSpellSkillGemLevelWeapon'
        it.buy(lv, top)
        it.essence(essence)                                                # 1 bait suffix
        it.astrid()                                                        # 2
        it.essence(alloy, S)                                               # 3
        return goal(it, it.has(lv) and not it.on(S), 'bait gone, prefix kept')
    return run


def v10_weapon(it):
    it.rarity = 'Rare'
    it.buy(PHYS, 75)
    it.buy(FLAT, 65)
    it.roll([S], 0)
    it.essence('Perfect Essence of Abrasion', S)
    return goal(it, it.has(PHYS) and it.has(FLAT) and it.has('DamageasExtraPhysical'), 'three prefixes')


# ---- V11
def v11(group, top, essence):
    def run(it):
        it.buy(group, top)
        it.essence(essence)
        while it.room(S):                                                  # 1
            it.orb('exalt', 'Greater', (S,))
        m = it.bone('Preserved')                                           # 2 without omen
        if m['side'] != P:
            it.issues.append(('claim_broken', 'bone went to a suffix', ''))
        it.reveal()
        return goal(it, it.has(group), 'base line kept')
    return run


# ---- V13
def v13(n_res):
    def run(it):
        it.rarity = 'Rare'
        for g in RES[:n_res]:
            it.buy(g, 71)
        for _ in range(3):
            it.roll([P], 0)
        it.flux()                                                          # 1
        left = sum(not it.has(g) for g in RES)
        it.bone('Ancient', S)                                              # 2
        it.reveal(RES, 71)
        if left < 3:
            it.issues.append(('claim_broken', f'only {left} elemental resistances can appear, the text says all three', ''))
        return goal(it, it.has('ChaosResistance'), 'chaos resistance')
    return run


# ---- V14
def v14(with_suffix):
    def run(it):
        it.buy(PHYS, 46)                                                   # 1
        if with_suffix:
            it.roll([S], 0)
        it.essence('Greater Essence of Abrasion')                          # 2
        it.bone('Preserved', P)                                            # 3
        it.reveal((HYB, 'ImpaleEffect', 'HazardAreaOfEffect'))
        it.orb('exalt', 'Greater', (P, S), count=2)                        # 4
        it.astrid()                                                        # 5
        it.essence('Perfect Essence of Battle', None if not it.room(S) else S)
        goal(it, it.has(PHYS) and it.has(FLAT) and it.has('EssenceAttackSkillLevel') and it.n('craft') == 2, 'both essences')
        return it
    return run


# ---- V15
def v15(literal=True):
    def run(it):
        want = {P: ('PhysicalDamageReductionRating', 'IncreasedLife', 'IncreasedMana'), S: RES + ('ChaosResistance',)}
        top = {'PhysicalDamageReductionRating': 70, 'IncreasedLife': 60, 'IncreasedMana': 60, **{r: 71 for r in RES}, 'ChaosResistance': 68}
        good = lambda m: m['group'] in top and m['level'] >= top[m['group']]                      # noqa: E731
        it.rarity = 'Rare'
        for _ in range(2):
            it.roll([S], 0)
        for _ in range(2):
            it.roll([P], 0)
        it.mark(it.on(S)[0], kind='blood')                                 # 1
        it.reforge()
        while len(it.free()) > 1:                                          # 2
            it.annul(may='any')
        for _ in range(LOOP):
            m = it.free()[0]
            if good(m):
                keep(m)
                break
            it.orb('chaos', '', want=want[P] + want[S], top=68, may='any')
        else:
            raise Stop('budget')
        for _ in range(LOOP):
            for m in it.mods:
                if good(m):
                    keep(m)
            slots = 5 - len(it.mods)                                       # one suffix stays for the bone
            bad = [m for m in it.free() if not m['key'] and not m['abyss']]
            if not bad and slots <= 0:
                break
            if bad:
                b = bad[0]
                alone = all(not m['key'] for m in it.free(b['side']))
                if literal:                                                # 4 as written: crystallisation + Essence of the Abyss, every time
                    it.essence('Essence of the Abyss', b['side'], may='any')
                elif alone and not it.n('abyss') and not it.n('craft'):
                    it.essence('Essence of the Abyss', b['side'])
                else:
                    it.annul(b['side'], may='any')
            else:                                                          # 3 opposite side of the good line first
                s = P if it.room(P) and (len(it.on(S)) >= 2 or it.rng.random() < .5) else S
                if s == S and len(it.on(S)) >= 2:
                    s = P
                it.orb('exalt', 'Greater', (s,), want[s], 68 if s == S else 60)
        else:
            raise Stop('budget')
        res = [m for m in it.on(S) if m['group'] in RES]
        if len(res) == 1 and not it.has('ChaosResistance'):                # 5 (V13)
            it.flux()
        if not it.n('abyss') and it.n('craft') < it.limit and not it.room(S):
            it.essence('Essence of the Abyss', S, may='any')
        if not (it.n('abyss') or it.room(S)):
            raise Stop('no slot for the bone')
        it.bone('Ancient', None if it.n('abyss') else S)
        it.reveal(RES, 71)
        it.divine()                                                        # 6
        return goal(it, it.has('Bloodmark') and len(it.mods) >= 5, 'legacy kept')
    return run


PLANS = [  # method, what, class, item level, plan, base used for the paste test
    ('V01', '양손검, 제련 징표 2개', 'two_hand_sword', 82, v01('forge')),
    ('V01', '양손검, 제련 1개 + 피 약병 1개', 'two_hand_sword', 82, v01('blood')),
    ('V01', '한손 철퇴, 제련 징표 2개', 'one_hand_mace', 82, v01('forge')),
    ('V02', '목걸이 접두(정신력)', 'amulet', 82, v02_amulet),
    ('V02', '장갑 접미', 'gloves_dex', 82, v02_gloves),
    ('V02', '무기 접미', 'two_hand_sword', 82, v02_weapon),
    ('V03', '+4 목걸이 접두', 'amulet', 82, v03),
    ('V03', '+4 목걸이 접두, 재련을 먼저 끝낸 목걸이에서 시작', 'amulet', 82, lambda it: v03(it, v03_open_marks)),
    ('V04', '단검 접미', 'dagger', 82, v04()),
    ('V05', '활 셋째 접두', 'bow', 82, v05(True)),
    ('V06', '양손검 마법 단계', 'two_hand_sword', 82, v06),
    ('V07', '단검, 첫 징표는 피 약병', 'dagger', 82, v07((SPEED, CRIT), 'blood')),
    ('V07', '장화', 'boots_dex', 82, v07(RES)),
    ('V07', '접미가 이미 꽉 찬 장화', 'boots_dex', 82, v07(RES, full=True)),
    ('V08', '집중구 레벨 33', 'focus', 33, v08_focus),
    ('V08', '셉터 레벨 35', 'sceptre', 35, v08_sceptre),
    ('V09', '단검 접두 3 + 접미 2', 'dagger', 82, v09((3, 2))),
    ('V09', '단검 접두 2 + 접미 3', 'dagger', 82, v09((2, 3))),
    ('V10', '지팡이 + 천공의 합금', 'staff', 82, v10('Celestial Alloy', 78)),
    ('V10', '막대 + 천공의 합금', 'wand', 82, v10('Celestial Alloy', 60)),
    ('V10', '검 + 완벽한 마모의 에센스', 'one_hand_sword', 82, v10_weapon),
    ('V11', '셉터', 'sceptre', 82, v11('GlobalIncreaseMinionSpellSkillGemLevelWeapon', 78, 'Greater Essence of Command')),
    ('V11', '장화', 'boots_str', 82, v11('MovementVelocity', 65, 'Greater Essence of Thawing')),
    ('V11', '단검', 'dagger', 82, v11(PHYS, 75, 'Greater Essence of Haste')),
    ('V12', '+3 근접 목걸이', 'amulet', 82, v12),
    ('V13', '벨트, 저항 한 줄', 'belt', 82, v13(1)),
    ('V13', '벨트, 저항 두 줄', 'belt', 82, v13(2)),
    ('V14', '덫, 접미 없는 마법 베이스', 'trap', 82, v14(False)),
    ('V14', '덫, 접미 있는 마법 베이스', 'trap', 82, v14(True)),
    ('V15', '유산 벨트', 'belt', 82, v15(True)),
]

# what changes after the first run (the written steps are corrected the same way in methods.json); every other plan stays as it was
FIXED = {
    ('V04', '단검 접미'): v04(False),
    ('V05', '활 셋째 접두'): v05(False),
    ('V09', '단검 접두 2 + 접미 3'): v09((2, 3), False),
    ('V13', '벨트, 저항 두 줄'): None,                                       # taken out: the text now asks for exactly one elemental resistance
    ('V15', '유산 벨트'): v15(False),
}
