"""Crafting simulator: start from a chosen base and item level (no game item needed) and use currency on a
virtual item. Mods roll from the same pool and weights the coach uses (poe2db spawn weights where known,
"추정" otherwise), so results are practice, not a promise.

Rules modelled (POE2 1.0): Transmutation normal->magic +1 mod, Augmentation magic +1 (max 1 prefix + 1 suffix),
Regal magic->rare +1, Alchemy normal->rare with 4 mods, Exalted rare +1 (max 3 prefixes + 3 suffixes),
Chaos rare: remove one random mod then add one, Annulment: remove one random mod, Essence: normal/magic ->
rare (magic keeps its mods) with the essence's mod. Omens, desecration (lord omens too) and fracturing and forgemark (marks the unwanted lines) are simulated.
Nothing here reads the game.
"""
from __future__ import annotations

import random
import re
from dataclasses import dataclass, field, replace

from . import moddb
from .. import datastore

CURRENCY_EN = {'transmute': 'Orb of Transmutation', 'augment': 'Orb of Augmentation', 'regal': 'Regal Orb',
               'alchemy': 'Orb of Alchemy', 'exalt': 'Exalted Orb', 'chaos': 'Chaos Orb', 'annul': 'Orb of Annulment',
               'fracture': 'Fracturing Orb'}
ORDER = ('transmute', 'augment', 'regal', 'alchemy', 'exalt', 'chaos', 'annul')
EXTRA = ('fracture',)        # rarer tools with their own button


TIERS = ('greater_', 'perfect_')


def tiered(what: str):
    """'perfect_transmute' -> ('transmute', 70): Greater/Perfect orbs = the base orb with a minimum mod level
    (craft_rules.json min_mod_level). Plain orbs -> (what, 0)."""
    for t in TIERS:
        if what.startswith(t):
            c = (datastore.load('craft_rules.json').get('currencies') or {}).get(what) or {}
            return what[len(t):], int(c.get('min_mod_level') or 0)
    return what, 0


def family(what: str) -> str:
    """The currency an omen is written for: 'perfect_chaos' -> 'chaos', 'bone_ancient' -> 'bone'."""
    return 'bone' if what.startswith('bone') else tiered(what)[0]


def tiered_keys():
    cur = datastore.load('craft_rules.json').get('currencies') or {}
    return [k for k in cur if k.startswith(TIERS) and tiered(k)[0] in ORDER]


BONE_KO = {'gnawed': '갉힌', 'preserved': '보존된', 'ancient': '고대'}


def forgemark_parts(what: str):
    """'forgemark_2:3' -> (grade index 2, 3 marks). Not a forgemark -> None."""
    if not what.startswith('forgemark_'):
        return None
    g, _, n = what[len('forgemark_'):].partition(':')
    return int(g or 0), int(n or 1)


def currency_ko(what: str) -> str:
    fp = forgemark_parts(what)
    if fp:
        g = (datastore.load('craft_rules.json').get('forgemark') or {}).get('grades') or []
        ko = g[fp[0]]['ko'] if fp[0] < len(g) else ''
        return f'{ko} 제련의 징표 × {fp[1]} + 재련'
    if what.startswith('bone'):
        return BONE_KO.get(what.split('_', 1)[-1], '') + ' 뼈 (훼손)'
    if what.startswith(TIERS):
        c = (datastore.load('craft_rules.json').get('currencies') or {}).get(what) or {}
        if c.get('ko'):
            return c['ko']
    en = CURRENCY_EN.get(what)
    return (datastore.ko_name(en) or en) if en else what


def essence_ko(e: dict) -> str:
    return e.get('ko') or datastore.ko_name(e.get('name', '')) or e.get('name', '에센스')


# poe2db 2026-12-28: these "remove a random modifier and augment a Rare item with a new guaranteed modifier",
# exactly like perfect essences (Breach adds a fractured crafted mod; treated the same here)
RARE_REPLACE_ESSENCES = {'Essence of the Abyss', 'Essence of the Breach', 'Essence of Delirium', 'Essence of Horror',
                         'Essence of Hysteria', 'Essence of Insanity'}


def is_perfect(e: dict) -> bool:
    """True = used on a Rare item, removes a random mod and adds its own (perfect, special and alloys)."""
    if e.get('alloy'):
        return True                                 # alloys act like perfect essences
    return e.get('name', '').startswith('Perfect') or e.get('name', '') in RARE_REPLACE_ESSENCES


CLASS_NAME = {'Bow': 'Bows', 'Crossbow': 'Crossbows', 'Wand': 'Wands', 'Staff': 'Staves', 'Sceptre': 'Sceptres',
              'One Hand Mace': 'One Hand Maces', 'Two Hand Mace': 'Two Hand Maces', 'Spear': 'Spears',
              'Flail': 'Flails', 'Dagger': 'Daggers', 'Claw': 'Claws', 'One Hand Sword': 'One Hand Swords',
              'Two Hand Sword': 'Two Hand Swords', 'One Hand Axe': 'One Hand Axes', 'Two Hand Axe': 'Two Hand Axes',
              'Talisman': 'Talismans', 'Body Armour': 'Body Armours', 'Helmet': 'Helmets', 'Gloves': 'Gloves',
              'Boots': 'Boots', 'Shield': 'Shields', 'Focus': 'Foci', 'Amulet': 'Amulets', 'Ring': 'Rings',
              'Belt': 'Belts', 'Quiver': 'Quivers', 'Trap': 'Traps'}
LIMIT = {'Magic': 1, 'Rare': 3}


class SimError(ValueError):
    """The currency can't be used on the item as it is (message is Korean, shown to the player)."""


@dataclass
class Rolled:
    mod: moddb.ModDef
    lines: list               # rolled English lines
    desecrated: bool = False  # came from an abyssal bone (shown revealed: the practice picks at once)
    fractured: bool = False   # Fracturing Orb: stays, never removed by chaos / annul / essence
    crafted: bool = False     # essence / alloy / Breach line (an item holds 1, 2 with Astrid's Creativity)

    @property
    def side(self):
        return self.mod.side


@dataclass
class SimItem:
    base: str
    ilvl: int
    rarity: str = 'Normal'
    mods: list = field(default_factory=list)       # [Rolled]
    log: list = field(default_factory=list)        # Korean, newest last
    used: dict = field(default_factory=dict)       # currency key -> count
    crafted_cap: int = 1                           # 2 with an Astrid's Creativity rune socketed

    def count(self, side):
        return sum(1 for r in self.mods if r.side == side)

    def free(self, side):
        return LIMIT.get(self.rarity, 0) - self.count(side)


def bases_for_sim() -> list:
    """Base names that have a mod pool (gear and weapons), best (highest level) first within each type."""
    out = [b for b in moddb._data()['bases'].values() if b.type in CLASS_NAME]
    out.sort(key=lambda b: (b.type, -b.level, b.name))
    return [b.name for b in out]


def _roll_line(line: str, rng) -> str:
    def pick(m):
        lo, hi = float(m.group(1)), float(m.group(2))
        if '.' in m.group(1) or '.' in m.group(2):
            return f'{rng.uniform(lo, hi):.1f}'.rstrip('0').rstrip('.')
        return str(rng.randint(int(min(lo, hi)), int(max(lo, hi))))
    return re.sub(r'\((-?[\d.]+)-(-?[\d.]+)\)', pick, line)


def candidates(item: SimItem, side: str | None = None, forced_group=None, min_level=0):
    """[(ModDef, weight)] that could be added now: level <= item level, a group not on the item yet, room."""
    groups = {r.mod.group for r in item.mods}
    sides = [s for s in ('prefix', 'suffix') if item.free(s) > 0 and (side is None or s == side)]
    out = []
    for m, w in moddb.weighted_pool(item.base):
        if m.level > item.ilvl or m.group in groups or m.side not in sides:
            continue
        out.append((m, w))
    return moddb.floor_keep(out, min_level)


def _add(item: SimItem, rng, side=None, min_level=0) -> Rolled:
    cands = candidates(item, side, min_level=min_level)
    if not cands:
        raise SimError('붙일 수 있는 옵션이 없어요 (칸이 꽉 찼거나 후보가 없음).')
    total = sum(w for _m, w in cands)
    x = rng.uniform(0, total)
    for m, w in cands:
        x -= w
        if x <= 0:
            break
    r = Rolled(m, [_roll_line(line, rng) for line in m.lines])
    item.mods.append(r)
    return r


def _remove(item: SimItem, rng, side=None, lowest=False) -> Rolled:
    pool = [r for r in item.mods if (side is None or r.side == side) and not r.fractured]
    if not pool:
        raise SimError('지울 옵션이 없어요' + (' (징조가 고른 쪽이 비었어요).' if side else '.'))
    if lowest:
        low = min(r.mod.level for r in pool)
        pool = [r for r in pool if r.mod.level == low]
    r = rng.choice(pool)
    item.mods.remove(r)
    return r


# Omens the simulator understands: key -> (currency it changes, effect)
OMENS = {'sinistral_exaltation': ('exalt', 'add_prefix'), 'dextral_exaltation': ('exalt', 'add_suffix'),
         'greater_exaltation': ('exalt', 'add_two'),
         'sinistral_annulment': ('annul', 'remove_prefix'), 'dextral_annulment': ('annul', 'remove_suffix'),
         'sinistral_erasure': ('chaos', 'remove_prefix'), 'dextral_erasure': ('chaos', 'remove_suffix'),
         'whittling': ('chaos', 'remove_lowest'),
         'sinistral_crystallisation': ('essence', 'remove_prefix'), 'dextral_crystallisation': ('essence', 'remove_suffix'),
         'sinistral_necromancy': ('bone', 'add_prefix'), 'dextral_necromancy': ('bone', 'add_suffix'),
         # lord omens: the Well of Souls offers only that lord's mods (craft_rules liege / blackblooded / sovereign)
         'liege': ('bone', 'lord:Amanamu'), 'blackblooded': ('bone', 'lord:Kurgal'), 'sovereign': ('bone', 'lord:Ulaman')}
BONES = {'gnawed': 0, 'preserved': 0, 'ancient': 40}      # bone grade -> minimum mod level (craft_rules bones)


def desecrate(item: SimItem, rng, grade='preserved', side=None, want=(), lord=None) -> Rolled:
    """Abyssal bone + Well of Souls in one go: 3 candidates (the base's normal mods by weight + lord-only mods at
    the average weight; how often each shows up is not public), the practice picks a wanted one if offered,
    else the highest level. A full side loses a random mod first. One desecrated mod per item."""
    if item.rarity != 'Rare':
        raise SimError('훼손은 희귀 아이템에 써요.')
    if any(r.desecrated for r in item.mods):
        raise SimError('훼손된 옵션은 아이템당 1개예요.')
    ml = BONES.get(grade, 0)
    if grade == 'gnawed' and item.ilvl > 64:
        raise SimError('갉힌 뼈는 아이템 레벨 64 이하에만 써요.')
    if ml and item.ilvl < ml:
        raise SimError(f'고대 뼈는 아이템 레벨 {ml} 이상에만 써요 (지금 {item.ilvl}).')
    if lord:
        from . import coach
        if not coach.lord_omen_fits(moddb.base(item.base).type):
            raise SimError('군주 징조는 무기·장신구 훼손에만 써요.')
    if lord and side is None:              # a lord omen: only sides where that lord has a mod for this item
        sides = {m.side for m in moddb.desecrated_pool(item.base) if m.affix == lord and m.level <= item.ilvl}
        if not sides:
            raise SimError(f'이 아이템에는 {moddb.LORD_KO.get(lord, lord)} 전용 속성이 없어요.')
        open_sides = [s for s in sorted(sides) if item.free(s) > 0]
        side = rng.choice(open_sides) if open_sides else rng.choice(sorted(sides))
    if side is None:
        open_sides = [s for s in ('prefix', 'suffix') if item.free(s) > 0]
        side = rng.choice(open_sides) if open_sides else None
    gone = None
    if side is None:
        gone = _remove(item, rng)
        side = gone.side
    elif item.free(side) <= 0:
        gone = _remove(item, rng, side)
    normal = candidates(item, side, min_level=ml)
    avg = (sum(w for _m, w in normal) / len(normal)) if normal else 1
    groups = {r.mod.group for r in item.mods}
    lords = [(m, avg) for m in moddb.desecrated_pool(item.base)
             if m.side == side and m.level <= item.ilvl and m.group not in groups]
    pool = list(normal) + lords
    picks = []
    if lord:
        # poe2db 1.0: the lord omen "will guarantee a random <lord> modifier": one candidate of that lord is sure;
        # the other candidates come as usual (which ones, and how often, is unconfirmed)
        own = [m for m, _w in lords if m.affix == lord]
        if not own:
            raise SimError(f'이 칸에는 {moddb.LORD_KO.get(lord, lord)} 전용 속성이 없어요.')
        first = rng.choice(own)
        picks.append(first)
        pool = [(m, w) for m, w in pool if m is not first]
    if not pool and not picks:
        raise SimError('훼손으로 붙을 옵션 후보가 없어요.')
    for _ in range(min(3 - len(picks), len(pool))):
        total = sum(w for _m, w in pool)
        x = rng.uniform(0, total)
        for i, (m, w) in enumerate(pool):
            x -= w
            if x <= 0:
                break
        picks.append(pool.pop(i)[0])
    wanted = [m for m in picks if (m.group, m.side) in set(want)]
    m = wanted[0] if wanted else max(picks, key=lambda m: m.level)
    r = Rolled(m, [_roll_line(line, rng) for line in m.lines], True)
    item.mods.append(r)
    return r, gone, picks



def from_copy(text: str) -> SimItem:
    """A practice copy of a real game item (advanced copy text): same base, item level, rarity and lines, so the
    simulator and the coach start from exactly what the game shows. Lines the data can't name are refused (no
    guessing), as are unrevealed desecrated lines (reveal first)."""
    from ..items import reader
    from . import coach
    try:
        it = reader.read(text)
    except Exception as exc:                        # noqa: BLE001
        raise SimError(f'아이템을 읽지 못했어요: {exc}') from exc
    if not it.base or not moddb.base(it.base):
        raise SimError(f'베이스 "{it.base or "?"}"는 제작 데이터에 없어요.')
    if it.rarity not in ('Normal', 'Magic', 'Rare'):
        raise SimError('일반·마법·희귀 아이템만 연습으로 옮길 수 있어요.')
    if it.item_level is None:
        raise SimError('아이템 레벨이 복사본에 없어요. 아이템 전체를 복사하세요.')
    if moddb.base(it.base).type not in CLASS_NAME:
        raise SimError('이 종류(주얼 등)는 시뮬레이터가 아직 지원하지 않아요. 칸 수·옵션 규칙이 달라서 옮기지 않았어요.')
    st = coach.analyze(it, [])
    if st.problems:          # corrupted / mirrored / unmodifiable / sanctified / unidentified / untranslated lines
        raise SimError('게임 아이템과 같은 상태로 옮길 수 없어서 연습으로 옮기지 않았어요: ' + st.problems[0])
    bad = [s.text for s in st.slots if s.mod is None or s.unrevealed]
    if bad:
        raise SimError('데이터에서 못 찾은 줄이 있어서 연습으로 옮기지 않았어요: ' + ' / '.join(bad[:2]))
    out = SimItem(moddb.base(it.base).name, int(it.item_level), it.rarity)
    for s in st.slots:
        out.mods.append(Rolled(s.mod, [s.text] if len(s.mod.lines) == 1 else list(s.mod.lines), s.desecrated, s.fractured,
                               s.crafted))
    out.crafted_cap = st.crafted_cap
    out.log.append('게임 아이템 복사본에서 시작 (실제 재화는 안 써요)')
    return out


def omens_for(what: str) -> list:
    return [k for k, (cur, _e) in OMENS.items() if cur == what]


def use(item: SimItem, what: str, rng=None, essence=None, omens=(), want=()) -> str:
    """Use one currency on the item (with omens switched on). Returns a Korean log line; raises SimError when it
    can't be used. Omens are spent only when the currency they change is used."""
    rng = rng or random.Random()
    item_before = (item.rarity, list(item.mods))
    try:
        line = _use(item, what, rng, essence, omens, want)
    except SimError:
        item.rarity, item.mods = item_before
        raise
    for o in omens:
        if OMENS.get(o, ('',))[0] == family(what):
            item.used['omen:' + o] = item.used.get('omen:' + o, 0) + 1
    return line


def _use(item, what, rng, essence, omens, want=()):
    ko = currency_ko(what)
    full = what
    what, ml = tiered(what)                       # greater/perfect = same orb, higher minimum mod level
    if ml and item.ilvl < ml:
        raise SimError(f'{ko}는 아이템 레벨 {ml} 이상에만 써요 (지금 {item.ilvl}).')
    eff = {OMENS[o][1] for o in omens if o in OMENS and OMENS[o][0] == family(full)}
    rm_side = 'prefix' if 'remove_prefix' in eff else 'suffix' if 'remove_suffix' in eff else None
    add_side = 'prefix' if 'add_prefix' in eff else 'suffix' if 'add_suffix' in eff else None
    if eff:
        ko += ' (+징조)'
    if what == 'transmute':
        if item.rarity != 'Normal':
            raise SimError('변화의 오브는 일반(흰) 아이템에만 써요.')
        item.rarity = 'Magic'
        got = [_add(item, rng, min_level=ml)]
    elif what == 'augment':
        if item.rarity != 'Magic' or len(item.mods) >= 2:
            raise SimError('확장의 오브는 옵션이 1개인 마법 아이템에만 써요.')
        got = [_add(item, rng, min_level=ml)]
    elif what == 'regal':
        if item.rarity != 'Magic':
            raise SimError('제왕의 오브는 마법(파랑) 아이템에만 써요.')
        item.rarity = 'Rare'
        got = [_add(item, rng, min_level=ml)]
    elif what == 'alchemy':
        # poe2db: Normal or Magic -> Rare with 4 random mods, "Current modifiers are not retained"
        if item.rarity not in ('Normal', 'Magic'):
            raise SimError('연금술의 오브는 일반(흰)·마법(파랑) 아이템에만 써요.')
        had = len(item.mods)
        item.mods = []
        item.rarity = 'Rare'
        got = [_add(item, rng, min_level=ml) for _ in range(4)]
        if had:
            ko += f' (있던 옵션 {had}개 사라짐)'
    elif what == 'exalt':
        if item.rarity != 'Rare' or len(item.mods) >= 6:
            raise SimError('엑잘티드 오브는 빈 칸이 있는 희귀(노랑) 아이템에만 써요.')
        if add_side and item.free(add_side) <= 0:
            raise SimError('징조가 고른 쪽에 빈 칸이 없어요.')
        got = [_add(item, rng, add_side, min_level=ml)]
        if 'add_two' in eff and len(item.mods) < 6:
            got.append(_add(item, rng, add_side, min_level=ml))
    elif what == 'chaos':
        if item.rarity != 'Rare' or not item.mods:
            raise SimError('카오스 오브는 희귀 아이템에 써요.')
        gone = _remove(item, rng, rm_side, lowest='remove_lowest' in eff)
        got = [_add(item, rng, min_level=ml)]
        item.used[full] = item.used.get(full, 0) + 1
        line = f'{ko}: {_ko(gone)} 빠지고 → {_ko(got[0])}'
        item.log.append(line)
        return line
    elif what == 'annul':
        if item.rarity not in ('Magic', 'Rare') or not item.mods:
            raise SimError('소멸의 오브는 옵션이 있는 마법·희귀 아이템에 써요.')
        gone = _remove(item, rng, rm_side)
        item.used[full] = item.used.get(full, 0) + 1
        line = f'{ko}: {_ko(gone)} 빠짐'
        item.log.append(line)
        return line
    elif what == 'essence':
        if essence is None:
            raise SimError('에센스를 골라 주세요.')
        e, m = essence
        ko = essence_ko(e)
        crafted_now = sum(1 for r in item.mods if r.crafted)
        if crafted_now >= item.crafted_cap:
            # 0.5.0 notes / poe2db: an item holds one crafted modifier (Astrid's Creativity +1); essence and alloy
            # lines are crafted (normal/greater essence = guides, not seen marked in game yet)
            raise SimError(f'제작 옵션이 이미 {crafted_now}개 있어요. 에센스·합금 옵션도 제작 옵션이라 더 못 붙여요 '
                           f'(아이템당 {item.crafted_cap}개, 아스트리드의 창의성 룬이 있으면 2개).')
        if is_perfect(e):
            # Perfect essence: rare only, one random mod is removed and the essence mod added.
            if item.rarity != 'Rare' or not item.mods:
                raise SimError('완벽한 에센스는 옵션이 있는 희귀 아이템에 써요 (옵션 하나를 지우고 확정 옵션을 붙여요).')
            if any(r.mod.group == m.group for r in item.mods):
                raise SimError('같은 종류 옵션이 이미 있어요.')
            trial = list(item.mods)
            if rm_side is None and item.count(m.side) >= LIMIT['Rare']:
                rm_side = m.side      # its side is full: the line removed comes from that side (guides, 3 sources)
            pick = [r for r in trial if (rm_side is None or r.side == rm_side) and not r.fractured]
            if not pick:
                raise SimError('징조가 고른 쪽에 지울 옵션이 없어요.' if any(o in OMENS for o in omens) and eff
                               else '그 옵션 쪽이 꽉 찼는데 지울 수 있는 줄이 없어요 (분열된 줄은 안 지워져요).')
            gone = rng.choice(pick)
            trial.remove(gone)
            if sum(1 for r in trial if r.side == m.side) >= LIMIT['Rare']:
                raise SimError('지워진 뒤에도 그 옵션이 들어갈 칸이 없어요. 반대쪽 옵션이 지워졌어요 (아이템은 그대로).')
            item.mods = trial
            # Essence of the Breach: "a new guaranteed Fractured Crafted modifier" (poe2db) - it stays
            r = Rolled(m, [_roll_line(line, rng) for line in m.lines], fractured=e.get('name') == 'Essence of the Breach',
                       crafted=True)
            item.mods.append(r)
            item.used['essence'] = item.used.get('essence', 0) + 1
            line = f'{ko}: {_ko(gone)} 빠지고 → {_ko(r)}'
            item.log.append(line)
            return line
        if item.rarity != 'Magic':
            raise SimError('에센스는 마법 아이템에 써요 (희귀로 바뀌면서 그 옵션이 붙어요).')
        if any(r.mod.group == m.group for r in item.mods):
            raise SimError('같은 종류 옵션이 이미 있어요.')
        if sum(1 for r in item.mods if r.side == m.side) >= LIMIT['Rare']:
            raise SimError('그 옵션이 들어갈 칸이 없어요.')
        item.rarity = 'Rare'
        r = Rolled(m, [_roll_line(line, rng) for line in m.lines], crafted=True)
        item.mods.append(r)
        got = [r]
    elif what.startswith('forgemark_'):
        # poe2db Forgemarks: mark the lines you choose, reforge once -> each becomes a random fractured mod from
        # the item's normal pool (greater = min level 35, perfect = 50); not on an item that has a fractured mod.
        # The practice marks the unwanted lines (lowest level first). Same side as the marked line = assumption.
        gi, n = forgemark_parts(what)
        grades = (datastore.load('craft_rules.json').get('forgemark') or {}).get('grades') or []
        fml = int((grades[gi] if gi < len(grades) else {}).get('min_mod_level') or 0)
        gmax = int((grades[gi] if gi < len(grades) else {}).get('max_ilvl') or 0)
        if gmax and item.ilvl > gmax:
            raise SimError(f'기본 제련의 징표는 아이템 레벨 {gmax} 이하에만 써요.')
        if fml and item.ilvl < fml:
            raise SimError(f'이 징표는 아이템 레벨 {fml} 이상에만 써요 (지금 {item.ilvl}).')
        if item.rarity != 'Rare':
            raise SimError('제련의 징표는 희귀 아이템에 써요.')
        if any(r.fractured for r in item.mods):
            raise SimError('분열된 옵션이 있는 아이템에는 제련의 징표를 못 찍어요.')
        wanted = set(want)
        bad = sorted([r for r in item.mods if (r.mod.group, r.side) not in wanted and not r.desecrated],
                     key=lambda r: r.mod.level)[:n]
        if not bad:
            raise SimError('징표를 찍을 쓸모없는 옵션이 없어요.')
        item.mods = [r for r in item.mods if not any(r is b for b in bad)]
        got = []
        for b in bad:
            r = _add(item, rng, b.side, min_level=fml)
            item.mods[-1] = r = replace(r, fractured=True)
            got.append(r)
        item.used[full] = item.used.get(full, 0) + 1
        line = (f'{ko}: ' + ', '.join(_ko(b) for b in bad) + ' 지워지고 → ' + ', '.join(_ko(r) for r in got)
                + ' (분열, 다시 못 바꿔요)')
        item.log.append(line)
        return line
    elif what == 'fracture':
        # 1.0: rare with 4+ mods, one random non-desecrated mod becomes fractured (craft_rules fracture)
        if item.rarity != 'Rare' or sum(1 for r in item.mods if not r.desecrated) < 4:
            # 1.0: 4+ mods that can fracture; a desecrated mod neither fractures nor counts (poe2db Fracturing Orb)
            raise SimError('분열의 오브는 분열 가능한 옵션(훼손 제외)이 4개 이상인 희귀 아이템에 써요.')
        if any(r.fractured for r in item.mods):
            raise SimError('이미 분열된 옵션이 있어요.')
        pool = [r for r in item.mods if not r.desecrated]
        if not pool:
            raise SimError('분열시킬 수 있는 옵션이 없어요 (훼손된 속성은 분열 안 돼요).')
        old = rng.choice(pool)
        r = replace(old, fractured=True)          # a new object: undo / rollback keep the old one
        item.mods = [r if x is old else x for x in item.mods]
        item.used[full] = item.used.get(full, 0) + 1
        line = f'{ko}: {_ko(r)} 분열됨 (이제 안 지워져요)'
        item.log.append(line)
        return line
    elif what.startswith('bone'):
        grade = what.split('_', 1)[1] if '_' in what else 'preserved'
        lord = next((e[5:] for e in eff if e.startswith('lord:')), None)
        r, gone, picks = desecrate(item, rng, grade, add_side, want, lord=lord)
        item.used[full] = item.used.get(full, 0) + 1
        line = (f'{ko}: ' + (f'{_ko(gone)} 빠지고 → ' if gone else '') + f'훼손 {_ko(r)} (후보 '
                + ', '.join(moddb.ko_mod_text(m) for m in picks) + ' 중)')
        item.log.append(line)
        return line
    else:
        raise SimError(f'모르는 화폐: {what}')
    item.used[full] = item.used.get(full, 0) + 1
    line = f'{ko}: ' + ', '.join(_ko(r) for r in got)
    item.log.append(line)
    return line


def _ko(r: Rolled) -> str:
    return ' / '.join(moddb.ko_line(line) for line in r.lines)


def game_tier(base_name: str, m) -> int | None:
    """Tier as the game prints it in copied text (POE2 counts up: the highest number is the best)."""
    t = moddb.tier_of(base_name, m)
    lst = moddb.tiers(base_name).get((m.group, m.side))
    return len(lst) - t + 1 if t and lst else None


def ko_mods(item: SimItem) -> list:
    """[(side_ko, Korean text, app tier 1=best, number of tiers)] prefixes first."""
    out = []
    for r in sorted(item.mods, key=lambda r: (r.side != 'prefix', -r.mod.level)):
        lst = moddb.tiers(item.base).get((r.mod.group, r.side)) or []
        out.append(('접두' if r.side == 'prefix' else '접미', _ko(r), moddb.tier_of(item.base, r.mod), len(lst)))
    return out


def implicit_rolled(line: str) -> str:
    """'(20-30)% increased ...' -> '25% increased ...' (the middle of the range; enough for the coach)."""
    def mid(m):
        a, b = float(m.group(1)), float(m.group(2))
        v = (a + b) / 2
        return f'{v:g}' if '.' in m.group(0) else str(int(round(v)))
    return re.sub(r'\((-?[\d.]+)-(-?[\d.]+)\)', mid, line)


def to_text(item: SimItem) -> str:
    """The item as game copy text (advanced, with prefix/suffix headers) so the crafting coach can read it."""
    b = moddb.base(item.base)
    lines = [f'Item Class: {CLASS_NAME.get(b.type, b.type)}', f'Rarity: {item.rarity}']
    if item.rarity == 'Rare':
        lines.append('Simulated Item')
    lines += [item.base, '--------', f'Item Level: {item.ilvl}', '--------']
    if b.implicit:                                  # the base's own line (user: quivers lost theirs)
        for ln in b.implicit.splitlines():
            lines.append(implicit_rolled(ln) + ' (implicit)')
        lines.append('--------')
    for r in sorted(item.mods, key=lambda r: (r.side != 'prefix', -r.mod.level)):
        kind = 'Prefix' if r.side == 'prefix' else 'Suffix'
        tier = game_tier(item.base, r.mod)
        mark = 'Desecrated ' if r.desecrated else 'Fractured ' if r.fractured else ''
        mark += 'Crafted ' if r.crafted else ''
        lines.append(f'{{ {mark}{kind} Modifier "{r.mod.affix}"'
                     + (f' (Tier: {tier})' if tier else '') + ' }')
        lines += r.lines
    return '\n'.join(lines) + '\n'
