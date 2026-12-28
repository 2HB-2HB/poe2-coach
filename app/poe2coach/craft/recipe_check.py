"""Check an imported real-craft recipe (data/recipes_101.json) against the coach's own rules, step by step.

check_and_fix(recipe) -> (fixes, problems). Fixes are safe corrections made in place (a base the target can't
roll on is taken out, the minimum item level raised to what an orb / bone / mark / target needs); problems are
conflicts the coach can't follow, and such a recipe is left out. Every rule here is one the coach already uses
(craft_rules.json, moddb pools, coach.lord_omen_fits, sim crafted-mod cap).
"""
from __future__ import annotations

from . import moddb
from .. import datastore

# templates that put a crafted modifier on the item (research templates.json uses_crafted_slot)
CRAFTED_TEMPLATES = {'T02', 'T06', 'T14'}
BONE_KIND = {'jawbone': 'weapon', 'rib': 'armour', 'collarbone': 'jewellery', 'cranium': 'jewel'}
MARK_KIND = {'iron': 'weapon', 'hide': 'armour', 'gold': 'jewellery', 'bloodstone': 'jewel'}
MARK_GRADE = {'crimson': 0, 'scarlet': 0, 'vermilion': 0, 'raw': 0,
              'sanguine': 1, 'incurable': 1, 'auric': 1,
              'sovereign': 2, 'undying': 2, 'eternal': 2}
ORB_KEY = {'Orb of Transmutation': 'transmute', 'Orb of Augmentation': 'augment', 'Regal Orb': 'regal',
           'Exalted Orb': 'exalt', 'Chaos Orb': 'chaos'}


def slot_kind(base_type: str) -> str:
    from .stages import slot_kind as sk
    return sk('Staff' if base_type == 'Quarterstaff' else base_type)


def mark_kind(base_type: str) -> str:
    from .stages import forgemark_kind
    return forgemark_kind('Staff' if base_type == 'Quarterstaff' else base_type)


def fits_type(b, base_type: str) -> bool:
    if b is None:
        return False
    if base_type == 'Quarterstaff':
        return b.type == 'Staff' and b.sub_type == 'Warstaff'
    if base_type == 'Staff':
        return b.type == 'Staff' and b.sub_type != 'Warstaff'
    return b.type == base_type


def target_group(base_name: str, t: dict):
    """The target's mod group on this base. Armour targets name one group per armour kind (group_by_class
    'body_armour_str_dex' -> the base tag 'str_dex_armour')."""
    if t.get('group'):
        return t['group']
    b = moddb.base(base_name)
    for cls, g in (t.get('group_by_class') or {}).items():
        for n in (2, 1):
            tag = '_'.join(cls.split('_')[-n:]) + '_armour'
            if set(cls.split('_')[-n:]) <= {'str', 'dex', 'int'} and b and tag in b.tags:
                if n == 1 and any(x.endswith('_armour') and x.count('_') == 2 for x in b.tags):
                    continue
                return g
    return None


def target_rolls(base_name: str, t: dict) -> bool | None:
    """True/False = the target group can / can't appear on this base; None = not checked (other sources)."""
    src = t.get('source') or 'normal'
    g = target_group(base_name, t)
    if g is None:
        return False
    t = dict(t, group=g)
    if src == 'normal':
        return any(m.group == t['group'] and m.side == t['side'] for m, _w in moddb.weighted_pool(base_name))
    if src == 'essence':
        return any(m.group == t['group'] for _e, m in moddb.essences_for(moddb.base(base_name)))
    if src == 'desecrated':
        return any(m.group.endswith(t['group']) or m.group == t['group'] for m in moddb.desecrated_pool(base_name))
    return None


def bases_of(base_type: str) -> list:
    """Every base the coach knows for this recipe slot (Quarterstaff = warstaves, Staff = the others)."""
    return sorted(b.name for b in moddb._data()['bases'].values() if fits_type(b, base_type))


def base_problem(base_name: str, targets: list) -> str:
    """Why this base can't make the recipe ('' = no known reason): a must-have mod that can't roll on it."""
    if not moddb.weighted_pool(base_name):
        return ''
    bad = [t for t in targets if target_rolls(base_name, t) is False]
    return ('꼭 필요한 옵션이 이 베이스엔 안 붙어요: ' + ', '.join(t.get('ko') or t.get('group') or '?' for t in bad)) if bad else ''


def _orb_min(en: str) -> int:
    cur = datastore.load('craft_rules.json').get('currencies') or {}
    for pre, key in (('Greater ', 'greater_'), ('Perfect ', 'perfect_')):
        if en.startswith(pre) and en[len(pre):] in ORB_KEY:
            return int((cur.get(key + ORB_KEY[en[len(pre):]]) or {}).get('min_mod_level') or 0)
    return 0


def check_and_fix(r: dict):
    from .coach import lord_omen_fits
    info = r['r101']
    stype = info['base_type']
    kind = slot_kind(stype)
    fixes, problems = [], []
    ilvl = int(r['base'].get('ilvl_min') or 1)

    def raise_to(level, why):
        nonlocal ilvl
        if level > ilvl:
            fixes.append({'what': f'최소 아이템 레벨 {ilvl} → {level}', 'why': why, 'source': '코치 규칙 (craft_rules.json)'})
            ilvl = level

    # 1. bases: right type, and every must-have target can roll there
    check_bases = list(info['bases']) or (['Ruby'] if stype == 'Jewel' else [])
    kept = []
    for name in check_bases:
        b = moddb.base(name)
        if b is not None and not moddb.weighted_pool(name):
            problems.append('코치 옵션 데이터에 이 종류의 옵션이 없어요 (주얼 등은 코치·연습이 아직 지원 안 함)')
            break
        if not fits_type(b, stype):
            fixes.append({'what': f'베이스 {name} 뺌', 'why': '코치 데이터에 없는 베이스이거나 종류가 달라요',
                          'source': 'PoB2 v0.26.0 베이스 (앱 데이터)'})
            continue
        bad = [t for t in info['targets'] if target_rolls(name, t) is False]
        if bad:
            fixes.append({'what': f'베이스 {name} 뺌', 'source': 'PoB2 옵션 풀 (앱 데이터)',
                          'why': '이 베이스엔 꼭 필요한 옵션이 안 붙어요: ' + ', '.join(t.get('ko') or t.get('group') or '?' for t in bad)})
            continue
        kept.append(name)
    if check_bases and not kept and not problems:
        problems.append('꼭 필요한 옵션이 붙는 베이스가 하나도 없어요')
    if info['bases']:
        info['bases'] = kept
        r['base']['examples'] = [f'{datastore.ko_name(n)} ({n})' if datastore.ko_name(n) else n for n in kept]

    # 2. item level: orbs, must-have target levels
    p = info.get('params') or {}
    for k in ('transmute', 'augment', 'regal', 'exalt', 'chaos'):
        if p.get(k):
            raise_to(_orb_min(p[k]), f'{p[k]}의 최소 옵션 레벨')
    for t in info['targets']:
        if t.get('min_mod_level') and (t.get('source') or 'normal') == 'normal':
            raise_to(int(t['min_mod_level']), f'꼭 필요한 옵션 "{t.get("ko") or t.get("group")}"의 옵션 레벨')

    route = [x.split('_')[0] for x in info['route']]
    # 3. bone
    bone = (p.get('bone') or '').lower()
    if bone and 'T05' in route:
        bk = next((v for k, v in BONE_KIND.items() if k in bone), None)
        if bk and bk != kind:
            problems.append(f'{p["bone"]}는 이 부위에 못 써요')
        if 'ancient' in bone:
            raise_to(int(datastore.load('craft_rules.json')['bones']['grades']['ancient'].get('min_mod_level') or 40),
                     '고대 뼈의 최소 옵션 레벨')
        if 'gnawed' in bone and ilvl > 64:
            problems.append('갉힌 뼈는 아이템 레벨 64 이하만')
    # 4. lord omen
    if p.get('lord_omen') and not lord_omen_fits('Staff' if stype == 'Quarterstaff' else stype):
        problems.append('군주 징조는 무기·장신구 훼손에만 써요')
    # 5. forgemark
    mark = (p.get('mark') or '').lower()
    if mark and any(x in route for x in ('T10', 'T26')):
        mk = next((v for k, v in MARK_KIND.items() if k in mark), None)
        if mk and mk != mark_kind(stype):
            problems.append(f'{p["mark"]}는 이 부위에 못 찍어요')
        grade = next((v for k, v in MARK_GRADE.items() if mark.startswith(k)), None)
        grades = datastore.load('craft_rules.json')['forgemark']['grades']
        if grade:
            raise_to(int(grades[grade].get('min_mod_level') or 0), f'{p["mark"]}의 최소 옵션 레벨')
        elif grade == 0 and ilvl > int(grades[0].get('max_ilvl') or 64):
            problems.append('기본 징표는 아이템 레벨 64 이하만')
    # 6. essence (magic -> rare)
    if p.get('essence') and 'T02' in route:
        bases = [moddb.base(n) for n in (info['bases'] or check_bases)]
        found = [e for b in bases if b for e, _m in moddb.essences_for(b) if e['name'] == p['essence']]
        if not found:
            problems.append(f'{p["essence"]}가 이 베이스에 안 맞아요')
        else:
            from .sim import is_perfect
            if is_perfect(found[0]):
                problems.append(f'{p["essence"]}는 희귀 아이템용이라 마법 → 희귀 단계에 못 써요')
    # 7. order: one crafted mod, no forgemark after a fracture, Breach only on jewellery
    crafted = [t for t in dict.fromkeys(route) if t in CRAFTED_TEMPLATES]
    if len(crafted) > 1:
        problems.append('제작 옵션을 두 번 넣어요 (아이템당 1개): ' + ', '.join(crafted))
    if 'T09' in route and 'T10' in route[route.index('T09'):]:
        problems.append('분열의 오브 뒤에 제련의 징표를 써요 (분열된 아이템엔 못 찍어요)')
    if 'T14' in route and stype not in ('Ring', 'Amulet'):
        problems.append('균열의 에센스 + 기폭제 단계는 반지·목걸이용이에요')
    r['base']['ilvl_min'] = ilvl
    if r['base'].get('ilvl_ideal') and r['base']['ilvl_ideal'] < ilvl:
        r['base']['ilvl_ideal'] = ilvl
    return fixes, problems
