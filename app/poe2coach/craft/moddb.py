"""Modifier database for crafting: which mods can roll on a base, their tiers and weights.

Data comes from the official Path of Building 2 source (Data/ModItem.lua, Data/Bases, Data/Essence.lua),
dumped by tools/dump_pob_data.lua. Spawn weights follow the game rule: the first tag in a mod's
weight list that the base has decides the weight (0 = cannot roll).
"""
from __future__ import annotations

import itertools
import re
from dataclasses import dataclass
from functools import lru_cache

from .. import datastore
from ..textutil import clean, template, NUMBER_RE

SHIELD_KEYS = {'Armour': 'TowerShield', 'Evasion': 'Buckler', 'Armour/Energy Shield': 'CrestShield',
               'Armour/Evasion': 'Targe'}


@dataclass(frozen=True)
class ModDef:
    id: str
    type: str            # 'Prefix' / 'Suffix'
    affix: str
    lines: tuple
    level: int
    group: str
    weights: tuple       # ((tag, weight), ...)
    tags: tuple
    hashes: tuple

    @property
    def side(self):
        return 'prefix' if self.type == 'Prefix' else 'suffix'

    def weight_for(self, base_tags) -> int:
        for tag, w in self.weights:
            if tag in base_tags:
                return int(w)
        return 0

    @property
    def text(self):
        return ' / '.join(self.lines)


@dataclass(frozen=True)
class BaseDef:
    id: str
    name: str
    type: str
    sub_type: str | None
    tags: frozenset
    implicit: str | None
    level: int

    @property
    def essence_key(self):
        if self.type == 'Shield':
            return SHIELD_KEYS.get(self.sub_type or '', 'TowerShield')
        if self.type == 'Staff' and self.sub_type == 'Warstaff':
            return 'Warstaff'
        if self.type == 'Trap':
            return 'TrapTool'
        return self.type


@lru_cache(maxsize=1)
def _data():
    p = datastore.pob_items()
    mods = []
    for m in p['mods']:
        if m['table'] != 'ModItem' or m.get('type') not in ('Prefix', 'Suffix'):
            continue
        mods.append(ModDef(m['id'], m['type'], m.get('affix') or '', tuple(m['lines']), int(m.get('level') or 1),
                           m.get('group') or m['id'], tuple((k, v) for k, v in m['weights']),
                           tuple(m.get('tags') or ()), tuple(m.get('hashes') or ())))
    all_mods = {m['id']: m for m in p['mods']}
    bases = {}
    for b in p['bases']:
        bases[b['name']] = BaseDef(b['id'], b['name'], b['type'], b.get('subType'), frozenset(b['tags']),
                                   b.get('implicit'), int(b.get('level') or 1))
    return {'mods': mods, 'bases': bases, 'all_mods': all_mods, 'essences': p['essences'],
            'affix_ko': p.get('affix_ko', {})}


def base(name: str) -> BaseDef | None:
    return _data()['bases'].get(name)


def mod_by_id(mod_id: str):
    for m in _data()['mods']:
        if m.id == mod_id:
            return m
    raw = _data()['all_mods'].get(mod_id)
    if raw:
        return ModDef(raw['id'], raw.get('type') or '', raw.get('affix') or '', tuple(raw['lines']),
                      int(raw.get('level') or 1), raw.get('group') or raw['id'], (), tuple(raw.get('tags') or ()),
                      tuple(raw.get('hashes') or ()))
    return None


@lru_cache(maxsize=256)
def context_pool(base_name: str) -> tuple:
    """Mods that only roll with a Genesis tree context on this base (not in weighted_pool). Kept only so a real
    copied item that has one is still recognised."""
    b = base(base_name)
    if not b or not any(t.startswith('genesis_') for t in b.tags):
        return ()
    plain = frozenset(t for t in b.tags if not t.startswith('genesis_'))
    return tuple(m for m in _data()['mods'] if m.weight_for(b.tags) > 0 and m.weight_for(plain) <= 0)


def pool(b: BaseDef) -> list:
    """Every prefix/suffix that can ever roll on this base (any item level)."""
    return [m for m, _ in weighted_pool(b.name)]


@lru_cache(maxsize=1)
@lru_cache(maxsize=1)
def _real_weights():
    """poe2db weights per class page. A weight of 1 is poe2db's stand-in for a hidden value (2026-12-28: ring
    cast speed, life, resistances, +skill levels all show a bare number 1 while real rows show "1000"/"500"),
    so it is dropped here and those mods count as unknown (median stand-in, no % claimed from them)."""
    try:
        d = datastore.load('mod_weights.json')
    except (OSError, ValueError):
        return {'classes': {}, 'weights': {}}
    d = dict(d)
    d['weights'] = {page: {k: v for k, v in w.items() if v > 1} for page, w in d.get('weights', {}).items()}
    return d


def weight_class(b: BaseDef):
    """poe2db item class page for this base (None = no real weights known)."""
    for page, (typ, sub) in _real_weights()['classes'].items():
        if typ == b.type and sub == b.sub_type:
            return page
    return None


def has_real_weights(base_name: str) -> bool:
    b = base(base_name)
    return bool(b and weight_class(b))


def weights_known(base_name: str, mods) -> bool:
    """Every one of these candidate mods has its own poe2db weight for this base's class (no stand-in median).
    Only then may a % be shown; otherwise the coach shows counts and "확률 미검증"."""
    b = base(base_name)
    page = weight_class(b) if b else None
    if not page:
        return False
    real = _real_weights()['weights'].get(page, {})
    mods = list(mods)
    return bool(mods) and all(m.id in real for m in mods)


def weights_cover(base_name: str, mods) -> float:
    """Share of these candidate mods that have their own poe2db weight (0..1). The rest use the class's typical
    weight. User ask 2026-12-19: show the estimated % when most candidates are covered, saying so."""
    b = base(base_name)
    page = weight_class(b) if b else None
    mods = list(mods)
    if not page or not mods:
        return 0.0
    real = _real_weights()['weights'].get(page, {})
    return sum(1 for m in mods if m.id in real) / len(mods)


@lru_cache(maxsize=256)
def weighted_pool(base_name: str) -> tuple:
    """(ModDef, weight) of every mod that can roll on the base. Weights are the game's real spawn weights
    from poe2db.tw where known (e.g. 1000 common, 100 rare); PoB2 only knows 0/1, so a base without poe2db data
    (or a mod poe2db does not list for that class) gets the class's typical weight."""
    b = base(base_name)
    if not b:
        return ()
    # PoB2 puts 'genesis_tree_*' tags on rings/belts/some armour: those mods only roll when the Genesis tree
    # grants that context, not on an ordinary item (review 3686518)
    tags = frozenset(t for t in b.tags if not t.startswith('genesis_'))
    can = [m for m in _data()['mods'] if m.weight_for(tags) > 0]
    page = weight_class(b)
    if not page:
        return tuple((m, 1) for m in can)
    real = _real_weights()['weights'].get(page, {})
    known = sorted(real.values())
    typical = known[len(known) // 2] if known else 1
    return tuple((m, real.get(m.id, typical)) for m in can if real.get(m.id, typical) > 0)


@lru_cache(maxsize=256)
def tiers(base_name: str) -> dict:
    """(group, side) -> list of ModDef sorted best first (tier 1 = highest level)."""
    b = base(base_name)
    out = {}
    if not b:
        return out
    for m in pool(b):
        out.setdefault((m.group, m.side), []).append(m)
    for k in out:
        out[k].sort(key=lambda m: -m.level)
    return out


def tier_of(base_name: str, m: ModDef) -> int | None:
    lst = tiers(base_name).get((m.group, m.side))
    if not lst:
        return None
    for i, x in enumerate(lst, 1):
        if x.id == m.id:
            return i
    return None


@lru_cache(maxsize=1)
def _poe2db_implicits() -> dict:
    """base name -> Korean implicit lines as the Korean client shows them (data/ko_implicits_poe2db.json)."""
    try:
        return {k: v for k, v in datastore.load('ko_implicits_poe2db.json').items() if not k.startswith('_')}
    except (OSError, ValueError):
        return {}


@lru_cache(maxsize=1)
def _poe2db_lines() -> dict:
    """English implicit line -> Korean client line, where a base's lines pair up one to one."""
    out = {}
    blocks = _poe2db_implicits()
    for name, b in _data()['bases'].items():
        block = blocks.get(name)
        raw = [re.sub(r'^(\{[^}]*\})+', '', ln).strip() for ln in (b.implicit or '').splitlines() if ln.strip()]
        if block and len(block) == len(raw) and not any(ln.startswith('{variant') for ln in (b.implicit or '').splitlines()):
            for en, ko in zip(raw, block):
                out.setdefault(en, ko)
    return out


def ko_implicit(b) -> str:
    """A base's own (implicit) lines in Korean, ' / ' joined. Lines our templates miss come from the Korean
    client's wording (poe2db) for that base; bases with a random granted skill show the client's one line."""
    if not b or not b.implicit:
        return ''
    raw = [ln for ln in b.implicit.splitlines() if ln.strip()]
    lines = [ko_line(ln) for ln in raw]
    if any(ln.startswith('{variant') for ln in raw):     # one of many granted skills: don't list them all
        fixed = [ko_line(ln) for ln in raw if not ln.startswith('{variant')]
        return ' / '.join(fixed + ['스킬 부여: 여러 스킬 중 하나 (레벨 1~20)'])
    block = _poe2db_implicits().get(b.name)
    if block and any(not re.search('[가-힣]', x) for x in lines):
        return ' / '.join(block)
    return ' / '.join(lines)


def ko_line(line: str) -> str:
    """Korean display of one English mod line (numbers or ranges kept); English if unknown."""
    line = re.sub(r'^(\{[^}]*\})+', '', line).strip()        # PoB tags: {variant:1}, {unscalable}
    line = plain(line)
    if '\n' in line:                              # one mod on two lines (poe.ninja uniques)
        flat = line.replace('\n', ' ')
        whole = ko_line(flat)
        if whole != flat:
            return whole
        slashed = line.replace('\n', ' / ')      # game data keeps some multi-line mods as 'a / b / c'
        whole = ko_line(slashed)
        if whole != slashed:
            return whole.replace(' / ', '\n')
        return '\n'.join(ko_line(x) for x in line.split('\n'))
    found = _TOKEN.findall(line)
    key = template(line)
    ko = _lookup(key)
    if not ko and '-#' in key:
        # '-(12-6)% to ...' (a negative range, home 1.7.6 Atziri's Step): the game text is the '#% to ...' line with
        # the signed value in it, the same as '-10% to ...'
        ko = _lookup(key.replace('-#', '#', 1))
    if not ko and 1 < len(found) <= 3:
        # a number that is part of the game sentence ('... while you have at least 200 Dexterity'): try keys
        # with some numbers kept as written
        for keep in itertools.product((False, True), repeat=len(found)):
            if not any(keep) or all(keep):
                continue
            it = iter(keep)
            k = _TOKEN.sub(lambda m: m.group(0).lstrip('+') if next(it) else '#', line)
            ko = _lookup(clean(k).replace('+#', '#'))
            if ko:
                found = [f for f, kp in zip(found, keep) if not kp]
                break
    if not ko:
        out = _composed(line)
        if out:
            return out
        return _poe2db_lines().get(line, line)
    if re.search(r'#\d', ko):                      # positional ('#2' = second number of the English line)
        out = re.sub(r'#(\d)', lambda m: found[int(m.group(1)) - 1] if int(m.group(1)) <= len(found) else '#', ko)
    else:
        vals = iter(found)
        out = re.sub('#', lambda _: next(vals, '#'), ko)
    out = out.replace('—', '-').replace('–', '-')
    return line if '#' in out else out             # numbers did not fit: the English line, never a broken one


_TOKEN = re.compile(r'[+-]?\(-?[\d.]+-[\d.]+\)|[+-]?[\d.]+')


def _lookup(key: str):
    return (datastore.en_to_ko_stats().get(key) or datastore.en_to_ko_stats_folded().get(key.casefold())
            or _unique_lines().get(key))       # poe2db unique pages, English/Korean paired (tools/poe2db_unique_lines.py)


_HANGUL = re.compile('[가-힣]')
_LEVEL_ALL = re.compile(r'^([+-]?(?:\(-?[\d.]+-[\d.]+\)|[\d.]+)) to Level of all (.+) Skills$')
_RADIUS = re.compile(r'^(Small|Notable) Passive Skills in Radius also grant (.+)$')
_RADIUS_KO = {'Small': '반경 내 소형 패시브 스킬이 {}도 부여', 'Notable': '반경 내 주요 패시브 스킬이 {}도 부여'}


_FROM_NOTHING = re.compile(r'^Passives in Radius of (.+) can be Allocated without being connected to your tree$')
_BECOMES = re.compile(r'^One Conquered Notable Passive Skill becomes (.+)$')
_NAMES = None


def _passive_name_ko(name: str):
    """Korean name of a keystone / notable a unique names (poe2db Korean page titles, data/unique_names_ko.json)."""
    global _NAMES
    if _NAMES is None:
        try:
            _NAMES = datastore.load('unique_names_ko.json')
        except (OSError, ValueError):
            _NAMES = {}
    return _NAMES.get(name)


def _composed(line: str):
    """Lines built from a game sentence pattern + a part the game data has in Korean (no new words):
    '+1 to Level of all Barrage Skills' = the game's '모든 X 스킬 레벨 #' with the gem's Korean name (Prism of Belief);
    'Small Passive Skills in Radius also grant <mod>' = the game's '반경 내 소형 패시브 스킬이 <mod>도 부여'."""
    m = _LEVEL_ALL.match(line)
    if m:
        ko = datastore.ko_name(m.group(2))
        if ko and _HANGUL.search(ko):
            return f'모든 {ko} 스킬 레벨 {m.group(1)}'
        return None
    ko = _passive_name_ko(line.strip())            # a line that is just a keystone's name (Flesh Crucible)
    if ko:
        return ko
    m = _FROM_NOTHING.match(line)
    if m and _passive_name_ko(m.group(1)):          # the game's '반경 # 내 ...' sentence with the keystone's name
        return f'반경 {_passive_name_ko(m.group(1))} 내 패시브 스킬이 트리와 연결되지 않아도 할당 가능'
    m = _BECOMES.match(line)
    if m and _passive_name_ko(m.group(1)):
        return f'점거된 주요 패시브 스킬 하나가 {_passive_name_ko(m.group(1))}(으)로 변경'
    m = _RADIUS.match(line)
    if m:
        inner = ko_line(m.group(2))
        if inner != m.group(2) and not re.search(r'[A-Za-z]{3,}', inner):
            return _RADIUS_KO[m.group(1)].format(inner)
    return None


_UNIQUE = None


def _unique_lines() -> dict:
    global _UNIQUE
    if _UNIQUE is None:
        try:
            raw = datastore.load('unique_lines_ko.json')
        except (OSError, ValueError):
            raw = {}
        # poe2db Korean text keeps keyword markup ([Resistance|저항]) and once a broken half ("Block막아낼]"):
        # show only the Korean word (price tab scan 2026-12-28)
        _UNIQUE = {k: _ko_markup_off(v) if isinstance(v, str) else v for k, v in raw.items()}
    return _UNIQUE


def _ko_markup_off(text: str) -> str:
    text = re.sub(r'\[[^\]|]*\|([^\]]*)\]', r'\1', text)
    return re.sub(r'(?<![\[A-Za-z])[A-Za-z]+([가-힣][^\]\s]*)\]', r'\1', text)


def plain(line: str) -> str:
    """poe.ninja / game markup off: [Physical|Physical] -> Physical, [Attack] -> Attack (home 1.7.4: shown raw)."""
    line = re.sub(r'\[[^\]|]*\|([^\]]*)\]', r'\1', line or '')
    return re.sub(r'\[([^\]]*)\]', r'\1', line)


def ko_mod_text(m: ModDef) -> str:
    """Korean display of a mod's line(s) with ranges: '힘 +(5-8)'."""
    return ' / '.join(ko_line(line) for line in m.lines)


def affix_name_ko(m: ModDef) -> str:
    """Korean affix name ("코발트색"); another tier's Korean name for the same English name; else '' (no English on
    screen, user rule: then only the tier is shown)."""
    d = _data()
    ko = d['affix_ko'].get(m.id)
    if ko:
        return ko
    by_name = d.get('_affix_ko_by_name')
    if by_name is None:
        ids = {x.id: x.affix for x in d['mods']}
        by_name = d['_affix_ko_by_name'] = {ids[i]: k for i, k in d['affix_ko'].items() if i in ids and k}
    return by_name.get(m.affix, '')


# ---------------------------------------------------------------- matching existing lines to mods

def _value_in(line_template_vals, mod_line):
    """Does a rolled line fit the numeric ranges of a mod line?"""
    ranges = re.findall(r'\((-?[\d.]+)-(-?[\d.]+)\)|(-?\d+(?:\.\d+)?)', mod_line)
    if len(ranges) != len(line_template_vals):
        return False
    for (lo, hi, fixed), v in zip(ranges, line_template_vals):
        if fixed:
            if abs(float(fixed) - abs(v)) > 1e-6 and abs(float(fixed) - v) > 1e-6:
                return False
        else:
            lo, hi = sorted((float(lo), float(hi)))
            if not (lo - 1e-6 <= abs(v) <= hi + 1e-6 or lo - 1e-6 <= v <= hi + 1e-6):
                return False
    return True


def match_line(base_name: str, line: str, side: str | None = None, affix_name: str | None = None):
    """Find the ModDef for one rolled line of an item on this base. Returns (ModDef, exact) or (None, False)."""
    return match_detail(base_name, line, side, affix_name)[:2]


def match_detail(base_name: str, line: str, side: str | None = None, affix_name: str | None = None):
    """(ModDef, exact, level_sure). level_sure = the mod LEVEL is certain: the rolled numbers fit, every fitting
    candidate has the same level, and a copied affix name (if any) was found in the data. Whittling decisions
    need this, a guessed level is not enough (review b314f1e)."""
    b = base(base_name)
    if not b:
        return None, False, False
    t = template(line).casefold()
    vals = [float(x) for x in NUMBER_RE.findall(line)]
    candidates = []
    every, ids = [], set()
    # essence-only lines (perfect / special essences, Breach) too, so a copy that has one is read (2.6.2)
    for m in list(pool(b)) + list(desecrated_pool(base_name)) + [m for _a, m in alloys_for(b)] + \
            list(context_pool(b.name)) + [m for _e, m in essences_for(b)]:
        if m.id not in ids:
            ids.add(m.id)
            every.append(m)
    for m in every:
        if side and m.side != side:
            continue
        for ml in m.lines:
            if template(ml).casefold() == t:
                candidates.append((m, ml))
    name_ok = True
    if affix_name:
        named = [c for c in candidates if clean(c[0].affix).casefold() == clean(affix_name).casefold()]
        if named:
            candidates = named
        else:
            name_ok = False
    fitting = [c for c in candidates if _value_in(vals, c[1])]
    if len(fitting) >= 1:
        # several tiers can overlap at the edges; take the highest level that fits
        fitting.sort(key=lambda c: -c[0].level)
        return (fitting[0][0], len({c[0].group for c in fitting}) == 1,
                name_ok and len({c[0].level for c in fitting}) == 1)
    if candidates:
        candidates.sort(key=lambda c: -c[0].level)
        return candidates[0][0], False, False
    return None, False, False


def alloys_for(b: BaseDef):
    """Verisium alloys usable on this base: [(alloy dict, ModDef)] (data/alloys.json from poe2db). An alloy works
    like a perfect essence: rare only, removes a random modifier, adds its guaranteed one (crystallisation omens pick
    the side to remove from)."""
    try:
        data = datastore.load('alloys.json').get('alloys', {})
    except Exception:                               # noqa: BLE001
        return []
    out = []
    for name, a in data.items():
        mod_id = (a.get('by_type') or {}).get(b.type)
        m = mod_by_id(mod_id) if mod_id else None
        if m:
            out.append(({'name': name, 'ko': a.get('ko') or name, 'id': 'alloy:' + name, 'alloy': True,
                         'level': m.level}, m))
    return out


def essences_for(b: BaseDef):
    """Essences that can be used on this base: [(essence dict, ModDef)]."""
    key = b.essence_key
    out = []
    for e in _data()['essences']:
        for slot, mod_id in e['mods']:
            if slot == key:
                m = mod_by_id(mod_id)
                if m:
                    out.append((e, m))
    return out + alloys_for(b)


# ---------------------------------------------------------------- desecrated (훼손) mods

LORD_KO = {'Amanamu': '아마나무', 'Kurgal': '쿠르갈', 'Ulaman': '울라만', 'Lightless': '빛 없는 자', 'the Abyss': '심연'}


def _desecrated_class(b: BaseDef) -> str:
    if b.type == 'Shield':
        return b.essence_key                 # TowerShield / Buckler / Targe / CrestShield
    if b.type == 'Staff' and b.sub_type == 'Warstaff':
        return 'Warstaff'
    if b.type == 'Trap':
        return 'TrapTool'
    return b.type


def is_desecrated_only(m: ModDef) -> bool:
    return m.id.startswith('desecrated:')


@lru_cache(maxsize=256)
def desecrated_pool(base_name: str) -> tuple:
    """Lord mods (Amanamu / Kurgal / Ulaman ...) that only come from desecration on this base.

    From RePoE 1.0.0.4 (research/crafting-data/desecrated_pools_1.0.json). Weights there are 1/0 only,
    so these are candidates, not odds. The base's own normal mods can also be offered at the Well of Souls."""
    b = base(base_name)
    if not b:
        return ()
    try:
        d = datastore.load('desecrated_pools.json')
    except OSError:
        return ()
    best, best_len = None, -1
    for entry in d['classes'].get(_desecrated_class(b), []):
        for ts in entry['tags']:
            tags = set(ts.split(','))
            if tags <= b.tags and len(tags) > best_len:
                best, best_len = entry, len(tags)
    if not best:
        return ()
    out = []
    for i in best['m']:
        group, side, lord, lvl, text = d['mods'][i][:5]
        out.append(ModDef(f'desecrated:{i}', 'Prefix' if side == 'p' else 'Suffix', lord, tuple(text.split(' / ')),
                          int(lvl), f'훼손:{lord}:{group}', (), ('desecrated',), ()))
    return tuple(out)


def lord_of(m: ModDef) -> str:
    return m.affix if is_desecrated_only(m) else ''


def floor_keep(cands, min_level):
    """Minimum modifier level (greater/perfect orbs, bones): added mods are at least that level, EXCEPT when a
    whole modifier type would be left out - then that type keeps its best tier the item can roll (poe2db
    Minimum_Modifier_Level, review 3110e9c). `cands` = [(ModDef, weight)] already cut by item level, groups on
    the item and open sides. Type = (group, side)."""
    if not min_level:
        return list(cands)
    best = {}
    for m, _w in cands:
        k = (m.group, m.side)
        best[k] = max(best.get(k, 0), m.level)
    return [(m, w) for m, w in cands
            if m.level >= min_level or (best[(m.group, m.side)] < min_level and m.level == best[(m.group, m.side)])]
