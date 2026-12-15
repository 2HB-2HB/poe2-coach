"""Built-in crafting recipes per item type (data/recipes.json, research 2026-12-15, POE2 1.0).

Each recipe: base advice, must/nice targets, tiers (cheap / mid / high) of steps, finishing, when to buy instead.
The coach picks the recipes that fit the copied item's base type and guesses which step the item is at.
Prices in the file are a 12/15 poe.ninja snapshot: shown as "참고 시세", never as live prices.
"""
from __future__ import annotations

from dataclasses import dataclass
from functools import lru_cache

from .. import datastore

TIER_KO = {'cheap': '저예산', 'mid': '중간', 'high': '고급'}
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


def for_base(base_type: str, sub_type: str | None = None) -> list:
    return [r for r in data()['recipes'] if _slot_matches(r['slot'], base_type, sub_type)]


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


def steps_view(recipe: dict, tier: str, state=None) -> list:
    t = next((x for x in recipe['tiers'] if x['tier'] == tier), None)
    if not t:
        return []
    steps = t['steps']
    now = -1
    if state is not None and state.rarity in ('Normal', 'Magic', 'Rare'):
        free = state.free('prefix') + state.free('suffix') if state.rarity != 'Normal' else 6
        now = guess_step(steps, state.rarity, free, bool(state.desecrated))
    out = []
    for i, s in enumerate(steps):
        out.append(StepView(i + 1, s['do'], [name_of(u) for u in s.get('use', [])],
                            [name_of(o) for o in s.get('omen', [])], s.get('if', ''), s.get('on_fail', ''),
                            s.get('source', ''), i == now))
    return out


def tier_cost(recipe: dict, tier: str) -> str:
    t = next((x for x in recipe['tiers'] if x['tier'] == tier), None)
    return t.get('est_cost', '') if t else ''
