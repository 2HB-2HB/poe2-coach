"""목표 경로석 티어까지 부족한 것: DPS · 생존 스탯 게이지 + 장비 칸별로 무엇을 바꾸면 얼마나 메워지는지 (PoB2 계산).

User ask 2026-12-22: "경로석 ?티어 가는거 기준, 현재 dps가 얼마 낮다 체력 에너지보호막 회피 방어도 등 생존 관련 기재가
얼마나 낮다" + "아이템 창 보여주면서 거기서 뭐뭐 바꿔야한다도 같이" + "텍스트로만 보여주지마".

There is no official "needed" number per tier, so every target says where it comes from:
- 정예 DPS: rare life from the game's monster life table (PoB2 Misc.lua, confirmed) x rare x8 (confirmed) x waystone
  "more life" worst roll (poe2db, confirmed range; which roll appears at a tier is assumed) / 3 seconds (the
  build-design rule, editable there).  보스 DPS: same with x29 (unique) and 30 s; the boss's own multiplier is an
  estimate.
- 원소 저항 75%: the game's cap (confirmed).
- 생명력 / 에너지 보호막 / 회피 / 방어도 / 카오스 저항: a reference build made for T15 (default: the coach's own
  10-div Deadeye T15 design, or any saved build), calculated by PoB2, scaled to the tier by the game's monster damage
  table (PoB2 Misc.lua). Estimate. Only the defences the reference actually uses become targets (an evasion build
  is never told it lacks armour).
- Gear marks: PoB2 recalculates the build with ONE best-tier mod (lowest roll of the best tier at item level 82)
  added to each rare/magic slot that can roll it, and shows the gain. Uniques are not changed.
"""
from __future__ import annotations

import re
from dataclasses import dataclass, field

from . import design

# PoB2 v0.26.0 src/Data/Misc.lua data.monsterDamageTable (index = monster level 1..100)
DMG_TABLE = (9.16, 10.26, 11.39, 12.57, 13.78, 15.03, 16.32, 17.65, 19.02, 20.44, 21.9, 23.41, 24.97, 26.57, 28.23,
             29.93, 31.69, 33.5, 35.37, 37.29, 39.27, 41.31, 43.41, 45.57, 47.8, 50.09, 52.45, 54.88, 57.37, 59.94,
             62.59, 65.31, 68.1, 70.98, 73.94, 76.98, 80.11, 83.32, 86.63, 90.02, 93.51, 97.1, 100.79, 104.57, 108.46,
             112.46, 116.57, 120.78, 125.12, 129.56, 134.13, 138.82, 143.64, 148.58, 153.66, 158.87, 164.21, 169.7,
             175.34, 181.12, 187.05, 193.14, 199.38, 205.79, 212.36, 219.11, 226.03, 233.12, 240.4, 247.86, 255.52,
             263.37, 271.42, 279.68, 288.14, 296.82, 305.72, 314.84, 324.19, 333.78, 343.6, 353.67, 364.0, 374.58,
             385.42, 396.53, 407.92, 419.58, 431.54, 443.79, 456.34, 469.2, 482.38, 495.87, 509.7, 523.86, 538.37,
             553.23, 568.46, 584.05)
REF_TIER = 15

# waystone "Monsters have X% more Life" (Tough): highest roll of the band a tier usually sees (assumption, see top)
TOUGH_WORST = ((5, 14), (10, 19), (14, 25), (16, 30))

STATS = {   # key: (Korean, glyph, colour, unit)
    'dps_rare': ('정예 DPS', '⚔', '#e8b64c', ''), 'dps_boss': ('보스 DPS', '♛', '#f0c060', ''),
    'Life': ('생명력', '♥', '#e05555', ''), 'EnergyShield': ('에너지 보호막', '◆', '#7fb8ff', ''),
    'Evasion': ('회피', '≋', '#6fd08c', ''), 'Armour': ('방어도', '▣', '#c8ccd2', ''),
    'FireResist': ('화염 저항', '화', '#e0603a', '%'), 'ColdResist': ('냉기 저항', '냉', '#58b4e8', '%'),
    'LightningResist': ('번개 저항', '번', '#f2cf3a', '%'), 'ChaosResist': ('카오스 저항', '카', '#b070e0', '%'),
}
STATUS_KR = {'confirmed': '게임 숫자', 'rule': '규칙', 'estimate': '추정'}

# what to try on a slot for each stat: mod group names in the bundled mod data (first that the base can roll wins)
MOD_TRY = {
    'Life': (r'^\+\(\d+-\d+\) to maximum Life$',),
    'EnergyShield': (r'^\+\(\d+-\d+\) to maximum Energy Shield$',),
    'Evasion': (r'^\+\(\d+-\d+\) to Evasion Rating$', r'^\(\d+-\d+\)% increased Evasion Rating$'),
    'Armour': (r'^\+\(\d+-\d+\) to Armour$', r'^\(\d+-\d+\)% increased Armour$'),
    'FireResist': (r'to Fire Resistance$',), 'ColdResist': (r'to Cold Resistance$',),
    'LightningResist': (r'to Lightning Resistance$',), 'ChaosResist': (r'to Chaos Resistance$',),
    'dps': (r'to Level of all Projectile Skills$', r'^Adds .* Cold Damage$', r'increased Physical Damage$',
            r'^Adds .* Cold Damage to Attacks$', r'^Adds .* Physical Damage to Attacks$', r'increased Attack Speed$',
            r'increased Cold Damage$', r'Critical Damage Bonus$', r'increased Critical Hit Chance$'),
}
SKIP_SLOTS = ('Flask 1', 'Flask 2', 'Charm 1', 'Charm 2', 'Charm 3')


@dataclass
class Target:
    key: str
    need: float | None
    current: float | None
    status: str                 # confirmed / rule / estimate
    source: str
    gains: list = field(default_factory=list)      # [(slot, gain, line)] best first

    @property
    def short(self):
        return self.need is not None and self.current is not None and self.current < self.need

    @property
    def ratio(self):
        if not self.need or self.current is None:      # not calculated: unknown, never drawn as 0
            return None
        return max(0.0, self.current / self.need)


def area_level(tier: int) -> int:
    return design.area_level(tier)


def dmg_ratio(tier: int) -> float:
    a, b = area_level(tier), area_level(REF_TIER)
    return DMG_TABLE[min(a, 100) - 1] / DMG_TABLE[b - 1]


def tough(tier: int) -> float:
    for top, pct in TOUGH_WORST:
        if tier <= top:
            return float(pct)
    return 30.0


def dps_of(stats: dict):
    for k in ('CombinedDPS', 'FullDPS', 'TotalDPS'):
        v = (stats or {}).get(k)
        if isinstance(v, (int, float)) and v > 0:
            return float(v), k
    return None, None


def targets(tier: int, mine: dict, ref: dict | None = None, ref_name: str = '', rules=None) -> list:
    """Targets for this tier with my current values (PoB2 stats dicts)."""
    rules = rules or design.load_rules()
    rules.tier = tier
    rules.more_life_pct = tough(tier)
    out = []
    cur_dps, _k = dps_of(mine)
    rare = rules.life('rare')
    if rare:
        out.append(Target('dps_rare', rare / max(0.5, rules.rare_seconds), cur_dps, 'rule',
                          f'정예 생명력 {rare:,.0f} (게임 표 ×8, 경로석 생명력 +{tough(tier):g}% 가정) ÷ '
                          f'{rules.rare_seconds:g}초 (빌드 설계 규칙)'))
    boss = rules.life('boss')
    if boss:
        out.append(Target('dps_boss', boss / max(1.0, rules.boss_seconds), cur_dps, 'estimate',
                          f'보스 생명력 {boss:,.0f} (×29, 보스별 배수는 추정) ÷ {rules.boss_seconds:g}초'))
    for k in ('FireResist', 'ColdResist', 'LightningResist'):
        out.append(Target(k, 75.0, (mine or {}).get(k), 'confirmed', '원소 저항 최대치 75% (게임 규칙)'))
    if ref:
        ratio = dmg_ratio(tier)
        pool = (ref.get('Life') or 0) + (ref.get('EnergyShield') or 0)
        for k in ('Life', 'EnergyShield', 'Evasion', 'Armour'):
            v = ref.get(k) or 0
            uses = v >= 0.15 * pool if k in ('Life', 'EnergyShield') else v >= 1000
            if not uses:
                continue                               # the reference build does not lean on it: no target
            out.append(Target(k, v * ratio, (mine or {}).get(k), 'estimate',
                              f'참고 빌드 "{ref_name}" {REF_TIER}티어 값 {v:,.0f} × 몬스터 피해 비율 {ratio:.2f} '
                              f'(지역 {area_level(tier)} / {area_level(REF_TIER)}, PoB2 표)'))
        ch = ref.get('ChaosResist')
        if isinstance(ch, (int, float)) and ch > 0:
            out.append(Target('ChaosResist', float(ch), (mine or {}).get('ChaosResist'), 'estimate',
                              f'참고 빌드 "{ref_name}" 카오스 저항'))
    return out


# ------------------------------------------------------------------ which slot to change (PoB2)
def _base_of(text: str):
    """(RARITY, base name) of a PoB item text or of a game copy (registered gear keeps the game's copy, which starts
    with "Item Class:" and has "--------" lines: home 1.9.0 got 0 slots to try because only PoB text was read)."""
    lines = [x.strip() for x in (text or '').splitlines() if x.strip() and not x.strip().startswith('---')]
    i = next((k for k, x in enumerate(lines) if x.startswith('Rarity')), None)
    if i is None:
        return None, None
    rarity = lines[i].split(':', 1)[-1].strip().upper()
    rest = lines[i + 1:]
    if rarity == 'RARE' and len(rest) >= 2:
        return rarity, rest[1]
    if rarity in ('MAGIC', 'NORMAL') and rest:
        return rarity, _magic_base(rest[0])
    return rarity, None


def _magic_base(name: str):
    from .craft import moddb
    if moddb.base(name):
        return name
    words = name.split()
    for i in range(len(words)):                      # "Effervescent Ultimate Life Flask of X" -> longest base inside
        for j in range(len(words), i, -1):
            cand = ' '.join(words[i:j])
            if moddb.base(cand):
                return cand
    return None


def _shape(line: str) -> str:
    return re.sub(r'\(?-?\d+(?:\.\d+)?(?:-\d+(?:\.\d+)?\))?', '#', line).strip()


def best_mod(base_name: str, key: str, ilvl: int = 82, have: str = '', groups=frozenset()):
    """(PoB line, side, group) of the best tier (lowest roll) of the first mod this base can roll for the stat.
    A mod the item already has, or one of a group it already has (one mod per group), is skipped."""
    from .craft import moddb
    pats = MOD_TRY['dps' if key.startswith('dps') else key]
    tiers = moddb.tiers(base_name)
    owned = {_shape(x) for x in (have or '').splitlines()}
    for pat in pats:
        rx = re.compile(pat)
        for (g, side), lst in tiers.items():
            m = lst[0]
            if len(m.lines) != 1 or not rx.search(m.lines[0]) or _shape(m.lines[0]) in owned or g in groups:
                continue
            ok = [x for x in lst if x.level <= ilvl]
            if not ok:
                continue
            line = ok[0].lines[0]
            return re.sub(r'\((-?\d+(?:\.\d+)?)-(-?\d+(?:\.\d+)?)\)', lambda mm: mm.group(1), line), side, g
    return None


def best_line(base_name: str, key: str, ilvl: int = 82, have: str = ''):
    r = best_mod(base_name, key, ilvl, have)
    return r[0] if r else None


CAPS = {'RARE': 3, 'MAGIC': 1}                       # prefixes = suffixes = this many


def _explicit_lines(text: str) -> list:
    lines = [x.strip() for x in (text or '').splitlines() if x.strip()]
    for i, x in enumerate(lines):
        m = re.match(r'Implicits:\s*(\d+)', x)
        if m:
            return [y for y in lines[i + 1 + int(m.group(1)):]
                    if not re.search(r'\((rune|enchant|implicit)\)|^\{(enchant|rune)', y, re.I) and y != 'Corrupted']
    return []


def affix_room(text: str, base_name: str) -> dict:
    """Free prefix / suffix places of an item: {'prefix': n or None, 'suffix': n or None, 'groups': set,
    'corrupted': bool}. None = not known (a line no mod of the base explains): shown as "빈칸 미확인", never as free.
    Review 466de29: a rare with 2 prefixes + 3 suffixes has 5 mods but no room for a suffix."""
    from .craft import moddb
    rarity, _b = _base_of(text)
    cap = CAPS.get(rarity)
    out = {'prefix': None, 'suffix': None, 'groups': set(),
           'corrupted': bool(re.search(r'^\s*(Corrupted|타락)', text or '', re.M))}
    if cap is None:
        return out
    heads = re.findall(r'\{ *(Prefix|Suffix) Modifier', text or '')
    tiers = moddb.tiers(base_name) if base_name else {}
    shapes = {}
    for (g, side), lst in tiers.items():
        for m in lst:
            for ln in m.lines:
                shapes.setdefault(_shape(ln), set()).add((g, side))
    if heads:                                        # game copy: the game names each mod's side
        n = {'prefix': heads.count('Prefix'), 'suffix': heads.count('Suffix')}
        for ln in (text or '').splitlines():
            for g, _sd in shapes.get(_shape(ln.strip()), ()):
                out['groups'].add(g)
        out['prefix'], out['suffix'] = cap - n['prefix'], cap - n['suffix']
        return out
    lines = {'prefix': [], 'suffix': []}
    for ln in _explicit_lines(text):
        cand = shapes.get(_shape(ln))
        if not cand or len({sd for _g, sd in cand}) != 1:
            out['groups'] |= {g for g, _sd in (cand or ())}
            return out                               # unknown line or a line both sides can roll: don't guess
        out['groups'] |= {g for g, _sd in cand}
        lines[next(iter(cand))[1]].append({g for g, _sd in cand})
    for side, ls in lines.items():
        exact = all(len(c) == 1 for c in ls) and len({next(iter(c)) for c in ls}) == len(ls)
        if len(ls) < cap:                            # at most len(ls) mods there -> at least this many free
            out[side] = cap - len(ls)
        elif exact and len(ls) == cap:
            out[side] = 0
        # else: hybrids could share a place, or more lines than places (odd item text): unknown
    return out


def item_level(text: str, default: int = 82) -> int:
    m = re.search(r'^Item Level:\s*(\d+)', text or '', re.M)
    return int(m.group(1)) if m else default


def explicit_count(text: str) -> int:
    """Explicit mod lines of a PoB item text (after the implicits; rune/enchant/crafted-bench lines not counted)."""
    lines = [x.strip() for x in (text or '').splitlines() if x.strip()]
    heads = [x for x in lines if re.match(r'\{ *(Prefix|Suffix) Modifier', x)]
    if heads:                                        # game copy with Ctrl+Alt+C: one header per explicit mod
        return len(heads)
    n_imp, start = 0, None
    for i, x in enumerate(lines):
        m = re.match(r'Implicits:\s*(\d+)', x)
        if m:
            n_imp, start = int(m.group(1)), i + 1
            break
    if start is None:
        return 0
    rest = lines[start + n_imp:]
    return sum(1 for x in rest if not re.search(r'\((rune|enchant|implicit)\)|^\{(enchant|rune)', x, re.I))


def full_slots(xml: bytes) -> set:
    """Slots whose item has no free affix (rare 6, magic 2): a new mod there means swapping one out."""
    from .build import pob_code
    out = set()
    for slot, it in (pob_code.summary(xml).items or {}).items():
        rarity, _b = _base_of(it.text)
        cap = {'RARE': 6, 'MAGIC': 2}.get(rarity)
        if cap and explicit_count(it.text) >= cap:
            out.add(slot)
    return out


def variants(xml: bytes, short: list) -> list:
    """[(slot, key, line, room, xml)] : the build with one mod added to one slot, for each short target.
    room = 'free' (that side has a free place), 'swap' (that side is full: one mod has to go) or 'unknown'.
    Corrupted items are skipped (currency can't change them)."""
    from .build import pob_code
    s = pob_code.summary(xml)
    out = []
    keys = []
    for t in short:
        k = 'dps' if t.key.startswith('dps') else t.key
        if k not in keys:
            keys.append(k)
    for slot, it in (s.items or {}).items():
        if slot in SKIP_SLOTS:
            continue
        rarity, base = _base_of(it.text)
        if rarity not in ('RARE', 'MAGIC') or not base:
            continue
        room = affix_room(it.text, base)
        if room['corrupted']:
            continue
        for k in keys:
            r = best_mod(base, k, ilvl=min(82, item_level(it.text)), have=it.text, groups=room['groups'])
            if not r:
                continue
            line, side, _g = r
            free = room[side]
            state = 'unknown' if free is None else ('free' if free > 0 else 'swap')
            text = it.text.rstrip() + '\n' + line
            out.append((slot, k, line, state, pob_code.with_items(xml, {slot: text})))
    return out


def gains(base_stats: dict, tried: list, results: list) -> dict:
    """{stat key: [(slot, gain, line, room)] best first} from the PoB2 results of variants().
    gain = one line added on its own (a "what if"), not several at once and not net of a removed mod."""
    out = {}
    base_dps, dk = dps_of(base_stats)
    for (slot, k, line, room, _x), res in zip(tried, results):
        st = (res or {}).get('stats') or {}
        if k == 'dps':
            v, _ = dps_of(st)
            g = (v - base_dps) if (v is not None and base_dps is not None) else None
        else:
            a, b = st.get(k), (base_stats or {}).get(k)
            g = (a - b) if isinstance(a, (int, float)) and isinstance(b, (int, float)) else None
        if g is not None and g > 0:
            out.setdefault(k, []).append((slot, g, line, room))
    for k in out:
        out[k].sort(key=lambda x: -x[1])
    return out


def attach(tgts: list, found: dict):
    for t in tgts:
        k = 'dps' if t.key.startswith('dps') else t.key
        t.gains = found.get(k, [])[:3]
    return tgts


def marks(tgts: list) -> dict:
    """{slot: [(key, gain, room)]} for the equipment picture: the top slots of each short target."""
    out = {}
    for t in tgts:
        if not t.short:
            continue
        for slot, g, _line, room in t.gains[:3]:
            out.setdefault(slot, [])
            if all(x[0] != t.key for x in out[slot]):
                out[slot].append((t.key, g, room))
    return out


def fmt(v, key='', compact=False) -> str:
    if v is None:
        return '-'
    if STATS.get(key, ('', '', '', ''))[3] == '%':
        return f'{v:.0f}%'
    if abs(v) >= 10000:
        return f'{v / 10000:.1f}만'
    if compact and abs(v) >= 1000:
        return f'{v / 1000:.1f}천'
    return f'{v:,.0f}'


ORDER = ('FireResist', 'ColdResist', 'LightningResist', 'Life', 'EnergyShield', 'Evasion', 'Armour', 'ChaosResist',
         'dps_rare', 'dps_boss')


def ladder(tier: int, mine: dict, ref: dict | None = None, ref_name: str = '') -> dict:
    """Step by step past the picked tier (home 2026-12-23 "다음 목표까지 단계적으로"). Same numbers, no new PoB2 run.
    reach = highest tier with nothing short and nothing unknown up to it (0 = none); first = status of tier 1.
    wall = the first tier above the picked one that still asks for more AFTER the picked tier's targets are met
    (review 8095f88: a stat already short whose target keeps rising is a wall too): {'tier', 'new': [(key, more)]}
    where more = that tier's need minus max(now, the picked tier's need). None = nothing more up to 16.
    'status' per tier: 'ok' / 'short' / 'unknown' (a stat not calculated and nothing short)."""
    tgs = {t: targets(t, mine, ref, ref_name) for t in range(1, 17)}
    status = {}
    for t, tg in tgs.items():
        status[t] = ('short' if any(x.short for x in tg)
                     else 'unknown' if any(x.current is None and x.need is not None for x in tg) else 'ok')
    reach = max([t for t in range(1, 17) if all(status[u] == 'ok' for u in range(1, t + 1))], default=0)
    base = {x.key: x.need for x in tgs[tier] if x.need is not None}
    wall = None
    for t in range(tier + 1, 17):
        more = []
        for x in tgs[t]:
            if x.need is None or x.current is None:
                continue
            bar = max(x.current, base.get(x.key, x.current))
            if x.need > bar + 1e-9:
                more.append((x.key, x.need - bar))
        if more:
            more.sort(key=lambda kv: ORDER.index(kv[0]) if kv[0] in ORDER else 99)
            wall = {'tier': t, 'new': more}
            break
    # stats with a target but no calculated value: "no wall" can't be told apart from "can't judge" (review 83c6c3b)
    unknown = sorted({x.key for t in range(tier, 17) for x in tgs[t] if x.current is None and x.need is not None},
                     key=lambda k: ORDER.index(k) if k in ORDER else 99)
    return {'reach': reach, 'status': status, 'wall': wall, 'unknown': unknown}


def plan(tgs: list, limit: int = 4) -> list:
    """"그래서 뭘 하라는 건데" (home 1.9.0): the first things to do, in order. Resists first (game rule, cheap),
    then life/defence, then damage. Each step: (key, short by, slot or None, line or None, gain, room) where
    room = 'free' / 'unknown' / 'swap' (review 466de29: only a free place is a plain "add this"). Free places
    first, then unknown, then swaps; different slots preferred so the steps don't all pile on one item."""
    used, out = set(), []
    for key in ORDER:
        t = next((x for x in tgs if x.key == key and x.short), None)
        if t is None:
            continue
        gap = t.need - t.current
        pick = None
        for room in ('free', 'unknown', 'swap'):
            cand = [g for g in t.gains if g[3] == room]
            pick = next((g for g in cand if g[0] not in used), None) or (cand[0] if cand else None)
            if pick:
                break
        if pick:
            slot, gain, line, room = pick
            if slot in used and room == 'free':
                room = 'unknown'                     # an earlier step may already take that free place
            used.add(slot)
            out.append((key, gap, slot, line, gain, room))
        else:
            out.append((key, gap, None, None, 0.0, None))
        if len(out) >= limit:
            break
    return out
