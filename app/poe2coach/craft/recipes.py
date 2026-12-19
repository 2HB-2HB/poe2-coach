"""Built-in crafting recipes per item type (data/recipes.json, research 2026-12-15, POE2 1.0).

Each recipe: base advice, must/nice targets, tiers (cheap / mid / high) of steps, finishing, when to buy instead.
The coach picks the recipes that fit the copied item's base type and guesses which step the item is at.
Prices in the file are a 12/15 poe.ninja snapshot: shown as "참고 시세", never as live prices.
"""
from __future__ import annotations

from dataclasses import dataclass
from functools import lru_cache

from .. import datastore

TIER_KO = {'budget': '간단', 'cheap': '저예산', 'mid': '중간', 'high': '고급'}
MARTIAL = {'Two Hand Mace', 'One Hand Mace', 'Spear', 'Crossbow', 'Flail', 'Two Hand Sword', 'One Hand Sword',
           'Two Hand Axe', 'One Hand Axe', 'Dagger', 'Claw', 'Talisman'}


@lru_cache(maxsize=1)
def data():
    return datastore.load('recipes.json')


def _slot_matches(slot: str, base_type: str, sub_type: str | None) -> bool:
    if slot == 'Martial Weapon':
        return base_type in MARTIAL or (base_type == 'Staff' and sub_type == 'Warstaff')
    parts = [p.strip() for p in slot.split('/')]
    if base_type == 'Staff' and sub_type == 'Warstaff':
        return False
    return base_type in parts


def is_generic(recipe: dict) -> bool:
    """'Any ...' recipes (beginner 4-mod, campaign crimson, reforge finish) fit every base."""
    return recipe.get('slot', '').startswith('Any')


def for_base(base_type: str, sub_type: str | None = None) -> list:
    """Recipes for this base: slot-specific ones first, then the generic 'Any' ones."""
    rs = data()['recipes']
    own = [r for r in rs if not is_generic(r) and _slot_matches(r['slot'], base_type, sub_type)]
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


def steps_view(recipe: dict, tier: str, state=None, base_type: str = '') -> list:
    t = next((x for x in recipe['tiers'] if x['tier'] == tier), None)
    if not t:
        return []
    steps = t['steps']
    now = -1
    if state is not None and state.rarity in ('Normal', 'Magic', 'Rare'):
        free = state.free('prefix') + state.free('suffix') if state.rarity != 'Normal' else 6
        now = guess_step(steps, state.rarity, free, bool(state.desecrated))
    from .stages import slot_kind
    kind = slot_kind(base_type) if base_type else ''
    out = []
    for i, s in enumerate(steps):
        out.append(StepView(i + 1, s['do'], [name_of(u) for u in s.get('use', []) if _bone_fits(u, kind)],
                            [name_of(o) for o in s.get('omen', [])], s.get('if', ''), s.get('on_fail', ''),
                            s.get('source', ''), i == now))
    return out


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
        if score > best_score:
            best, best_score = r, score
    return best
