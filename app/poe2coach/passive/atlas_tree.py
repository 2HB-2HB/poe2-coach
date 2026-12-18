"""The 1.0 atlas passive tree (main tree + league trees): nodes, links, Korean text, and a saved plan.

Data: data/atlas_tree.json, from poe2db.tw's 1.0 atlas tree extract (node places are worked out from the game's
group + orbit numbers). Every tree has its own free "시작" node; a node can be taken when it links to a taken
node or to a start. Nothing here reads the game.
"""
from __future__ import annotations

import json
from collections import deque
from dataclasses import dataclass, field

from .. import paths

TREE_KO = {'core': '메인 아틀라스', 'abyss': '심연', 'breach': '균열', 'delirium': '환영', 'expedition': '탐험',
           'ritual': '의식', 'temple': '사원', 'unique_maps': '고유 지도'}
PLAN_FILE = 'atlas_plan.json'


@dataclass
class ANode:
    key: str
    tree: str
    kind: str                 # small / notable / keystone
    name: str
    name_en: str
    stats: list
    unlock: str
    area_level: int | None
    x: float
    y: float
    icon: str | None = None
    start: bool = False
    choices: list = field(default_factory=list)


class AtlasTree:
    def __init__(self, data: dict):
        self.meta = data.get('meta', {})
        self.points = {p['tree']: p.get('points') for p in data.get('point_sources', [])}
        self.tree_names = {p['tree']: p.get('name_kr') or TREE_KO.get(p['tree'], p['tree'])
                           for p in data.get('point_sources', [])}
        self.nodes = {}
        for n in data['nodes']:
            u = n.get('unlock') or {}
            name = n.get('name_kr') or n.get('name_en') or n['skill']
            self.nodes[n['skill']] = ANode(
                n['skill'], n['tree'], n.get('type') or 'small', name, n.get('name_en') or '',
                n.get('stats_kr') or n.get('stats_en') or [], u.get('requires_kr') or u.get('requires_en') or '',
                u.get('area_level'), float(n['x']), float(n['y']), n.get('icon'), start=name == '시작',
                choices=n.get('multi_choice') or [])
        self.adj = {k: set() for k in self.nodes}
        for a, b in data.get('edges', []):
            if a in self.nodes and b in self.nodes:
                self.adj[a].add(b)
                self.adj[b].add(a)
        self.starts = {k for k, n in self.nodes.items() if n.start}

    def trees(self):
        order = ['core', 'abyss', 'breach', 'delirium', 'expedition', 'ritual', 'temple', 'unique_maps']
        have = {n.tree for n in self.nodes.values()}
        return [t for t in order if t in have] + sorted(have - set(order))

    def name_of(self, tree):
        return self.tree_names.get(tree) or TREE_KO.get(tree, tree)

    def connected(self, plan) -> set:
        """The planned nodes that still link to a start (starts left out)."""
        seen = set(self.starts)
        q = deque(self.starts)
        plan = set(plan)
        while q:
            k = q.popleft()
            for m in self.adj.get(k, ()):
                if m in plan and m not in seen:
                    seen.add(m)
                    q.append(m)
        return seen - self.starts

    def path_to(self, plan, key):
        """Shortest list of nodes to take so that `key` links to the plan (or a start)."""
        have = set(plan) | self.starts
        if key in have:
            return []
        prev = {key: None}
        q = deque([key])
        while q:
            k = q.popleft()
            for m in self.adj.get(k, ()):
                if m in prev:
                    continue
                prev[m] = k
                if m in have:
                    out, cur = [], k
                    while cur is not None:
                        out.append(cur)
                        cur = prev[cur]
                    return out
                q.append(m)
        return None

    def toggle(self, plan, key) -> set:
        plan = set(plan)
        if key in self.starts or self.nodes[key].tree == 'unique_maps':     # free when the map is entered
            return plan
        if key in plan:
            return self.connected(plan - {key})
        path = self.path_to(plan, key)
        return plan | set(path or [])

    def add_order(self, order, plan, key) -> list:
        """The take order after clicking `key`: new path nodes go to the end in path order (nearest first),
        dropped nodes leave the list."""
        path = self.path_to(plan, key) or []
        new = self.toggle(plan, key)
        out = [k for k in order if k in new]
        out += [k for k in path if k in new and k not in out]
        out += sorted(k for k in new if k not in out)
        return out

    def used(self, plan, tree):
        return sum(1 for k in plan if k in self.nodes and self.nodes[k].tree == tree and k not in self.starts)


_TREE = None


def load() -> AtlasTree:
    global _TREE
    if _TREE is None:
        _TREE = AtlasTree(json.loads((paths.DATA / 'atlas_tree.json').read_text(encoding='utf-8')))
    return _TREE


def load_order(league='') -> list:
    """Planned nodes in the order they were taken (files from before 1.0.79 hold them sorted)."""
    try:
        d = json.loads((paths.user_dir() / PLAN_FILE).read_text(encoding='utf-8'))
    except (OSError, ValueError):
        return []
    return list(dict.fromkeys(d.get(league or 'default', [])))


def load_plan(league='') -> set:
    return set(load_order(league))


def save_plan(plan, league=''):
    f = paths.user_dir() / PLAN_FILE
    try:
        d = json.loads(f.read_text(encoding='utf-8'))
    except (OSError, ValueError):
        d = {}
    d[league or 'default'] = list(plan) if isinstance(plan, list) else sorted(plan)   # a list keeps the take order
    f.parent.mkdir(parents=True, exist_ok=True)
    f.write_text(json.dumps(d, ensure_ascii=False, indent=1), encoding='utf-8')
