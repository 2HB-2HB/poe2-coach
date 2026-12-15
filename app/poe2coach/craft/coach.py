"""Step-by-step crafting coach.

Given the item as copied from the game and the modifiers the player wants, it answers:
  * where the item stands now (prefix/suffix used, which wanted mods are there, which are missing),
  * what to do RIGHT NOW: which currency / essence / omen, and the odds for that one step,
  * what to do after success or failure, and when to stop (finished, impossible, too expensive).

Odds come from the official PoB2 mod table (which mods can roll, mod levels) and a seeded
simulation of each action. The game's real spawn weights are not public, so every possible
mod is treated as equally likely: the numbers are rough guides, shown as "N개 중 M개".
Rules marked unverified in data/craft_rules.json are shown as 미확인.
"""
from __future__ import annotations

import random
from dataclasses import dataclass, field
from functools import lru_cache

from .. import datastore
from ..items.model import Item
from . import moddb

SIMULATIONS = 1000
COST_RANK = ['transmute', 'augment', 'regal', 'alchemy', 'exalt', 'chaos', 'annul', 'essence', 'greater_transmute',
             'greater_augment', 'greater_regal', 'greater_exalt', 'greater_chaos', 'perfect_transmute',
             'perfect_augment', 'perfect_regal', 'perfect_exalt', 'perfect_chaos', 'perfect_essence', 'divine', 'fracture']


@lru_cache(maxsize=1)
def rules():
    return datastore.load('craft_rules.json')


@dataclass(frozen=True)
class Target:
    group: str
    side: str
    min_tier: int | None = None     # 1 = best; None = any tier
    label: str = ''

    def met_by(self, base_name, m: moddb.ModDef | None) -> bool:
        if m is None or m.group != self.group or m.side != self.side:
            return False
        if self.min_tier is None:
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

    @property
    def limits(self):
        return rules()['affix_limits'].get(self.rarity, [0, 0])

    def used(self, side):
        return sum(1 for s in self.slots if s.side == side)

    def free(self, side):
        lim = self.limits[0 if side == 'prefix' else 1]
        return max(0, lim - self.used(side))

    def met(self, slots=None):
        slots = self.slots if slots is None else slots
        return [t for t in self.targets if any(t.met_by(self.base.name, s.mod) for s in slots)]

    def missing(self):
        met = self.met()
        return [t for t in self.targets if t not in met]

    def unwanted(self):
        return [s for s in self.slots if not any(t.met_by(self.base.name, s.mod) for t in self.targets)]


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
    counts: tuple | None = None      # (wanted, possible) for "add one mod" steps
    group: str = ''                  # essence options: the target group the essence guarantees
    level: int = 0                   # essence level (higher = stronger mod, more expensive)

    @property
    def odds_text(self):
        if self.counts and self.counts[1]:
            m, n = self.counts
            return f'붙을 수 있는 옵션 {n}개 중 원하는 옵션 {m}개 (대략 {self.p_progress * 100:.0f}%)'
        return f'대략 {self.p_progress * 100:.0f}%'


@dataclass
class Plan:
    state: State
    verdict: str                     # '완성' / '진행' / '중단' / '베이스 교체' / '확인 필요'
    headline: str
    options: list
    stop_rules: list
    tips: list = field(default_factory=list)

    @property
    def best(self):
        return self.options[0] if self.options else None


# ------------------------------------------------------------------ reading the item

def analyze(item: Item, targets: list) -> State:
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
    if item.rarity not in ('Normal', 'Magic', 'Rare'):
        problems.append('일반·마법·희귀 장비만 제작 안내를 해요.')
    if item.item_level is None:
        problems.append('아이템 레벨이 복사본에 없어요. 아이템 전체를 복사하세요.')
    if item.unknown_lines:
        problems.append('번역하지 못한 옵션이 있어요: ' + ' / '.join(item.unknown_lines[:2]))
    slots = []
    inferred = not item.advanced
    if b:
        seen_hybrid = set()
        for m in item.explicit:
            mdef, exact = moddb.match_line(b.name, m.text, m.affix, m.affix_name)
            if m.affix is None and item.advanced and m.affix_name and (m.affix_name, m.tier) in seen_hybrid:
                continue        # second line of a hybrid modifier
            if m.affix_name:
                seen_hybrid.add((m.affix_name, m.tier))
            side = m.affix or (mdef.side if mdef else None)
            if side is None:
                problems.append(f'옵션의 접두/접미를 알 수 없어요: {m.text}')
            slots.append(Slot(side, mdef, m.text, m.kind == 'fractured'))
    state = State(item, b, item.rarity, item.item_level or 0, slots, list(targets), inferred, problems)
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
    for m, w in moddb.weighted_pool(b.name):
        if m.level > state.ilvl or m.level < min_level or m.group in taken:
            continue
        if side and m.side != side:
            continue
        if free[m.side] <= 0:
            continue
        out.append((m, w))
    return out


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


def _counts(state, rarity, side, min_level):
    original = state.rarity
    state.rarity = rarity or original
    try:
        pool = _pool(state, state.slots, side, min_level)
    finally:
        state.rarity = original
    missing = state.missing()
    wanted = sum(1 for m, _ in pool if any(t.met_by(state.base.name, m) for t in missing))
    return wanted, len(pool)


# ------------------------------------------------------------------ planning

def _cur(key):
    c = rules()['currencies'][key]
    return c


def _omen(key):
    return rules()['omens'][key]


def plan(state: State) -> Plan:
    stop_rules = [
        '원하는 옵션이 다 붙으면 바로 멈추세요. 더 바르면 오히려 잃을 수 있어요.',
        '타락(바알 오브)은 되돌릴 수 없어요. 완성품에만, 잃어도 괜찮을 때만.',
        '오브를 쓴 뒤에는 결과를 다시 복사해서(Ctrl+C) 이 화면에 붙여 넣으세요.',
    ]
    if state.problems and (state.base is None or state.item.corrupted or state.rarity not in ('Normal', 'Magic', 'Rare')
                           or 'Mirrored' in state.item.flags or 'Unidentified' in state.item.flags):
        return Plan(state, '중단', state.problems[0], [], stop_rules)
    if not state.targets:
        return Plan(state, '확인 필요', '먼저 원하는 옵션(목표)을 골라 주세요. 목표가 없으면 다음 오브를 추천할 수 없어요.',
                    [], stop_rules)
    base_name = state.base.name
    # impossible targets
    impossible = []
    for t in state.targets:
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
        return Plan(state, '완성', '원하는 옵션이 모두 붙었어요! 여기서 멈추고 사용하거나 파세요. '
                                   '수치를 더 올리고 싶으면 신성한 오브(수치 재굴림)만 고려하세요.', [], stop_rules)
    # sides that still have to receive a target
    need_side = {t.side for t in missing}
    blocked = [sd for sd in need_side if state.rarity == 'Rare' and state.free(sd) == 0]
    options = []

    def add_option(key, title, how, apply, uses, verified, on_success, on_fail, note='', rarity=None, clear=False,
                   side=None, min_level=0, single_add=False):
        p, l, c = _simulate(state, apply, rarity, clear=clear)
        if p <= 0 and c <= 0:
            return
        counts = None
        if single_add:
            counts = _counts(state, rarity, side, min_level)
        options.append(Option(key, title, how, p, l, c, verified, on_success, on_fail, uses, note=note, counts=counts))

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
                o = _omen('sinistral_coronation' if side == 'prefix' else 'dextral_coronation')
                add_option(key + '+coronation', f'{o["ko"]} 켜고 {c["ko"]} 사용',
                           f'징조를 먼저 켜면 제왕의 오브가 {"접두" if side == "prefix" else "접미"}에만 옵션을 붙여요.',
                           lambda s, g, c=c, side=side: _add(state, s, g, 1, side, c.get('min_mod_level', 0)),
                           [o['ko'], c['ko']], c['verified'] and o['verified'], '원하는 쪽에 붙었어요. 남은 칸은 엑잘티드로.',
                           '같은 쪽에 다른 옵션이 붙었어요.', rarity='Rare', side=side,
                           min_level=c.get('min_mod_level', 0), single_add=True)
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
            # omen-restricted versions when only one side is wanted and it has room
            if len(need_side) == 1:
                side = next(iter(need_side))
                okey = 'sinistral_exaltation' if side == 'prefix' else 'dextral_exaltation'
                o = _omen(okey)
                if state.free(side) > 0:
                    add_option(key + '+' + okey, f'{o["ko"]} 켜고 {c["ko"]} 사용',
                               f'징조를 먼저 활성화하면 {"접두" if side == "prefix" else "접미"}에만 옵션이 붙어요.',
                               lambda s, g, c=c, side=side: _add(state, s, g, 1, side, c.get('min_mod_level', 0)),
                               [o['ko'], c['ko']], c['verified'] and o['verified'],
                               '원하는 쪽에 원하는 옵션이 붙었어요.',
                               '같은 쪽에 다른 옵션이 붙었어요. 칸이 남았으면 다시.', side=side,
                               min_level=c.get('min_mod_level', 0), single_add=True)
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
                add_option('chaos+' + okey, f'{o["ko"]} 켜고 {c["ko"]} 사용',
                           f'{"접두" if side == "prefix" else "접미"} 옵션만 지우고 새 옵션을 붙여요.',
                           lambda s, g, side=side: _remove(s, g, side) and _add(state, s, g, 1),
                           [o['ko'], c['ko']], o['verified'], '지울 쪽만 골라 굴렸어요.', '원하는 옵션이 지워질 수 있어요.')
            w = _omen('whittling')
            add_option('chaos+whittling', f'{w["ko"]} 켜고 {c["ko"]} 사용',
                       '옵션 레벨이 가장 낮은 옵션(대개 제일 약한 옵션)을 지우고 새 옵션을 붙여요.',
                       lambda s, g: _remove(s, g, None, True) and _add(state, s, g, 1),
                       [w['ko'], c['ko']], w['verified'], '약한 옵션이 바뀌었어요.', '가장 낮은 레벨 옵션이 목표였다면 잃어요.')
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
                               note='성공 확률 = 쓸모없는 옵션을 지울 확률', clear=True)
                    so = _omen('sinistral_exaltation' if side == 'prefix' else 'dextral_exaltation')
                    ex = _cur('exalt')
                    add_option('annul+exalt:' + side, f'2단계: {o["ko"]}+{a["ko"]} → {so["ko"]}+{ex["ko"]}',
                               '같은 쪽에서 쓸모없는 옵션을 지우고, 그 칸에 다시 옵션을 붙이는 2단계 계획이에요.',
                               lambda s, g, side=side: _remove(s, g, side) and _add(state, s, g, 1, side),
                               [o['ko'], a['ko'], so['ko'], ex['ko']], o['verified'] and so['verified'],
                               '원하는 옵션이 붙었어요.', '1단계에서 원하는 옵션이 지워졌는지 먼저 확인하세요.',
                               note='두 번의 행동을 합친 확률')
    # essences
    if state.base:
        er = rules()['essence_rules']
        for e, m in moddb.essences_for(state.base):
            hit = [t for t in missing if t.met_by(base_name, m)]
            if not hit:
                continue
            perfect = e['name'].startswith('Perfect')
            rule = er['perfect' if perfect else 'normal']
            if r not in rule['from']:
                continue
            ko_name = datastore.ko_name(e['name'])
            if perfect:
                def apply(slots, g, m=m, side=None):
                    if not _remove(slots, g, side):
                        return False
                    if any(s.mod and s.mod.group == m.group for s in slots):
                        return False
                    if sum(1 for s in slots if s.side == m.side) >= state.limits[0 if m.side == 'prefix' else 1]:
                        return False
                    slots.append(Slot(m.side, m, m.text))
                    return True
            else:
                def apply(slots, g, m=m):
                    if any(s.mod and s.mod.group == m.group for s in slots):
                        return False
                    slots.append(Slot(m.side, m, m.text))
                    return True
            n_before = len(options)
            add_option('essence:' + e['id'], f'{ko_name} 사용', rule['text'] + f' (확정 옵션: {moddb.ko_mod_text(m)})',
                       apply, [ko_name], rule['verified'], '원하는 옵션이 확정으로 붙었어요.',
                       '희귀가 되면서 다른 옵션은 그대로예요. 남은 칸을 확인하세요.' if not perfect else
                       '지워진 옵션이 원하는 옵션이었는지 확인하세요.',
                       note=f'에센스 레벨 {e.get("level") or "?"}', rarity='Rare' if not perfect else None)
            for o in options[n_before:]:
                o.group, o.level = f'{"P" if perfect else "N"}:{hit[0].group}', int(e.get('level') or 0)
            if perfect:
                for side in {x.side for x in state.unwanted() if not x.fractured and x.side}:
                    o = _omen('sinistral_crystallisation' if side == 'prefix' else 'dextral_crystallisation')
                    add_option('perfect_essence+cryst:' + e['id'] + side, f'{o["ko"]} 켜고 {ko_name} 사용',
                               f'{"접두" if side == "prefix" else "접미"} 옵션 하나만 지우고 에센스 옵션을 확정으로 붙여요. '
                               f'(확정 옵션: {moddb.ko_mod_text(m)})',
                               lambda s, g, apply=apply, side=side: apply(s, g, side=side),
                               [o['ko'], ko_name], o['verified'], '원하는 옵션이 확정으로 붙었어요.',
                               '지워진 옵션이 목표였는지 확인하세요.', note='제작 옵션 1개 제한에 걸리는지 확인')
    if not options:
        return Plan(state, '중단', '지금 상태에서 원하는 옵션을 붙일 방법이 보이지 않아요. '
                                   '칸이 꽉 찼는지, 목표 등급이 너무 높은지 확인하고 새 베이스나 완성품 구매를 고려하세요.',
                    [], stop_rules)
    for o in options:
        rank = COST_RANK.index(o.key.split('+')[0]) if o.key.split('+')[0] in COST_RANK else (
            COST_RANK.index('essence') if o.key.startswith('essence') else len(COST_RANK))
        progress = o.p_progress * (0.4 if '지울 확률' in o.note else 1.0)   # clearing a slot is only half the job
        o.score = progress + 2 * o.p_complete - 1.5 * o.p_loss - 0.004 * rank - (0.02 if not o.verified else 0)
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
    verdict = '진행'
    what = '쓸모없는 옵션을 지울' if '지울 확률' in best.note else '목표 옵션이 붙을'
    head = f'지금 할 일: {best.title}. 이번 한 번으로 {what} 가능성 {best.odds_text}'
    if '지울 확률' in best.note:
        head += ' (빈 칸이 생기면 다음은 엑잘티드)'
    if best.p_loss > 0:
        head += f', 이미 있는 목표 옵션을 잃을 위험 약 {best.p_loss * 100:.0f}%'
    head += '.'
    if best.p_progress < 0.03 and best.p_complete < 0.03:
        verdict = '구매 검토'
        head = ('남은 목표가 붙을 확률이 한 번에 3% 미만이에요. 완성품 시세를 먼저 보고, '
                '계속한다면 ' + best.title + '부터.')
    if blocked and not any(o.key.startswith(('chaos', 'annul', 'essence')) for o in options[:1]):
        head += ' (원하는 쪽 칸이 꽉 찼어요)'
    return Plan(state, verdict, head, options, stop_rules, list(rules().get('tips', [])))


def expected_tries(p: float):
    return None if p <= 0 else 1 / p
