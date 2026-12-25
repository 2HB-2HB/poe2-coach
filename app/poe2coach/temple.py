"""Atziri's Temple (앗지리의 사원, "바알 사원") planner: 9x9 room grid, room tiers from neighbours, generator
power, and "this card -> this cell" suggestions for a chosen goal.

Everything here is worked out from the board in the app: entered by hand, or read from the game's console by one
F6 press (temple_read.py). Room data: data/temple/temple.json (tools/temple_data.py).

Rules used (community rules, still to be checked in game, so suggestions are labelled 추정):
- Cells (r, c), 0-based, 4-neighbour links. The game draws the square turned 45 degrees (a diamond).
  The entrance and Atziri's chamber sit OUTSIDE the grid, in the middle of the lower-left and upper-right sides
  (seen on a real 1.0 console picture, 2026-12-25). The player can still move both.
- Path: must touch the path network (entrance, paths, Architect's chamber). Other rooms: must touch the network
  or a room they upgrade / that upgrades them. Rooms do not carry the path on.
- Not allowed: a Garrison with more than one Armoury or more than one Spymaster next to it, a Corruption chamber
  with more than one Thaumaturge next to it.
- Garrison / Armoury: T2 with either upgrader kind, T3 with both. Corruption: T2 with a Sacrificial + a
  Thaumaturge, T3 with two of each. Golem works: +1 per generator in range (max +2). (Best table found, not
  confirmed for 1.0; 1.0 notes change no temple rules.)
- Other tiers from neighbours (UPGRADES), Commander 2/3 neighbours -> T2/T3, Alchemy lab 1/2 Thaumaturges -> T2/T3,
  Legion and Transcendent barracks start at T2. Smithy / Synthflesh / Transcendent need 1 powered generator in
  range, Golem works 2. Generator range (Manhattan) by its tier: 3/4/5/5. Highest tier 3 unless the temple atlas
  node for tier 4 is taken (setting).
- Collapse: rooms with few neighbours (dead ends) go first.
"""
from __future__ import annotations

import json
from collections import deque
from functools import lru_cache

from . import paths

N = 9
# Measured on a real 1.0 console picture (2560x1440, 2026-12-25), drawn with (0, 0) at the top corner: the
# entrance pad sits just outside the lower-left side, below row 8 col 4 -> (9, 4); Atziri's chamber just outside
# the upper-right side, above row 0 col 4 -> (-1, 4). A room on (8, 4) joins the entrance, one on (0, 4) Atziri.
DEFAULT_ENTRANCE = (9, 4)
DEFAULT_ATZIRI = (-1, 4)
# earlier placeholders: moved when never changed by hand
OLD_DEFAULTS = (((8, 8), (0, 0)), ((8, 4), (0, 4)), ((8, 4), (-1, 4)))
LAYOUT = 4
CONNECT = ('Path', 'Entrance', "Architect's Chamber")
FIXED = ('Entrance', "Atziri's Chamber")

# room -> neighbour types that raise it one tier each
UPGRADES = {
    'Garrison': ('Commander', 'Armoury'),
    'Armoury': ('Smithy', 'Alchemy Lab'),
    'Smithy': ('Golem Works',),
    'Generator': ('Thaumaturge', 'Sacrificial Chamber'),
    'Legion Barracks': ('Armoury', 'Spymaster'),
    'Synthflesh Lab': ('Flesh Surgeon',),
    'Flesh Surgeon': ('Synthflesh Lab',),
    'Transcendent Barracks': ('Synthflesh Lab',),
    'Thaumaturge': ('Sacrificial Chamber',),
    'Corruption Chamber': ('Thaumaturge', 'Sacrificial Chamber'),
    'Commander': ('Garrison', 'Transcendent Barracks'),     # counted: 2 -> T2, 3 -> T3
    'Alchemy Lab': ('Thaumaturge',),                         # counted: 1 -> T2, 2 -> T3
}
BASE_TIER = {'Legion Barracks': 2, 'Transcendent Barracks': 2}
NEEDS_POWER = {'Smithy': 1, 'Synthflesh Lab': 1, 'Transcendent Barracks': 1, 'Golem Works': 2}
TOO_MANY = [('Garrison', 'Armoury'), ('Garrison', 'Spymaster'), ('Corruption Chamber', 'Thaumaturge')]

# goal -> (Korean name, one-line idea, value per room type per tier, extras)
GOALS = {
    'atziri': ('앗지리 빨리 가기', '현관에서 석실까지 짧은 길, 건축가 → 왕실 전실을 석실 옆에',
               {'Royal Access Chamber': 50, "Architect's Chamber": 30, 'Path': 1},
               {'route': 40, 'collapse': 3, 'royal_next_to_atziri': 30}),
    'infuser': ('주입기 (대장간 3등급 이상)', '대장간 + 골렘 가공소 + 발전기를 붙이고, 사슬 끝엔 버릴 방',
                {'Smithy': 12, 'Golem Works': 5, 'Generator': 5, 'Armoury': 2},
                {'route': 5, 'collapse': 6, 'tier3': {'Smithy': 25}}),
    'rarity': ('희귀도·골드', '대장간 → 연금술 연구소, 마석학자 2개로 연금술 3등급',
               {'Smithy': 8, 'Alchemy Lab': 9, 'Thaumaturge': 4, 'Spymaster': 3, 'Golem Works': 3,
                'Sacrificial Chamber': 3},
               {'route': 5, 'collapse': 5, 'tier3': {'Alchemy Lab': 10}}),
    'xp': ('경험치', '인조육체 연구소 + 수비실 + 골렘 가공소 + 발전기 (발전기 범위 먼저)',
           {'Synthflesh Lab': 10, 'Garrison': 5, 'Transcendent Barracks': 5, 'Legion Barracks': 4,
            'Commander': 3, 'Golem Works': 3, 'Generator': 4, 'Flesh Surgeon': 2},
           {'route': 5, 'collapse': 4}),
}
BUFF_ROOMS = ('Spymaster', 'Golem Works', 'Thaumaturge')
VAULT_VALUE = {'Currency Vault': 4, 'Tablets Vault': 3, 'Extraction Chamber': 2, 'Lineage Gems Vault': 2,
               'Augments Vault': 2}


# ---------------------------------------------------------------------------------------------- data
@lru_cache(maxsize=1)
def data() -> dict:
    return json.loads((paths.DATA / 'temple' / 'temple.json').read_text(encoding='utf-8'))


def types() -> dict:
    return data()['types']


def kr(t: str) -> str:
    return types().get(t, {}).get('kr', t)


def room_name(t: str, tier: int) -> str:
    tiers = types().get(t, {}).get('tiers', {})
    if not tiers:
        return kr(t)
    k = str(tier) if str(tier) in tiers else min(tiers, key=lambda x: abs(int(x) - tier))
    return tiers[k]['kr']


def effects(t: str, tier: int) -> list:
    tiers = types().get(t, {}).get('tiers', {})
    k = str(tier) if str(tier) in tiers else (min(tiers, key=lambda x: abs(int(x) - tier)) if tiers else None)
    return list(tiers[k]['effects']) if k else []


def card_types(restricted=True) -> list:
    """Types the player can place (cards), rooms first, then special, then restricted (after the Architect)."""
    order = {'room': 0, 'special': 1, 'restricted': 2}
    out = [t for t, e in types().items() if e['kind'] in order and (restricted or e['kind'] != 'restricted')]
    return sorted(out, key=lambda t: (order[types()[t]['kind']], list(types()).index(t)))


def find_type(name: str):
    """Korean or English type / room name -> type key (None when unknown)."""
    n = (name or '').strip().casefold()
    if not n:
        return None
    for t, e in types().items():
        if n in (t.casefold(), e['kr'].casefold()):
            return t
        for tier in e['tiers'].values():
            if n in (tier['en'].casefold(), tier['kr'].casefold()):
                return t
    return None


# ---------------------------------------------------------------------------------------------- grid
class Grid:
    """cells: {(r, c): {'type': str, 'tier': int | None}}; tier None = worked out from neighbours."""

    def __init__(self, entrance=DEFAULT_ENTRANCE, atziri=DEFAULT_ATZIRI, max_tier=3):
        self.cells = {}
        self.entrance, self.atziri = tuple(entrance), tuple(atziri)
        self.max_tier = max_tier

    def copy(self) -> 'Grid':
        g = Grid(self.entrance, self.atziri, self.max_tier)
        g.cells = {k: dict(v) for k, v in self.cells.items()}
        return g

    def type_at(self, cell):
        if cell == self.entrance:
            return 'Entrance'
        if cell == self.atziri:
            return "Atziri's Chamber"
        v = self.cells.get(cell)
        return v['type'] if v else None

    def taken(self, cell) -> bool:
        return self.type_at(cell) is not None

    def place(self, cell, t, tier=None):
        if cell in (self.entrance, self.atziri):
            raise ValueError('fixed cell')
        self.cells[cell] = {'type': t, 'tier': tier}

    def remove(self, cell):
        self.cells.pop(cell, None)

    def move_fixed(self, which, cell):
        """Move the entrance or Atziri's chamber (the game has them at DEFAULT_*; kept movable for odd boards)."""
        self.cells.pop(cell, None)
        if which == 'entrance' and cell != self.atziri:
            self.entrance = cell
        elif which == 'atziri' and cell != self.entrance:
            self.atziri = cell

    # -------------------------------------------------------------------- save
    def to_dict(self) -> dict:
        return {'layout': LAYOUT, 'entrance': list(self.entrance), 'atziri': list(self.atziri),
                'max_tier': self.max_tier,
                'cells': [[r, c, v['type'], v['tier']] for (r, c), v in sorted(self.cells.items())]}

    @classmethod
    def from_dict(cls, d: dict) -> 'Grid':
        ent = tuple(d.get('entrance') or DEFAULT_ENTRANCE)
        atz = tuple(d.get('atziri') or DEFAULT_ATZIRI)
        if d.get('layout', 1) < LAYOUT and (ent, atz) in OLD_DEFAULTS:
            ent, atz = DEFAULT_ENTRANCE, DEFAULT_ATZIRI
        g = cls(ent, atz, int(d.get('max_tier') or 3))
        for row in d.get('cells') or []:
            try:
                r, c, t, tier = row
                if 0 <= r < N and 0 <= c < N and t in types() and (r, c) not in (g.entrance, g.atziri):
                    g.cells[(int(r), int(c))] = {'type': t, 'tier': int(tier) if tier else None}
            except (TypeError, ValueError):
                continue
        return g


def neighbours(cell, g: 'Grid | None' = None):
    """Grid cells beside cell; with g, also the entrance when it sits outside the grid next to cell (the game's
    entrance pad is outside, below (8, 4))."""
    r, c = cell
    for dr, dc in ((-1, 0), (1, 0), (0, -1), (0, 1)):
        rr, cc = r + dr, c + dc
        if 0 <= rr < N and 0 <= cc < N:
            yield (rr, cc)
        elif g is not None and (rr, cc) == g.entrance:
            yield (rr, cc)


def touches(a, b) -> bool:
    return abs(a[0] - b[0]) + abs(a[1] - b[1]) == 1


def gateways(g: Grid) -> list:
    """Grid cells next to Atziri's chamber (it may sit outside the grid)."""
    return [c for c in ((g.atziri[0] + 1, g.atziri[1]), (g.atziri[0] - 1, g.atziri[1]),
                        (g.atziri[0], g.atziri[1] + 1), (g.atziri[0], g.atziri[1] - 1))
            if 0 <= c[0] < N and 0 <= c[1] < N]


def network(g: Grid) -> set:
    """Cells joined to the entrance through paths (and the Architect's chamber)."""
    seen, q = {g.entrance}, deque([g.entrance])
    while q:
        cur = q.popleft()
        for nb in neighbours(cur):
            if nb not in seen and g.type_at(nb) in CONNECT:
                seen.add(nb)
                q.append(nb)
    return seen


# which rooms may sit next to which (besides paths, which join everything). Community planner rules, 0.5 era.
CONNECTS = {
    'Garrison': ('Commander', 'Armoury', 'Spymaster', 'Synthflesh Lab'),
    'Legion Barracks': ('Commander', 'Armoury', 'Spymaster'),
    'Transcendent Barracks': ('Commander', 'Armoury', 'Synthflesh Lab'),
    'Commander': ('Garrison', 'Transcendent Barracks'),
    'Spymaster': ('Garrison', 'Legion Barracks'),
    'Armoury': ('Garrison', 'Legion Barracks', 'Transcendent Barracks', 'Smithy', 'Alchemy Lab'),
    'Smithy': ('Armoury', 'Golem Works'),
    'Golem Works': ('Smithy',),
    'Generator': ('Thaumaturge', 'Sacrificial Chamber'),
    'Synthflesh Lab': ('Garrison', 'Transcendent Barracks', 'Flesh Surgeon'),
    'Flesh Surgeon': ('Synthflesh Lab',),
    'Alchemy Lab': ('Armoury', 'Thaumaturge'),
    'Thaumaturge': ('Alchemy Lab', 'Sacrificial Chamber', 'Corruption Chamber', 'Generator'),
    'Corruption Chamber': ('Thaumaturge', 'Sacrificial Chamber'),
    'Sacrificial Chamber': ('Thaumaturge', 'Corruption Chamber', 'Generator'),
}


def partners(t: str) -> set:
    """Rooms t may sit next to without touching a path: the connect list, plus upgrade partners."""
    out = set(CONNECTS.get(t, ()))
    out |= set(UPGRADES.get(t, ()))
    out |= {k for k, ups in UPGRADES.items() if t in ups}
    return out


def upgraded_by(t: str) -> list:
    return list(UPGRADES.get(t, ()))


def upgrades(t: str) -> list:
    """Room types this one raises a tier."""
    return [k for k, ups in UPGRADES.items() if t in ups]


def can_place(g: Grid, cell, t: str):
    """(True, '') or (False, Korean reason)."""
    if not (0 <= cell[0] < N and 0 <= cell[1] < N):
        return False, '칸 밖'
    if g.taken(cell):
        return False, '이미 방이 있어'
    if t in FIXED:
        return False, '현관·석실은 옮기기로만'
    net = network(g)
    near = [nb for nb in neighbours(cell, g) if g.taken(nb)]
    on_path = any(nb in net for nb in near)
    if t == 'Path':
        return (True, '') if on_path else (False, '길은 현관에서 이어진 길 옆에만')
    if not on_path and not any(g.type_at(nb) in partners(t) for nb in near):
        return False, '길 옆이나, 등급을 주고받는 방 옆에만'
    g2 = g.copy()
    g2.cells[cell] = {'type': t, 'tier': None}
    for spot in [cell] + near:
        st = g2.type_at(spot)
        for a, b in TOO_MANY:
            if st == a and sum(1 for nb in neighbours(spot) if g2.type_at(nb) == b) > 1:
                return False, f'{kr(a)} 옆에 {kr(b)}은(는) 하나만'
    return True, ''


# ---------------------------------------------------------------------------------------------- tiers
def gen_range(tier: int) -> int:
    return int(data()['generator_range'].get(str(tier), 5))


def evaluate(g: Grid) -> dict:
    """cell -> {'type', 'tier', 'powered' (None if the room needs no power), 'gens', 'why': [Korean]}."""
    cap = max(1, min(4, g.max_tier))
    out = {}

    powered = {}

    def count(cell, kinds, only=None):
        # an upgrader that needs power and has none does not count
        return sum(1 for nb in neighbours(cell)
                   if g.type_at(nb) in kinds and powered.get(nb, True) and (only is None or only(nb)))

    def fixed_tier(cell, t):
        v = g.cells.get(cell) or {}
        return v.get('tier')

    # 1) generators (raised by Thaumaturge / Sacrificial neighbours)
    gens = {}
    for cell, v in g.cells.items():
        if v['type'] == 'Generator':
            nt, ns = count(cell, ('Thaumaturge',)), count(cell, ('Sacrificial Chamber',))
            tier = fixed_tier(cell, 'Generator') or min(cap, 1 + (nt > 0) + (ns > 0))
            gens[cell] = tier
            out[cell] = {'type': 'Generator', 'tier': tier, 'powered': None, 'gens': 0,
                         'why': [f'마석학자 {"있음" if nt else "없음"} · 희생의 방 {"있음" if ns else "없음"} '
                                 '(하나면 2등급, 둘 다면 3등급)',
                                 f'전력: 이어진 방을 따라 {gen_range(tier)}칸까지']}

    # power spreads from each generator through joined (occupied) cells, up to its range in steps; rooms that use
    # power take it but do not pass it on
    reach = {}
    for gc, gt in gens.items():
        seen, q = {gc}, deque([(gc, 0)])
        while q:
            cur, d = q.popleft()
            if d >= gen_range(gt):
                continue
            for nb in neighbours(cur):
                if nb in seen or not g.taken(nb):
                    continue
                seen.add(nb)
                reach[nb] = reach.get(nb, 0) + 1
                if g.type_at(nb) not in NEEDS_POWER:
                    q.append((nb, d + 1))

    def power(cell):
        return reach.get(cell, 0)

    powered.update({cell: power(cell) >= NEEDS_POWER[v['type']]
                    for cell, v in g.cells.items() if v['type'] in NEEDS_POWER})

    later = [c for c, v in g.cells.items() if v['type'] == 'Flesh Surgeon']
    for cell, v in [(c, v) for c, v in g.cells.items() if v['type'] != 'Flesh Surgeon'] + \
            [(c, g.cells[c]) for c in later]:
        t = v['type']
        if t == 'Generator':
            continue
        why = []
        need = NEEDS_POWER.get(t)
        gcount = power(cell) if need else 0
        on = (gcount >= need) if need else None
        if t == 'Commander':
            n = count(cell, UPGRADES[t])
            tier = 1 + (n >= 2) + (n >= 3)
            why.append(f'수비실·초월적 주둔지 이웃 {n}개 (2개=2등급, 3개=3등급)')
        elif t == 'Alchemy Lab':
            n = count(cell, UPGRADES[t])
            tier = 1 + min(2, n)
            why.append(f'마석학자 이웃 {n}개 (1개=2등급, 2개=3등급)')
        elif t in ('Garrison', 'Armoury'):
            # one of each upgrader kind counts: T2 with either, T3 with both
            a, b = UPGRADES[t]
            na, nb = count(cell, (a,)), count(cell, (b,))
            tier = 1 + (na > 0) + (nb > 0)
            why.append(f'{kr(a)} {"있음" if na else "없음"} · {kr(b)} {"있음" if nb else "없음"} (하나면 2등급, 둘 다면 3등급)')
        elif t == 'Corruption Chamber':
            ns, nt = count(cell, ('Sacrificial Chamber',)), count(cell, ('Thaumaturge',))
            tier = 1 + (ns >= 1 and nt >= 1) + (ns >= 2 and nt >= 2)
            why.append(f'희생의 방 {ns}개 · 마석학자 {nt}개 (둘 다 1개=2등급, 둘 다 2개=3등급)')
        elif t == 'Golem Works':
            tier = 1 + min(2, gcount) if on else 1
            why.append('범위 안 발전기 1개마다 +1등급 (최대 +2)')
        elif t == 'Flesh Surgeon':
            labs = [nb for nb in neighbours(cell) if g.type_at(nb) == 'Synthflesh Lab' and powered.get(nb)]
            strong = any(out.get(nb, {}).get('tier', 1) >= 2 for nb in labs)
            tier = 1 + bool(labs) + (bool(labs) and strong)
            why.append(f'전력 받는 인조육체 연구소 이웃 {len(labs)}개 (3등급은 그 연구소가 2등급 이상일 때)')
        elif t in UPGRADES:
            n = count(cell, UPGRADES[t])
            tier = BASE_TIER.get(t, 1) + n
            names = '·'.join(kr(x) for x in UPGRADES[t])
            why.append(f'{names} 이웃 {n}개' if n else f'등급 올려줄 이웃({names}) 없음')
            if any(x in NEEDS_POWER for x in UPGRADES[t]):
                why.append('(전력 없는 이웃은 등급을 못 올려줘)')
        else:
            tier = BASE_TIER.get(t, 1)
            if t in ('Spymaster', 'Sacrificial Chamber'):
                why.append('등급은 게임 안에서 올라가: 오른쪽 클릭으로 정해 줘')
        if need and on and t != 'Golem Works':
            tier += 1
            why.append('전력 받음 → +1등급')
        manual = v.get('tier')
        if manual:
            tier = manual
            why.append('등급 직접 정함')
        tier = max(BASE_TIER.get(t, 1), min(cap, tier))
        tiers = types().get(t, {}).get('tiers', {})
        if tiers:
            tier = min(tier, max(int(k) for k in tiers))
        if need:
            why.append(f'전력 닿는 발전기 {gcount}/{need}개' + ('' if on else ' → 꺼짐 (효과 없음)'))
        out[cell] = {'type': t, 'tier': tier, 'powered': on, 'gens': gcount, 'why': why}
    return out


def exposure(g: Grid, cell) -> float:
    """0..1: how soon a collapse eats this room (dead ends first)."""
    n = sum(1 for nb in neighbours(cell, g) if g.taken(nb))
    return 1.0 if n <= 1 else (0.4 if n == 2 else 0.1)


def route_steps(g: Grid) -> int:
    """Empty cells still needed to join the path network to Atziri's chamber (0 = already next to it)."""
    net = network(g)
    gate = set(gateways(g))
    if gate & net:
        return 0
    q = deque((c, 0) for c in net)
    seen = set(net)
    while q:
        cur, d = q.popleft()
        for nb in neighbours(cur):
            if nb not in seen and not g.taken(nb):
                if nb in gate:
                    return d + 1
                seen.add(nb)
                q.append((nb, d + 1))
    return 99


def score(g: Grid, goal: str, ev=None) -> float:
    _name, _idea, w, x = GOALS[goal]
    ev = ev if ev is not None else evaluate(g)
    s = 0.0
    seen_type = {}
    for cell, e in sorted(ev.items(), key=lambda kv: -kv[1]['tier']):
        t = e['type']
        k = seen_type.get(t, 0)
        seen_type[t] = k + 1
        fade = 1.0 if t in BUFF_ROOMS else round(0.9 ** k, 3)     # the same room again counts a bit less
        val = (w.get(t, 0) or VAULT_VALUE.get(t, 0)) * e['tier']
        if e['powered'] is False:
            val *= 0.3                  # does nothing yet, but works once a generator reaches it
        if e['tier'] >= 3:
            val += x.get('tier3', {}).get(t, 0)
        if t == 'Royal Access Chamber' and touches(g.atziri, cell):
            val += x.get('royal_next_to_atziri', 0)
        s += fade * val * (1 - 0.5 * exposure(g, cell) * x['collapse'] / 10)
    s -= x['route'] * min(route_steps(g), 20) / 10
    return s


def _changes(before: dict, after: dict, cell, g_before: Grid, g_after: Grid) -> list:
    notes = []
    e = after.get(cell)
    if e:
        line = f'{kr(e["type"])} {e["tier"]}등급'
        if e['powered'] is False:
            line += ' (발전기 부족 → 꺼짐)'
        notes.append(line)
    for c, a in after.items():
        if c == cell or c not in before:
            continue
        b = before[c]
        if a['tier'] != b['tier']:
            notes.append(f'옆 {kr(a["type"])} {b["tier"]}→{a["tier"]}등급')
        if b['powered'] is False and a['powered']:
            notes.append(f'{kr(a["type"])} 전력 연결')
    r0, r1 = route_steps(g_before), route_steps(g_after)
    if r1 < r0 and r0 < 99:
        notes.append(f'앗지리까지 {r0}→{r1}칸')
    return notes


def recommend(g: Grid, cards: list, goal: str, top=6, per_card=2, skip=()) -> list:
    """Best placements for the offered cards: [{'card', 'cell', 'gain', 'notes'}], best first. Cells in skip
    (read as "something there, not sure what") are never offered, before each card's best are picked."""
    skip = set(skip)
    base_ev = evaluate(g)
    base = score(g, goal, base_ev)
    found = []
    for card in dict.fromkeys(c for c in cards if c and c in types()):
        opts = []
        for r in range(N):
            for c in range(N):
                cell = (r, c)
                if cell in skip:
                    continue
                ok, _why = can_place(g, cell, card)
                if not ok:
                    continue
                g2 = g.copy()
                g2.place(cell, card)
                ev2 = evaluate(g2)
                gain = round(score(g2, goal, ev2) - base, 1)
                # tie-break: toward Atziri for paths, away from the edge for rooms
                tie = -abs(r - g.atziri[0]) - abs(c - g.atziri[1]) if card == 'Path' else -exposure(g2, cell)
                opts.append((gain, tie, cell, ev2, g2))
        opts.sort(key=lambda o: (o[0], o[1]), reverse=True)
        for gain, _tie, cell, ev2, g2 in opts[:per_card]:
            found.append({'card': card, 'cell': cell, 'gain': gain,
                          'notes': _changes(base_ev, ev2, cell, g, g2)})
    found.sort(key=lambda f: f['gain'], reverse=True)
    return found[:top]


def cell_lines(g: Grid, cell, ev=None) -> list:
    """Korean lines for the hover card of one cell."""
    t = g.type_at(cell)
    if t is None:
        return ['빈 칸']
    if t in FIXED:
        return [kr(t)] + (effects(t, 1) if t != 'Entrance' else ['여기서 시작'])
    ev = ev if ev is not None else evaluate(g)
    e = ev.get(cell) or {'tier': 1, 'why': [], 'powered': None}
    out = [f'{room_name(t, e["tier"])} ({kr(t)} {e["tier"]}등급)']
    out += effects(t, e['tier'])
    out += e['why']
    ex = exposure(g, cell)
    if ex >= 1.0:
        out.append('막다른 방: 붕괴 때 먼저 사라질 수 있어')
    return out


# ---------------------------------------------------------------------------------------------- save
def _file():
    return paths.user_dir() / 'temple.json'


def load() -> dict:
    """{'grid': Grid, 'cards': [type or ''] * 6, 'goal': str, 'unsure': {cells read as unknown}}"""
    try:
        d = json.loads(_file().read_text(encoding='utf-8'))
    except (OSError, ValueError):
        d = {}
    cards = [c if c in types() else '' for c in (d.get('cards') or [])][:6]
    cards += [''] * (6 - len(cards))
    goal = d.get('goal') if d.get('goal') in GOALS else 'atziri'
    grid = Grid.from_dict(d.get('grid') or {})
    unsure = set()
    for cell in d.get('unsure') or []:
        try:
            r, c = int(cell[0]), int(cell[1])
        except (TypeError, ValueError, IndexError):
            continue
        if 0 <= r < N and 0 <= c < N and not grid.taken((r, c)):
            unsure.add((r, c))
    return {'grid': grid, 'cards': cards, 'goal': goal, 'unsure': unsure}


def save(grid: Grid, cards: list, goal: str, unsure=()):
    p = _file()
    tmp = p.with_suffix('.tmp')
    tmp.write_text(json.dumps({'grid': grid.to_dict(), 'cards': list(cards), 'goal': goal,
                               'unsure': sorted([list(c) for c in unsure])},
                              ensure_ascii=False), encoding='utf-8')
    tmp.replace(p)
