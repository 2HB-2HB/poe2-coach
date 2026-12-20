"""In what order to take a build's passives.

Builds don't store a click order, only a set of nodes per stage ('Levels 1 to 14', ...). The order here is:
stage by stage (earlier stage first), and inside a stage the path to the NEAREST notable or keystone first
(every node taken touches the tree you already have), then the small nodes left over. This is a guess at a
sensible order, not the guide author's own; the panel says so.
"""
from __future__ import annotations

from collections import deque


def _path(tree, have, allowed, walls):
    """Shortest walk from `have` into `allowed` ending on the nearest important node: {node: prev}."""
    prev = {n: None for n in have}
    q = deque(sorted(have))
    while q:
        n = q.popleft()
        for m in sorted(tree.adj.get(n, ())):
            if m in prev or m in walls or m not in allowed:
                continue
            prev[m] = n
            q.append(m)
    return prev


def take_order(tree, cls, stages) -> list[tuple[str, int]]:
    """[(node, stage number from 1)] in a takeable order. `stages` = [set of nodes per stage], earliest first.
    A node that a later stage drops (respec) keeps its first number; nodes that can't connect are left out."""
    start = tree.start_of(cls)
    walls = set(tree.starts.values()) - {start}
    have = {start}
    out = []
    for si, nodes in enumerate(stages, 1):
        todo = {str(n) for n in nodes if str(n) in tree.adj} - have
        while todo:
            prev = _path(tree, have, todo | have, walls)
            reach = [n for n in todo if n in prev]
            if not reach:
                break                                   # rest does not connect to what we have
            nodes_ = tree.nodes
            big = [n for n in reach if nodes_.get(n) is not None and (nodes_[n].notable or nodes_[n].keystone)]
            if big:
                # nearest notable/keystone: walk back to the tree, take that path in order
                def depth(n):
                    d = 0
                    while prev[n] is not None:
                        n, d = prev[n], d + 1
                    return d
                goal = min(big, key=lambda n: (depth(n), n))
                path = []
                n = goal
                while n not in have:
                    path.append(n)
                    n = prev[n]
                for n in reversed(path):
                    out.append((n, si))
                    have.add(n)
                    todo.discard(n)
            else:
                n = min((n for n in reach if prev[n] in have), key=lambda n: n)
                out.append((n, si))
                have.add(n)
                todo.discard(n)
    return out


def branches(tree, cls, seq) -> list[dict]:
    """The take order cut into "갈래길" (user 2026-12-20, from their sketch): a branch runs on while each node
    continues from the one taken just before it; a node that starts from somewhere else opens a new branch.
    Short pieces with no notable/keystone (filler nodes) join the branch they hang off instead of getting their
    own number. Returns [{'nodes': [...] in take order, 'stage': n, 'tip': key of its last notable/keystone (else
    last node), 'parent': node it starts from}] in take order; numbers = position + 1."""
    start = tree.start_of(cls)
    nodes = tree.nodes

    def big(k):
        n = nodes.get(k)
        return n is not None and (n.notable or n.keystone)

    have = [start]
    pieces = []
    for k, st in seq:
        adj = tree.adj.get(k, ())
        prev = have[-1]
        if pieces and prev in adj and pieces[-1]['stage'] == st:
            pieces[-1]['nodes'].append(k)
        else:
            parent = next((h for h in reversed(have) if h in adj), start)
            pieces.append({'nodes': [k], 'stage': st, 'parent': parent})
        have.append(k)
    owner = {start: None}
    out = []
    for p in pieces:
        host = owner.get(p['parent'])
        # filler, or the very next piece forking off the branch just made (same area, one number for both)
        if host is not None and ((not any(big(k) for k in p['nodes']) and len(p['nodes']) <= 3)
                                 or (out and host is out[-1] and host['stage'] == p['stage']
                                     and sum(map(big, host['nodes'])) < 2)):
            host['nodes'].extend(p['nodes'])                 # filler: same colour as the branch it hangs off
            for k in p['nodes']:
                owner[k] = host
            continue
        out.append(p)
        for k in p['nodes']:
            owner[k] = p
    for p in out:
        bigs = [k for k in p['nodes'] if big(k)]
        p['tip'] = bigs[-1] if bigs else p['nodes'][-1]
    return out
