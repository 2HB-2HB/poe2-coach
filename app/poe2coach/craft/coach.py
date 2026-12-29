"""Step-by-step crafting coach.

Given the item as copied from the game and the modifiers the player wants, it answers:
  * where the item stands now (prefix/suffix used, which wanted mods are there, which are missing),
  * what to do RIGHT NOW: which currency / essence / omen, and the odds for that one step,
  * what to do after success or failure, and when to stop (finished, impossible, too expensive).

Odds come from the official PoB2 mod table (which mods can roll, mod levels), the game's spawn weights
per item class from poe2db.tw (data/mod_weights.json, where known) and a seeded simulation of each action.
Without known weights every possible mod counts the same and the text says so.
Rules marked unverified in data/craft_rules.json are shown as 미확인.
"""
from __future__ import annotations

import random
import time
import re
from dataclasses import dataclass, field
from functools import lru_cache

from .. import datastore
from ..items.model import Item
from . import moddb, stages

SIMULATIONS = 1000
COST_RANK = ['transmute', 'augment', 'regal', 'alchemy', 'exalt', 'chaos', 'annul', 'essence', 'greater_transmute',
             'greater_augment', 'greater_regal', 'greater_exalt', 'greater_chaos', 'perfect_transmute',
             'perfect_augment', 'perfect_regal', 'perfect_exalt', 'perfect_chaos', 'perfect_essence', 'bone_gnawed',
             'bone_preserved', 'bone_ancient', 'divine', 'forgemark_0', 'forgemark_1', 'forgemark_2', 'fracture']


@lru_cache(maxsize=1)
def rules():
    return datastore.load('craft_rules.json')


@dataclass(frozen=True)
class Target:
    group: str
    side: str
    min_tier: int | None = None     # 1 = best; None = any tier
    label: str = ''
    optional: bool = False          # 선택 목표: nice to have, never worth risking the must-have lines (user 2026-12-28)

    def met_by(self, base_name, m: moddb.ModDef | None) -> bool:
        if m is None or m.group != self.group or m.side != self.side:
            return False
        if self.min_tier is None or self.group.startswith('훼손:'):
            return True
        t = moddb.tier_of(base_name, m)
        return t is not None and t <= self.min_tier


@dataclass
class Slot:
    """One modifier on the item as the simulation sees it."""
    side: str | None
    mod: moddb.ModDef | None
    text: str
    fractured: bool = False
    desecrated: bool = False
    unrevealed: bool = False
    level_sure: bool = True          # mod level certain (numbers + name fit one level); False = a guess
    crafted: bool = False            # crafted line (essence, alloy, Breach) as the copy marks it


# research 2026-12-19 (Exiled-Exchange-2 ko client strings): an unrevealed desecrated mod copies as
# '훼손된 접두어' / '훼손된 접미어' (the whole line), English 'Unrevealed Desecrated Prefix/Suffix'
UNREVEALED = ('unrevealed', '공개되지', '드러나지', '미공개', '훼손된 접두어', '훼손된 접미어')


ASTRID = re.compile(r'additional Crafted Modifier|제작 속성 부여 추가', re.I)


def _hidden_side(text):
    low = (text or '').casefold()
    return 'prefix' if ('접두' in low or 'prefix' in low) else ('suffix' if ('접미' in low or 'suffix' in low) else None)


@dataclass
class State:
    item: Item
    base: moddb.BaseDef | None
    rarity: str
    ilvl: int
    slots: list
    targets: list
    inferred_sides: bool
    problems: list = field(default_factory=list)
    owned: frozenset | None = None       # currencies/omens the player has (None = not told: assume buyable)

    @property
    def limits(self):
        lim = rules()['affix_limits'].get(self.rarity, [0, 0])
        if self.rarity == 'Rare' and self.base is not None and self.base.type == 'Jewel':
            # ordinary jewels stop at 2 prefixes + 2 suffixes (review crafting-1.0.1 D, 2026-12-28)
            j = rules().get('limits_extra', {}).get('jewel_affixes', [2, 2])
            lim = [min(lim[0], j[0]), min(lim[1], j[1])]
        return lim

    def used(self, side):
        return sum(1 for s in self.slots if s.side == side)

    @property
    def crafted_cap(self):
        """Crafted modifiers the item may hold: 1 (poe2db Crafted Modifiers, 0.5.0 notes), +1 with an Astrid's
        Creativity rune socketed ("Can have 1 additional Crafted Modifiers")."""
        raw = (self.item.raw or '') if self.item is not None else ''
        return 2 if ASTRID.search(raw) else 1

    def crafted_count(self, slots=None):
        return sum(1 for s in (self.slots if slots is None else slots) if s.crafted)

    def free(self, side):
        lim = self.limits[0 if side == 'prefix' else 1]
        return max(0, lim - self.used(side))

    def met(self, slots=None):
        slots = self.slots if slots is None else slots
        return [t for t in self.targets if any(t.met_by(self.base.name, s.mod) for s in slots)]

    def missing(self):
        met = self.met()
        return [t for t in self.targets if t not in met]

    def missing_required(self):
        return [t for t in self.missing() if not t.optional]

    def lord_reserved(self, side):
        """Free slots on `side` that must stay open for must-have desecration-only (lord) mods."""
        return sum(1 for t in self.missing_required() if t.side == side and t.group.startswith('훼손:'))

    def unwanted(self):
        return [s for s in self.slots if not any(t.met_by(self.base.name, s.mod) for t in self.targets)]

    @property
    def desecrated(self):
        return [s for s in self.slots if s.desecrated]

    @property
    def unrevealed(self):
        return [s for s in self.slots if s.unrevealed]


@dataclass
class Option:
    key: str
    title: str
    how: str
    p_progress: float
    p_loss: float
    p_complete: float
    verified: bool
    on_success: str
    on_fail: str
    uses: list                       # currency/essence/omen names to show
    score: float = 0.0
    note: str = ''
    counts: tuple | None = None      # (wanted, possible, wanted weight, total weight, real weights?) for add steps
    group: str = ''                  # essence options: the target group the essence guarantees
    level: int = 0                   # essence level (higher = stronger mod, more expensive)
    keys: tuple = ()                 # currency/omen keys used (for the "what I own" list)
    missing_items: tuple = ()        # names of things the player said they do not have
    penalty: float = 0.0             # ranking push-down (last-slot or irreversible steps)
    rare: str = ''                   # why this needs a rare / pricey currency ('' = common); shown apart (💎)

    @property
    def odds_text(self):
        """Shown everywhere (main card, '다른 방법', headline): a % only when verified, else counts only."""
        return odds_line(self).split(' · 이미 있는')[0]


MIN_COVER = 0.8                    # share of candidates with their own weight before a % is shown (user 2026-12-19)
UNVERIFIED_PROGRESS = 0.1          # ranking stand-in for options whose odds are not verified (never shown)


def counts_text(counts) -> str:
    """'붙을 수 있는 21개 중 원하는 4개, poe2db 가중치로 한 번에 약 18% (추정)' or the count only (no weights)."""
    if not counts or not counts[1]:
        return ''
    m, n = counts[0], counts[1]
    if len(counts) >= 5 and counts[4] and counts[3]:
        return f'붙을 수 있는 옵션 {n}개(등급별) 중 원하는 것 {m}개 · poe2db 가중치로 한 번에 약 {counts[2] / counts[3] * 100:.0f}% (추정)'
    return f'붙을 수 있는 옵션 {n}개(등급별) 중 원하는 것 {m}개 (가중치 모름: 같은 확률로 가정)'


def verified_odds(o) -> bool:
    """Is the % of this option backed by real weights? (unknown weights or desecration = not verified)"""
    if any(k.startswith('bone') or k in ('abyssal_echoes',) for k in (o.keys or ())) or 'reveal' in o.key \
            or 'desecr' in o.key or 'bone' in o.key:
        return False
    if o.counts and len(o.counts) >= 5:
        return bool(o.counts[4])
    return moddb_real_default(o)


RANDOM_ADD = ('chaos', 'exalt', 'regal', 'transmute', 'augment', 'alchemy')


def moddb_real_default(o) -> bool:
    """No candidate counts: plain counting (annul / removal) is fine, but a random NEW mod (chaos, exalt ...)
    has no public weights, so its % is not verified (review f4bb32d: whittling + chaos showed '약 1.0%')."""
    keys = set(o.keys or ()) | {o.key.split('+')[0]}
    return not any(k.replace('greater_', '').replace('perfect_', '') in RANDOM_ADD for k in keys)


def odds_line(o) -> str:
    """The odds sentence for the card/answer: a % only when it is backed by real weights."""
    what = '이번 한 번에 쓸모없는 속성이 지워질' if '지울 확률' in (o.note or '') else '이번 한 번에 원하는 속성이 하나라도 붙을'
    if verified_odds(o) and o.p_progress >= 0.995 and 'ess' in (o.key or ''):
        txt = '에센스라서 원하는 옵션이 확정으로 붙어요'
    elif verified_odds(o):
        txt = f'{what} 확률 약 {o.p_progress * 100:.1f}%' if o.p_progress < 0.1 else \
            f'{what} 확률 약 {o.p_progress * 100:.0f}%'
        if o.counts and len(o.counts) >= 5 and o.counts[4]:
            gap = 1 - float(o.counts[4])
            txt += ' (추정 · poe2db 커뮤니티 가중치, 공식값 아님' + \
                (f', 가중치 없는 후보 {gap * 100:.0f}%는 평균값' if gap > 0.005 else '') + ')'
    elif o.counts and o.counts[1]:
        txt = f'후보 {o.counts[1]}종 중 목표 {o.counts[0]}종 · 확률 미검증 (붙는 비율이 공개 안 돼서 숫자 생략)'
    elif any(k.startswith('bone') for k in (o.keys or ())) or 'bone' in o.key or 'desecr' in o.key:
        txt = f'{what} 확률: 미검증 (훼손 후보 비율이 공개 안 됨)'
    else:
        txt = f'{what} 확률: 미검증 (새 옵션이 붙는 비율이 공개 안 됨)'
    if o.p_loss:
        txt += f' · 이미 있는 원하는 속성을 잃을 위험 {o.p_loss * 100:.0f}%'
    return txt


def odds_text(counts, p) -> str:
    if counts and counts[1]:
        return f'{counts_text(counts)} · 이번 단계 성공 약 {p * 100:.0f}%'
    return f'대략 {p * 100:.0f}%'


@dataclass
class Plan:
    state: State
    verdict: str                     # '완성' / '진행' / '중단' / '베이스 교체' / '확인 필요'
    headline: str
    options: list
    stop_rules: list
    tips: list = field(default_factory=list)
    stage: str = ''                  # 캠페인 / 초반 맵 / 엔드게임
    route: list = field(default_factory=list)       # [(text, 'done'|'now'|'todo')]
    finish: list = field(default_factory=list)      # finishing order, shown when complete
    recovery: list = field(default_factory=list)    # "if it went wrong" lines that fit now
    recipe_route: dict = field(default_factory=dict)  # real route: {'now', 'check', 'step', 'matched'}
    level_caps: list = field(default_factory=list)  # wanted mods whose best tier this item level can't roll

    @property
    def best(self):
        return self.options[0] if self.options else None


# ------------------------------------------------------------------ reading the item

def analyze(item: Item, targets: list, owned=None) -> State:
    problems = []
    b = moddb.base(item.base) if item.base else None
    if b is None:
        problems.append(f'베이스 "{item.base}"를 제작 데이터에서 찾지 못했어요.')
    if item.corrupted:
        problems.append('타락한 아이템은 더 이상 제작할 수 없어요.')
    if 'Mirrored' in item.flags or 'Unmodifiable' in item.flags:
        problems.append('복제됐거나 수정할 수 없는 아이템이에요.')
    if 'Unidentified' in item.flags:
        problems.append('미확인 아이템이에요. 먼저 감정하세요.')
    if 'Sanctified' in item.flags:
        problems.append('축성된 아이템이에요. 대부분의 제작·수정을 더 할 수 없어요 (poe2db).')
    if item.rarity not in ('Normal', 'Magic', 'Rare'):
        problems.append('일반·마법·희귀 장비만 제작 안내를 해요.')
    if item.item_level is None:
        problems.append('아이템 레벨이 복사본에 없어요. 아이템 전체를 복사하세요.')
    hidden_lines = [ln for ln in item.unknown_lines if any(k in ln.casefold() for k in UNREVEALED)]
    unknown = [ln for ln in item.unknown_lines if ln not in hidden_lines]
    if unknown:
        problems.append('번역하지 못한 옵션이 있어요: ' + ' / '.join(unknown[:2]))
    slots = []
    inferred = not item.advanced
    if b:
        seen_hybrid = set()
        for m in item.explicit:
            mdef, exact, level_sure = moddb.match_detail(b.name, m.text, m.affix, m.affix_name)
            if m.affix is None and item.advanced and m.affix_name and (m.affix_name, m.tier) in seen_hybrid:
                continue        # second line of a hybrid modifier
            if m.affix_name:
                seen_hybrid.add((m.affix_name, m.tier))
            hidden = any(k in m.text.casefold() for k in UNREVEALED)
            if hidden:
                mdef = None
            side = m.affix or (mdef.side if mdef else None) or (_hidden_side(m.text) if hidden else None)
            if side is None and not hidden:
                problems.append(f'옵션의 접두/접미를 알 수 없어요: {m.text}')
            slots.append(Slot(side, mdef, m.text, m.kind == 'fractured', m.kind == 'desecrated' or hidden, hidden,
                              level_sure=bool(mdef) and level_sure,
                              crafted=m.kind == 'crafted' or bool(getattr(m, 'crafted', False))))
    for ln in hidden_lines:
        slots.append(Slot(_hidden_side(ln), None, ln, False, True, True))
    state = State(item, b, item.rarity, item.item_level or 0, slots, list(targets), inferred, problems,
                  frozenset(owned) if owned is not None else None)
    if b and item.rarity in ('Magic', 'Rare'):
        for side in ('prefix', 'suffix'):
            if state.used(side) > state.limits[0 if side == 'prefix' else 1]:
                problems.append('접두/접미 개수가 희귀도 한도를 넘어요. 고급 복사(Ctrl+Alt+C)로 다시 읽어 주세요.')
    return state


def possible_targets(base_name: str, ilvl: int | None = None):
    """Every (group, side) that can roll on the base, with the best tier available at this item level."""
    rows = []
    for (group, side), lst in sorted(moddb.tiers(base_name).items(), key=lambda kv: (kv[0][1], kv[0][0])):
        usable = [m for m in lst if ilvl is None or m.level <= ilvl]
        best = usable[0] if usable else None
        rows.append({'group': group, 'side': side, 'tiers': len(lst), 'best': best, 'top': lst[0],
                     'best_tier': (lst.index(best) + 1) if best else None,
                     'text': moddb.ko_mod_text(best or lst[0])})
    lords = {}
    for m in moddb.desecrated_pool(base_name):
        key = (m.group, m.side)
        usable = ilvl is None or m.level <= ilvl
        if key not in lords or (usable and m.level > lords[key][0].level):
            lords[key] = (m, usable)
    b = moddb.base(base_name)
    have = {(r['group'], r['side']) for r in rows}
    for a, m in (moddb.alloys_for(b) if b else []):
        if (m.group, m.side) in have:
            continue
        have.add((m.group, m.side))
        rows.append({'group': m.group, 'side': m.side, 'tiers': 1, 'best': m, 'top': m, 'best_tier': 1,
                     'text': f'[합금 전용·{a["ko"]}] ' + moddb.ko_mod_text(m)})
    for (group, side), (m, usable) in sorted(lords.items(), key=lambda kv: (kv[0][1], kv[0][0])):
        rows.append({'group': group, 'side': side, 'tiers': 1, 'best': m if usable else None, 'top': m,
                     'best_tier': 1 if usable else None,
                     'text': f'[훼손 전용·{moddb.LORD_KO.get(m.affix, m.affix)}] ' + moddb.ko_mod_text(m)})
    return rows


PRESET_KEYWORDS = {
    'life': ('IncreasedLife', 'MaximumLife'),
    'res': ('FireResistance', 'ColdResistance', 'LightningResistance', 'ChaosResistance', 'AllResistances'),
    'move': ('MovementVelocity',),
    'phys': ('LocalPhysicalDamagePercent', 'LocalAddedPhysicalDamage'),
    'aspd': ('LocalIncreasedAttackSpeed', 'IncreasedAttackSpeed'),
    'proj': ('ProjectileSkillGemLevel', 'ProjectileSkillLevel', 'ProjectileGemLevel', 'IncreaseProjectileAttackDamagePercent', 'ProjectileSkills'),
    'crit': ('CriticalStrikeChance', 'LocalCriticalStrikeChance', 'CriticalStrikeMultiplier'),
    'es': ('LocalEnergyShield', 'EnergyShield'),
    'spell': ('SpellDamage', 'SpellSkillLevel', 'GlobalSpellGemsLevel'),
}


def preset_targets(base_name: str, kinds=('life', 'res')):
    rows = possible_targets(base_name)
    out = []
    for kind in kinds:
        keys = PRESET_KEYWORDS.get(kind, ())
        for r in rows:
            if any(k.lower() in r['group'].lower() for k in keys):
                out.append(Target(r['group'], r['side'], None, r['text']))
    return out


# ------------------------------------------------------------------ simulation

def _pool(state: State, slots, side=None, min_level=0):
    b = state.base
    taken = {s.mod.group for s in slots if s.mod}
    free = {sd: state.limits[i] - sum(1 for s in slots if s.side == sd) for i, sd in enumerate(('prefix', 'suffix'))}
    out = []
    if min_level > state.ilvl:
        return []                                 # the orb itself can't be used below its minimum level
    for m, w in moddb.weighted_pool(b.name):
        if m.level > state.ilvl or m.group in taken:
            continue
        if side and m.side != side:
            continue
        if free[m.side] <= 0:
            continue
        out.append((m, w))
    return moddb.floor_keep(out, min_level)


def _add(state, slots, rng, n=1, side=None, min_level=0):
    for _ in range(n):
        pool = _pool(state, slots, side, min_level)
        total = sum(w for _, w in pool)
        if total <= 0:
            return False
        r = rng.uniform(0, total)
        for m, w in pool:
            r -= w
            if r <= 0:
                slots.append(Slot(m.side, m, m.text))
                break
        else:
            m = pool[-1][0]
            slots.append(Slot(m.side, m, m.text))
    return True


def _remove(slots, rng, side=None, lowest=False):
    cands = [s for s in slots if not s.fractured and (side is None or s.side == side)]
    if not cands:
        return False
    if lowest:
        low = min((s.mod.level if s.mod else 0) for s in cands)
        cands = [s for s in cands if (s.mod.level if s.mod else 0) == low]
    slots.remove(rng.choice(cands))
    return True


def _desecrate(state, slots, rng, side=None, min_level=0, choices=None, lord=None):
    """Abyssal bone + reveal at the Well of Souls (pick the best of `choices` candidates).

    Free room: no removal (random side if both have room, else the side with room). Full item: a random
    non-fractured mod is removed first and the new one goes to the same side. Necromancy omen = forced side.
    Candidates: the base's normal mods + the lord mods only desecration gives (RePoE 1.0 data). How often
    each kind shows up is not public, so every candidate counts the same (shown as 미확인). An omen of the
    Liege/Blackblooded/Sovereign (`lord`) limits the candidates to that lord's mods."""
    choices = choices or rules()['bones'].get('reveal_choices', 3)
    lim = {'prefix': state.limits[0], 'suffix': state.limits[1]}
    free = {sd: lim[sd] - sum(1 for x in slots if x.side == sd) for sd in lim}
    if side:
        if free[side] <= 0 and not _remove(slots, rng, side):
            return False
    else:
        open_sides = [sd for sd in lim if free[sd] > 0]
        if open_sides:
            side = rng.choice(open_sides)
        else:
            cands = [x for x in slots if not x.fractured]
            if not cands:
                return False
            gone = rng.choice(cands)
            slots.remove(gone)
            side = gone.side or 'prefix'
    normal = _pool(state, slots, side, min_level)
    taken = {x.mod.group for x in slots if x.mod}
    avg = (sum(w for _, w in normal) / len(normal)) if normal else 1
    extra = [(m, avg) for m in moddb.desecrated_pool(state.base.name)
             if m.side == side and m.level <= state.ilvl and m.group not in taken]
    pool = normal + extra
    picks = []
    if lord:
        # poe2db (1.0): "your next Weapon or Jewellery Desecration attempt will guarantee a random Kurgal modifier".
        # Read as ONE guaranteed lord candidate; which one and what the other candidates are is unconfirmed.
        own = [m for m, _w in extra if m.affix == lord]
        if not own:
            return False
        first = rng.choice(own)
        picks.append(first)
        pool = [(m, w) for m, w in pool if m is not first]
    while len(picks) < choices and pool:
        total = sum(w for _, w in pool)
        if total <= 0:
            break
        r = rng.uniform(0, total)
        for i, (m, w) in enumerate(pool):
            r -= w
            if r <= 0:
                break
        picks.append(pool.pop(i)[0])
    if not picks:
        return False
    missing = [t for t in state.targets if not any(t.met_by(state.base.name, x.mod) for x in slots)]
    good = [m for m in picks if any(t.met_by(state.base.name, m) for t in missing)]
    m = good[0] if good else picks[0]
    slots.append(Slot(side, m, m.text, False, True))
    return True


def _simulate(state: State, apply, rarity=None, n=SIMULATIONS, clear=False):
    rng = random.Random(1234)
    before = state.met()
    unwanted_before = len(state.unwanted())
    progress = loss = complete = 0
    original = state.rarity
    state.rarity = rarity or original
    try:
        for _ in range(n):
            slots = list(state.slots)
            if not apply(slots, rng):
                continue
            after = state.met(slots)
            lost = any(t not in after for t in before)
            if lost:
                loss += 1
            elif len(after) > len(before):
                progress += 1
            elif clear and sum(1 for x in slots if not any(t.met_by(state.base.name, x.mod) for t in state.targets)) < unwanted_before:
                progress += 1
            if len(after) == len(state.targets) and not lost:
                complete += 1
    finally:
        state.rarity = original
    return progress / n, loss / n, complete / n


def next_add_chance(state, side=None, min_level=0):
    """Chance that one add (exalt) on `side` (None = either) brings a still-missing wanted mod, by weight,
    as if that side had room. Used to value slot-clearing steps."""
    missing = state.missing()
    if not missing or not state.base:
        return 0.0
    taken = {s.mod.group for s in state.slots if s.mod}
    if min_level > state.ilvl:
        return 0.0
    pool = moddb.floor_keep([(m, w) for m, w in moddb.weighted_pool(state.base.name)
                             if m.level <= state.ilvl and m.group not in taken and (side is None or m.side == side)],
                            min_level)
    total = sum(w for _m, w in pool)
    hit = sum(w for m, w in pool if any(t.met_by(state.base.name, m) for t in missing))
    return hit / total if total else 0.0


def route_table(state):
    """The rest of the way, one row per wanted mod still missing: the chance one exalted orb of each grade adds it
    (side omen on, by weight, as if that side had room) and the average number needed (1/p). The order is easiest
    first. Each row assumes the earlier ones worked; clearing bad lines costs extra.
    p[grade] = None when fewer than MIN_COVER of that grade's candidates have their own weight (no % then);
    'why' says why a mod can't be added: same group already on the item, item level, or no room on that side
    (review e30e63a); 'desecrated' = lord-only mod, only from a desecration reveal (review 65d73d4)."""
    rows = []
    if not state.base:
        return rows
    taken = {s.mod.group for s in state.slots if s.mod}
    for t in state.missing():
        r = {'target': t, 'side': t.side, 'p': {}, 'cover': 0.0, 'covers': {}, 'why': '',
             'full': state.free(t.side) <= 0, 'unusable': set()}
        if t.group.startswith('훼손:'):
            # lord-only desecrated mod: not in the exalted pool at all, so no exalt %, average or level verdict
            r['why'] = 'desecrated'
            r['p'] = dict.fromkeys(('exalt', 'greater_exalt', 'perfect_exalt'))
            r['best'] = None
            rows.append(r)
            continue
        if t.group in taken:
            r['why'] = 'group'                    # a lower tier of the same mod is on the item: no second one
        for key in ('exalt', 'greater_exalt', 'perfect_exalt'):
            ml = _cur(key).get('min_mod_level', 0)
            if ml > state.ilvl:                   # the orb can't be used on this item at all (not a 0% chance)
                r['unusable'].add(key)
                r['p'][key] = None
                r['covers'][key] = 0.0
                continue
            # same candidate rule as the real add (_pool / sim): min level keeps a whole type's best tier
            pool = moddb.floor_keep([(m, w) for m, w in moddb.weighted_pool(state.base.name)
                                     if m.level <= state.ilvl and m.group not in taken and m.side == t.side], ml)
            total = sum(w for _m, w in pool)
            hit = sum(w for m, w in pool if t.met_by(state.base.name, m))
            cover = moddb.weights_cover(state.base.name, [m for m, _w in pool])
            r['covers'][key] = cover
            p = hit / total if total else 0.0
            r['p'][key] = p if (cover >= MIN_COVER or p <= 0) else None
            if key == 'exalt':
                r['cover'] = cover
        if not r['why'] and all(v == 0 for k, v in r['p'].items() if k not in r['unusable']) and \
                len(r['unusable']) < len(r['p']):                          # None (hidden %) is not 0
            r['why'] = 'level'
        known = {k: v for k, v in r['p'].items() if v}
        r['best'] = max(known, key=lambda k: known[k]) if known else None
        rows.append(r)
    rows.sort(key=lambda r: -max([v for v in r['p'].values() if v] or [0]))
    return rows


def _counts(state, rarity, side, min_level):
    original = state.rarity
    state.rarity = rarity or original
    try:
        pool = _pool(state, state.slots, side, min_level)
    finally:
        state.rarity = original
    missing = state.missing()
    hits = [w for m, w in pool if any(t.met_by(state.base.name, m) for t in missing)]
    # 1.0 = every candidate has its own poe2db weight; 0.8+ = shown as an estimate with the gap named; else hidden
    cover = moddb.weights_cover(state.base.name, [m for m, _w in pool])
    real = cover if cover >= MIN_COVER else 0
    return len(hits), len(pool), sum(hits), sum(w for _, w in pool), real


# ------------------------------------------------------------------ planning

def _cur(key):
    c = rules()['currencies'][key]
    return c


def _omen(key):
    return rules()['omens'][key]


def level_limits(base_name: str, ilvl: int, targets) -> list:
    """Each wanted (normal) mod checked against the item level before crafting (user list 2026-12-29 #5 베이스
    레벨 경고): {'label', 'best' (best tier this ilvl rolls, None = none), 'tiers', 'top_level' (level of tier 1),
    'state' ('ok' / 'capped' / 'none' / 'absent')}. Levels are the game's mod levels from PoB2 data; desecrated and
    alloy-only targets have no tiers here and are skipped."""
    out = []
    b = moddb.base(base_name) if base_name else None
    alloys = {(m.group, m.side) for _a, m in (moddb.alloys_for(b) if b else [])}
    for t in targets or []:
        if t.group.startswith('훼손:') or (t.group, t.side) in alloys:
            continue
        lst = moddb.tiers(base_name).get((t.group, t.side), [])
        row = {'label': t.label or t.group, 'group': t.group, 'side': t.side, 'tiers': len(lst), 'best': None,
               'top_level': lst[0].level if lst else None, 'want': t.min_tier, 'optional': t.optional}
        if not lst:
            row['state'] = 'absent'
        else:
            best = next((i for i, m in enumerate(lst, 1) if m.level <= ilvl), None)
            row['best'] = best
            row['next_level'] = lst[best - 2].level if best and best > 1 else None   # level for one tier better
            # a wanted tier ("2등급 이상") this level already reaches is fine even when tier 1 isn't
            row['state'] = ('none' if best is None else 'ok' if best == 1 or (t.min_tier and best <= t.min_tier)
                            else 'capped')
        out.append(row)
    return out


def level_cap_text(row: dict, ilvl: int) -> str:
    """One short Korean line for a capped / impossible wanted mod."""
    if row['state'] == 'absent':
        return f'{row["label"]}: 이 베이스엔 안 붙어요'
    if row['state'] == 'none':
        return f'{row["label"]}: 아이템 레벨 {ilvl}로는 안 나와요'
    if row['state'] == 'capped':
        more = f', {row["best"] - 1}등급은 {row["next_level"]}' if row['best'] > 2 else ''
        return f'{row["label"]}: 최고 {row["best"]}등급까지 (1등급은 아이템 레벨 {row["top_level"]}{more})'
    return ''


def plan(state: State) -> Plan:
    p = _plan_route(state)
    if state.base and state.targets:
        p.level_caps = [r for r in level_limits(state.base.name, state.ilvl, state.targets) if r['state'] != 'ok']
    return p


def _plan_route(state: State) -> Plan:
    """What to do now, plus where the item is on the whole A-to-Z route."""
    p = _plan(state)
    complete = p.verdict == '완성'
    p.stage, p.route = stages.route(state, complete)
    if complete:
        p.finish = list(stages.FINISH)
        if state.rarity == 'Rare' and 'Sanctified' not in state.item.flags:
            p.finish.append('(선택, 되돌릴 수 없음) 축성의 징조 + 신성한 오브 = 축성: 모든 수치가 78~122% 범위로 다시 굴러가요 '
                            '(예: 젬 레벨 +4가 +5가 될 수도, 다른 줄은 떨어질 수도). 축성 후엔 제작·복제가 안 돼요. '
                            '(78~122%: poe2db 축성 설명)')
    if state.base and state.rarity in ('Magic', 'Rare') and state.crafted_count() >= state.crafted_cap:
        p.tips.insert(0, f'제작 옵션이 이미 {state.crafted_count()}개라 에센스·합금은 못 써요 (아이템당 {state.crafted_cap}개, '
                         '아스트리드의 창의성 룬이 있으면 2개). 제작 줄을 소멸·카오스로 지우면 다시 쓸 수 있어요.')
    if state.base and p.verdict not in ('중단', '베이스 교체'):
        lines = removal_lines(state)
        rest = stages.recovery(state)
        if lines:      # the concrete comparison replaces the generic "mixed with good lines" advice
            rest = [x for x in rest if '좋은 속성과 섞여' not in x]
        p.recovery = lines + rest
    return p


def _line_ko(s: Slot) -> str:
    return moddb.ko_line(s.text) if hasattr(moddb, 'ko_line') else s.text


def removal_lines(state: State) -> list:
    """For each line that is not a target: what each way of removing it really does on THIS item (user's pearl
    ring, 2026-12-28): plain annul, one-side annul, whittling (lowest modifier LEVEL, not tier), with the lines it
    can take instead. Annul picks uniformly among the non-fractured lines (count-based, not weight-based)."""
    if state.rarity != 'Rare' or not state.base:
        return []
    out = []
    pool = [s for s in state.slots if not s.fractured]
    bad = [s for s in state.unwanted() if not s.fractured and not s.desecrated and not s.unrevealed]
    keep = [s for s in pool if s not in bad and not s.unrevealed]
    for b in bad:
        name = _line_ko(b)
        n = len(pool)
        side_n = sum(1 for s in pool if s.side == b.side)
        lost = ', '.join(_line_ko(s) for s in keep) or '없음'
        side_keep = [s for s in keep if s.side == b.side]
        omen = '좌측' if b.side == 'prefix' else '우측'
        part = [f'"{name}" 지우기 비교 · 소멸의 오브: ' + (f'이 줄 1/{n}, 지킬 줄을 잃을 확률 {n - 1}/{n} (잃을 수 있는 줄: {lost})'
                                                       if n > 1 else '이 줄만 지워져요 (확정)')]
        part.append(f'{omen} 소멸의 징조 + 소멸: 이 줄 1/{side_n}' + (
            f', 지킬 줄 잃을 확률 {side_n - 1}/{side_n} ({", ".join(_line_ko(s) for s in side_keep)})' if side_keep else ' (확정)'))
        known = all(s.mod is not None and s.level_sure for s in pool)
        if not known:
            part.append('절사의 징조: 옵션 레벨을 다 알 수 없어서 판정 보류 (고급 복사로 다시 읽어 주세요)')
        else:
            low = min(s.mod.level for s in pool)
            lows = [s for s in pool if s.mod.level == low]
            if lows == [b]:
                part.append(f'절사의 징조 + 카오스: 가장 낮은 레벨({low})이 이 줄뿐이라 확정으로 지워져요 (새 옵션 1개가 무작위로 붙어요)')
            else:
                who = ', '.join(f'{_line_ko(s)}' for s in lows if s is not b)
                part.append(f'절사의 징조: 안전하지 않아요. 가장 낮은 옵션 레벨 {low} = {who}'
                            + (f' (이 줄은 레벨 {b.mod.level})' if b not in lows else ' (같은 레벨이 여럿)')
                            + ' → 지킬 줄이 지워져요')
        out.append(' · '.join(part))
    opt = [t for t in state.missing() if t.optional]
    req = state.missing_required()
    if bad and opt and req and all(state.free(t.side) >= state.lord_reserved(t.side) for t in req) and \
            all(sum(1 for x in req if x.side == sd) <= state.free(sd) for sd in ('prefix', 'suffix')):
        out.append('추천: 지우지 말고 그대로 두세요. 꼭 필요한 목표는 남은 칸으로 아직 넣을 수 있고, 지우는 방법은 모두 '
                   '지킬 줄을 잃을 위험이 있어요. 선택 목표(' + ', '.join(t.label or t.group for t in opt)
                   + ')는 포기하는 쪽이 차선책이에요.')
    return out


def removal_map(state: State, best=None) -> dict | None:
    """Which line each way of removing would hit on THIS item, as odds per line (F10 card picture, user
    2026-12-28 "절사 키면 뭐가 지워지는지"). Columns: plain annul/chaos (any non-fractured line, count-based),
    prefix-only / suffix-only (소멸·말소 징조), whittling (lowest modifier LEVEL; ties split; None = levels
    unknown), light (훼손 lines only). Fractured lines are never hit. `best` = the coach's pick, marked 'now'."""
    if state.rarity != 'Rare' or not state.base or not state.slots:
        return None
    lines = []
    for s in state.slots:
        met = [t for t in state.targets if t.met_by(state.base.name, s.mod)]
        lines.append({'text': _line_ko(s), 'side': s.side, 'target': bool(met),
                      'required': any(not t.optional for t in met), 'fractured': s.fractured,
                      'desecrated': s.desecrated, 'unrevealed': s.unrevealed,
                      'level': s.mod.level if s.mod is not None and s.level_sure else None})
    pool = [i for i, s in enumerate(state.slots) if not s.fractured]
    if not pool:
        return None

    def col(key, label, sub, idx):
        hits = [None] * len(lines)
        for i in range(len(lines)):
            hits[i] = (1 / len(idx)) if i in idx else 0.0
        return {'key': key, 'label': label, 'sub': sub, 'hits': hits, 'known': True}
    cols = [col('annul', '소멸', '아무 줄', pool)]
    for side, label in (('prefix', '좌측'), ('suffix', '우측')):
        idx = [i for i in pool if state.slots[i].side == side]
        if idx and len(idx) < len(pool):
            cols.append(col('annul_' + side, label, '접두만' if side == 'prefix' else '접미만', idx))
    known = all(state.slots[i].mod is not None and state.slots[i].level_sure and not state.slots[i].unrevealed
                for i in pool)
    if known:
        low = min(state.slots[i].mod.level for i in pool)
        cols.append(col('whittle', '절사', f'레벨 {low}',
                        [i for i in pool if state.slots[i].mod.level == low]))
    else:
        c = col('whittle', '절사', '레벨?', [])
        c['hits'] = [None if i in pool else 0.0 for i in range(len(lines))]
        c['known'] = False
        cols.append(c)
    des = [i for i in pool if state.slots[i].desecrated]
    if des:
        cols.append(col('light', '빛', '훼손만', des))
    now = None
    if best is not None:
        keys = set(best.keys or ())
        if 'whittling' in keys:
            now = 'whittle'
        elif 'light' in keys:
            now = 'light'
        elif keys & {'sinistral_annulment', 'sinistral_erasure'}:
            now = 'annul_prefix'
        elif keys & {'dextral_annulment', 'dextral_erasure'}:
            now = 'annul_suffix'
        elif keys & {'annul', 'chaos', 'greater_chaos', 'perfect_chaos'}:
            now = 'annul'
    for c in cols:
        c['now'] = c['key'] == now
        c['risk'] = sum(h for h, ln in zip(c['hits'], lines) if h and ln['required'])
    return {'lines': lines, 'cols': cols, 'levels_known': known}


def _available(state: State, keys):
    """None = can't use (unobtainable and not owned); else the names the player still has to buy."""
    r = rules()
    need = []
    for k in keys:
        info = r['omens'].get(k) or r['currencies'].get(k) or {}
        have = state.owned is not None and k in state.owned
        if info.get('obtainable') is False and not have and state.owned is not None:
            return None                                  # (owned None: kept, shown as a 💎 rare option)
        if state.owned is not None and not have and k not in ('essence',):
            need.append(info.get('ko', k))
    return need


def _plan(state: State) -> Plan:
    stop_rules = list(stages.STOP)
    if state.problems and (state.base is None or state.item.corrupted or state.rarity not in ('Normal', 'Magic', 'Rare')
                           or any(f in state.item.flags for f in ('Mirrored', 'Unidentified', 'Unmodifiable',
                                                                   'Sanctified'))):
        return Plan(state, '중단', state.problems[0], [], stop_rules)
    if state.unrevealed and state.base and not state.item.corrupted:
        tip = ('2막 매스토돈 황무지 → 빛 없는 통로의 "영혼의 우물"에서 공개하면 후보 3개가 나와요. 목표에 맞는 걸 고르세요. '
               '다 별로면 심연의 메아리의 징조를 켜고 한 번 다시 굴릴 수 있어요.')
        o = Option('reveal', '영혼의 우물에서 훼손된 속성 공개', tip, 0.0, 0.0, 0.0, True,
                   '원하는 속성을 골랐으면 다시 복사해서 붙여 넣으세요.',
                   '다 별로면: 아무거나 고른 뒤 빛의 징조 + 소멸의 오브로 그 줄만 지우고 다시 훼손.',
                   ['영혼의 우물', '(선택) 심연의 메아리의 징조'], keys=('abyssal_echoes',))
        return Plan(state, '진행', '지금 할 일: 공개 안 된 훼손된 속성이 있어요. 영혼의 우물에서 먼저 공개하세요.',
                    [o], stop_rules, list(rules().get('tips', [])))
    if not state.targets:
        return Plan(state, '목표 고르기', '먼저 원하는 옵션(목표)을 골라 주세요. 목표가 없으면 다음 오브를 추천할 수 없어요.',
                    [], stop_rules)
    base_name = state.base.name
    # impossible targets
    impossible = []
    for t in state.targets:
        if t.group.startswith('훼손:'):
            lord = [m for m in moddb.desecrated_pool(base_name) if m.group == t.group and m.side == t.side]
            if not lord:
                impossible.append(f'"{t.label or t.group}" 속성은 이 베이스에 붙지 않아요.')
            elif min(m.level for m in lord) > state.ilvl:
                impossible.append(f'"{t.label or t.group}"는 아이템 레벨 {min(m.level for m in lord)} 이상이 필요해요 '
                                  f'(지금 {state.ilvl}).')
            continue
        if any(m.group == t.group and m.side == t.side for _a, m in moddb.alloys_for(state.base)):
            continue                                    # alloy-only mod: always the same one, no tiers
        lst = moddb.tiers(base_name).get((t.group, t.side), [])
        need = lst[(t.min_tier or len(lst)) - 1] if lst and (t.min_tier or len(lst)) <= len(lst) else None
        if not lst:
            impossible.append(f'"{t.label or t.group}" 옵션은 이 베이스에 붙지 않아요.')
        elif need and need.level > state.ilvl:
            impossible.append(f'"{t.label or t.group}" {t.min_tier}등급 이상은 아이템 레벨 {need.level} 이상이 필요해요 '
                              f'(지금 {state.ilvl}).')
    if impossible:
        return Plan(state, '베이스 교체', ' '.join(impossible) + ' 다른 베이스(또는 더 높은 아이템 레벨)로 시작하세요.',
                    [], stop_rules)
    missing = state.missing()
    if not missing:
        return Plan(state, '완성', '원하는 옵션이 모두 붙었어요! 여기서 더 굴리지 말고 아래 마무리 순서대로 끝내세요 '
                                   '(품질 → 소켓 → 신성한 오브 → 바알은 선택).', [], stop_rules)
    required = state.missing_required()
    if not required:
        opt = ', '.join(t.label or t.group for t in missing)
        room = state.rarity == 'Rare' and any(state.free(t.side) > 0 for t in missing)
        extra = [s for s in state.unwanted() if not s.unrevealed]
        harmless = (' 목표가 아닌 줄(' + ', '.join(_line_ko(s) for s in extra) + ')은 능력치가 더 붙어 있을 뿐이라 '
                    '그대로 써도 손해는 없어요.') if extra else ''
        if not room:
            return Plan(state, '완성', f'꼭 필요한 옵션은 다 붙었어요. 선택 목표({opt})는 칸이 없어서 지금 줄을 지워야만 '
                                       '넣을 수 있어요. 그러면 지킬 줄을 잃을 위험이 커서 여기서 멈추는 걸 추천해요.'
                        + harmless + ' 아래 마무리 순서대로 끝내세요.', [], stop_rules)
    # sides that still have to receive a target
    need_side = {t.side for t in missing}
    blocked = [sd for sd in need_side if state.rarity == 'Rare' and state.free(sd) == 0]
    options = []

    def add_option(key, title, how, apply, uses, verified, on_success, on_fail, note='', rarity=None, clear=False,
                   side=None, min_level=0, single_add=False, keys=None):
        if keys is None:
            keys = (key.split('+')[0].split(':')[0],)
        need = _available(state, keys)
        if need is None:
            return None
        if any(_cur(k).get('min_mod_level', 0) > state.ilvl for k in keys if k in rules()['currencies']):
            return None                           # orb not usable below its minimum modifier level
        p, l, c = _simulate(state, apply, rarity, clear=clear)
        if p <= 0 and c <= 0:
            return None
        counts = None
        if single_add:
            counts = _counts(state, rarity, side, min_level)
        o = Option(key, title, how, p, l, c, verified, on_success, on_fail, uses, note=note, counts=counts,
                   keys=tuple(keys), missing_items=tuple(need))
        options.append(o)
        return o

    r = state.rarity
    if r == 'Normal':
        for key in ('transmute', 'greater_transmute', 'perfect_transmute'):
            c = _cur(key)
            add_option(key, f'{c["ko"]} 사용', '흰 아이템을 마법으로 바꾸며 옵션 1개를 붙여요.',
                       lambda s, g, c=c: _add(state, s, g, 1, None, c.get('min_mod_level', 0)),
                       [c['ko']], c['verified'], '원하는 옵션이 붙었어요. 다음은 확장 또는 에센스.',
                       '원하는 게 안 붙으면 새 흰 베이스로 다시(마법 옵션이 쓸모없으면 굳이 이어가지 마세요).',
                       rarity='Magic', min_level=c.get('min_mod_level', 0), single_add=True)
        c = _cur('alchemy')
        add_option('alchemy', f'{c["ko"]} 사용', '흰 아이템을 희귀로 바꾸며 무작위 옵션 4개를 붙여요.',
                   lambda s, g: _add(state, s, g, 4), [c['ko']], c['verified'],
                   '쓸만한 옵션이 붙었으면 엑잘티드로 남은 칸을 채우세요.',
                   '건질 게 없으면 카오스로 굴리거나 새 베이스.', rarity='Rare')
    if r == 'Magic':
        for key in ('augment', 'greater_augment', 'perfect_augment'):
            c = _cur(key)
            if state.free('prefix') + state.free('suffix') > 0:
                add_option(key, f'{c["ko"]} 사용', '마법 아이템의 빈 칸에 옵션 1개를 추가해요.',
                           lambda s, g, c=c: _add(state, s, g, 1, None, c.get('min_mod_level', 0)),
                           [c['ko']], c['verified'], '이제 제왕의 오브나 에센스로 희귀로 올리세요.',
                           '원하는 게 안 붙으면 소멸로 지우거나 새로 시작.', min_level=c.get('min_mod_level', 0), single_add=True)
        for key in ('regal', 'greater_regal', 'perfect_regal'):
            c = _cur(key)
            add_option(key, f'{c["ko"]} 사용', '마법 아이템을 희귀로 바꾸며 옵션 1개를 추가해요.',
                       lambda s, g, c=c: _add(state, s, g, 1, None, c.get('min_mod_level', 0)),
                       [c['ko']], c['verified'], '희귀가 됐어요. 남은 칸은 엑잘티드로.',
                       '원치 않는 옵션이 붙어도 희귀는 됐어요. 남은 칸 수를 보고 계속할지 정하세요.', rarity='Rare',
                       min_level=c.get('min_mod_level', 0), single_add=True)
            if len(need_side) == 1:
                side = next(iter(need_side))
                okey = 'sinistral_coronation' if side == 'prefix' else 'dextral_coronation'
                o = _omen(okey)
                add_option(key + '+coronation', f'{o["ko"]} 켜고 {c["ko"]} 사용',
                           f'징조를 먼저 켜면 제왕의 오브가 {"접두" if side == "prefix" else "접미"}에만 옵션을 붙여요.',
                           lambda s, g, c=c, side=side: _add(state, s, g, 1, side, c.get('min_mod_level', 0)),
                           [o['ko'], c['ko']], c['verified'] and o['verified'], '원하는 쪽에 붙었어요. 남은 칸은 엑잘티드로.',
                           '같은 쪽에 다른 옵션이 붙었어요.', rarity='Rare', side=side,
                           min_level=c.get('min_mod_level', 0), single_add=True, keys=(key, okey))
        # poe2db Orb of Alchemy: "Upgrades a Normal or Magic item to a Rare item with 4 random modifiers ...
        # Current modifiers are not retained." Wanted lines already on the item count as lost.
        c = _cur('alchemy')
        add_option('alchemy', f'{c["ko"]} 사용 (지금 옵션은 사라져요)',
                   '마법 아이템을 희귀로 바꾸며 무작위 옵션 4개를 붙여요. 지금 있는 옵션은 모두 사라져요.',
                   lambda s, g: (s.clear() or True) and _add(state, s, g, 4), [c['ko']], c['verified'],
                   '쓸만한 옵션이 붙었으면 엑잘티드로 남은 칸을 채우세요.',
                   '건질 게 없으면 카오스로 굴리거나 새 베이스.', rarity='Rare',
                   note='지금 있는 옵션은 남지 않아요 (poe2db 연금술의 오브 설명)')
    if r == 'Rare':
        for key in ('exalt', 'greater_exalt', 'perfect_exalt'):
            c = _cur(key)
            if state.free('prefix') + state.free('suffix') == 0:
                continue
            add_option(key, f'{c["ko"]} 사용', '희귀 아이템의 빈 칸에 무작위 옵션 1개를 추가해요.',
                       lambda s, g, c=c: _add(state, s, g, 1, None, c.get('min_mod_level', 0)),
                       [c['ko']], c['verified'], '원하는 옵션 추가 성공. 남은 목표가 있으면 같은 방식으로.',
                       '쓸모없는 옵션이 칸을 차지했어요. 칸이 남았으면 계속, 꽉 찼으면 카오스/소멸 검토.',
                       min_level=c.get('min_mod_level', 0), single_add=True)
            if state.free('prefix') + state.free('suffix') >= 2:
                go = _omen('greater_exaltation')
                add_option(key + '+greater_exaltation', f'{go["ko"]} 켜고 {c["ko"]} 사용',
                           '징조를 켜면 이번 엑잘이 옵션을 2개 붙여요 (둘 다 무작위).',
                           lambda s, g, c=c: _add(state, s, g, 2, None, c.get('min_mod_level', 0)),
                           [go['ko'], c['ko']], c['verified'] and go['verified'], '원하는 옵션이 붙었어요.',
                           '빈 칸 2개가 한 번에 차요. 쓸모없는 게 붙으면 지우는 데 더 들어요.',
                           min_level=c.get('min_mod_level', 0), keys=(key, 'greater_exaltation'))
            # omen-restricted versions when only one side is wanted and it has room
            if len(need_side) == 1:
                side = next(iter(need_side))
                okey = 'sinistral_exaltation' if side == 'prefix' else 'dextral_exaltation'
                o = _omen(okey)
                other = 'suffix' if side == 'prefix' else 'prefix'
                if state.free(side) > 0 and state.free(other) > 0:
                    add_option(key + '+' + okey, f'{o["ko"]} 켜고 {c["ko"]} 사용',
                               f'징조를 먼저 활성화하면 {"접두" if side == "prefix" else "접미"}에만 옵션이 붙어요.',
                               lambda s, g, c=c, side=side: _add(state, s, g, 1, side, c.get('min_mod_level', 0)),
                               [o['ko'], c['ko']], c['verified'] and o['verified'],
                               '원하는 쪽에 원하는 옵션이 붙었어요.',
                               '같은 쪽에 다른 옵션이 붙었어요. 칸이 남았으면 다시.', side=side,
                               min_level=c.get('min_mod_level', 0), single_add=True, keys=(key, okey))
        unwanted = state.unwanted()
        removable = [s for s in unwanted if not s.fractured]
        if removable:
            c = _cur('chaos')
            for key in ('chaos', 'greater_chaos', 'perfect_chaos'):
                cc = _cur(key)
                add_option(key, f'{cc["ko"]} 사용', '무작위 옵션 1개를 지우고 새 옵션 1개를 붙여요.',
                           lambda s, g, cc=cc: _remove(s, g) and _add(state, s, g, 1, None, cc.get('min_mod_level', 0)),
                           [cc['ko']], cc['verified'], '쓸모없는 옵션이 원하는 옵션으로 바뀌었어요.',
                           '원하는 옵션이 지워질 수도 있어요. 결과를 꼭 다시 확인하세요.')
            sides_unwanted = {s.side for s in removable}
            for side in sides_unwanted:
                okey = 'sinistral_erasure' if side == 'prefix' else 'dextral_erasure'
                o = _omen(okey)
                for ck in ('chaos', 'perfect_chaos'):
                    cc = _cur(ck)
                    ml = cc.get('min_mod_level', 0)
                    add_option(f'{ck}+' + okey, f'{o["ko"]} 켜고 {cc["ko"]} 사용',
                               f'{"접두" if side == "prefix" else "접미"} 옵션만 지우고 새 옵션을 붙여요.'
                               + (f' 새 옵션은 레벨 {ml} 이상만.' if ml else ''),
                               lambda s, g, side=side, ml=ml: _remove(s, g, side) and _add(state, s, g, 1, None, ml),
                               [o['ko'], cc['ko']], o['verified'], '지울 쪽만 골라 굴렸어요.',
                               '원하는 옵션이 지워질 수 있어요.', keys=(ck, okey))
            w = _omen('whittling')
            # only when the lowest mod level is known for every line and no wanted line shares it (review a10fd94):
            # whittling hits the lowest level, not the lowest tier number or roll
            pool = [s for s in state.slots if not s.fractured]
            known = all(s.mod is not None and s.level_sure for s in pool)   # guessed levels: hold (review b314f1e)
            low = min((s.mod.level for s in pool if s.mod), default=None)
            wanted_ids = {id(s) for s in pool if s not in unwanted}
            safe_whittle = known and low is not None and not any(
                id(s) in wanted_ids and s.mod.level == low for s in pool)
        if removable and safe_whittle:
            for ck in ('chaos', 'perfect_chaos'):        # the omen changes any Chaos Orb; perfect = new mod level 50+
                cc = _cur(ck)
                ml = cc.get('min_mod_level', 0)
                add_option(f'{ck}+whittling', f'{w["ko"]} 켜고 {cc["ko"]} 사용',
                           '옵션 레벨이 가장 낮은 옵션(대개 제일 약한 옵션)을 지우고 새 옵션을 붙여요.'
                           + (f' 새 옵션은 레벨 {ml} 이상만.' if ml else ''),
                           lambda s, g, ml=ml: _remove(s, g, None, True) and _add(state, s, g, 1, None, ml),
                           [w['ko'], cc['ko']], w['verified'], '약한 옵션이 바뀌었어요.',
                           '새로 붙은 옵션이 다음엔 가장 낮은 레벨일 수 있어요. 매번 옵션 레벨을 다시 확인하세요.',
                           keys=(ck, 'whittling'))
        if removable:
            if blocked:
                a = _cur('annul')
                add_option('annul', f'{a["ko"]} 사용', '무작위 옵션 1개를 지워 빈 칸을 만들어요.',
                           lambda s, g: _remove(s, g) or True, [a['ko']], a['verified'],
                           '쓸모없는 옵션이 지워졌으면 그 칸에 엑잘티드.', '원하는 옵션이 지워질 수 있어요.',
                           note='성공 확률 = 쓸모없는 옵션을 지울 확률', clear=True)
                for side in blocked:
                    okey = 'sinistral_annulment' if side == 'prefix' else 'dextral_annulment'
                    o = _omen(okey)
                    add_option('annul+' + okey, f'{o["ko"]} 켜고 {a["ko"]} 사용',
                               f'{"접두" if side == "prefix" else "접미"}에서만 옵션 1개를 지워요.',
                               lambda s, g, side=side: _remove(s, g, side) or True, [o['ko'], a['ko']],
                               o['verified'], '빈 칸이 생겼어요. 엑잘티드로 채우세요.', '원하는 옵션이 지워질 수 있어요.',
                               note='성공 확률 = 쓸모없는 옵션을 지울 확률', clear=True, keys=('annul', okey))
                    so = _omen('sinistral_exaltation' if side == 'prefix' else 'dextral_exaltation')
                    ex = _cur('exalt')
                    add_option('annul+exalt:' + side, f'2단계: {o["ko"]}+{a["ko"]} → {so["ko"]}+{ex["ko"]}',
                               '같은 쪽에서 쓸모없는 옵션을 지우고, 그 칸에 다시 옵션을 붙이는 2단계 계획이에요.',
                               lambda s, g, side=side: _remove(s, g, side) and _add(state, s, g, 1, side),
                               [o['ko'], a['ko'], so['ko'], ex['ko']], o['verified'] and so['verified'],
                               '원하는 옵션이 붙었어요.', '1단계에서 원하는 옵션이 지워졌는지 먼저 확인하세요.',
                               note='두 번의 행동을 합친 확률',
                               keys=('annul', okey, 'sinistral_exaltation' if side == 'prefix' else 'dextral_exaltation',
                                     'exalt'))
    # essences
    if state.base:
        er = rules()['essence_rules']
        crafted_full = state.crafted_count() >= state.crafted_cap
        from .sim import is_perfect as _rare_replace          # perfect + special essences + alloys (one rule)
        for e, m in moddb.essences_for(state.base):
            hit = [t for t in missing if t.met_by(base_name, m)]
            if not hit:
                continue
            perfect = _rare_replace(e)
            rule = er['perfect' if perfect else 'normal']
            if r not in rule['from']:
                continue
            if crafted_full:
                continue          # every essence/alloy line is crafted: no room for another one
            ko_name = e.get('ko') or datastore.ko_name(e['name'])
            if perfect:
                def apply(slots, g, m=m, side=None, fr=e.get('name') == 'Essence of the Breach'):
                    lim = state.limits[0 if m.side == 'prefix' else 1]
                    if side is None and sum(1 for s in slots if s.side == m.side) >= lim:
                        side = m.side         # the essence's side is full: the line removed comes from that side
                    if not _remove(slots, g, side):
                        return False
                    if any(s.mod and s.mod.group == m.group for s in slots):
                        return False
                    if sum(1 for s in slots if s.side == m.side) >= lim:
                        return False
                    slots.append(Slot(m.side, m, m.text, fractured=fr, crafted=True))
                    return True
            else:
                def apply(slots, g, m=m):
                    if any(s.mod and s.mod.group == m.group for s in slots):
                        return False
                    slots.append(Slot(m.side, m, m.text, crafted=True))
                    return True
            n_before = len(options)
            add_option('essence:' + e['id'], f'{ko_name} 사용', rule['text'] + f' (확정 옵션: {moddb.ko_mod_text(m)})',
                       apply, [ko_name], rule['verified'], '원하는 옵션이 확정으로 붙었어요.',
                       '희귀가 되면서 다른 옵션은 그대로예요. 남은 칸을 확인하세요.' if not perfect else
                       '지워진 옵션이 원하는 옵션이었는지 확인하세요.',
                       note=f'에센스 레벨 {e.get("level") or "?"}', rarity='Rare' if not perfect else None,
                       keys=('essence',))
            for o in options[n_before:]:
                o.group, o.level = f'{"P" if perfect else "N"}:{hit[0].group}', int(e.get('level') or 0)
                if e.get('alloy'):
                    o.note = alloy_note(state, m)
            if perfect:
                for side in {x.side for x in state.unwanted() if not x.fractured and x.side}:
                    o = _omen('sinistral_crystallisation' if side == 'prefix' else 'dextral_crystallisation')
                    add_option('perfect_essence+cryst:' + e['id'] + side, f'{o["ko"]} 켜고 {ko_name} 사용',
                               f'{"접두" if side == "prefix" else "접미"} 옵션 하나만 지우고 에센스 옵션을 확정으로 붙여요. '
                               f'(확정 옵션: {moddb.ko_mod_text(m)})',
                               lambda s, g, apply=apply, side=side: apply(s, g, side=side),
                               [o['ko'], ko_name], o['verified'], '원하는 옵션이 확정으로 붙었어요.',
                               '지워진 옵션이 목표였는지 확인하세요.',
                               note=alloy_note(state, m, side) if e.get('alloy') else '제작 옵션 1개 제한에 걸리는지 확인',
                               keys=('essence', 'sinistral_crystallisation' if side == 'prefix'
                                     else 'dextral_crystallisation'))
    if r == 'Rare' and state.base:
        _desecration_options(state, add_option, need_side, options)
        _forgemark_options(state, add_option, options)
        _fracture_option(state, options)
    if r == 'Rare' and state.base:
        _exalt_compare(state, options)
    if not options:
        return Plan(state, '중단', '지금 상태에서 원하는 옵션을 붙일 방법이 보이지 않아요. '
                                   '칸이 꽉 찼는지, 목표 등급이 너무 높은지 확인하고 새 베이스나 완성품 구매를 고려하세요.',
                    [], stop_rules)
    for o in options:
        rank = COST_RANK.index(o.key.split('+')[0]) if o.key.split('+')[0] in COST_RANK else (
            COST_RANK.index('essence') if o.key.startswith('essence') else len(COST_RANK))
        sure = verified_odds(o)
        # an unverified % must not decide the ranking: those options all get the same neutral chance
        progress = o.p_progress if sure else UNVERIFIED_PROGRESS
        if '지울 확률' in o.note:
            # clearing a slot is only worth what the NEXT add can bring: p(clear) x p(wanted on the follow-up add).
            # Ranking it by p(clear) alone made the coach loop on 소멸 (user report 2026-12-19)
            side = 'prefix' if 'sinistral' in o.key else 'suffix' if 'dextral' in o.key else None
            progress *= next_add_chance(state, side)
        complete = o.p_complete if sure else 0.0
        o.score = progress + 2 * complete - 1.5 * o.p_loss - 0.004 * rank - (0.02 if not o.verified else 0)
        o.score -= o.penalty
        o.rare = rare_reason(o.keys)
        if o.rare and not (state.owned and set(o.keys) & set(state.owned)):
            # common currency first; rare ones listed apart. But a pricey way that risks nothing beats a common
            # way that throws away kept lines (staff check 2026-12-28: necromancy bone on a full side, 34% loss)
            safe_vs_risky = o.p_loss == 0 and any(x.p_loss >= 0.2 for x in options if x is not o)
            o.score -= 0.3 if safe_vs_risky else 1.0
        if o.missing_items:
            o.score -= 0.03
            o.note = (o.note + ' · ' if o.note else '') + '없는 것: ' + ', '.join(o.missing_items) + ' (사야 해요)'
    options.sort(key=lambda o: (-round(o.score, 3), -o.level))
    # one essence line per guaranteed mod: the strongest one this item level allows, cheaper ones as a note
    seen, kept = {}, []
    for o in options:
        if o.group and o.key.startswith('essence:'):
            if o.group in seen:
                first = seen[o.group]
                first.note = (first.note + ' · ' if first.note else '') + f'더 싼 대안: {o.uses[0]} (옵션 등급 낮음)'
                continue
            seen[o.group] = o
        kept.append(o)
    options = kept
    best = options[0]
    common = [o for o in options if not o.rare]
    if best.rare and best.p_loss == 0 and common and common[0].p_loss >= 0.2:
        head = (f'지금 할 일: 💎 {best.title}. 지킬 줄을 잃지 않는 방법이에요 ({best.rare}). '
                f'일반 재화로는 {common[0].title}인데 지킬 줄을 잃을 위험이 약 {common[0].p_loss * 100:.0f}%예요.')
        return Plan(state, '진행', head, options, stop_rules, list(rules().get('tips', [])))
    if best.rare and not (state.owned and set(best.keys) & set(state.owned)):
        # only rare ways left and we don't know the user has them: never "use it now"
        return Plan(state, '희귀 재화 필요', '일반 재화로 갈 방법이 안 보여요. 아래 "💎 희귀 재화가 있으면"에 있는 재화를 '
                                       '이미 가졌다면 그 방법을, 아니면 새 베이스나 완성품 구매를 고려하세요.',
                    options, stop_rules, list(rules().get('tips', [])))
    verdict = '진행'
    what = '쓸모없는 옵션을 지울' if '지울 확률' in best.note else '목표 옵션이 붙을'
    odds = best.odds_text
    head = (f'지금 할 일: {best.title}. {odds}' if odds.startswith('이번 한 번에')
            else f'지금 할 일: {best.title}. 이번 한 번으로 {what} 가능성 {odds}')
    if '지울 확률' in best.note:
        head += ' (빈 칸이 생기면 다음은 엑잘티드)'
    if best.p_loss > 0:
        head += f', 이미 있는 목표 옵션을 잃을 위험 약 {best.p_loss * 100:.0f}%'
    head += '.'
    if verified_odds(best) and best.p_progress < 0.03 and best.p_complete < 0.03:
        verdict = '구매 검토'
        head = ('남은 목표가 붙을 확률이 한 번에 3% 미만이에요. 완성품 시세를 먼저 보고, '
                '계속한다면 ' + best.title + '부터.')
    if blocked and not any(o.key.startswith(('chaos', 'annul', 'essence', 'bone', 'forgemark')) for o in options[:1]):
        head += ' (원하는 쪽 칸이 꽉 찼어요)'
    return Plan(state, verdict, head, options, stop_rules, list(rules().get('tips', [])))


# ------------------------------------------------------------------ 1.0 steps: desecration, forgemark, fracture

def alloy_note(state: State, m, side=None) -> str:
    """What an alloy really risks on this item (staff guides 2026-12-28): it removes a RANDOM modifier first
    (poe2db: "Removes a random modifier and augments a Rare item with a new guaranteed modifier"), so without a
    crystallisation omen kept prefixes can go too; and a line with the same stat may block it (guides say so; our
    data has no mod-family field, so this is a warning, not a rule)."""
    pool = [s for s in state.slots if not s.fractured and (side is None or s.side == side)]
    keep = [s for s in pool if s not in state.unwanted()]
    out = []
    if pool:
        out.append(f'지워질 수 있는 줄 {len(pool)}개 중 지킬 줄 {len(keep)}개'
                   + ('' if side else ' (결정화 징조 없이는 반대쪽 줄도 지워질 수 있어요)'))
    same = [s for s in state.slots if s.mod and set(s.mod.hashes) & set(m.hashes)]
    if same:
        out.append('같은 능력치 줄(' + ', '.join(_line_ko(s) for s in same) + ')이 있어서 합금이 안 붙을 수 있어요 '
                   '(가이드 주장, 데이터로 확인 안 됨)')
    out.append('합금 = 완벽한 에센스처럼 동작 (지우는 범위는 결정화 징조로만 고정)')
    return ' · '.join(out)


EXALTS = ('exalt', 'greater_exalt', 'perfect_exalt')


def _exalt_compare(state: State, options):
    """Plain / greater / perfect exalt side by side (user's ring 2026-12-28):
    - a grade whose minimum modifier level drops a wanted mod family entirely is named (e.g. rarity's best tier 47 <
      perfect's 50), even when that grade is not offered at all;
    - when a higher grade keeps every wanted candidate and only cuts low tiers, it is at least as likely as the lower
      grade whatever the weights are (same wanted weight, smaller total): the lower grade is pushed below it;
    - a free slot that must stay open for a must-have lord (desecration-only) mod is not spent by an exalt."""
    missing = [t for t in state.missing() if not t.group.startswith('훼손:')]
    gone = []
    by = {}
    for o in options:
        head = o.key.split('+')[0]
        if head in EXALTS:
            by.setdefault(o.key[len(head):], {})[head] = o
    dropped = []
    for key in EXALTS[1:]:
        ml = _cur(key).get('min_mod_level', 0)
        for t in missing:
            lst = [m for m in moddb.tiers(state.base.name).get((t.group, t.side), []) if m.level <= state.ilvl]
            fit = [m for m in lst if t.met_by(state.base.name, m)]
            # a type whose best rollable tier is below the floor still rolls that tier (min-level exception), so
            # only a wanted tier under the floor while higher tiers of the same type exist is really lost
            if fit and max(m.level for m in fit) < ml and lst and max(m.level for m in lst) >= ml:
                dropped.append(f'{_cur(key)["ko"]}(최소 옵션 레벨 {ml})로는 "{t.label or t.group}"이(가) 아예 안 붙어요 '
                               f'(원하는 등급 중 가장 높은 레벨 {max(m.level for m in fit)})')
    for tail, grp in by.items():
        side = 'prefix' if 'sinistral' in tail else 'suffix' if 'dextral' in tail else None
        wanted = {}
        for key, o in grp.items():
            pool = _pool(state, state.slots, side, _cur(key).get('min_mod_level', 0))
            wanted[key] = ({m.id for m, _w in pool if any(t.met_by(state.base.name, m) for t in missing)}, len(pool))
        for lo, hi in (('exalt', 'greater_exalt'), ('greater_exalt', 'perfect_exalt'), ('exalt', 'perfect_exalt')):
            if lo in grp and hi in grp and wanted[hi][0] and wanted[hi][0] == wanted[lo][0] and wanted[hi][1] < wanted[lo][1]:
                o = grp[lo]
                if '더 유리' not in o.note:
                    o.penalty += 0.05
                    o.note = (o.note + ' · ' if o.note else '') + (
                        f'{_cur(hi)["ko"]}가 원하는 후보는 그대로 두고 낮은 등급 {wanted[lo][1] - wanted[hi][1]}종만 빼서 '
                        '더 유리해요 (가중치를 몰라도 성립)')
        for o in grp.values():
            if dropped:
                o.note = (o.note + ' · ' if o.note else '') + ' · '.join(dropped)
            lands = [side] if side else [sd for sd in ('prefix', 'suffix') if state.free(sd) > 0]
            n_add = 2 if 'greater_exaltation' in tail else 1        # the omen adds two mods
            room = sum(state.free(sd) for sd in lands)
            held = [sd for sd in lands if state.lord_reserved(sd) and
                    (state.free(sd) <= state.lord_reserved(sd) or room - n_add < state.lord_reserved(sd))]
            reserved = sum(state.lord_reserved(sd) for sd in lands)
            certain = reserved and (room - n_add < reserved or
                                    (len(lands) == 1 and state.free(lands[0]) - n_add < state.lord_reserved(lands[0])))
            if certain:
                # every outcome takes the slot a must-have lord mod needs (review 0fe6db7): never offered
                gone.append(o)
                continue
            if held:
                lords = ', '.join(t.label or t.group for t in state.missing_required()
                                  if t.group.startswith('훼손:') and t.side in held)
                o.penalty += 0.6 if len(held) == len(lands) else 0.3
                o.note = (o.note + ' · ' if o.note else '') + (
                    f'마지막 {"·".join(_side_ko(sd) for sd in held)} 칸은 꼭 필요한 훼손 목표({lords})용으로 남겨요. '
                    '엑잘을 쓰면 그 칸이 없어져요')
            other = [sd for sd in ('prefix', 'suffix') if state.free(sd) == 0]
            if not side and len(lands) == 1 and other:
                o.note = (o.note + ' · ' if o.note else '') + (
                    f'{_side_ko(other[0])}가 꽉 차서 징조 없이도 {_side_ko(lands[0])}에만 붙어요 (좌측·우측 찬미의 징조 필요 없음)')
    for o in gone:
        if o in options:
            options.remove(o)


def lord_omen_fits(base_type) -> bool:
    """Liege / Blackblooded / Sovereign: "your next Weapon or Jewellery Desecration attempt" (poe2db). Quivers,
    shields and foci are left out until a game copy shows them working (review 7e68d2c)."""
    return base_type in stages.JEWELLERY_TYPES or (base_type in stages.WEAPON_TYPES and base_type != 'Quiver')


def _side_ko(side):
    return '접두' if side == 'prefix' else '접미'


def _desecration_options(state: State, add_option, need_side, options):
    """Abyssal bone (훼손) for the last slot, and Omen of Light to clear a bad desecrated mod."""
    if 'Sanctified' in state.item.flags:
        return
    kind = stages.slot_kind(state.base.type)
    bones = rules()['bones']
    bone = bones['kinds'].get(kind)
    if not bone:
        return
    free_total = state.free('prefix') + state.free('suffix')
    bad_des = [s for s in state.desecrated if not s.unrevealed and s in state.unwanted()]
    if bad_des:
        a, light = _cur('annul'), _omen('light')
        target = bad_des[0]

        def clear(slots, g, target=target):
            if target in slots:
                slots.remove(target)
                return True
            return False
        o = add_option('annul+light', f'{light["ko"]} 켜고 {a["ko"]} 사용',
                       '빛의 징조를 켜면 소멸의 오브가 훼손된 속성만 지워요. 지운 뒤 다시 뼈로 훼손할 수 있어요 (반복 가능).',
                       clear, [light['ko'], a['ko']], light['verified'],
                       '훼손된 속성이 지워졌어요. 다음은 다시 뼈로 훼손.', '(다른 속성은 안 지워져요)',
                       note='성공 확률 = 쓸모없는 옵션을 지울 확률', clear=True, keys=('annul', 'light'))
        if o:
            o.note = '훼손 칸을 비우는 단계 (확정)'
        return
    if state.desecrated:
        return                                  # one desecrated mod per item, and it is a wanted one
    if not state.missing():
        return
    for gk in ('gnawed', 'preserved', 'ancient'):
        g = bones['grades'][gk]
        if g.get('max_ilvl') and state.ilvl > g['max_ilvl']:
            continue
        if state.ilvl < g.get('min_mod_level', 0):
            continue                            # ancient bone (min level 40) can't be used below item level 40
        if gk == 'preserved' and state.ilvl <= bones['grades']['gnawed'].get('max_ilvl', 0):
            continue                            # same result as the cheaper gnawed bone
        name = f'{g["ko"]} {bone}'
        ml = g.get('min_mod_level', 0)
        how = (f'{name}를 희귀 아이템에 쓰면 공개 안 된 훼손된 속성이 붙어요. 빈 칸이 있으면 아무것도 안 지워지고, '
               f'꽉 차 있으면 무작위 속성 1개가 먼저 지워져요. 그다음 영혼의 우물에서 후보 3개 중 고르기.'
               + (' 고대 뼈는 속성 레벨 40 이상만 나와요.' if ml else ''))
        o = add_option('bone_' + gk, f'{name}로 훼손 → 영혼의 우물에서 공개', how,
                       lambda s, rng, ml=ml: _desecrate(state, s, rng, None, ml),
                       [name, '영혼의 우물'], bones.get('pool_verified', False),
                       '원하는 속성이 후보에 있으면 그걸 고르세요.',
                       '후보 3개가 다 별로면 심연의 메아리의 징조로 한 번 다시. 그래도 별로면 빛의 징조 + 소멸로 지우고 다시 훼손.',
                       note='후보 3개 중 고른다고 보고 계산 (일반 속성 + 군주 전용 속성, 후보끼리 확률은 같다고 가정)', min_level=ml, keys=('bone_' + gk,))
        last_note = '빈 칸이 2개 이상이면 다른 칸을 먼저 채우고 마지막 칸에 쓰는 게 정석이에요'
        for x in (o,):
            if x and free_total > 1:
                x.note += ' · ' + last_note
        if o and free_total > 1:
            o.penalty = 0.5                     # desecration is the LAST slot: fill the others first (guides agree)
        for side in sorted(need_side):          # one per side the wanted mods need (recipes name the side)
            okey = 'sinistral_necromancy' if side == 'prefix' else 'dextral_necromancy'
            om = _omen(okey)
            o2 = add_option(f'bone_{gk}+{okey}', f'{om["ko"]} 켜고 {name}로 훼손',
                            f'강령술의 징조를 켜면 훼손된 속성이 {_side_ko(side)}에만 붙어요 '
                            f'(그쪽이 꽉 찼으면 그쪽 속성 1개가 지워져요). ' + how,
                            lambda s, rng, ml=ml, side=side: _desecrate(state, s, rng, side, ml),
                            [om['ko'], name, '영혼의 우물'], bones.get('pool_verified', False) and om['verified'],
                            '원하는 속성이 후보에 있으면 그걸 고르세요.',
                            '다 별로면 심연의 메아리의 징조로 한 번 다시, 아니면 빛의 징조 + 소멸.',
                            note='후보 3개 중 고른다고 보고 계산 (일반 속성 + 군주 전용 속성, 후보끼리 확률은 같다고 가정)', min_level=ml,
                            keys=('bone_' + gk, okey))
            if o2 and free_total > 1:
                o2.penalty = 0.5
    lord_targets = {t for t in state.missing() if t.group.startswith('훼손:')}
    lords = {m.affix for m in moddb.desecrated_pool(state.base.name) if any(m.group == t.group for t in lord_targets)}
    lord_ok = lord_omen_fits(state.base.type)
    for okey in ('liege', 'blackblooded', 'sovereign'):
        om = _omen(okey)
        if om['lord'] not in lords or not lord_ok:
            continue
        gk = 'preserved' if state.ilvl > bones['grades']['gnawed'].get('max_ilvl', 0) else 'gnawed'   # lord mods are level 65: ancient adds nothing
        g = bones['grades'][gk]
        name = f'{g["ko"]} {bone}'
        lk = moddb.LORD_KO[om['lord']]
        if any(t.group.startswith(f'훼손:{om["lord"]}:') for t in state.missing_required()):
            for x in options:
                if x.key.startswith('bone_') and '+' not in x.key.replace('+sinistral_necromancy', '').replace(
                        '+dextral_necromancy', '') and not x.key.endswith(('liege', 'blackblooded', 'sovereign')):
                    x.penalty += 0.05
                    if '보장' not in x.note:
                        x.note += f' · 꼭 필요한 {lk} 속성이 목표라 {om["ko"]}(그 계열 후보 1개 보장) 쪽이 더 나아요'
        sides_free = [sd for sd in ('prefix', 'suffix') if state.free(sd) > 0]
        own = sorted({moddb.ko_mod_text(m) for m in moddb.desecrated_pool(state.base.name)
                      if m.affix == om['lord'] and m.level <= state.ilvl and (not sides_free or m.side in sides_free)})
        lo = add_option(f'bone_{gk}+{okey}', f'{om["ko"]} 켜고 {name}로 훼손',
                        f'이 징조를 켜면 이번 훼손에서 {lk} 속성 1개가 보장돼요 (공식 문구: "무작위 {lk} 속성 보장"). '
                        f'어떤 {lk} 속성이 나올지, 나머지 후보가 뭔지는 정해지지 않아요. '
                        + (f'이 아이템에 붙을 수 있는 {lk} 속성 {len(own)}종: ' + ' / '.join(own) + '. ' if own else '')
                        + ('빈 칸에 붙어요. ' if sides_free else '빈 칸이 없으면 무작위 속성 1개가 먼저 지워져요. '),
                        lambda s, rng, lord=om['lord']: _desecrate(state, s, rng, None, 0, lord=lord),
                        [om['ko'], name, '영혼의 우물'], False, '원하는 속성이 후보에 있으면 그걸 고르세요.',
                        '공개할 때 후보가 별로면 심연의 메아리의 징조로 한 번 다시 굴려요. 이미 골랐다면 빛의 징조 + '
                        '소멸의 오브로 훼손된 줄만 지우고 다시 훼손.',
                        note=f'{lk} 계열 1개 보장 ≠ 원하는 속성 보장. 후보 범위·확률 미확인 (계산은 후보끼리 같다고 가정)',
                        keys=('bone_' + gk, okey))
        if lo and state.free('prefix') + state.free('suffix') > 1:
            lo.penalty = 0.5
            lo.note += ' · 빈 칸이 2개 이상이면 다른 칸을 먼저 채우고 마지막 칸에 쓰는 게 정석이에요'


def _forgemark_options(state: State, add_option, options):
    """Forgemark + Vorana... Forgemaster reforge: marked lines become random fractured mods (once per item)."""
    if any(s.fractured for s in state.slots) or not state.missing():
        return
    fm = rules()['forgemark']
    kind = stages.forgemark_kind(state.base.type)
    mats = fm['materials'].get(kind)
    if not mats:
        return
    bad = [s for s in state.unwanted() if not s.desecrated and s.mod]
    good = len(state.met())
    if not (1 <= len(bad) <= 3) or good < 2:
        return
    for i, g in enumerate(fm['grades']):
        mat = mats[i] if i < len(mats) else None
        if not mat or (g.get('max_ilvl') and state.ilvl > g['max_ilvl']):
            continue
        ml = g.get('min_mod_level', 0)
        if state.ilvl < ml:
            continue                            # greater/perfect marks need item level >= their minimum level

        def apply(slots, rng, bad=bad, ml=ml):
            sides = []
            for b in bad:
                if b in slots:
                    slots.remove(b)
                    sides.append(b.side)
            for sd in sides:
                pool = _pool(state, slots, sd, ml)
                if not pool:
                    return False
                m = rng.choice([m for m, _ in pool])
                slots.append(Slot(sd, m, m.text, True))
            return True
        name = f'{g["ko"]} 제련의 징표({mat})'
        o = add_option(f'forgemark_{i}', f'{name}로 쓸모없는 {len(bad)}줄 표시 → 바릭 재련',
                       f'쓸모없는 줄 {len(bad)}개에 전부 징표를 표시한 다음 바릭(제련 장인의 작업대)에서 한 번 재련하면, '
                       '표시한 줄이 각각 무작위 분열된 속성(고정)으로 바뀌어요. 아이템당 1번, 되돌릴 수 없어요. 장착 해제 상태에서.',
                       apply, [f'{name} × {len(bad)}', '바릭 재련'], fm.get('verified', False),
                       '원하는 속성이 고정으로 붙었어요. 남은 빈칸은 평소처럼 엑잘/훼손.',
                       '결과가 별로여도 되돌릴 수 없어요. 이 아이템은 재련 끝 (다른 화폐는 계속 쓸 수 있어요).',
                       note='바뀌는 속성이 같은 쪽(접두/접미)에 나온다고 가정, 미확인', keys=(f'forgemark_{i}',))
        if o:
            o.penalty = 0.05


def _fracture_option(state: State, options):
    """Fracturing Orb: locks one random mod. 1.0: needs 4+ mods that can fracture; desecrated mods don't count."""
    if any(s.fractured for s in state.slots):
        return
    can = [s for s in state.slots if not s.desecrated and s.mod]
    if len(can) < 4:
        return
    wanted = [s for s in can if any(t.met_by(state.base.name, s.mod) for t in state.targets)]
    if not wanted:
        return
    c = _cur('fracture')
    need = _available(state, ('fracture',))
    if need is None:
        return
    p = len(wanted) / len(can)
    o = Option('fracture', f'{c["ko"]}로 좋은 속성 고정', f'분열의 오브는 속성 {len(can)}개 중 1개를 무작위로 영구 고정해요. '
               '비싼 1등급 속성을 지키고 나머지를 마음 놓고 굴리고 싶을 때 써요. 훼손된 속성은 고정 안 되고 개수에도 안 들어가요.',
               p, 0.0, 0.0, c.get('verified', True), '원하는 속성이 고정됐어요. 이제 소멸·카오스로 나머지를 정리해도 안전해요.',
               '쓸모없는 속성이 고정되면 그 아이템은 팔거나 재료로. 분열된 아이템엔 제련의 징표도 못 써요.', [c['ko']],
               note=f'성공 = 원하는 속성({len(wanted)}개 중 하나)이 고정될 확률. 목표 개수는 그대로'
                    + ' · 분열되면 수치도 그대로 굳어요: 고정할 줄은 먼저 신성한 오브로 수치를 올려 두세요'
                    + (f' · 줄이 {len(can)}개라 확률이 1/{len(can)}이에요. 소멸·엑잘로 4개로 맞추면 1/4'
                       if len(can) > 4 else ''),
               counts=None, keys=('fracture',), missing_items=tuple(need), penalty=1.0)
    options.append(o)


def _option_matches_step(o: Option, step: dict) -> bool:
    """Does a coach option do exactly what a recipe step says? Same currency; for an essence step the same
    essence (by name); and every omen the step names must be switched on in the option (an option with fewer
    or other omens is a different action)."""
    from . import recipes as R
    use = list(step.get('use', []))
    omens = {GLOSSARY_REVERSE.get(x, x[5:] if x.startswith('omen_') else x) for x in step.get('omen', [])}
    main = o.key.split('+')[0].split(':')[0]
    if main == 'essence' or main.startswith('perfect_essence'):
        wanted = set()
        for u in use:
            if u.startswith('ess:'):
                e = R.data()['essences'].get(u[4:]) or {}
                wanted |= {e.get('kr'), datastore.ko_name(e.get('en', '')) if e.get('en') else None}
        wanted.discard(None)
        if not wanted or not (set(o.uses or ()) & wanted):
            return False
    elif main.startswith('bone_'):
        # recipe ids name grade + bone ('preserved_jawbone'), the coach names the grade ('bone_preserved')
        if not any(u.startswith(main[5:] + '_') for u in use):
            return False
        # a bone step's omens are choices ('우측 강령술 또는 군주 징조'): exactly one of them must be on; a bare bone
        # fits only a step that names no omen or says the omen is optional (review fe99953: no side guarantee)
        on = set(o.keys or ()) - {main}
        if not omens or step.get('omen_optional'):
            return on <= omens
        return len(on) == 1 and on <= omens
    elif main not in use:
        return False
    keys = set(o.keys or ())
    return omens <= keys and not ((keys - {main, 'essence'}) - omens)


def follow_recipe(plan: Plan, recipe: dict | None, tier: str) -> int:
    """_follow_recipe, then one more check: an item that already has a fractured line can't take a forgemark, so a
    recipe whose next mark step is still ahead (or whose place on the route is unknown) says so plainly instead of
    only "outside the recipe" (user 2026-12-29 "코치에 경고 ... 넣어")."""
    now = _follow_recipe(plan, recipe, tier)
    from . import recipes as R
    st = plan.state
    if not recipe or not any(s.fractured for s in st.slots):
        return now
    rt = plan.recipe_route or {}
    if rt.get('check') in ('reveal', 'unknown_side'):
        return now
    t = next((x for x in recipe.get('tiers', []) if x.get('tier') == tier), None)
    steps = (t or {}).get('steps') or []
    item = {'base_type': st.base.type, 'ilvl': st.ilvl, 'fractured': True}
    for i, step in enumerate(steps):
        if i < now:
            continue                                  # a mark step the route already passed: nothing to say
        block = [x for k, x in R.mark_warn(step, item) if k == 'block' and '제련의 징표' in x]
        if not block:
            continue
        if now >= 0:
            # the step the item is at still works: keep it, and say now that the mark step ahead can't be done
            plan.recipe_route = dict(rt, mark_ahead={'step': i, 'text': block[0]})
            return now
        # the coach's own options never hold a forgemark here (_forgemark_options needs no fractured line)
        plan.recipe_route = dict(rt, now=-1, check='mark_fractured', step=step, mark_step=i, matched=False,
                                 mark_text=block[0])
        return -1
    return now


def _follow_recipe(plan: Plan, recipe: dict | None, tier: str) -> int:
    """One answer for the top card and the recipe steps: the recipe step the item is at decides which coach option
    comes first when the coach has an option for it; otherwise the step that matches the coach's best option is
    marked. Returns the 0-based step index that is "now" (-1 = the coach's answer is outside this recipe)."""
    from . import recipes as R
    if not recipe or not plan.options:
        return -1
    t = next((x for x in recipe.get('tiers', []) if x.get('tier') == tier), None)
    steps = (t or {}).get('steps') or []
    if not steps:
        return -1
    st = plan.state
    if st.unrevealed:
        # the plan says "reveal first" (only that option): no recipe step may override it (review 3ba18f9);
        # the next step is worked out from the copy taken after the reveal
        plan.recipe_route = {'now': -1, 'check': 'reveal', 'step': None, 'matched': False}
        return -1
    if R.recorded(recipe) and any(s.side is None for s in st.slots):
        # a line whose side the copy didn't give: the route can't be placed safely, ask for an advanced copy
        plan.recipe_route = {'now': -1, 'check': 'unknown_side', 'step': None, 'matched': False}
        return -1
    free = st.free('prefix') + st.free('suffix') if st.rarity != 'Normal' else 6
    if R.is_real(recipe):
        # real route: follow its order, including '체크 → 계속 / 리셋' gates (research 2026-12-19)
        n_mods = sum(1 for s in st.slots if s.side in ('prefix', 'suffix')) if st.rarity != 'Normal' else 0
        # room that still helps: free slots on the sides of the wanted mods still missing
        sides = {t.side for t in st.missing()} if st.rarity != 'Normal' else set()
        room = sum(st.free(sd) for sd in sides if sd in ('prefix', 'suffix')) if sides else free
        marks = R.route_marks(st) if R.recorded(recipe) else None
        now, check = R.route_now(steps, st.rarity, n_mods, room, len(st.met()), len(st.targets), marks)
        plan.recipe_route = {'now': now, 'check': check, 'step': steps[now] if now >= 0 else None,
                             'matched': False, 'free': free}
        if now < 0 or check in (False, 'stop'):
            return now
        hits = [o for o in plan.options if _option_matches_step(o, steps[now])]
        # several ways fit one step (a bone with or without a side omen): the one most likely to add a wanted mod
        hit = max(hits, key=lambda o: o.p_progress) if hits else None
        if hit is not None:
            plan.options.remove(hit)
            plan.options.insert(0, hit)
            plan.recipe_route['matched'] = True
        return now
    now = R.guess_step(steps, st.rarity, free, bool(st.desecrated))
    if 0 <= now < len(steps):
        hits = [o for o in plan.options if _option_matches_step(o, steps[now])]
        hit = max(hits, key=lambda o: o.p_progress) if hits else None
        if hit is not None:
            plan.options.remove(hit)
            plan.options.insert(0, hit)
            return now
    best = plan.best
    for i, step in enumerate(steps):
        if i >= max(0, now) and _option_matches_step(best, step):
            return i
    return -1


def short(plan: Plan) -> dict:
    """The short, direct answer for the top of the panel and the in-game card.

    keys: now (what to use), why, odds, ok (if it works), fail (if not), left (wanted mods still missing),
    verdict, done (bool)."""
    st = plan.state
    left = [t.label for t in st.missing()] if st.targets else []
    out = {'verdict': plan.verdict, 'left': left, 'done': plan.verdict == '완성', 'now': '', 'why': '', 'odds': '',
           'alts': [],
           'ok': '', 'fail': '', 'uses': [], 'rare': ''}
    if not st.targets and not plan.options:
        out['now'] = '원하는 옵션을 먼저 골라 주세요'
        out['why'] = '아래 "② 원하는 옵션" 목록에서 원하는 옵션을 클릭해 체크하면, 그걸 기준으로 뭘 쓸지 알려줘요.'
        return out
    if out['done']:
        out['now'] = '완성! 더 굴리지 마세요'
        if st.missing():            # only optional targets left (user's ring 2026-12-28)
            out['now'] = '완성 (꼭 필요한 것 다 붙음) · 여기서 멈춤'
            opt = ', '.join(t.label or t.group for t in st.missing())
            extra = [s for s in st.unwanted() if not s.unrevealed]
            out['why'] = (f'선택 목표({opt})는 포기 추천, 빈 칸이 없어서 넣으려면 지킬 줄을 지워야 해요. '
                          + (f'남는 줄({", ".join(_line_ko(s) for s in extra)})은 능력치가 더 붙은 것뿐이라 손해 없어요. '
                             if extra else '')
                          + '마무리: 품질 → 소켓 → 신성한 오브 (바알은 선택).')
            return out
        out['why'] = '원하는 속성이 다 붙었어요. 마무리: 품질 → 소켓 → 신성한 오브 (바알은 선택).'
        return out
    best = plan.best
    if plan.verdict == '희귀 재화 필요':
        out['now'] = '일반 재화로는 방법 없음'
        out['why'] = plan.headline
        out['rare'] = '💎 희귀 재화가 있으면: ' + best.title + (f' ({best.rare})' if best.rare else '') if best else ''
        out['alts'] = alternatives(plan, include_best=True)
        return out
    if not best:
        out['now'] = {'베이스 교체': '이 아이템으로는 안 돼요', '중단': '더 진행할 방법이 없어요'}.get(plan.verdict, plan.verdict)
        out['why'] = plan.headline
        return out
    out['now'] = best.title
    out['uses'] = list(best.uses)
    out['why'] = best.how
    if best.key != 'reveal':
        out['odds'] = odds_line(best)
    out['ok'] = best.on_success
    out['fail'] = best.on_fail
    if best.missing_items:
        out['why'] += ' (없는 것: ' + ', '.join(best.missing_items) + ')'
    if best.rare:                                  # only rare ways left: say so
        out['now'] = '💎 ' + out['now']
        out['why'] += f' (희귀 재화: {best.rare})'
    rare = next((o for o in plan.options[1:] if o.rare), None)
    out['rare'] = f'💎 희귀 재화가 있으면: {rare.title} ({rare.rare})' if rare and not best.rare else ''
    out['alts'] = alternatives(plan)
    return out


def alternatives(plan: Plan, include_best=False, limit=4) -> list:
    """Other ways the coach lists (the 💎 rare-currency one first), as {'title', 'uses', 'rare'} so the practice
    card can offer each one as its own "써 보기" button (user 2026-12-19: '이거를 하게 해야지')."""
    opts = list(plan.options if include_best else plan.options[1:])
    opts.sort(key=lambda o: not o.rare)              # the 💎 one the card mentions comes first
    out, seen = [], set()
    for o in opts:
        uses = tuple(o.uses or ())
        if not uses or uses in seen or o.key == 'reveal':
            continue
        seen.add(uses)
        out.append({'title': o.title, 'uses': list(uses), 'rare': o.rare or ''})
        if len(out) >= limit:
            break
    return out


GLOSSARY_KEY = {'sinistral_exaltation': 'omen_sinistral_exalt', 'dextral_exaltation': 'omen_dextral_exalt',
                'greater_exaltation': 'omen_greater_exalt', 'sinistral_annulment': 'omen_sinistral_annul',
                'dextral_annulment': 'omen_dextral_annul', 'sinistral_crystallisation': 'omen_sinistral_crystal',
                'dextral_crystallisation': 'omen_dextral_crystal', 'sinistral_necromancy': 'omen_sinistral_necro',
                'dextral_necromancy': 'omen_dextral_necro', 'abyssal_echoes': 'omen_echoes'}


GLOSSARY_REVERSE = {v: k for k, v in GLOSSARY_KEY.items()}


RARE_CHAOS = 40          # a currency / omen at or above this many chaos counts as rare (user: suggest it apart)


def rare_reason(keys) -> str:
    """'' for common currency; else why it is rare: not dropping in this patch, or its price (snapshot)."""
    r = rules()
    why = []
    for k in keys or ():
        info = r['omens'].get(k) or r['currencies'].get(k) or {}
        if info.get('obtainable') is False:
            why.append(f'{info.get("ko", k)}: 지금 패치에서 새로 안 나옴')
            continue
        _t, rows, _n = material_cost([k])
        for name, price in rows:
            if price is not None and price >= RARE_CHAOS:
                why.append(f'{name} 약 {price:g}c')
    return ', '.join(why)


BUNDLED_PRICE_DATE = '12/16'
_LIVE = {'sig': None, 'table': {}, 'divine': None, 'at': 0}
PRICE = {'league': None, 'chosen': None, 'last': set()}
FRESH_HOURS = 24        # live prices older than this are "옛 시세": shown, but no sure cheaper-way answer


def set_price_league(league, used=None):
    """league = the setting; used = the poe.ninja league the 시세 tab really fetched for it (an alias / unindexed
    league is swapped there, review 9fc1ae9). The craft costs read only `used`'s saved files."""
    used = used or league
    PRICE['chosen'] = league
    if used != PRICE['league']:
        PRICE['league'] = used
        _LIVE['sig'] = None


def same_league() -> bool:
    """The material prices are from the league the player chose (an asking price there is the same economy).
    A swap by the 시세 tab (unindexed / alias league) is another economy: shown, never compared (review 2b33660)."""
    def norm(x):
        return re.sub(r'[^0-9a-z]', '', str(x or '').lower())
    return PRICE['chosen'] is None or norm(PRICE['chosen']) == norm(PRICE['league'])


def prices_fresh(used=None) -> bool:
    """Every price of the last cost came live from this league's 시세 tab within FRESH_HOURS (no bundled 12/16
    value, no unknown)."""
    used = PRICE['last'] if used is None else used
    ats = [u for u in used if isinstance(u, (int, float))]
    return bool(ats) and len(ats) == len(used) and time.time() - min(ats) <= FRESH_HOURS * 3600


def _league_files(d, league):
    """market_cache files of THIS league only (board names them '<league>_<kind>' with non-alnum -> '_'); another
    league's newer copy must never price this one (review eb79b97)."""
    if not league:
        return []
    pre = ''.join(c if c.isalnum() else '_' for c in league) + '_'
    return [f for f in sorted(d.glob('*.json')) if f.stem.startswith(pre) and '_' not in f.stem[len(pre):]]


def live_prices() -> dict:
    """{English name: (chaos, fetched_at)} from the newest poe.ninja copies the 시세 tab saved on disk (no network).
    Empty when the market was never opened. Re-read only when those files change."""
    import json
    import os
    from .. import paths
    try:
        d = paths.user_dir() / 'market_cache'
        files = _league_files(d, PRICE['league']) if d.is_dir() else []
        sig = (PRICE['league'],) + tuple((f.name, os.path.getmtime(f)) for f in files)
    except OSError:
        return {}
    if sig == _LIVE['sig']:
        return _LIVE['table']
    table, div_at = {}, (None, 0)
    for f in files:
        try:
            got = json.loads(f.read_text(encoding='utf-8'))
        except (OSError, ValueError):
            continue
        at, data = got.get('at') or 0, got.get('data') or {}
        core = data.get('core') or {}
        unit, rates = core.get('primary') or 'chaos', dict(core.get('rates') or {})
        rates.setdefault(unit, 1.0)
        per = rates.get('chaos')                    # chaos per 1 primary unit
        if not per or not rates.get('divine'):
            continue
        if at > div_at[1]:
            div_at = (per / rates['divine'], at)
        names = {i.get('id'): i.get('name') for i in (data.get('items') or []) + (core.get('items') or [])
                 if isinstance(i, dict)}
        for line in data.get('lines') or []:
            name = names.get(line.get('id')) or line.get('name')
            v = line.get('primaryValue')
            if isinstance(name, str) and isinstance(v, (int, float)) and v > 0 and at >= table.get(name, (0, 0))[1]:
                table[name] = (v * per, at)
    _LIVE.update(sig=sig, table=table, divine=div_at[0], at=div_at[1])
    return table


def _date(at) -> str:
    import time
    return time.strftime('%m/%d', time.localtime(at)).lstrip('0').replace('/0', '/')


def material_cost(keys) -> tuple:
    """(chaos total, [(name, chaos)], note). Prices = the newest poe.ninja copy the 시세 tab fetched (coordinator
    2026-12-29: the 12/16 snapshot is two weeks old), else the snapshot in data/recipes.json (None = unknown price)."""
    try:
        rec = datastore.load('recipes.json')
    except (OSError, ValueError):
        return None, [], ''
    gl = rec.get('glossary') or {}
    live = live_prices()
    rows, total = [], 0.0
    used = set()
    for k in keys or ():
        g = gl.get(k) or gl.get(GLOSSARY_KEY.get(k, 'omen_' + k))
        if not g:
            # not in the price list: still a cost of this step, shown as unknown (review bd8be71: a partly
            # known cost must not look like the whole cost)
            rows.append((_ko_key(k), None))
            total = None
            continue
        price, src = _price(g, live)
        used.add(src)
        rows.append((g.get('kr') or k, price))
        if price is None:
            total = None
        elif total is not None:
            total += price
    return (total if rows else None), rows, price_note(used)


def _price(entry: dict, live: dict) -> tuple:
    """(chaos, source) for one glossary/essence entry: (price, fetch time) live, else (snapshot, 'bundled')."""
    hit = live.get(entry.get('en') or '')
    if hit:
        return hit[0], hit[1]
    return entry.get('price_chaos'), ('bundled' if entry.get('price_chaos') is not None else None)


def price_note(used) -> str:
    """Where the prices came from, with their date."""
    PRICE['last'] = set(used)
    ats = [u for u in used if isinstance(u, (int, float))]
    parts = []
    if ats:
        swap = (f' (설정 {PRICE["chosen"]} 대신 시세 탭이 받은 리그)'
                if PRICE['chosen'] and PRICE['chosen'] != PRICE['league'] else '')
        old = ' · 하루 넘은 값' if time.time() - min(ats) > FRESH_HOURS * 3600 else ''
        parts.append(f'{PRICE["league"]}{swap} {_date(min(ats))} 시세{old} (시세 탭에서 받은 값)')
    if 'bundled' in used:
        parts.append(f'{"일부 " if ats else ""}{BUNDLED_PRICE_DATE} 시세 (코치에 들어 있는 값' +
                     (')' if ats else ', 시세 탭을 열면 최신 값으로 바뀌어요)'))
    return ' + '.join(parts) or '가격 정보 없음'


def option_cost(o) -> tuple:
    """material_cost for an option; the generic 'essence' key is priced by the essence the option names."""
    keys = list(o.keys or ())
    if 'essence' not in keys:
        return material_cost(keys)
    try:
        ess = {e.get('kr'): e for e in (datastore.load('recipes.json').get('essences') or {}).values()}
    except (OSError, ValueError):
        ess = {}
    hit = next((ess[u] for u in (o.uses or ()) if u in ess), None)
    rest = [k for k in keys if k != 'essence']
    total, rows, _note = material_cost(rest)
    price, src = _price(hit, live_prices()) if hit else (None, None)
    used = {src}
    for k in rest:                                  # the note must cover every line's source
        g = (datastore.load('recipes.json').get('glossary') or {}).get(k) or {}
        used.add(_price(g, live_prices())[1])
    rows = [((hit or {}).get('kr') or '에센스', price)] + rows
    total = None if price is None or (total is None and len(rows) > 1) else price + (total or 0)
    return total, rows, price_note(used)


def _ko_key(k: str) -> str:
    try:
        return _omen(k)['ko']
    except Exception:                       # noqa: BLE001
        try:
            return _cur(k)['ko']
        except Exception:                   # noqa: BLE001
            return k


def stop_check(plan: Plan, buy_div=None) -> list:
    """'여기서 멈출까?': [(choice, text, style)] for equip now / keep crafting / buy finished.
    Gains and losses of the next step are shown as they are; with unknown weights no %/expected cost is made up."""
    st = plan.state
    if not st.targets or st.problems and plan.verdict in ('중단', '베이스 교체'):
        return []
    n = len(st.targets)
    got = n - len(st.missing())
    rows = []
    free = [st.limits[0] - sum(1 for x in st.slots if x.side == 'prefix'),
            st.limits[1] - sum(1 for x in st.slots if x.side == 'suffix')]
    full = st.slots and free[0] <= 0 and free[1] <= 0
    rows.append(('그냥 끼기', f'원하는 속성 {n}개 중 {got}개가 지금 붙어 있어요'
                 + (f' · 빈 칸 접두 {max(0, free[0])} / 접미 {max(0, free[1])}' if st.slots else '')
                 + (' (꽉 참: 엑잘티드 오브는 바로 못 써요)' if full else ''),
                 'good' if got == n else ('gold' if got else 'dim')))
    best = plan.best
    if plan.verdict == '완성':
        rows.append(('계속 제작', '필요 없어요. 다 붙었어요 (마무리만).', 'dim'))
    elif plan.verdict == '희귀 재화 필요':
        rows.append(('계속 제작', '일반 재화로는 방법 없음. 희귀 재화를 이미 가졌을 때만 아래 💎 방법으로.', 'dim'))
    elif best:
        gain = '얻는 것: ' + odds_line(best).split(' · 이미 있는')[0]
        loss = (f'잃을 수 있는 것: 이미 있는 원하는 속성을 잃을 위험 {best.p_loss * 100:.0f}%' if best.p_loss
                else '잃을 수 있는 것: 이미 있는 원하는 속성은 안 지워져요')
        if best.penalty and best.penalty >= 1:
            loss += ' · 마지막 빈 칸이 원하지 않는 속성으로 막힐 수 있어요'
        total, mats, note = option_cost(best)
        cost = ''
        if mats:
            parts = [f'{name} {p:.3g}c' if p is not None else f'{name} (가격 모름)' for name, p in mats]
            known = sum(p for _n, p in mats if p is not None)
            if total is not None:
                tail = f' = 1회 약 {total:.3g}c'
            elif known:
                tail = f' = 1회 최소 {known:.3g}c · 일부 가격 미확인'
            else:
                tail = ' · 가격 미확인'
            cost = ('1회 재료비(재시도·남은 단계 비용 제외): ' + ', '.join(parts) + tail + f' ({note})')
        rows.append(('계속 제작', f'{best.title} · {gain} · {loss}' + (f' · {cost}' if cost else ''), 'gold'))
    cv = craft_vs_buy(plan, buy_div)
    rows += cv['rows']
    return rows


def cost_bars(plan: Plan, buy_div=None, width=20) -> list:
    """[(label, bar, value text, style)] comparing crafting (average / unlucky) with the asking price, in divine.
    Empty unless the craft side is known (verified odds and prices) and at least one other bar exists."""
    cv = craft_vs_buy(plan, buy_div)
    dc = divine_chaos()
    if cv['avg'] is None or not dc:
        return []
    vals = ([('제작 확정', cv['avg'] / dc, 'good')] if cv['p'] == 1.0 else
            [('제작 보통', cv['avg'] / dc, 'good'), ('운 나쁘면', cv['bad'] / dc, 'warn')])
    if buy_div and cv.get('comparable'):         # an asking price from another economy / old prices: no bar
        vals.append(('매물', float(buy_div), 'blue'))
    top = max(v for _l, v, _s in vals) or 1
    return [(lab, '█' * max(1, round(v / top * width)), f'{v:.2f} div' if v >= 0.1 else f'{v * dc:.3g} 카오스', st)
            for lab, v, st in vals]


def repeatable(o) -> bool:
    """Can this step be tried again from the same state at the same odds (so 1/p tries is fair)? Only a chaos
    reroll that can't take a wanted line: a failed exalt fills a slot, an annul changes the item (review
    b3e5c92). Everything else is costed for one try only."""
    head = o.key.split('+')[0].replace('greater_', '').replace('perfect_', '')
    return head == 'chaos' and not o.p_loss and len(o.key.split('+')) == 1


UNLUCKY = 0.9          # "운 나쁘면" = the try count that 9 out of 10 players finish within


def divine_chaos():
    """Chaos per divine from the same price snapshot as the materials (None = unknown)."""
    live_prices()
    if _LIVE['divine']:
        return _LIVE['divine']
    try:
        return (datastore.load('recipes.json').get('glossary') or {}).get('divine', {}).get('price_chaos')
    except (OSError, ValueError):
        return None


def craft_vs_buy(plan: Plan, buy_div=None) -> dict:
    """제작 vs 구매 (user list 2026-12-29 #4): cost of the NEXT wanted line by crafting, average and unlucky, next to
    the asking price the player saw. Tries come only from verified odds (real weights); otherwise they stay 미확인
    and no range is made up. Only this one step is costed, never the whole craft."""
    out = {'per_try': None, 'p': None, 'avg': None, 'bad': None, 'n_avg': None, 'n_bad': None, 'rows': [],
           'note': ''}
    st, best = plan.state, plan.best
    dc = divine_chaos()
    rows = out['rows']

    def div(c):
        return f'{c / dc:.1f} div' if dc and c / dc >= 0.1 else f'{c:.3g} 카오스'

    buy = float(buy_div) if buy_div not in (None, '') else None
    if not best or plan.verdict in ('완성', '중단', '베이스 교체', '희귀 재화 필요'):
        if plan.verdict != '완성':
            rows.append(('완제품 사기', f'매물 호가 {buy:g} div (내가 본 값)' if buy is not None else
                         '"거래소에서 비슷한 매물"로 호가를 보고 매물 값 칸에 적어 두면 여기서 같이 보여요.', 'blue'))
        return out
    total, _mats, note = option_cost(best)
    fresh = prices_fresh()
    same = same_league()
    out['per_try'], out['note'], out['fresh'] = total, note, fresh
    out['comparable'] = fresh and same          # the asking price may be set against these costs
    p = best.p_progress if verified_odds(best) else None
    left = len(st.missing())
    scope = f'남은 목표 {left}개 중 다음 1줄만' if left > 1 else '마지막 목표 1줄'
    head = best.key.split('+')[0].replace('greater_', '').replace('perfect_', '')
    if p and p >= 0.995 and 'ess' in best.key:              # a real guarantee (essence), not a rounded 99.5%
        out.update(p=1.0, n_avg=1, n_bad=1)
    elif p and 0 < p < 1 and repeatable(best):           # p = 1 would be log(0)
        import math
        out.update(p=p, n_avg=1 / p, n_bad=math.ceil(math.log(1 - UNLUCKY) / math.log(1 - p)))
    elif p and p > 0:
        out['p'] = p                                         # one try is known; how many tries is not
    if total is not None and out['p'] is not None and out['n_avg'] is None:
        rows.append(('제작 비용', f'{scope}: 1번에 {p * 100:.0f}% · {div(total)}. 실패하면 '
                     + ('빈 칸이 차서' if head in ('exalt', 'augment', 'regal', 'transmute') else '아이템이 바뀌어서')
                     + ' 같은 확률로 다시 못 해요: 몇 번 걸릴지는 미확인 (재료값 ' + note + ')', 'dim'))
    elif total is not None and out['p'] == 1.0:
        out['avg'] = out['bad'] = total
        rows.append(('제작 비용', f'{scope}: 확정 1번 = {div(total)} (재료값 {note})', 'gold'))
    elif total is not None and out['n_avg']:
        out['avg'], out['bad'] = total * out['n_avg'], total * out['n_bad']
        txt = (f'{scope}: 보통 약 {out["n_avg"]:.0f}번 = {div(out["avg"])}, 운 나쁘면(10명 중 9명이 끝나는 선) '
               f'{out["n_bad"]}번 = {div(out["bad"])}')
        if best.p_loss:
            txt += f' · 매번 {best.p_loss * 100:.0f}% 확률로 있던 줄을 잃어요 (되살리는 비용은 빠짐)'
        rows.append(('제작 비용', txt + f' · 재료값 {note}, 확률은 poe2db 가중치 추정', 'gold'))
    elif total is not None and out['p'] is None:
        rows.append(('제작 비용', f'{scope}: 1번에 {div(total)} · 몇 번 해야 할지는 미확인 (붙는 확률이 공개 안 됨)', 'dim'))
    else:
        rows.append(('제작 비용', f'{scope}: 미확인 (재료 가격 또는 확률을 몰라요)', 'dim'))
    if buy is None:
        rows.append(('완제품 사기', '"거래소에서 비슷한 매물"로 호가를 보고 매물 값 칸에 적으면 여기서 나란히 비교해요.', 'blue'))
        return out
    buy_c = buy * dc if dc else None
    if out['avg'] is None or buy_c is None:
        rows.append(('완제품 사기', f'매물 호가 {buy:g} div (내가 적은 값) · 제작 쪽 횟수를 몰라서 어느 쪽이 싼지는 단정 안 해요', 'blue'))
    elif not same:      # materials priced in another league than the asking price: two economies (review 2b33660)
        rows.append(('완제품 사기', f'매물 호가 {buy:g} div ({PRICE["chosen"]}, 내가 적은 값) · 재료값은 {PRICE["league"]} '
                     '시세라서 서로 비교하지 않아요. 같은 리그 시세가 생기면 비교해요', 'dim'))
    elif not fresh:     # old / bundled / mixed prices: a guess from history, never a sure answer (review 9fc1ae9)
        side = '사는 쪽' if buy_c <= out['avg'] else ('비슷해요' if buy_c <= out['bad'] else '제작 쪽')
        rows.append(('완제품 사기', f'매물 호가 {buy:g} div (내가 적은 값) · 지금 시세가 아니라서 어느 쪽이 싼지 단정 안 해요 '
                     f'(옛 시세로는 {side}{"" if side == "비슷해요" else "이 싸 보여요"}). 시세 탭을 열어 새로 받고 매물도 다시 확인', 'warn'))
    elif buy_c <= out['avg']:
        rows.append(('완제품 사기', f'매물 호가 {buy:g} div (내가 적은 값) ≤ 제작 보통 비용: 사는 게 싸요 (같은 옵션 매물인지는 직접 확인)', 'good'))
    elif buy_c <= out['bad']:
        rows.append(('완제품 사기', f'매물 호가 {buy:g} div (내가 적은 값): 제작이 보통은 싸지만 운 나쁘면 더 비싸요', 'warn'))
    else:
        rows.append(('완제품 사기', f'매물 호가 {buy:g} div (내가 적은 값) > 운 나쁜 제작 비용: 이 줄은 제작이 싸요'
                     + (f' (남은 목표 {left - 1}개는 따로)' if left > 1 else ''), 'gold'))
    return out


def expected_tries(p: float):
    return None if p <= 0 else 1 / p
