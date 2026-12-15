"""Official POE2 1.0 passive tree (grindinggear/poe2-skilltree-export 1.0.0) and path finding."""
from __future__ import annotations

import hashlib
import json
import math
import urllib.request
from collections import deque
from dataclasses import dataclass
from pathlib import Path

from .. import datastore

TREE_URL = 'https://raw.githubusercontent.com/grindinggear/poe2-skilltree-export/1.0.0/data.json'
TREE_SHA = '765bcfa6f95d7361d8f0dbd820a38b32fe0a02ecf616bfbac75eba4b8e0f5966'
LIMIT = 12_000_000
CLASS_KO = dict(zip(
    ('Marauder', 'Witch', 'Ranger', 'Duelist', 'Shadow', 'Templar', 'Warrior', 'Sorceress', 'Huntress',
     'Mercenary', 'Monk', 'Druid'),
    ('머라우더', '위치', '레인저', '듀얼리스트', '쉐도우', '템플러', '워리어', '소서리스', '헌트리스',
     '머서너리', '몽크', '드루이드')))
SKIP = ('ascendancyId', 'isMastery', 'isBlighted', 'isMultipleChoiceOption', 'isMultipleChoiceVariant',
        'unlockConstraint', 'isFree')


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
    if len(raw) > LIMIT or hashlib.sha256(raw).hexdigest() != TREE_SHA:
        raise ValueError('공식 1.0.0 패시브 트리 파일과 달라요. 다시 받아 주세요.')
    return Tree(json.loads(raw))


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

    @property
    def label(self):
        return self.ko or self.name or self.key


class Tree:
    def __init__(self, data: dict):
        if data.get('tree') != 'Default' or not isinstance(data.get('nodes'), dict):
            raise ValueError('공식 기본 패시브 트리 데이터가 아니에요.')
        self.classes = [c.get('name', '') for c in data['classes']]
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
                                 bool(v.get('isNotable')), bool(v.get('isKeystone')), tuple(v.get('stats') or ()))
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
        """Find nodes by Korean or English name (exact, then contains)."""
        t = (text or '').strip().casefold()
        if not t:
            return []
        exact = [n for n in self.nodes.values() if n.key in self.normal and t in (n.name.casefold(), n.ko.casefold())]
        if exact:
            return exact
        return [n for n in self.nodes.values() if n.key in self.normal and (n.notable or n.keystone)
                and (t in n.name.casefold() or t in n.ko.casefold())][:30]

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
        near = sorted((n for n in self.nodes.values() if n.notable and n.key in self.normal and names[n.label] == 1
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
