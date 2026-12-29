"""목표 vs 내 것 (user 2026-12-28): the loaded build is the TARGET (a direction, not the right answer); my registered
gear, jewels, gems and the tree read from my game are MINE. What differs, what can stay, and upgrades ranked by
what they really give (PoB2), not by "the guide says so".

Gear/jewels: PoB2 runs "my build" (target tree + gems, my registered gear) once, then once per slot with the
target's item put back. The change is what moving to the target's item would give me; when it gives nothing
(or less), my item can stay. Gems and passives are listed (have / lower level / missing), not calculated.
"""
from __future__ import annotations

from dataclasses import dataclass, field

from . import gear_store

# a slot counts as an upgrade only above this (PoB2 rounding, tiny rolls): below = "그대로 둬도 돼요"
MIN_GAIN_PCT = 1.0


@dataclass
class SlotResult:
    slot: str
    mine: str                       # my item's name
    target: str                     # the target build's item name ('' = target has nothing there)
    dps_pct: float | None = None    # change if I move to the target's item (+ = target better)
    ehp_pct: float | None = None
    life: float | None = None       # change in life / ES / resists (absolute)
    es: float | None = None
    res: dict = field(default_factory=dict)   # 'FireResist' -> change
    verdict: str = ''               # 'upgrade' / 'keep' / 'mixed' / 'no_target' / 'unknown'
    score: float = 0.0              # ranking: bigger = do first
    partial: bool = False           # only one of DPS / EHP was calculated

    @property
    def jewel(self) -> bool:
        return self.slot.startswith('Jewel ')


def _name(text: str) -> str:
    rows = [x.strip() for x in (text or '').replace('\r', '').split('\n') if x.strip()]
    rows = [x for x in rows if not x.startswith(('Rarity:', 'Item Class:'))]
    return rows[0] if rows else ''


def _pct(a, b):
    if not isinstance(a, (int, float)) or not isinstance(b, (int, float)) or not a:
        return None
    return (b / a - 1) * 100


def _dps(stats):
    from .tier_gap import dps_of
    return dps_of(stats)[0]


RES = ('FireResist', 'ColdResist', 'LightningResist', 'ChaosResist')


def judge(mine_stats: dict, alt_stats: dict, r: SlotResult) -> SlotResult:
    """Fill the change of moving to the target's item and the verdict."""
    r.dps_pct = _pct(_dps(mine_stats), _dps(alt_stats))
    r.ehp_pct = _pct(mine_stats.get('TotalEHP'), alt_stats.get('TotalEHP'))
    for k, attr in (('Life', 'life'), ('EnergyShield', 'es')):
        a, b = mine_stats.get(k), alt_stats.get(k)
        if isinstance(a, (int, float)) and isinstance(b, (int, float)):
            setattr(r, attr, b - a)
    for k in RES:
        a, b = mine_stats.get(k), alt_stats.get(k)
        if isinstance(a, (int, float)) and isinstance(b, (int, float)) and abs(b - a) >= 1:
            r.res[k] = b - a
    gains = [p for p in (r.dps_pct, r.ehp_pct) if p is not None]
    if not gains:
        r.verdict = 'unknown'
        return r
    r.partial = len(gains) < 2                     # DPS or EHP missing: "as good or better" can't be said
    # a capped resist falling below 75 is a real loss even when DPS goes up
    res_loss = any(mine_stats.get(k, 0) >= 75 > alt_stats.get(k, 0) for k in RES[:3]
                   if isinstance(mine_stats.get(k), (int, float)) and isinstance(alt_stats.get(k), (int, float)))
    up = [p for p in gains if p >= MIN_GAIN_PCT]
    down = [p for p in gains if p <= -MIN_GAIN_PCT] or ([-1.0] if res_loss else [])
    if up and not down:
        r.verdict = 'upgrade'
    elif up and down:
        r.verdict = 'mixed'
    else:
        # keep needs both numbers: with one missing the other side could be worse (review 1b5730c)
        r.verdict = 'unknown' if r.partial else 'keep'
    r.score = sum(gains) - (10.0 if res_loss else 0.0)
    return r


def gear_variants(target_xml: bytes):
    """(my xml, [(slot, my item name, target item name, xml with the target's item back)], slots not read)."""
    from .build import pob_code
    mine_xml, put, bad = gear_store.apply(target_xml)
    s = pob_code.summary(target_xml)
    out = []
    for slot in put:
        mine_text = (gear_store.load().get(slot) or {}).get('text', '')
        if slot.startswith('Jewel '):
            ti = (s.jewels or {}).get(slot[6:])
        else:
            ti = (s.items or {}).get(slot)
        tname = _name(ti.text) if ti is not None else ''
        mname = (gear_store.load().get(slot) or {}).get('name') or _name(mine_text)
        alt = gear_store.apply(target_xml, skip={slot})[0] if ti is not None else None
        out.append((slot, mname, tname, alt))
    return mine_xml, out, bad


def gear(engine, target_xml: bytes) -> dict:
    """{'mine': my stats, 'slots': [SlotResult] ranked, 'unregistered': [target slots I didn't register],
    'bad': [registered slots that could not be read]}."""
    from .build import pob_code
    mine_xml, rows, bad = gear_variants(target_xml)
    s = pob_code.summary(target_xml)
    mine_slots = {r[0] for r in rows}
    unreg = [k for k in (s.items or {}) if k not in mine_slots and not k.startswith(('Flask', 'Charm'))]
    unreg += [f'Jewel {n}' for n in (s.jewels or {}) if f'Jewel {n}' not in mine_slots]
    alts = [r for r in rows if r[3] is not None]
    res = engine.evaluate([mine_xml] + [r[3] for r in alts]) if engine is not None else []
    mine_stats = (res[0].get('stats') or {}) if res and not res[0].get('error') else {}
    results = []
    for i, (slot, mname, tname, alt) in enumerate(alts):
        r = SlotResult(slot, mname, tname)
        row = res[i + 1] if len(res) > i + 1 else {}
        if mine_stats and row and not row.get('error'):
            judge(mine_stats, row.get('stats') or {}, r)
        else:
            r.verdict = 'unknown'
        results.append(r)
    for slot, mname, tname, alt in rows:
        if alt is None:
            results.append(SlotResult(slot, mname, '', verdict='no_target'))
    order = {'upgrade': 0, 'mixed': 1, 'unknown': 2, 'keep': 3, 'no_target': 4}
    results.sort(key=lambda r: (order.get(r.verdict, 5), -r.score))
    return {'mine': mine_stats, 'slots': results, 'unregistered': unreg, 'bad': bad}


def gems(summary, mine: dict) -> list:
    """The target's gems against mine: [(group title, [(name, target level, my level or None, state)])],
    state = 'ok' (have, level >= target) / 'low' / 'missing' / 'unknown_level'. Then my gems the target
    doesn't use as one more group ('extra')."""
    from . import datastore
    ko = datastore.gem_names_now()
    used = set()
    out = []
    for g in getattr(summary, 'groups', []) or []:
        rows = []
        for gem in g.gems:
            if not gem.enabled:
                continue
            used.add(gem.name)
            m = mine.get(gem.name)
            if m is None:
                st, lv = 'missing', None
            elif gem.support:                     # supports: having it is what counts (no level to reach)
                st, lv = 'ok', None
            elif m.get('level') is None:
                st, lv = 'unknown_level', None
            else:
                lv = m['level']
                st = 'ok' if lv >= (gem.level or 1) else 'low'
            rows.append((ko.get(gem.name, gem.name), gem.level, lv, st, gem.support))
        if rows:
            out.append((g.title, rows))
    extra = [(v.get('name') or en, None, v.get('level'), 'extra', bool(v.get('support')))
             for en, v in mine.items() if en not in used]
    if extra:
        out.append(('빌드에 없는 내 젬', extra))
    return out


def passives(tree, target_nodes, my_nodes, target_sets=None, my_sets=None) -> dict:
    """Taken in the target but not in my read tree (and the other way), notables named.
    Weapon sets (user 2026-12-29 "무기 패시브"): 'sets' = per set I / II, the target's nodes for that set that I don't
    have in the same set ('missing') and mine there that the target doesn't put in it ('extra'); 'moved' = nodes we
    both have but in another set (or shared). None when my tree was never split (nothing compared by guessing)."""
    t, m = set(map(str, target_nodes or [])), set(map(str, my_nodes or []))
    missing, extra = t - m, m - t
    tsets = {ws: set(map(str, (target_sets or {}).get(ws, ()))) for ws in ('1', '2')}
    msets = None if my_sets is None else {ws: set(map(str, my_sets.get(ws, ()))) & m for ws in ('1', '2')}

    def named(ids):
        out = []
        for n in ids:
            node = getattr(tree, 'nodes', {}).get(n) if tree is not None else None
            if node is not None and (getattr(node, 'notable', False) or getattr(node, 'keystone', False)):
                out.append(getattr(node, 'label', None) or n)
        return sorted(out)
    sets, moved = None, 0
    if msets is not None and m:
        sets = {ws: {'target': len(tsets[ws]), 'mine': len(msets[ws]),
                     'missing': len(tsets[ws] - msets[ws]), 'extra': len(msets[ws] - tsets[ws])} for ws in ('1', '2')}

        def where(ss, n):
            return next((ws for ws in ('1', '2') if n in ss[ws]), None)
        moved = sum(1 for n in t & m if where(tsets, n) != where(msets, n))
    return {'missing': len(missing), 'extra': len(extra), 'missing_named': named(missing),
            'extra_named': named(extra), 'known': bool(m), 'sets': sets, 'moved': moved,
            'target_split': bool(tsets['1'] or tsets['2'])}
