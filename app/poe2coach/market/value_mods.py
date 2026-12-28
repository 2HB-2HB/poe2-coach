"""Which mods make a rare worth money on each slot, and does this item have them?

Not a price: a checklist the player can read at a glance ("boots: movement speed, life, resistances").
The lists come from common trade advice (movement speed on boots, +skill levels on caster weapons, physical %
plus flat physical on bows, life and resistances on armour). Rank comes from the bundled mod data
(PoB2 dump), counted from the top: 1 = the best roll that mod can have on this base. The game's own
"Tier: N" in the copied text is NOT used for this: in POE2 a higher tier number is the better mod (the
opposite of POE1), so our "상위 1" and the game's tier number are different scales.
Nothing here reads the screen or the network.
"""
from __future__ import annotations

import re

from ..craft import moddb

# family key -> (Korean label, test on a mod group name)
_RES = re.compile(r'^(Fire|Cold|Lightning|Chaos|All)Resistances?$')
_DEF = re.compile(r'^Local(Base)?(Increased)?(PhysicalDamageReduction|Armour|Evasion|EnergyShield)'
                  r'(?!.*(Applies|Regeneration|StunThreshold|Mana$))')
_SKILLS = re.compile(r'^GlobalIncrease(\w*)SkillGemLevel')
FAMILIES = {
    'move': ('이동 속도', re.compile(r'^MovementVelocity$')),
    'life': ('최대 생명력', re.compile(r'^(IncreasedLife|MaximumLifeIncreasePercent)$')),
    'res': ('저항', _RES),
    'defence': ('방어 (방어도·회피·에너지 보호막)', _DEF),
    'es': ('에너지 보호막', re.compile(r'^(EnergyShield|GlobalEnergyShieldPercent|LocalEnergyShield\w*)$')),
    'rarity': ('아이템 희귀도', re.compile(r'^ItemFoundRarityIncrease')),
    'spirit': ('정신력', re.compile(r'^(BaseSpirit|LocalIncreasedSpirit\w*)$')),
    'skills': ('스킬 레벨 +', _SKILLS),
    'crit': ('치명타 확률', re.compile(r'^(Local|Attack|Spell)?CriticalStrikeChance$')),
    'critdmg': ('치명타 피해 보너스', re.compile(r'^(Local|Attack|Spell)?CriticalStrikeMultiplier$')),
    'aspd': ('공격 속도', re.compile(r'^(Local)?IncreasedAttackSpeed$')),
    'cast': ('시전 속도', re.compile(r'^IncreasedCastSpeed$')),
    'attack_flat': ('공격에 추가 피해 (고정)', re.compile(r'^(Physical|Fire|Cold|Lightning)Damage$')),
    'phys_pct': ('물리 피해 %', re.compile(r'^LocalPhysicalDamagePercent$|^LocalIncreasedPhysicalDamagePercentAndAccuracy')),
    'local_flat': ('무기 고정 피해', re.compile(r'^Local(Physical|Fire|Cold|Lightning)Damage$')),
    'ele_attack': ('공격 원소 피해 %', re.compile(r'^IncreasedWeaponElementalDamagePercent$')),
    'arrows': ('추가 화살·볼트', re.compile(r'^(AdditionalArrow\S*|AdditionalAmmo)$')),
    'spell_dmg': ('주문 피해', re.compile(r'^(SpellDamage|(Wand|Staff|Focus)MoreSpellDamage\w*)$')),
    'gain_as': ('추가 원소 피해로 얻기', re.compile(r'^DamageGainedAs\w+$')),
    'minion': ('소환수 (레벨·생명력)', re.compile(r'^(GlobalIncreaseMinion\w*|MinionLife)$')),
    'bow_dmg': ('활 스킬 피해', re.compile(r'^DamageWithBowSkills$')),
}

ARMOUR = ['life', 'res', 'defence', 'rarity']
MARTIAL = ['phys_pct', 'local_flat', 'aspd', 'crit', 'critdmg', 'skills', 'ele_attack']
CASTER = ['skills', 'spell_dmg', 'gain_as', 'cast', 'crit', 'critdmg']
BY_TYPE = {
    'Boots': ['move', 'life', 'res', 'defence', 'rarity'],
    'Helmet': ARMOUR + ['crit', 'skills'],
    'Gloves': ['life', 'res', 'attack_flat', 'aspd', 'crit', 'defence', 'skills'],
    'Body Armour': ['life', 'defence', 'spirit', 'res'],   # +skills only via Genesis context
    'Shield': ['life', 'res', 'defence'],
    'Amulet': ['skills', 'spirit', 'life', 'res', 'critdmg', 'crit', 'es', 'rarity'],
    'Ring': ['attack_flat', 'life', 'res', 'cast', 'rarity'],   # +skills only via Genesis context
    'Belt': ['life', 'res'],   # ES only via Genesis context
    'Bow': ['phys_pct', 'local_flat', 'skills', 'arrows', 'aspd', 'crit', 'critdmg', 'ele_attack'],
    'Crossbow': ['phys_pct', 'local_flat', 'skills', 'arrows', 'aspd', 'crit', 'critdmg', 'ele_attack'],
    'Quiver': ['skills', 'attack_flat', 'aspd', 'crit', 'critdmg', 'arrows', 'bow_dmg'],
    'Wand': CASTER, 'Staff': CASTER, 'Focus': ['skills', 'spell_dmg', 'cast', 'crit', 'critdmg', 'defence'],
    'Sceptre': ['minion', 'spirit', 'skills'],
}
MUST = {'Boots': 'move'}          # without it the item rarely sells, whatever else it has
HIGH_TIER = 2                     # best or second-best roll of that mod on this base = "높은 등급"


LINE_WORDS = {'phys_pct': 'physical damage'}      # the copied (English) line must say this to count


def families_for(base_type: str) -> list:
    if base_type in BY_TYPE:
        return list(dict.fromkeys(BY_TYPE[base_type]))
    if base_type in ('Claw', 'Dagger', 'Flail', 'One Hand Axe', 'One Hand Mace', 'One Hand Sword', 'Spear',
                     'Two Hand Axe', 'Two Hand Mace', 'Two Hand Sword', 'Talisman'):
        return MARTIAL
    return []


def family_of(group: str):
    for key, (_label, rx) in FAMILIES.items():
        if rx.search(group or ''):
            return key
    return None


def _tier_count(base_name, m):
    return len(moddb.tiers(base_name).get((m.group, m.side)) or [])


def check(item) -> dict | None:
    """{'type', 'rows': [{key, label, have, tier, tiers, text}], 'high', 'must_ok', 'verdict', 'style'} or None
    when the item is not gear with a known base. Explicit mods only (implicits and runes don't make the price)."""
    b = moddb.base(item.base) if getattr(item, 'base', None) else None
    if not b:
        return None
    want = families_for(b.type)
    if not want:
        return None
    found = {}
    for m in item.mods:
        if m.kind in ('implicit', 'rune', 'enchant'):
            continue
        md = _match(item.base, m)
        if md is None:
            continue
        fam = family_of(md.group)
        if fam not in want:
            continue
        need = LINE_WORDS.get(fam)               # hybrid mods (phys % + accuracy): only the line of this family
        if need and need not in m.text.casefold():
            continue
        sure = _fits(item.base, m, md)
        # 1 = best (from the top), not the game's tier number; a number outside every roll range = 미확인
        tier = moddb.tier_of(item.base, md) if sure else None
        best = found.get(fam)
        if best is None or (tier or 99) < (best['tier'] or 99):
            found[fam] = {'tier': tier, 'tiers': _tier_count(item.base, md), 'text': moddb.ko_line(m.text),
                          'sure': sure}
    rows = []
    for fam in want:
        f = found.get(fam)
        rows.append({'key': fam, 'label': FAMILIES[fam][0], 'have': f is not None,
                     'tier': f and f['tier'], 'tiers': f and f['tiers'], 'text': f and f['text'],
                     'sure': bool(f and f['sure'])})
    unread = len(getattr(item, 'unknown_lines', None) or getattr(getattr(item, 'translation', None),
                                                                 'unknown_lines', None) or [])
    high = sum(1 for r in rows if r['have'] and r['tier'] and r['tier'] <= HIGH_TIER)
    must = MUST.get(b.type)
    must_ok = must is None or any(r['key'] == must and r['have'] for r in rows)
    if not must_ok:
        verdict, style = f'{FAMILIES[must][0]} 옵션이 없으면 비싸게 팔기 어려워요', 'bad'
    elif high >= 3:
        verdict, style = f'비싼 옵션 {high}개가 높은 등급: 거래소에서 비슷한 매물 확인해 볼 만해요', 'good'
    elif high >= 1 or sum(r['sure'] for r in rows) >= 3:
        verdict, style = '쓸 만한 옵션은 있지만 비싸진 않을 수 있어요 (직접 쓰기·싸게 팔기)', 'gold'
    else:
        verdict, style = '이 부위에서 값나가는 옵션이 거의 없어요 (상점·재료)', 'dim'
    if unread and not must_ok:
        verdict, style = f'못 읽은 줄 {unread}개: {FAMILIES[must][0]} 옵션이 그 안에 있을 수 있어요 (판단 보류)', 'warn'
    return {'type': b.type, 'rows': rows, 'high': high, 'must_ok': must_ok, 'verdict': verdict, 'style': style,
            'unread': unread}


def short_rows(res: dict, limit=5) -> list:
    """Card lines: '✔ 이동 속도 35% (1등급)' / '✖ 저항'. Owned ones first, then the missing ones."""
    out = []
    have = [r for r in res['rows'] if r['have']]
    have.sort(key=lambda r: r['tier'] or 99)
    for r in have:
        if not r.get('sure', True):
            out.append((f'? {r["label"]}: {r["text"]} (수치가 알려진 범위 밖: 미확인)', 'warn'))
            continue
        t = f' (상위 {r["tier"]}/{r["tiers"]})' if r['tier'] and r['tiers'] else ''
        style = 'good' if r['tier'] and r['tier'] <= HIGH_TIER else 'body'
        out.append((f'✔ {r["label"]}: {r["text"]}{t}', style))
    missing = [r['label'] for r in res['rows'] if not r['have']]
    out = out[:limit]
    if missing:
        head = '✖ 못 찾음 (못 읽은 줄이 있어 확정 아님): ' if res.get('unread') else '✖ 없음: '
        out.append((head + ', '.join(missing[:5]), 'dim'))
    return out


def _match(base_name, m):
    md, _exact = moddb.match_line(base_name, m.text, side=m.affix)
    if md is None and m.affix:                     # a wrong prefix/suffix label must not hide the mod
        md, _exact = moddb.match_line(base_name, m.text)
    return md


def _fits(base_name, m, md) -> bool:
    """Do the rolled numbers fit one of the mod's real roll ranges? (match_line falls back to the best tier
    of the same wording when nothing fits; that must not count as a top roll, review 2026-12-18.)"""
    vals = [float(x) for x in moddb.NUMBER_RE.findall(m.text)]
    t = moddb.template(m.text).casefold()
    for ml in md.lines:
        if moddb.template(ml).casefold() == t and moddb._value_in(vals, ml):
            return True
    return False


def top_rank(item, m):
    """(rank from the top, how many ranks) of one rolled mod on this item's base, or (None, None)."""
    if not getattr(item, 'base', None):
        return None, None
    md = _match(item.base, m)
    if md is None or not _fits(item.base, m, md):
        return None, None
    return moddb.tier_of(item.base, md), _tier_count(item.base, md)
