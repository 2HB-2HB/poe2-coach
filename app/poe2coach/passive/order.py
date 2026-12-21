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


def from_lists(tree, cls, lists) -> list[tuple[str, int]]:
    """The guide's OWN order: game Build Planner files list their passives in the order the author put them in
    (checked on a 6-file leveling guide: nearly every node touches the ones before it). `lists` = [[node keys in
    file order] per stage, earliest stage first]. A node that doesn't touch the tree yet waits until it does
    (keeps the file order otherwise); nodes that never connect are left out. -> [(node, stage number)]."""
    start = tree.start_of(cls)
    walls = set(tree.starts.values()) - {start}
    have = {start}
    out = []
    for si, keys in enumerate(lists, 1):
        wait = [k for k in dict.fromkeys(str(k) for k in keys) if k in tree.adj and k not in have and k not in walls]
        moved = True
        while wait and moved:
            moved = False
            rest = []
            for k in wait:
                if tree.adj.get(k, set()) & have:
                    out.append((k, si))
                    have.add(k)
                    moved = True
                else:
                    rest.append(k)
            wait = rest
    return out


def parents(tree, cls, keys) -> dict:
    """Shortest-path parent of each node from the class start, walking only through `keys` (the build's nodes)."""
    start = tree.start_of(cls)
    keys = set(keys) | {start}
    par = {start: None}
    q = deque([start])
    while q:
        n = q.popleft()
        for m in sorted(tree.adj.get(n, ())):
            if m in keys and m not in par:
                par[m] = n
                q.append(m)
    return par


def outward(tree, cls, seq) -> list[tuple[str, int]]:
    """Make an order read outward along the drawn tree (user 2026-12-20: "a node can't come before the one it
    hangs off"): each node waits until its shortest-path parent from the start is placed; otherwise the given
    order (guide file / stage order) is kept. A parent pulled forward takes the stage of the node that needed it."""
    par = parents(tree, cls, [k for k, _s in seq])
    start = tree.start_of(cls)
    placed = {start}
    out = []
    stage_of = {}
    for k, st in seq:
        stage_of.setdefault(k, st)

    def place(k, st):
        chain = []
        while k is not None and k not in placed and k in par:
            chain.append(k)
            k = par[k]
        for n in reversed(chain):
            placed.add(n)
            out.append((n, min(stage_of.get(n, st), st)))

    for k, st in seq:
        if k not in placed and k in par:
            place(k, st)
    return out


def final_order(tree, cls, seq, keep, have=()) -> tuple[list, dict]:
    """The order as the user will SEE it (user 2026-12-21: "여전히 빌드순서가 이상해"): only the nodes that end up in
    the build (`keep`; nodes a guide stage takes and a later stage refunds are dropped, so a node can't look reached
    through something that isn't drawn). Each node is placed once it touches the placed set (start + nodes before
    it), keeping the given order otherwise. Its parent = the most recently placed neighbour, so along every drawn
    parent link the number goes up by construction. `have` = nodes already taken that get no number (my real
    tree outside the build): they count as placed from the start. -> ([(node, stage)], {node: parent})."""
    start = tree.start_of(cls)
    keep = set(keep)
    stage_of = {}
    wait = []
    for k, st in seq:
        if k in keep and k not in stage_of:
            stage_of[k] = st
            wait.append(k)
    placed = {start: 0}
    for k in have:
        placed.setdefault(k, 0)
    out, par = [], {}
    pending = []

    def take(k):
        near = [m for m in tree.adj.get(k, ()) if m in placed]
        if not near:
            return False
        par[k] = max(near, key=lambda m: placed[m])
        placed[k] = len(placed)
        out.append((k, stage_of[k]))
        return True

    for k in wait:
        if not take(k):
            pending.append(k)
            continue
        moved = True
        while moved and pending:                    # anything that was waiting for this node goes right after it
            moved = False
            for j, w in enumerate(pending):
                if take(w):
                    del pending[j]
                    moved = True
                    break
    return out, par
