"""Hand-written part of the dataset: which mod groups each slot/purpose wants, in order of priority.

Entries: 'Group' = normal pool; 'D:Group' = desecrated-only mod; 'C:Currency' = crafted mod from an alloy or a
Perfect/special essence. build.py takes the first 3 / 4 / 5 / 6 entries for low / mid / high / mirror and checks
every entry against the 1.0.1 pool of the class (so a typo or a mod that cannot roll stops the build).
Groups are never merged: 'adds cold damage to attacks' (ColdDamage) and 'increased cold damage'
(ColdDamagePercentage) are different entries.
"""


SLOTS = {   # slot -> (Korean, category, classes)
    'bow': ('활', 'martial', ['bow']), 'crossbow': ('석궁', 'martial', ['crossbow']), 'trap': ('덫', 'martial', ['trap']),
    'dagger': ('단검', 'martial', ['dagger']), 'one_hand_sword': ('한손검', 'martial', ['one_hand_sword']),
    'two_hand_sword': ('양손검', 'martial', ['two_hand_sword']), 'one_hand_mace': ('한손 철퇴', 'martial', ['one_hand_mace']),
    'two_hand_mace': ('양손 철퇴', 'martial', ['two_hand_mace']), 'spear': ('창', 'martial', ['spear']),
    'quarterstaff': ('육척봉', 'martial', ['quarterstaff']), 'talisman': ('부적', 'martial', ['talisman']),
    'wand': ('마법봉', 'caster', ['wand']), 'staff': ('지팡이', 'caster', ['staff']), 'sceptre': ('셉터', 'sceptre', ['sceptre']),
    'quiver': ('화살통', 'quiver', ['quiver']), 'focus': ('집중구', 'armour', ['focus']),
    'shield': ('방패', 'armour', ['tower_shield', 'buckler', 'targe', 'crest_shield']),
    'body_armour': ('갑옷', 'armour', None), 'helmet': ('투구', 'armour', None), 'gloves': ('장갑', 'armour', None),
    'boots': ('신발', 'armour', None),
    'ring': ('반지', 'jewellery', ['ring']), 'amulet': ('목걸이', 'jewellery', ['amulet']), 'belt': ('허리띠', 'jewellery', ['belt']),
    'jewel': ('주얼', 'jewel', ['ruby', 'emerald', 'sapphire']), 'flask': ('플라스크', 'flask', ['life_flask', 'mana_flask']),
    'charm': ('호신부', 'flask', ['charm']),
}
ATTR = ['str', 'dex', 'int', 'str_dex', 'str_int', 'dex_int']
ATTR_KO = {'str': '방어도', 'dex': '회피', 'int': '에너지 보호막', 'str_dex': '방어도/회피', 'str_int': '방어도/에너지 보호막',
           'dex_int': '회피/에너지 보호막'}

ELEM = {'fire': ('화염', 'Fire', 'Flames'), 'cold': ('냉기', 'Cold', 'Ice'), 'lightning': ('번개', 'Lightning', 'Electricity')}

P = []      # (slot, purpose, Korean, [entries], note, [classes] or None)


def add(slot, purpose, ko, order, note='', classes=None):
    P.append((slot, purpose, ko, order, note, classes))


LEVEL = {'bow': 'GlobalIncreaseProjectileSkillGemLevelWeapon', 'crossbow': 'GlobalIncreaseProjectileSkillGemLevelWeapon',
         'trap': 'GlobalIncreaseTrapSkillGemLevelWeapon', 'dagger': 'GlobalIncreaseMeleeSkillGemLevel',
         'one_hand_sword': 'GlobalIncreaseMeleeSkillGemLevel', 'one_hand_mace': 'GlobalIncreaseMeleeSkillGemLevel',
         'spear': 'GlobalIncreaseMeleeSkillGemLevel', 'two_hand_sword': 'GlobalIncreaseMeleeSkillGemLevelWeapon',
         'two_hand_mace': 'GlobalIncreaseMeleeSkillGemLevelWeapon', 'quarterstaff': 'GlobalIncreaseMeleeSkillGemLevelWeapon',
         'talisman': 'GlobalIncreaseMeleeSkillGemLevelWeapon'}
MARTIAL = list(LEVEL)

for w in MARTIAL:
    add(w, 'physical_attack', '물리 공격',
        ['LocalPhysicalDamagePercent', 'LocalPhysicalDamage', 'LocalIncreasedAttackSpeed',
         'LocalIncreasedPhysicalDamagePercentAndAccuracyRating', LEVEL[w], 'LocalCriticalStrikeMultiplier'],
        '물리 접두 3줄(물리 % / 물리 추가 / 물리 %+정확도)이 서로 곱해져서 먼저 채워요.')
    add(w, 'critical_attack', '치명타 물리 공격',
        ['LocalPhysicalDamagePercent', 'LocalPhysicalDamage', 'LocalCriticalStrikeChance', 'LocalIncreasedAttackSpeed',
         'LocalIncreasedPhysicalDamagePercentAndAccuracyRating', 'LocalCriticalStrikeMultiplier'],
        '무기 치명타 확률은 1.0부터 "증가" 옵션이에요. 기본 치명타가 높은 베이스를 먼저 고르세요.')
    for e, (ko, en, _ess) in ELEM.items():
        add(w, f'{e}_attack', f'{ko} 공격',
            [f'Local{en}Damage', 'LocalIncreasedAttackSpeed', 'IncreasedWeaponElementalDamagePercent',
             'LocalCriticalStrikeChance', f'D:Local{en}Penetration', LEVEL[w]],
            f'무기에 붙는 "{ko} 피해 추가"와 "공격 시 원소 피해 증가"는 서로 다른 줄이에요.')
    add(w, 'elemental_mixed_attack', '원소 혼합 공격',
        ['LocalLightningDamage', 'LocalColdDamage', 'LocalIncreasedAttackSpeed', 'LocalFireDamage',
         'LocalCriticalStrikeChance', LEVEL[w]],
        '화염·냉기·번개 피해 추가 세 줄이 접두 3칸을 다 써요.')
for w in ('bow', 'crossbow', 'dagger', 'spear', 'two_hand_sword', 'one_hand_sword'):
    add(w, 'chaos_ailment_attack', '카오스·지속 피해(중독·출혈)',
        [LEVEL[w], 'LocalPhysicalDamagePercent', 'DamagingAilmentEffect', 'LocalPhysicalDamage',
         'LocalIncreasedAttackSpeed', 'LocalIncreasedPhysicalDamagePercentAndAccuracyRating'],
        '무기에는 "카오스 피해 추가" 일반 옵션이 없어요. 중독·출혈은 물리/카오스 피해와 지속 피해 상태 이상 강도로 올려요.')
add('crossbow', 'grenade', '수류탄',
    ['GlobalIncreaseProjectileSkillGemLevelWeapon', 'LocalFireDamage', 'GrenadeCooldownUse', 'LocalPhysicalDamagePercent',
     'D:GrenadeDamageLongFuse', 'AdditionalAmmo'], '수류탄 전용 접두는 아마나무 훼손 옵션이에요.')
add('trap', 'trap_utility', '덫 운용(재사용·개수)',
    ['GlobalIncreaseTrapSkillGemLevelWeapon', 'TrapCooldownRecoveryWeapon', 'LocalPhysicalDamagePercent', 'TrapGlobalLimit',
     'D:TrapAdditionalCooldown', 'LocalPhysicalDamage'], '재사용 대기시간·덫 개수는 접미, 재사용 횟수 +1은 쿠르갈 훼손 접두예요.')
for w in ('two_hand_mace', 'one_hand_mace'):
    add(w, 'slam', '강타(여진·균열)',
        ['LocalPhysicalDamagePercent', 'LocalPhysicalDamage', 'AftershockChance' if w == 'two_hand_mace' else LEVEL[w],
         'LocalIncreasedPhysicalDamagePercentAndAccuracyRating', LEVEL[w] if w == 'two_hand_mace' else 'LocalIncreasedAttackSpeed',
         'LocalIncreasedAttackSpeed' if w == 'two_hand_mace' else 'ArmourBreak'], '')
add('talisman', 'shapeshift', '변신',
    ['LocalPhysicalDamagePercent', 'GlobalIncreaseMeleeSkillGemLevelWeapon', 'DruidShapeshiftEffect', 'LocalPhysicalDamage',
     'LocalIncreasedAttackSpeed', 'LocalIncreasedPhysicalDamagePercentAndAccuracyRating'], '')
add('talisman', 'companion', '동료',
    ['D:CompanionDamageAndDamageWithCompanion', 'LocalPhysicalDamagePercent', 'GlobalIncreaseMeleeSkillGemLevelWeapon',
     'LocalIncreasedAttackSpeed', 'LocalPhysicalDamage', 'DruidShapeshiftEffect'], '동료 피해 접두는 아마나무 훼손으로만 붙어요.')

for w, more, hyb in (('staff', 'StaffMoreSpellDamage', 'StaffMoreSpellDamageManaHybrid'),
                     ('wand', 'WandMoreSpellDamage', 'WandMoreSpellDamageManaHybrid')):
    add(w, 'all_spell', '모든 주문',
        ['GlobalIncreaseSpellSkillGemLevelWeapon', more, 'IncreasedCastSpeed', 'DamageGainedAsCold', 'SpellCriticalStrikeChance',
         'SpellCriticalStrikeMultiplier'], '스킬 레벨은 1.0부터 접두예요. "피해의 일부를 추가 원소 피해로 획득"은 쓰는 원소에 맞춰 골라요.')
    for e, (ko, en, _x) in ELEM.items():
        add(w, f'{e}_spell', f'{ko} 주문',
            [f'GlobalIncrease{en}SpellSkillGemLevelWeapon', more, 'IncreasedCastSpeed', f'DamageGainedAs{en}',
             'SpellCriticalStrikeChance', 'SpellCriticalStrikeMultiplier'], '')
    add(w, 'chaos_spell', '카오스 주문·지속 피해',
        ['GlobalIncreaseChaosSpellSkillGemLevelWeapon', more, 'IncreasedCastSpeed', 'WitheredEffect',
         'D:DamageGainedAsChaos' if w == 'staff' else 'D:DamageOverTime', 'IncreasedDecay'],
        '카오스 추가 피해 접두는 아마나무(지팡이), 지속 피해 접두는 울라만(마법봉) 훼손이에요.')
    add(w, 'physical_spell', '물리 주문',
        ['GlobalIncreasePhysicalSpellSkillGemLevelWeapon', more, 'IncreasedCastSpeed', 'SpellCriticalStrikeChance',
         'D:DamageasExtraPhysical' if w == 'wand' else hyb, 'SpellCriticalStrikeMultiplier'], '')
    add(w, 'mana_spell', '마나·주문',
        ['IncreasedMana', hyb, 'ManaRegeneration', 'IncreasedCastSpeed', 'GlobalIncreaseSpellSkillGemLevelWeapon',
         'ManaGainedFromEnemyDeath'], '')
add('sceptre', 'minion', '소환수',
    ['GlobalIncreaseMinionSpellSkillGemLevelWeapon', 'LocalIncreasedSpiritPercent', 'MinionLife', 'LocalIncreasedSpiritAndMana',
     'AlliesInPresenceIncreasedAttackSpeed', 'AlliesInPresenceCriticalStrikeMultiplier'], '소환수 레벨은 접두(1.0)예요.')
add('sceptre', 'ally_attack', '주변 아군 공격 강화',
    ['AlliesInPresenceAllDamage', 'AlliesInPresenceIncreasedAttackSpeed', 'AlliesInPresenceAddedPhysicalDamage',
     'AlliesInPresenceCriticalStrikeChance', 'LocalIncreasedSpiritPercent', 'AlliesInPresenceCriticalStrikeMultiplier'], '')
add('sceptre', 'aura_spirit', '정신력·오라',
    ['LocalIncreasedSpiritPercent', 'LocalIncreasedSpiritAndMana', 'C:Perfect Essence of Command', 'AlliesInPresenceAllResistances',
     'PresenceRadius', 'AlliesInPresenceAllDamage'], '오라 강도는 완벽한 통솔의 에센스(제작 옵션)로만 붙어요.')

add('quiver', 'physical_bow', '물리 활 공격',
    ['PhysicalDamage', 'GlobalIncreaseProjectileSkillGemLevel', 'IncreasedAttackSpeed', 'DamageWithBowSkills',
     'AttackCriticalStrikeMultiplier', 'D:ProjectileDamageFar'], '"공격 시 물리 피해 추가"는 접두예요.')
for e, (ko, en, _x) in ELEM.items():
    add('quiver', f'{e}_bow', f'{ko} 활 공격',
        [f'{en}Damage', 'IncreasedAttackSpeed', 'DamageWithBowSkills', 'AttackCriticalStrikeChance', 'AttackCriticalStrikeMultiplier',
         'D:ProjectileDamageFar'], '')
add('quiver', 'crit_bow', '치명타 활',
    ['AttackCriticalStrikeChance', 'AttackCriticalStrikeMultiplier', 'DamageWithBowSkills', 'IncreasedAttackSpeed', 'IncreasedAccuracy',
     'PhysicalDamage'], '')
add('quiver', 'extra_arrow', '화살 추가·관통',
    ['AdditionalArrowChanceCanExceed100%', 'DamageWithBowSkills', 'IncreasedAttackSpeed', 'C:Mystic Alloy', 'PhysicalDamage',
     'ProjectileSpeed'], '신비한 합금은 연쇄 확률 접미(제작 옵션)를 줘요.')

add('focus', 'spell_es', '주문 피해·에너지 보호막',
    ['GlobalIncreaseSpellSkillGemLevel', 'FocusMoreSpellDamage', 'IncreasedCastSpeed', 'LocalEnergyShieldPercent',
     'SpellCriticalStrikeChance', 'SpellCriticalStrikeMultiplier'], '')
add('focus', 'defence_es', '에너지 보호막 방어',
    ['LocalEnergyShieldPercent', 'LocalEnergyShield', 'FireResistance', 'EnergyShieldRegeneration', 'LocalIncreasedEnergyShieldAndMana',
     'ColdResistance'], '')
add('focus', 'minion', '소환수',
    ['D:GlobalIncreaseMinionSpellSkillGemLevel', 'LocalEnergyShieldPercent', 'IncreasedCastSpeed', 'FireResistance', 'LocalEnergyShield',
     'ColdResistance'], '소환수 레벨 +1은 아마나무 훼손 접두로만 붙어요.')
add('focus', 'mana', '마나', ['IncreasedMana', 'ManaRegeneration', 'LocalIncreasedEnergyShieldAndMana', 'IncreasedCastSpeed',
                            'GlobalIncreaseSpellSkillGemLevel', 'SpellCriticalStrikeChance'], '')

# '%' = increased defence of the base, '+' = flat defence, '%L' = defence + life hybrid, '%S' = defence + stun threshold
add('shield', 'defence_res', '방어·저항', ['%', 'IncreasedLife', 'FireResistance', 'ColdResistance', '+', 'LightningResistance'], '')
add('shield', 'block', '막기', ['LocalIncreasedBlockPercentage', '%', 'IncreasedLife', 'FireResistance', 'D:MaximumBlockChance',
                              'ColdResistance'], '최대 막기 확률은 울라만 훼손(+1~2) 또는 엘드라 피 약병(+2~4, 분열).')
add('shield', 'max_res', '최대 저항', ['MaximumElementalResistance', '%', 'IncreasedLife', 'D:MaximumResistances', 'FireResistance', '+'], '')
add('body_armour', 'life_defence', '생명력·방어', ['%', 'IncreasedLife', 'FireResistance', '+', 'ColdResistance', 'ChaosResistance'], '')
add('body_armour', 'spirit', '정신력', ['BaseSpirit', '%', 'FireResistance', '+', 'D:SpiritReservationEfficiency', 'ColdResistance'], '')
add('body_armour', 'pure_defence', '방어 수치 극대화', ['%', '+', '%B', 'FireResistance', 'ColdResistance', 'ChaosResistance'],
    '접두 3칸을 모두 그 방어구 수치로 채워요.')
add('helmet', 'defence_res', '방어·저항', ['%', 'IncreasedLife', 'FireResistance', '+', 'ColdResistance', 'LightningResistance'], '')
add('helmet', 'rarity', '희귀도', ['ItemFoundRarityIncreasePrefix', 'ItemFoundRarityIncrease', 'FireResistance', '%', 'ColdResistance',
                                'IncreasedLife'], '희귀도는 접두(최고 등급 레벨 47)와 접미(레벨 40)가 따로 있어요.')
add('helmet', 'minion', '소환수', ['GlobalIncreaseMinionSpellSkillGemLevel', '%', 'FireResistance', 'IncreasedLife', 'ColdResistance', '+'], '')
add('helmet', 'critical', '치명타', ['CriticalStrikeChance', '%', 'FireResistance', 'IncreasedLife', 'ColdResistance', 'IncreasedAccuracy'], '')
add('helmet', 'mana_caster', '마나·시전', ['IncreasedMana', '%', 'C:Mystic Alloy', 'FireResistance', '+', 'ColdResistance'], '')
for e, ko in (('Physical', '물리'), ('Fire', '화염'), ('Cold', '냉기'), ('Lightning', '번개')):
    add('gloves', f'{e.lower()}_attack', f'공격 ({ko} 피해 추가)',
        ['IncreasedAttackSpeed', f'{e}Damage', 'CriticalStrikeChance', 'IncreasedAccuracy', 'FireResistance', '%'],
        f'"공격 시 {ko} 피해 추가" 접두예요. 피해 증가(%)와는 다른 옵션이에요.')
add('gloves', 'melee_level', '근접 스킬 레벨', ['GlobalIncreaseMeleeSkillGemLevel', 'IncreasedAttackSpeed', 'PhysicalDamage', '%',
                                          'FireResistance', 'IncreasedLife'], '')
add('gloves', 'projectile_level', "투사체 스킬 레벨 (룬 필요)", ["R:Kolr's Hunt|GlobalIncreaseProjectileSkillGemLevel", 'LightningDamage', 'IncreasedAttackSpeed', 'ColdDamage',
                                                    "R:Kolr's Hunt|AdditionalProjectileChance", 'FireDamage'], "콜르의 사냥 룬을 먼저 끼워야 후보에 나와요. 주문 투사체면 피해 추가 대신 에너지 보호막을 써요.")
add('gloves', 'ailment_curse', '상태 이상·저주 (룬 필요)', ["R:Katla's Gloom|AilmentEffect", "R:Katla's Gloom|CurseEffectiveness", 'IncreasedAttackSpeed', '%', 'FireResistance', 'IncreasedLife'],
    '카틀라의 어둠 룬을 먼저 끼워야 후보에 나와요.')
add('helmet', 'warcry_rage', '함성·분노 (룬 필요)', ["R:Vorana's Carnage|MaximumRage", '%', "R:Vorana's Carnage|WarcryCooldownSpeed", 'FireResistance', 'IncreasedLife', 'ColdResistance'],
    '보라나의 학살 룬을 먼저 끼워야 후보에 나와요.')
add('boots', 'cooldown', '재사용 대기시간·지속시간 (룬 필요)', ["R:Uhtred's Sidereus|GlobalCooldownRecovery", 'MovementVelocity', '%', 'FireResistance', 'ColdResistance', 'IncreasedLife'],
    '우트레드의 룬을 먼저 끼워야 후보에 나와요.')
add('body_armour', 'soul_life_mana', '최대 생명력·정신력 % (룬 필요)', ["R:Medved's Tending|MaximumLifeIncreasePercent", '%', 'FireResistance', "R:Medved's Tending|MaximumSpiritPercentageAllowBaseSpirit", 'ColdResistance', 'ChaosResistance'],
    '메드베드의 룬을 먼저 끼워야 후보에 나와요.')
add('gloves', 'life_res', '생명력·저항', ['IncreasedLife', '%', 'FireResistance', 'ColdResistance', '+', 'ChaosResistance'], '')
add('gloves', 'rarity', '희귀도', ['ItemFoundRarityIncrease', '%', 'FireResistance', 'IncreasedLife', 'ColdResistance', 'IncreasedMana'],
    '장갑에는 희귀도 접두가 없어요. 접미만 있어요.')
add('gloves', 'caster', '주문(시전 속도)', ['C:Swift Alloy', '%', 'FireResistance', 'IncreasedMana', 'ColdResistance', '+'],
    '장갑 시전 속도는 재빠른 합금(제작 옵션)으로만 붙어요.')
add('boots', 'speed_defence', '이동 속도·방어', ['MovementVelocity', '%', 'FireResistance', 'IncreasedLife', 'ColdResistance', 'LightningResistance'],
    '이동 속도 35%는 아이템 레벨 82부터예요.')
add('boots', 'rarity', '희귀도', ['MovementVelocity', 'ItemFoundRarityIncrease', 'FireResistance', '%', 'ColdResistance', 'IncreasedLife'], '')
add('boots', 'spirit', '정신력', ['MovementVelocity', 'C:Mystic Alloy', '%', 'FireResistance', 'IncreasedLife', 'ColdResistance'],
    '신발 정신력은 신비한 합금(접미, 제작 옵션)으로만 붙어요.')

add('ring', 'physical_attack', '물리 공격', ['PhysicalDamage', 'IncreasedAccuracy', 'FireResistance', 'ColdResistance', 'IncreasedLife',
                                      'C:Swift Alloy'], '재빠른 합금은 반지에 공격 속도 접미(제작 옵션)를 줘요.')
for e, (ko, en, _x) in ELEM.items():
    add('ring', f'{e}_attack', f'{ko} 공격 (피해 추가)', [f'{en}Damage', f'{en}DamagePercentage', 'FireResistance', 'IncreasedAccuracy',
                                                   'ColdResistance', 'LightningResistance'],
        f'"공격 시 {ko} 피해 추가"({en}Damage)와 "{ko} 피해 증가"({en}DamagePercentage)는 다른 줄이라 둘 다 붙을 수 있어요.')
    add('ring', f'{e}_spell', f'{ko} 주문 (피해 증가)', [f'{en}DamagePercentage', 'IncreasedCastSpeed', 'FireResistance', 'IncreasedMana',
                                                 'D:IncreasedSpellDamageOnFullEnergyShield', 'ColdResistance'],
        f'주문에는 "{ko} 피해 증가"만 유효하고 "공격 시 피해 추가"는 쓸모없어요.')
add('ring', 'chaos_spell', '카오스 주문', ['IncreasedChaosDamage', 'IncreasedCastSpeed', 'FireResistance', 'D:IncreasedSpellDamageOnFullEnergyShield',
                                    'ColdResistance', 'ItemFoundRarityIncreasePrefix'], '진주 반지 완성 사례(user-pearl-ring-01)와 같은 구성이에요.')
add('ring', 'rarity', '희귀도', ['ItemFoundRarityIncreasePrefix', 'ItemFoundRarityIncrease', 'FireResistance', 'ColdResistance', 'IncreasedLife',
                              'PhysicalDamage'], '')
add('ring', 'life_res', '생명력·저항', ['IncreasedLife', 'FireResistance', 'ColdResistance', 'LightningResistance', 'EvasionRating',
                                  'IncreasedMana'], '')
add('ring', 'mana', '마나', ['IncreasedMana', 'ManaRegeneration', 'IncreasedCastSpeed', 'FireResistance', 'ColdDamagePercentage',
                           'D:IncreasedSpellDamageOnFullEnergyShield'], '')
add('ring', 'minion', '소환수', ['D:IncreasedMinionDamageIfYouHitEnemy', 'FireResistance', 'ColdResistance', 'IncreasedLife', 'IncreasedMana',
                              'LightningResistance'], '반지 소환수 피해 접두는 아마나무 훼손으로 붙어요. 균열 창세수 전용 옵션은 따로예요.')
for k, g, ko in (('spell', 'GlobalIncreaseSpellSkillGemLevel', '주문'), ('melee', 'GlobalIncreaseMeleeSkillGemLevel', '근접'),
                 ('projectile', 'GlobalIncreaseProjectileSkillGemLevel', '투사체'), ('minion', 'GlobalIncreaseMinionSpellSkillGemLevel', '소환수'),
                 ('trap', 'GlobalIncreaseTrapSkillGemLevel', '덫')):
    extra = {'spell': ['SpellDamage', 'IncreasedCastSpeed', 'BaseSpirit', 'CriticalStrikeChance', 'MaximumManaIncreasePercent']}.get(
        k, ['BaseSpirit', 'IncreasedLife', 'FireResistance', 'CriticalStrikeMultiplier', 'MaximumLifeIncreasePercent'])
    add('amulet', f'{k}_level', f'{ko} 스킬 레벨', [g] + extra, '스킬 레벨 +3은 아이템 레벨 75부터예요.')
add('amulet', 'spirit', '정신력', ['BaseSpirit', 'IncreasedLife', 'FireResistance', 'ColdResistance', 'MaximumLifeIncreasePercent', 'ChaosResistance'], '')
add('amulet', 'rarity', '희귀도', ['ItemFoundRarityIncreasePrefix', 'ItemFoundRarityIncrease', 'FireResistance', 'BaseSpirit', 'ColdResistance',
                                'IncreasedLife'], '')
add('amulet', 'critical', '치명타', ['CriticalStrikeMultiplier', 'CriticalStrikeChance', 'BaseSpirit', 'IncreasedLife', 'IncreasedAccuracy',
                                  'FireResistance'], '')
add('amulet', 'energy_shield', '에너지 보호막', ['GlobalEnergyShieldPercent', 'EnergyShield', 'FireResistance', 'D:MaximumEnergyShieldFromBodyArmour',
                                          'ColdResistance', 'ManaRegeneration'], '')
add('amulet', 'life_res', '생명력·저항', ['IncreasedLife', 'FireResistance', 'ColdResistance', 'MaximumLifeIncreasePercent', 'LightningResistance',
                                    'BaseSpirit'], '')
add('belt', 'life_res', '생명력·저항', ['IncreasedLife', 'FireResistance', 'ColdResistance', 'PhysicalDamageReductionRating', 'ChaosResistance',
                                  'C:Sovereign Alloy'], '군왕의 합금은 저항 옵션 수치를 20~30% 키우는 접두(제작 옵션)예요.')
add('belt', 'flask', '플라스크', ['AllFlaskChargeGeneration', 'BeltIncreasedFlaskChargesGained', 'IncreasedLife', 'BeltReducedFlaskChargesUsed',
                              'FireResistance', 'BeltFlaskLifeRecoveryRate'], '')
add('belt', 'charm', '호신부', ['BeltIncreasedCharmChargesGained', 'BeltIncreasedCharmDuration', 'IncreasedLife', 'BeltReducedCharmChargesUsed',
                              'D:CharmChargeGeneration', 'FireResistance'], '호신부 칸 +1은 세비라 피 약병(분열 접미)이에요.')
add('belt', 'mana', '마나', ['IncreasedMana', 'BeltFlaskManaRecoveryRate', 'FireResistance', 'D:ManaRegeneration', 'IncreasedLife', 'ColdResistance'], '')
add('belt', 'thorns', '가시', ['ThornsPhysicalDamage', 'IncreasedLife', 'FireResistance', 'PhysicalDamageReductionRating', 'D:ThornsCriticalStrikeChance',
                            'StunThreshold'], '')

add('jewel', 'attack', '공격 (루비)', ['AttackDamage', 'CriticalStrikeMultiplier', 'PhysicalDamagePercent', 'LifeLeechAmount'], '', ['ruby'])
add('jewel', 'minion_life', '소환수 생명력 (루비)', ['MinionLife', 'MinionPhysicalDamageReduction', 'MinionAreaOfEffect', 'LifeRegenerationRate'], '', ['ruby'])
add('jewel', 'projectile', '투사체·활 (에메랄드)', ['ProjectileDamage', 'IncreasedAttackSpeed', 'IncreasedBowDamageForJewel', 'CriticalStrikeMultiplier'],
    '', ['emerald'])
add('jewel', 'lightning', '번개 (에메랄드)', ['LightningDamagePercentage', 'IncreasedAttackSpeed', 'LightningResistancePenetration', 'CriticalStrikeMultiplier'],
    '', ['emerald'])
add('jewel', 'spell', '주문 (사파이어)', ['WeaponSpellDamage', 'IncreasedCastSpeed', 'ElementalDamagePercent', 'CriticalStrikeMultiplier'], '', ['sapphire'])
add('jewel', 'cold', '냉기 (사파이어)', ['ColdDamagePercentage', 'IncreasedCastSpeed', 'ColdResistancePenetration', 'CriticalStrikeMultiplier'], '', ['sapphire'])
add('jewel', 'chaos', '카오스 (사파이어)', ['IncreasedChaosDamage', 'IncreasedCastSpeed', 'WitheredEffect', 'SkillEffectDuration'], '', ['sapphire'])
add('jewel', 'minion', '소환수 (사파이어)', ['MinionDamage', 'MinionAttackSpeedAndCastSpeed', 'ElementalDamagePercent', 'MinionElementalResistance'],
    '', ['sapphire'])
add('jewel', 'energy_shield', '에너지 보호막 (사파이어)', ['GlobalEnergyShieldPercent', 'ManaRegeneration', 'EnergyShieldDelay', 'StunThresholdfromEnergyShield'],
    '', ['sapphire'])
add('flask', 'life', '생명력 플라스크', ['FlaskIncreasedRecoveryAmount', 'FlaskGainChargePerMinute'], '', ['life_flask'])
add('flask', 'life_instant', '생명력 즉시 회복', ['FlaskFullInstantRecovery', 'FlaskChargesUsed'], '', ['life_flask'])
add('flask', 'mana', '마나 플라스크', ['FlaskIncreasedRecoveryAmount', 'FlaskGainChargePerMinute'], '', ['mana_flask'])
add('charm', 'guard', '수호', ['CharmGuardWhileActive', 'FlaskGainChargePerMinute'], '')
add('charm', 'duration', '지속시간', ['CharmIncreasedDuration', 'FlaskChargesUsed'], '')
add('charm', 'recovery', '사용 시 생명력 회복', ['CharmGainLifeOnUse', 'FlaskIncreasedChargesAdded'], '')
