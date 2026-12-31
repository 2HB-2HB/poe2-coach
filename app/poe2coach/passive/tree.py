"""Official POE2 1.0 passive tree (grindinggear/poe2-skilltree-export, 1.0.1 data) and path finding."""
from __future__ import annotations

import difflib
import hashlib
import json
import math
import urllib.request
from collections import deque
from dataclasses import dataclass
from pathlib import Path

from .. import datastore

# 1.0.1 tree (main 1a72b08, 2026-12-31: 38 new nodes, 49 changed stat lines vs the 1.0.0 tag; PoB2 v0.28.0 has the
# same nodes). The file keeps its old name tree-1.0.0.json so every path stays the same.
TREE_URL = ('https://raw.githubusercontent.com/grindinggear/poe2-skilltree-export/'
            '1a72b08b75823aae3110523a81f164a99511e7e7/data.json')
TREE_SHA = '568b170cc9eccdefd9a83aef051d8e047eafca1badd6016e0e77e22a839e4e9b'
TREE_SHAS = {TREE_SHA,
             '765bcfa6f95d7361d8f0dbd820a38b32fe0a02ecf616bfbac75eba4b8e0f5966'}   # 1.0.0 tag (older installs)
LIMIT = 12_000_000
CLASS_KO = dict(zip(
    ('Marauder', 'Witch', 'Ranger', 'Duelist', 'Shadow', 'Templar', 'Warrior', 'Sorceress', 'Huntress',
     'Mercenary', 'Monk', 'Druid'),
    ('머라우더', '위치', '레인저', '듀얼리스트', '쉐도우', '템플러', '워리어', '소서리스', '헌트리스',
     '머서너리', '몽크', '드루이드')))
SKIP = ('ascendancyId', 'isMastery', 'isBlighted', 'isMultipleChoiceOption', 'isMultipleChoiceVariant',
        'unlockConstraint', 'isFree')


def arc_between(tree, a, b):
    """(cx, cy, r, start_deg, extent_deg) when a and b sit on the same orbit of the same group (the game draws
    those links as curves), else None. Angles follow Tk: degrees counter-clockwise from 3 o'clock, y up."""
    curves = getattr(tree, '_curves', None)
    if curves is None:
        curves = {}
        for k, r in (tree.raw or {}).items():
            for cn in (r.get('connections') or []) if isinstance(r, dict) else ():
                if not isinstance(cn, dict):
                    continue
                if cn.get('orbit') and 'orbitX' in cn and 'orbitY' in cn:
                    curves[(str(k), str(cn.get('to')))] = (float(cn['orbitX']), float(cn['orbitY']))
                elif not cn.get('orbit'):
                    curves[(str(k), str(cn.get('to')))] = 'straight'       # the data says: a straight line
        try:
            tree._curves = curves
        except AttributeError:
            pass
    c = curves.get((a, b)) or curves.get((b, a))
    if c == 'straight':
        return None
    if c is not None and a in tree.nodes and b in tree.nodes:   # 1.0 data: curved link with its own centre
        na, nb = tree.nodes[a], tree.nodes[b]
        cx, cy = c
        r1, r2 = math.hypot(na.x - cx, na.y - cy), math.hypot(nb.x - cx, nb.y - cy)
        if r1 > 1 and abs(r1 - r2) <= max(3.0, r1 * 0.02):
            t1 = math.degrees(math.atan2(-(na.y - cy), na.x - cx))
            t2 = math.degrees(math.atan2(-(nb.y - cy), nb.x - cx))
            ext = (t2 - t1 + 180) % 360 - 180
            if abs(ext) >= 0.5:
                return cx, cy, (r1 + r2) / 2, t1, ext
    ra, rb = tree.raw.get(a) or {}, tree.raw.get(b) or {}
    g = ra.get('group')
    if g is None or g != rb.get('group') or not ra.get('orbit') or ra.get('orbit') != rb.get('orbit'):
        return None
    grp = tree.groups.get(str(g))
    if not grp or 'x' not in grp:
        return None
    na, nb = tree.nodes[a], tree.nodes[b]
    cx, cy = float(grp['x']), float(grp['y'])
    r1, r2 = math.hypot(na.x - cx, na.y - cy), math.hypot(nb.x - cx, nb.y - cy)
    if r1 < 1 or abs(r1 - r2) > max(2.0, r1 * 0.02):
        return None
    t1 = math.degrees(math.atan2(-(na.y - cy), na.x - cx))
    t2 = math.degrees(math.atan2(-(nb.y - cy), nb.x - cx))
    ext = (t2 - t1 + 180) % 360 - 180          # the short way round
    if abs(ext) < 0.5:
        return None
    return cx, cy, (r1 + r2) / 2, t1, ext


def edge_points(tree, a, b, step=40.0):
    """World points along the game's line from node a to node b (the curve when both sit on one orbit),
    about `step` world units apart, ends included. For drawing the route on top of the game."""
    na, nb = tree.nodes[a], tree.nodes[b]
    arc = arc_between(tree, a, b)
    if arc:
        cx, cy, r, t1, ext = arc
        n = max(1, int(abs(math.radians(ext)) * r / step))
        out = []
        for i in range(n + 1):
            t = math.radians(t1 + ext * i / n)
            out.append((cx + r * math.cos(t), cy - r * math.sin(t)))
        return out
    d = math.hypot(nb.x - na.x, nb.y - na.y)
    n = max(1, int(d / step))
    return [(na.x + (nb.x - na.x) * i / n, na.y + (nb.y - na.y) * i / n) for i in range(n + 1)]


def download(path: Path) -> 'Tree':
    with urllib.request.urlopen(urllib.request.Request(TREE_URL, headers={'User-Agent': 'POE2-Coach'}), timeout=30) as r:
        raw = r.read(LIMIT + 1)
    tree = from_bytes(raw)
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix('.tmp')
    tmp.write_bytes(raw)
    tmp.replace(path)
    return tree


def load(path: Path) -> 'Tree':
    return from_bytes(Path(path).read_bytes())


def from_bytes(raw: bytes) -> 'Tree':
    if len(raw) > LIMIT or hashlib.sha256(raw).hexdigest() not in TREE_SHAS:
        raise ValueError('공식 패시브 트리 파일과 달라요. 다시 받아 주세요.')
    return Tree(json.loads(raw))


SOCKET_WORDS = ('소켓', '주얼', '쥬얼', '주얼소켓', '쥬얼소켓', '보석소켓', 'jewel', 'socket', 'jewelsocket')


@dataclass(frozen=True)
class Node:
    key: str            # numeric id as string (same as PoB "nodes" list)
    ident: str          # PassiveSkills id (for the game's Build Planner)
    name: str
    ko: str
    x: float
    y: float
    notable: bool
    keystone: bool
    stats: tuple
    socket: bool = False   # jewel socket (game data isJewelSocket; English name "[Jewel] Socket")

    @property
    def label(self):
        if self.socket:                      # game data names some '주얼 슬롯', most none ("[Jewel] Socket")
            return '주얼 소켓'
        return self.ko or self.name or self.key


class Tree:
    def __init__(self, data: dict):
        if data.get('tree') != 'Default' or not isinstance(data.get('nodes'), dict):
            raise ValueError('공식 기본 패시브 트리 데이터가 아니에요.')
        self.classes = [c.get('name', '') for c in data['classes']]
        self.groups = data.get('groups') if isinstance(data.get('groups'), dict) else {}
        self.raw_classes = data['classes']
        ko = datastore.passive_ko()
        self.raw = {k: v for k, v in data['nodes'].items() if k.isdecimal()}
        self.starts = {}
        for k, v in self.raw.items():
            for i in v.get('classStartIndex', []) or []:
                self.starts[int(i)] = k
        self.nodes = {}
        for k, v in self.raw.items():
            if 'x' not in v or 'y' not in v:
                continue
            self.nodes[k] = Node(k, v.get('id') or '', v.get('name') or '', ko.get(k, ''), float(v['x']), float(v['y']),
                                 bool(v.get('isNotable')), bool(v.get('isKeystone')), tuple(v.get('stats') or ()),
                                 bool(v.get('isJewelSocket')))
        self.ident_to_key = {v['id']: k for k, v in self.raw.items() if isinstance(v.get('id'), str)}
        normal = {k for k, v in self.raw.items() if not any(v.get(s) for s in SKIP)}
        self.normal = normal
        adj = {}
        for a in normal:
            v = self.raw[a]
            for b in (v.get('in') or []) + (v.get('out') or []):
                if b in normal and a != b:
                    adj.setdefault(a, set()).add(b)
                    adj.setdefault(b, set()).add(a)
        self.adj = adj

    def start_of(self, class_name: str) -> str:
        idx = [i for i, c in enumerate(self.classes) if c.casefold() == (class_name or '').casefold()]
        if len(idx) != 1 or idx[0] not in self.starts:
            raise ValueError(f'직업 "{class_name}"의 트리 시작점을 찾지 못했어요.')
        return self.starts[idx[0]]

    def reachable_allocated(self, class_name, allocated):
        """Allocated nodes connected to this class's start (other class starts are walls)."""
        start = self.start_of(class_name)
        walls = set(self.starts.values()) - {start}
        alloc = {str(n) for n in allocated} | {start}
        seen = {start}
        q = deque([start])
        while q:
            n = q.popleft()
            for m in self.adj.get(n, ()):
                if m in alloc and m not in seen and m not in walls:
                    seen.add(m)
                    q.append(m)
        return seen

    def path_to(self, class_name, allocated, target):
        """Shortest list of new nodes from the current allocation to `target` (not including allocated ones)."""
        start = self.start_of(class_name)
        walls = set(self.starts.values()) - {start}
        have = self.reachable_allocated(class_name, allocated)
        target = str(target)
        if target in have:
            return []
        prev = {n: None for n in have}
        q = deque(sorted(have))
        while q:
            n = q.popleft()
            for m in sorted(self.adj.get(n, ())):
                if m in prev or m in walls:
                    continue
                prev[m] = n
                if m == target:
                    out = [m]
                    while prev[out[-1]] not in have:
                        out.append(prev[out[-1]])
                    return list(reversed(out))
                q.append(m)
        return None

    def plan_towards(self, class_name, allocated, goal_nodes, points=10):
        """Order the goal build's nodes so each new node touches something already taken (BFS from current)."""
        have = self.reachable_allocated(class_name, allocated)
        goal = {str(n) for n in goal_nodes} - have
        order = []
        frontier = set(have)
        changed = True
        while changed and goal:
            changed = False
            # nearest-first: prefer goal nodes adjacent to the current frontier, cheapest first
            adjacent = sorted(n for n in goal if self.adj.get(n, set()) & frontier)
            if adjacent:
                n = adjacent[0]
                order.append(n)
                frontier.add(n)
                goal.discard(n)
                changed = True
        return {'steps': order[:points], 'remaining': len(order), 'unreachable': sorted(goal)}

    def find(self, text):
        """Find nodes by Korean or English name: exact, then contains, then close spellings (user typed "soket").
        Socket words (소켓, 주얼/쥬얼, jewel, socket and near misspellings) find the jewel sockets."""
        t = (text or '').strip().casefold()
        if not t:
            return []
        norm = [n for n in self.nodes.values() if n.key in self.normal]
        squash = t.replace(' ', '')
        if squash in SOCKET_WORDS or difflib.get_close_matches(squash, SOCKET_WORDS, n=1, cutoff=0.75):
            return sorted((n for n in norm if n.socket), key=lambda n: (n.y, n.x))
        exact = [n for n in norm if t in (n.name.casefold(), n.ko.casefold())]
        if exact:
            return exact
        found = [n for n in norm if (n.notable or n.keystone) and (t in n.name.casefold() or t in n.ko.casefold())]
        if found:
            return found[:30]
        found = [n for n in norm if t in n.name.casefold() or t in n.ko.casefold()]
        if found:
            return found[:30]
        # close spellings of a notable / keystone name (Korean or English)
        names = {}
        for n in norm:
            if n.notable or n.keystone:
                for nm in (n.ko.casefold(), n.name.casefold()):
                    if nm:
                        names.setdefault(nm, []).append(n)
        close = difflib.get_close_matches(t, list(names), n=5, cutoff=0.7)
        return [n for nm in close for n in names[nm]][:30]

    def anchors_near(self, keys, count=3):
        """Three well-spread notable nodes near the route, used to line the overlay up with the game."""
        pts = [self.nodes[k] for k in keys if k in self.nodes]
        if not pts:
            raise ValueError('경로가 비어 있어요.')
        cx = sum(p.x for p in pts) / len(pts)
        cy = sum(p.y for p in pts) / len(pts)
        names = {}
        for n in self.nodes.values():
            names[n.label] = names.get(n.label, 0) + 1
        near = sorted((n for n in self.nodes.values() if n.notable and n.ko and n.key in self.normal
                       and names[n.label] == 1
                       and abs(n.x - cx) < 2600 and abs(n.y - cy) < 2600),
                      key=lambda n: math.hypot(n.x - cx, n.y - cy))[:40]
        if len(near) < 3:
            raise ValueError('근처에 기준으로 쓸 특출 노드가 부족해요.')
        best = None
        for i in range(len(near)):
            for j in range(i + 1, len(near)):
                for k in range(j + 1, len(near)):
                    a, b, c = near[i], near[j], near[k]
                    area = abs((b.x - a.x) * (c.y - a.y) - (c.x - a.x) * (b.y - a.y))
                    span = max(math.hypot(b.x - a.x, b.y - a.y), math.hypot(c.x - a.x, c.y - a.y))
                    if span > 3200:
                        continue
                    if best is None or area > best[0]:
                        best = (area, [a, b, c])
        if best is None:
            raise ValueError('기준 노드를 고르지 못했어요.')
        return best[1]

    def class_ko(self, class_name):
        return CLASS_KO.get((class_name or '').title(), class_name or '내 직업')

    def calibration_refs(self, class_name, allocated, route=(), limit=8):
        """Points the player can always find, best first: the class portrait centre, then notables already
        taken (lit gold in game), then Korean-named notables near the route (findable with the game's search box).

        Returns [{'label', 'xy', 'hint', 'kind', 'key'}]. Only Korean names are used.
        """
        start = self.start_of(class_name)
        s = self.nodes[start]
        cls = self.class_ko(class_name)
        # In game the class portrait circle is drawn over the middle of the tree: its centre is world (0, 0),
        # and the class start node (marked with a cross) sits on the circle's rim (checked on a 1.0 screenshot).
        refs = [{'key': '', 'xy': (0.0, 0.0), 'kind': 'centre', 'label': f'{cls} 초상화 원의 한가운데',
                 'hint': f'트리에서 {cls} 그림이 들어 있는 큰 원의 정가운데예요. 대충 눌러도 돼요. '
                         '게임 설명창이 가리면 신경 쓰지 말고 그 위를 눌러요.'},
                {'key': start, 'xy': (s.x, s.y), 'kind': 'start', 'label': '초상화 테두리의 시작 노드',
                 'hint': '초상화 원 테두리에 붙어 있는 ✕ 모양 노드예요. 내가 찍은 길이 여기서 시작돼요.'}]
        counts = {}
        for n in self.nodes.values():
            if n.ko:
                counts[n.ko] = counts.get(n.ko, 0) + 1
        have = self.reachable_allocated(class_name, allocated) - {start}

        def ok(n):
            return n.ko and counts.get(n.ko) == 1 and (n.notable or n.keystone) and n.key in self.normal

        taken = [self.nodes[k] for k in have if k in self.nodes and ok(self.nodes[k])]
        taken.sort(key=lambda n: -math.hypot(n.x - s.x, n.y - s.y))
        # spread: farthest first, then ones not too close to what is already picked
        picked = []
        for n in taken:
            if all(math.hypot(n.x - m.x, n.y - m.y) > 700 for m in picked):
                picked.append(n)
        for n in picked[:4]:
            refs.append({'key': n.key, 'xy': (n.x, n.y), 'kind': 'taken', 'label': n.ko,
                         'hint': f'이미 찍은 특출 노드라 금색으로 빛나요. 안 보이면 게임 트리 오른쪽 위 검색창에 '
                                 f'"{n.ko}"를 치면 반짝여요.'})
        route = [str(k) for k in route if str(k) in self.nodes]
        if route:
            cx = sum(self.nodes[k].x for k in route) / len(route)
            cy = sum(self.nodes[k].y for k in route) / len(route)
            near = sorted((n for n in self.nodes.values() if ok(n) and n.key not in have),
                          key=lambda n: math.hypot(n.x - cx, n.y - cy))
            for n in near[:6]:
                if len(refs) >= limit:
                    break
                if all(math.hypot(n.x - r['xy'][0], n.y - r['xy'][1]) > 500 for r in refs):
                    refs.append({'key': n.key, 'xy': (n.x, n.y), 'kind': 'search', 'label': n.ko,
                                 'hint': f'게임 트리 오른쪽 위 검색창에 "{n.ko}"를 치면 그 노드가 반짝여요.'})
        return refs[:limit]

    def dots_near(self, allocated_keys, center, radius):
        """Every node within radius of center: [((x, y), kind)] kind = 'taken' | 'notable' | 'node' | 'start'."""
        cx, cy = center
        taken = {str(k) for k in allocated_keys}
        starts = set(self.starts.values())
        out = []
        for n in self.nodes.values():
            if abs(n.x - cx) > radius or abs(n.y - cy) > radius:
                continue
            raw = self.raw.get(n.key, {})
            if raw.get('ascendancyId'):
                continue
            kind = ('start' if n.key in starts else 'taken' if n.key in taken
                    else 'notable' if (n.notable or n.keystone) else 'node')
            out.append(((n.x, n.y), kind))
        return out

    def taken_edges(self, allocated_keys):
        """Lines between taken nodes (and the class start) for the little preview map."""
        keys = {str(k) for k in allocated_keys}
        out = []
        for a in keys:
            for b in self.adj.get(a, ()):
                if b in keys and a < b and a in self.nodes and b in self.nodes:
                    out.append(((self.nodes[a].x, self.nodes[a].y), (self.nodes[b].x, self.nodes[b].y)))
        return out

    def edge_points(self, a, b, count=5):
        """World points along the line the game draws between nodes a and b: an arc when both sit on the same
        orbit ring of one group, else a straight line. Ends excluded (the node icons cover them)."""
        na, nb = self.nodes[a], self.nodes[b]
        fr = [(i + 1) / (count + 1) for i in range(count)]
        arc = arc_between(self, a, b)                      # curved links (own centre in the 1.0 data, or ring)
        if arc:
            cx, cy, r, t1, ext = arc
            return [(cx + r * math.cos(math.radians(t1 + ext * f)), cy - r * math.sin(math.radians(t1 + ext * f)))
                    for f in fr]
        return [(na.x + (nb.x - na.x) * f, na.y + (nb.y - na.y) * f) for f in fr]
