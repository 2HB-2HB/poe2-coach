"""Built-in crafting recipes per item type (data/recipes.json, research 2026-12-15, POE2 1.0).

Each recipe: base advice, must/nice targets, tiers (cheap / mid / high) of steps, finishing, when to buy instead.
The coach picks the recipes that fit the copied item's base type and guesses which step the item is at.
Prices in the file are a 12/15 poe.ninja snapshot: shown as "참고 시세", never as live prices.
"""
from __future__ import annotations

from dataclasses import dataclass
from functools import lru_cache

from .. import datastore

TIER_KO = {'budget': '간단', 'cheap': '저예산', 'mid': '중간', 'high': '고급',
           # real_* routes (research 2026-12-19: the ways people actually craft)
           'endgame_perfect': '완벽 재화', 'abyssal': '훼손', 'conqueror_reforge': '정복자 재련',
           'fracture_chaos': '분열 + 카오스',
           # recipes with a recorded real craft (research crafting-1.0.1, data/recipes_101.json)
           'r101_low': '저자본', 'r101_mid': '중자본', 'r101_high': '고자본', 'r101_mirror': '미러급'}
# how much the player wants to spend: low while levelling, no limit for endgame gear (user, 2026-12-19:
# "레벨업 단계때는 싼 아이템 제작하겠지만 결국은 좋은 아이템을 제작하긴 해야")
BUDGETS = ('auto', 'low', 'normal', 'max')
BUDGET_KO = {'auto': '자동 (레벨에 맞춰)', 'low': '저예산', 'normal': '보통', 'max': '제한 없음 (좋은 템)'}
BUDGET_RANK = {'budget': 0, 'cheap': 0,
               'mid': 1, 'abyssal': 1, 'fracture_chaos': 1, 'hysteria_prefix': 1,
               'high': 2, 'endgame_perfect': 2, 'conqueror_reforge': 2, 'astrid_battle': 2,
               'perfect_enhancement': 2,
               'r101_low': 0, 'r101_mid': 1, 'r101_high': 2, 'r101_mirror': 2}
ENDGAME_LEVEL = 65          # maps open around here: from now on gear is made to keep


def auto_budget(level: int) -> str:
    """Levelling = cheap, endgame = the full route. Unknown level = middle."""
    if not level:
        return 'normal'
    return 'low' if level < ENDGAME_LEVEL else 'max'


def budget_of(choice: str, level: int = 0) -> str:
    return auto_budget(level) if choice not in ('low', 'normal', 'max') else choice


def pick_tier(recipe: dict, budget: str) -> str:
    """The recipe's route for this budget: the dearest one the budget allows (first in recipe order on ties),
    else the cheapest there is."""
    tiers = [t['tier'] for t in (recipe or {}).get('tiers', [])]
    if not tiers:
        return ''
    cap = {'low': 0, 'normal': 1, 'max': 2}.get(budget, 1)
    ok = [t for t in tiers if BUDGET_RANK.get(t, 1) <= cap]
    if not ok:
        return min(tiers, key=lambda t: BUDGET_RANK.get(t, 1))
    top = max(BUDGET_RANK.get(t, 1) for t in ok)
    return next(t for t in ok if BUDGET_RANK.get(t, 1) == top)


MARTIAL = {'Two Hand Mace', 'One Hand Mace', 'Spear', 'Crossbow', 'Flail', 'Two Hand Sword', 'One Hand Sword',
           'Two Hand Axe', 'One Hand Axe', 'Dagger', 'Claw', 'Talisman'}


@lru_cache(maxsize=1)
def data():
    d = datastore.load('recipes.json')
    extra = datastore.load('recipes_101.json') or {}
    if extra.get('recipes'):
        d = dict(d)                       # recipes with a recorded real craft go after the built-in ones
        d['recipes'] = list(d['recipes']) + [r for r in extra['recipes'] if r['id'] not in {x['id'] for x in d['recipes']}]
        d['glossary'] = {**extra.get('glossary', {}), **d['glossary']}
        d['essences'] = {**extra.get('essences', {}), **d['essences']}
    for r in d['recipes']:
        _normalize(r)
    return d


def recorded(recipe) -> bool:
    """A recipe from the research's recorded real crafts (someone made it for this slot/purpose/budget)."""
    return bool(recipe and recipe.get('r101'))


def price_date(recipe: dict, tier: str) -> str:
    t = next((x for x in (recipe or {}).get('tiers', []) if x['tier'] == tier), None)
    return (t or {}).get('price_date') or ''


def _normalize(r: dict):
    """real_* recipes keep their routes in 'routes'; give them the same 'tiers' shape the rest of the app reads."""
    if 'routes' in r and 'tiers' not in r:
        r['tiers'] = [{'tier': rt['route'], 'name': rt.get('name_kr', ''), 'est_cost': rt.get('est_cost', ''),
                       'steps': rt.get('steps', []), 'price_date': rt.get('price_date', '')} for rt in r['routes']]
        r['real'] = True
        r.setdefault('archetype', '실제 제작 루트')


def is_real(recipe) -> bool:
    """Routes people actually use (check -> continue or reset, stop points), recommended before the older ones."""
    return bool(recipe and recipe.get('real'))


def _slot_matches(slot: str, base_type: str, sub_type: str | None) -> bool:
    if slot == 'Quarterstaff':
        return base_type == 'Staff' and sub_type == 'Warstaff'
    if slot == 'Martial Weapon':
        return base_type in MARTIAL or (base_type == 'Staff' and sub_type == 'Warstaff')
    parts = [p.strip() for p in slot.split('/')]
    if base_type == 'Staff' and sub_type == 'Warstaff':
        return False
    return base_type in parts


def is_generic(recipe: dict) -> bool:
    """'Any ...' recipes (beginner 4-mod, campaign crimson, reforge finish) fit every base."""
    return recipe.get('slot', '').startswith('Any')


def blocked_why(recipe: dict, base_name: str = '', ilvl: int = 0) -> str:
    """Why a recorded-craft recipe does not fit this exact base ('' = it fits or nothing is known against it):
    a confirmed reason (0% base crit, a must-have mod that can't roll there) or an item level below the recipe's
    minimum. A base merely missing from the suggested list still fits."""
    info = (recipe or {}).get('r101') or {}
    if base_name and base_name in (info.get('blocked') or {}):
        return info['blocked'][base_name]
    need = int(((recipe or {}).get('base') or {}).get('ilvl_min') or 0)
    if ilvl and need and ilvl < need:
        return f'아이템 레벨 {ilvl} < 이 제작법 최소 {need}'
    return ''


def target_levels(recipe: dict, ilvl: int) -> list:
    """(Korean target line, mod level it needs, rolls at this item level?) for a recorded-craft recipe's must-have
    mods (user list 2026-12-29 #5: check every wanted mod against the item level before crafting)."""
    info = (recipe or {}).get('r101') or {}
    out = []
    for t in info.get('targets') or []:
        need = int(t.get('min_mod_level') or 0)
        if need:
            out.append((t.get('ko') or t.get('group') or '?', need, not ilvl or ilvl >= need))
    return out


def for_base(base_type: str, sub_type: str | None = None, base_name: str = '', ilvl: int = 0) -> list:
    """Recipes for this base: slot-specific ones first, then the generic 'Any' ones. With the exact base (and
    item level), recorded-craft recipes that can't work on it are left out."""
    rs = data()['recipes']
    own = [r for r in rs if not is_generic(r) and _slot_matches(r['slot'], base_type, sub_type)
           and not blocked_why(r, base_name, ilvl)]
    own.sort(key=lambda r: (not is_real(r) or recorded(r), not recorded(r)))   # real routes, recorded crafts, rest
    return own + [r for r in rs if is_generic(r)]


# Desecration bone per slot (craft_rules.json bones; a recipe step may list all three for 'Any' recipes)
BONE_IDS = {'weapon': 'jawbone', 'armour': 'rib', 'jewellery': 'collarbone', 'jewel': 'cranium'}


def _bone_fits(item_id: str, kind: str) -> bool:
    bone = item_id.rsplit('_', 1)[-1]
    if not kind or bone not in BONE_IDS.values():
        return True
    return BONE_IDS.get(kind) == bone


SELL_KEY = {'Ring': 'ring', 'Amulet': 'amulet', 'Belt': 'belt', 'Gloves': 'gloves', 'Boots': 'boots',
            'Wand': 'wand_staff', 'Staff': 'wand_staff'}


def sell_tip(base_type: str):
    """(text, source/status) from the market tips (one video source, unverified) or None."""
    tips = data().get('market_tips_kr') or {}
    sc = tips.get('sell_checklist') or {}
    from .stages import slot_kind
    key = SELL_KEY.get(base_type) or ('weapon' if slot_kind(base_type) == 'weapon' else 'non_weapon')
    txt = sc.get(key)
    status = tips.get('status', '')
    note = '미검증 (영상 1곳 기준)' if not status or status.startswith('unverified') else status
    return (txt, f"{tips.get('source', '')} · {note}") if txt else None


def all_recipes() -> list:
    return list(data()['recipes'])


def name_of(item_id: str) -> str:
    """Glossary id or 'ess:<id>' -> Korean name (falls back to the id)."""
    d = data()
    if item_id.startswith('ess:'):
        e = d['essences'].get(item_id[4:])
        return e['kr'] if e else item_id[4:]
    g = d['glossary'].get(item_id)
    return g['kr'] if g else item_id


def price_of(item_id: str):
    d = data()
    src = d['essences'].get(item_id[4:]) if item_id.startswith('ess:') else d['glossary'].get(item_id)
    return (src or {}).get('price_chaos')


@dataclass
class StepView:
    index: int
    text: str
    uses: list
    omens: list
    cond: str
    on_fail: str
    source: str
    now: bool = False
    on_success: str = ''
    stop_or_buy: str = ''
    losses: str = ''
    warn: str = ''
    check: bool = False


ADD_FIRST = ('transmute', 'augment')
TO_RARE = ('regal', 'alchemy')


def _kinds(step):
    ids = list(step.get('use', [])) + list(step.get('omen', []))
    s = ' '.join(ids)
    return {
        'start': any(k in s for k in ADD_FIRST),
        'to_rare': s.count('ess:') > 0 or any(k in s for k in TO_RARE),
        'bone': any(k in s for k in ('jawbone', 'rib', 'collarbone', 'cranium', 'skull')),
        'fix': any(k in s for k in ('chaos', 'annul', 'erasure', 'whittling', 'iron', 'hide', 'gold', 'crystal',
                                     'fracture', 'bloodstone', 'copper', 'silver', 'leather', 'bloodvial')),
        'add': 'exalt' in s,
    }


def is_check(step: dict) -> bool:
    """A '체크:' step: nothing to use, only continue (on_success) or reset (on_fail)."""
    return not step.get('use') and not step.get('omen') and bool(step.get('on_fail'))


def check_need(step: dict) -> int:
    """How many wanted mods the check asks for ('2개 이상' -> 2, else 1)."""
    import re
    m = re.search(r'(\d)\s*개\s*이상', step.get('do', ''))
    return int(m.group(1)) if m else 1


def roll_runes() -> set:
    """Socket-bound runes that let a mod family roll ('옵션 굴림'): only useful while a slot is still empty."""
    g = data()['glossary']
    return {k for k, v in g.items() if '소켓 고정 룬' in (v.get('note') or '') and '옵션' in (v.get('note') or '')
            and '없애고' not in (v.get('note') or '')}


IRREVERSIBLE = ('vaal',)


# forgemark materials (craft_rules forgemark + upgrading marks): none can go on an item with a fractured line
# (poe2db Forgemarks: "you cannot Forgemark an item that already has a Fractured Modifier"; upgrading marks are a
# type of Forgemark)
FORGEMARK_IDS = frozenset({'crimson_iron', 'sanguine_iron', 'sovereign_iron', 'scarlet_hide', 'incurable_hide',
                           'undying_hide', 'vermilion_gold', 'auric_gold', 'eternal_gold', 'raw_bloodstone',
                           'crimson_copper', 'crimson_leather', 'crimson_silver'})


def bloodvials() -> dict:
    """id -> bloodvial facts from craft_rules.json (poe2db, 2026-12-29)."""
    bv = datastore.load('craft_rules.json').get('bloodvial') or {}
    return {x['id']: dict(x, min_mod_level=bv.get('min_mod_level', 65), fractured_ok=bv.get('fractured_ok'))
            for x in bv.get('items', [])}


def bloodvial_slot(base_type: str) -> str:
    """The word a bloodvial's 'slots' use for this base type ('' = no bloodvial names it)."""
    from .stages import slot_kind
    if base_type in ('Quiver', 'Belt', 'Ring', 'Amulet'):
        return base_type.lower()
    k = slot_kind(base_type)
    return k if k in ('weapon', 'armour') else ''


def bloodvial_fit(vid: str, base_type: str) -> str:
    """'yes' / 'unsure' / 'no' / '' (unknown vial or base)."""
    v = bloodvials().get(vid)
    slot = bloodvial_slot(base_type)
    if not v or not slot:
        return '' if not v else 'no'
    if slot in v['slots']:
        return 'yes'
    return 'unsure' if slot in v.get('slots_unsure', []) else 'no'


def shown_vials(use: list, base_type: str) -> list:
    """The step's bloodvials worth naming for this base: a step that lists several (one per slot) keeps the ones that
    fit; a step with only wrong ones keeps them, so the warning can say so."""
    vs = [u for u in use if u in bloodvials()]
    if not base_type:
        return vs
    ok = [u for u in vs if bloodvial_fit(u, base_type) != 'no']
    return ok or vs


SLOT_KO = {'weapon': '무기', 'quiver': '화살통', 'armour': '방어구', 'belt': '허리띠', 'amulet': '목걸이', 'ring': '반지'}


def mark_warn(step: dict, item: dict | None) -> list:
    """What stops a forgemark / bloodvial step on this item: [(kind, text)], kind 'block' (can't be done) or
    'unsure' (not confirmed). item = {'base_type', 'ilvl', 'fractured'}; None = nothing known, no warning."""
    if not item:
        return []
    use = list(step.get('use', []))
    out = []
    marks = [u for u in use if u in FORGEMARK_IDS]
    if marks and item.get('fractured'):
        out.append(('block', '분열된 옵션이 있는 아이템이라 제련의 징표(' + ', '.join(name_of(u) for u in marks)
                    + ')를 못 써요 (poe2db). 이 제작법으로 이미 재련을 끝낸 거라면 이 단계는 지나간 거예요.'))
    vials = bloodvials()
    ilvl, bt = int(item.get('ilvl') or 0), item.get('base_type') or ''
    shown = shown_vials(use, bt)
    low = [vials[u] for u in shown if ilvl and ilvl < vials[u]['min_mod_level']]
    if low:
        # poe2db Minimum_Modifier_Level: currency can't be used on an item whose level is below its minimum
        out.append(('block', f"{', '.join(v['ko'] for v in low)}: 최소 속성 레벨 {low[0]['min_mod_level']}이라 "
                    f'아이템 레벨 {ilvl}엔 못 써요.'))
    for u in shown:
        v = vials[u]
        fit = bloodvial_fit(u, bt) if bt else ''
        where = '·'.join(SLOT_KO.get(x, x) for x in v['slots'])
        right = [x['ko'] for k, x in vials.items() if bloodvial_fit(k, bt) == 'yes'] if bt else []
        if fit == 'no':
            out.append(('block', f"{v['ko']}은(는) {where}용이라 이 아이템엔 못 써요"
                        + (f" (이 부위는 {', '.join(right)})." if right else '.')))
        elif fit == 'unsure':
            out.append(('unsure', f"{v['ko']}이(가) 이 부위에 되는지 확인 필요: poe2db 설명과 사용법 줄이 서로 달라요."))
    frac = [vials[u]['ko'] for u in shown
            if item.get('fractured') and vials[u].get('fractured_ok') is not True]
    if frac:
        out.append(('unsure', f"{', '.join(frac)}: 분열된 옵션이 있는 아이템에 쓸 수 있는지 미확인이에요 "
                    '(poe2db엔 피의 징표가 제련의 징표와 "똑같이 동작"한다고만 나와요). 게임에서 확인하세요.'))
    return out


def step_warn(step: dict, free_slots=None, item: dict | None = None) -> str:
    """Fixed warnings for a step: Vaal is never undone; a roll rune with no empty slot does nothing; a forgemark /
    bloodvial the item can't take (mark_warn)."""
    use = set(step.get('use', []))
    out = [t for _, t in mark_warn(step, item)]
    if use & set(IRREVERSIBLE):
        out.append('되돌릴 수 없음: 바알 타락 결과는 랜덤이고, 그 뒤엔 일반 재화를 못 써요')
        if '소켓' in step.get('do', '') or '홈' in step.get('do', ''):
            # poe2db Exceptional_Item (checked 2026-12-19): extra augment socket or quality over max
            out.append('추가 홈은 처음부터 특상품(Exceptional) 베이스를 사는 방법도 있어요 (타락 없음)')
    rr = use & roll_runes()
    if rr:
        names = ', '.join(name_of(x) for x in sorted(rr))
        if free_slots == 0:
            out.append(f'빈칸이 없어요: {names}은(는) 지금 박아도 효과가 없으니 박지 마세요')
        else:
            out.append(f'{names}: 빈칸이 있을 때 박고, 그 다음에 엑잘로 채워야 의미가 있어요 (확률은 비공개)')
    return ' / '.join(out)


def guess_step(steps: list, rarity: str, free_slots: int, has_desecrated: bool) -> int:
    """Rough guess of which step of a tier the item is at (shown as 추정)."""
    kinds = [_kinds(s) for s in steps]

    def first(pred, default=None):
        return next((i for i, k in enumerate(kinds) if pred(k)), default)
    if rarity == 'Normal':
        return first(lambda k: k['start'], 0)
    if rarity == 'Magic':
        return first(lambda k: k['to_rare'], first(lambda k: k['start'], 0))
    if free_slots == 0:
        return first(lambda k: k['fix'], len(steps) - 1)
    if free_slots == 1 and not has_desecrated:
        return first(lambda k: k['bone'], first(lambda k: k['add'], len(steps) - 1))
    after = first(lambda k: k['to_rare'], -1)
    return next((i for i, k in enumerate(kinds) if i > after and (k['add'] or k['bone'] or k['fix'])), len(steps) - 1)


def route_now(steps: list, rarity: str, n_mods: int, free: int, met: int, wanted: int, marks: dict | None = None):
    """Where a real route stands for this item: (0-based step, check) where check is None (no check right before),
    True (the check before this step passed), False (the check failed: that check step is 'now', reset) or
    'stop' (a full rare that is not done: the last filling step's stop point, use it or start over).
    -1 = the route has no step for this state."""
    kinds = [_kinds(s) for s in steps]
    checks = [is_check(s) for s in steps]
    # '(선택) …' / '(고위험, 선택) …' side steps are never where the item 'is'
    optional = [s.get('do', '').lstrip().startswith('(') and '선택' in s.get('do', '')[:12] for s in steps]

    def first(pred, start=0):
        return next((i for i in range(start, len(steps)) if not checks[i] and not optional[i] and pred(i)), None)
    uses = [' '.join(s.get('use', [])) for s in steps]
    if rarity == 'Normal':
        now = first(lambda i: kinds[i]['start'])
        now = 0 if now is None else now
    elif rarity == 'Magic':
        aug = first(lambda i: 'augment' in uses[i])
        rare = first(lambda i: kinds[i]['to_rare'])
        if n_mods < 2 and aug is not None and (rare is None or aug < rare):
            now = aug
        else:
            now = rare if rare is not None else first(lambda i: kinds[i]['add'])
    elif marks is not None and any(s.get('op') == 'fracture' or s.get('op') == 'breach' for s in steps):
        # recorded route with a fracture / Breach step (2.6.6, review 5695eaf): the same fill template comes
        # before and after them, so the item's marks (a fractured line, a used crafted slot) say which side it is on
        r = _route_marked(steps, kinds, checks, optional, free, met, wanted, marks)
        if r is not None:
            return r
        now = None
    else:
        after = first(lambda i: kinds[i]['to_rare'])
        after = -1 if after is None else after
        if free > 0:
            now = first(lambda i: kinds[i]['add'] or kinds[i]['bone'], after + 1)
        elif wanted and met >= wanted:
            # done with the mods: the first finishing step (quality, sockets, runes ...)
            now = first(lambda i: not any(kinds[i][k] for k in ('start', 'to_rare', 'add', 'bone')), after + 1)
        else:
            # full and not done: real routes stop here (use it, or a fresh base), no annul/exalt loop
            fills = [i for i in range(after + 1, len(steps))
                     if not checks[i] and not optional[i] and (kinds[i]['add'] or kinds[i]['bone'])]
            return (fills[-1], 'stop') if fills else (-1, None)
    if now is None:
        return -1, None
    if now > 0 and checks[now - 1]:
        if met < check_need(steps[now - 1]):
            return now - 1, False
        return now, True
    return now, None


BREACH_GROUP = 'LocalMaximumQuality'      # Essence of the Breach: "+20% to Maximum Quality", fractured + crafted


def route_marks(state) -> dict:
    """What the copy says about where a recorded fracture / Breach route stands (review a439ce9): how many lines
    a Fracturing Orb could hit (not desecrated, not fractured), whether a fractured line from the orb (not the
    Breach line) is a wanted one, whether the crafted slot holds the Breach line or something else."""
    slots = [s for s in state.slots if s.side in ('prefix', 'suffix')]
    wanted = [t for t in state.targets if not t.optional]
    base = state.base.name

    def is_wanted(s):
        return any(t.met_by(base, s.mod) for t in wanted)
    def is_kept(s):
        return any(t.met_by(base, s.mod) for t in state.targets)      # optional ones are kept too
    orb = [s for s in slots if s.fractured and not s.crafted]
    breach = [s for s in slots if s.crafted and s.fractured and s.mod is not None and s.mod.group == BREACH_GROUP]
    other = [s for s in slots if s.crafted and s not in breach]
    can = [s for s in slots if not s.fractured and not s.desecrated and not s.unrevealed]
    # Breach goes in as a prefix and removes one of the prefixes the sim / game may pick: every non-fractured
    # prefix, desecrated or unrevealed ones included (review 9cf9fd2). Safe only when every one of them is a line
    # to lose.
    cands = [s for s in slots if s.side == 'prefix' and not s.fractured]
    # a line whose mod the data can't name (mod None) is never "to lose": unknown counts as kept (review d355af8)
    kept = [s for s in cands if s.unrevealed or s.mod is None or is_kept(s)]
    if not cands:
        bp = 'need_prefix' if state.free('prefix') > 0 else 'stuck'
    elif not kept:
        bp = 'safe'
    elif len(kept) == len(cands):
        bp = 'protect'
    else:
        bp = 'risk'
    return {'fracturable': len(can), 'core_fracturable': sum(1 for s in can if is_wanted(s)),
            'breach_prefix': bp,
            'fractured': bool(orb), 'fracture_ok': any(is_wanted(s) for s in orb),
            'breach': bool(breach), 'crafted_full': len(other) + len(breach) >= state.crafted_cap,
            'crafted_other': bool(other)}


def _route_marked(steps, kinds, checks, optional, free, met, wanted, marks):
    """route_now for a recorded route with fracture / Breach steps (Rare items). Returns (step, check) where check
    may also be 'unsure' (the copy can't tell two steps apart), 'fracture_miss' (the orb locked a line that isn't
    wanted), 'crafted_full' (another crafted line holds the slot Breach needs), 'no_core' (nothing wanted to lock),
    'breach_need_prefix' / 'breach_stuck' / 'breach_protect' / 'breach_risk' (Breach would have nothing to replace,
    or could take a kept prefix); -1 step in those cases. None =
    fall back to the plain rules."""
    ops = [s.get('op') for s in steps]
    ok = [not checks[i] and not optional[i] for i in range(len(steps))]
    frac = next((i for i, o in enumerate(ops) if o == 'fracture'), None)
    breach = next((i for i, o in enumerate(ops) if o == 'breach'), None)
    to_rare = next((i for i in range(len(steps)) if ok[i] and kinds[i]['to_rare'] and ops[i] != 'breach'), -1)
    if frac is not None and not marks.get('fractured'):
        # before the fracture: fill until exactly 4 lines the orb can hit (desecrated ones don't count), then stop
        n = marks.get('fracturable')
        enough = n >= 4 if n is not None else free == 0
        if not enough:
            if free > 0:
                i = next((i for i in range(to_rare + 1, frac) if ok[i] and kinds[i]['add']), None)
                if i is not None:
                    return i, None
            return -1, 'unsure'
        if marks.get('core_fracturable') == 0:
            return -1, 'no_core'     # 4 lines but none worth locking: no Divine / Fracturing Orb on it
        last_add = max((i for i in range(to_rare + 1, frac) if ok[i] and kinds[i]['add']), default=to_rare)
        i = next((i for i in range(last_add + 1, frac + 1) if ok[i]), frac)
        return i, None
    if frac is not None and not marks.get('fracture_ok', True):
        return -1, 'fracture_miss'
    floor = frac if frac is not None else to_rare
    if breach is not None and breach > floor:
        if not marks.get('breach', marks.get('crafted')):
            if marks.get('crafted_full'):
                return -1, 'crafted_full'
            bp = marks.get('breach_prefix', 'safe')
            if bp != 'safe':
                # the recipe's own on_fail: no prefix to throw away -> add one first; wanted ones could go -> the
                # user decides (no odds: removal weights unconfirmed)
                return -1, 'breach_' + bp
            return breach, None
        floor = breach
    loop = [i for i in range(floor + 1, len(steps)) if ops[i] in ('annul_down', 'chaos_one')]
    adds = [i for i in range(floor + 1, len(steps)) if ok[i] and (kinds[i]['add'] or kinds[i]['bone'])]
    if free > 0:
        if loop and adds and loop[0] < adds[0]:
            return -1, 'unsure'      # still rolling the one line, or done and filling again: the copy can't say
        return (adds[0], None) if adds else (-1, None)
    if wanted and met >= wanted:
        i = next((i for i in range(floor + 1, len(steps)) if ok[i] and not any(
            kinds[i][k] for k in ('start', 'to_rare', 'add', 'bone'))
            and ops[i] not in ('annul_down', 'chaos_one', 'catalyst', 'repair_plan', 'repair')), None)
        return (i, None) if i is not None else (-1, None)
    return (adds[-1], 'stop') if adds else (-1, None)


def steps_view(recipe: dict, tier: str, state=None, base_type: str = '', free_slots=None,
               item: dict | None = None) -> list:
    t = next((x for x in recipe['tiers'] if x['tier'] == tier), None)
    if not t:
        return []
    steps = t['steps']
    now = -1
    if state is not None and state.rarity in ('Normal', 'Magic', 'Rare'):
        free = state.free('prefix') + state.free('suffix') if state.rarity != 'Normal' else 6
        now = guess_step(steps, state.rarity, free, bool(state.desecrated))
        if free_slots is None:
            free_slots = free
    from .stages import slot_kind
    kind = slot_kind(base_type) if base_type else ''
    out = []
    for i, s in enumerate(steps):
        src = s.get('source', '')
        if isinstance(src, list):
            src = ' / '.join(src)
        vials = set(shown_vials(s.get('use', []), base_type))
        out.append(StepView(i + 1, s['do'], [name_of(u) for u in s.get('use', []) if _bone_fits(u, kind)
                                             and (u in vials or u not in bloodvials())],
                            [name_of(o) for o in s.get('omen', [])], s.get('if', ''), s.get('on_fail', ''),
                            src, i == now, s.get('on_success', ''), s.get('stop_or_buy', ''),
                            s.get('possible_losses', ''), step_warn(s, free_slots, item), is_check(s)))
    return out


def tier_label(recipe: dict, tier: str) -> str:
    t = next((x for x in (recipe or {}).get('tiers', []) if x['tier'] == tier), None)
    return (t or {}).get('name') or TIER_KO.get(tier, tier)


def tier_cost(recipe: dict, tier: str) -> str:
    t = next((x for x in recipe['tiers'] if x['tier'] == tier), None)
    return t.get('est_cost', '') if t else ''


def _words(text: str) -> set:
    import re
    text = re.sub(r'\(.*?\)|[+%~\d.\-]', ' ', text or '')
    return {w for w in re.split(r'[\s/,·]+', text) if len(w) >= 2}


def best_for_targets(recipes: list, labels: list):
    """The built-in recipe whose must/nice mods overlap the wanted mods most (slot recipes first, generic last).
    None when nothing overlaps."""
    want = [_words(x) for x in labels]
    best, best_score = None, 0
    for r in recipes:
        t = r.get('targets') or {}
        score = 0
        for k, wt in (('must', 2), ('nice', 1)):
            for entry in t.get(k, []):
                ew = _words(entry)
                if any(len(ew & w) >= 2 or (ew and ew <= w) for w in want):
                    score += wt
        if is_generic(r):
            score -= 0.5
        if is_real(r) and not recorded(r):
            # recorded real crafts (r101) compete on how well their mods match, no bonus
            # the ways people actually craft come first (user 2026-12-19: '이런건 제작법이 아니잖아');
            # a real route fits its slot even when the words of the wanted mods differ
            score = max(score, 0) + 1.5
        if score > best_score:
            best, best_score = r, score
    return best
