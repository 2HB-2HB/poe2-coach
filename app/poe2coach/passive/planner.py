"""In-app "what if" tree: plan edits on top of the real tree, and PoB2 comparisons (pure logic, no Tk)."""
from collections import deque

# stats shown for a tree change: (PoB key, Korean name, percent change?)
DELTA_STATS = [('CombinedDPS', '딜(DPS)', True), ('TotalEHP', '실질 생존력(EHP)', True), ('Life', '생명력', False),
               ('EnergyShield', '에너지 보호막', False), ('Spirit', '정신력', False),
               ('FireResist', '화염 저항', False), ('ColdResist', '냉기 저항', False),
               ('LightningResist', '번개 저항', False), ('ChaosResist', '혼돈 저항', False)]


def connected(tree, cls, nodes) -> set:
    """Only the nodes that still connect to the class start (start itself left out)."""
    start = tree.start_of(cls)
    return tree.reachable_allocated(cls, nodes) - {start}


def tidy(tree, cls, nodes, gap=3, small=4, main_min=5):
    """A SUGGESTION for a tree read from the screen (never applied without the user's OK):
    - fill: a piece not connected to the class start that is at most `gap` empty nodes away, when exactly one
      shortest connection exists (two equally short ways = we cannot know which one, so nothing is guessed);
    - loose: small pieces (<= `small` nodes) that stay unconnected. Often a false hit, but a From Nothing jewel
      lets a real character take nodes far from the start, so these are only listed, never removed here.
    Nothing is listed as loose while the start piece is still tiny (then we cannot tell which piece is real).
    Returns (filled_nodes, added, loose): filled_nodes = nodes + added (loose ones still in)."""
    nodes = {str(n) for n in nodes}
    other = {n for n in nodes if n not in tree.normal}   # ascendancy etc.: not part of the walk, left alone
    nodes -= other
    start = tree.start_of(cls)
    walls = set(tree.starts.values()) - {start}
    main = tree.reachable_allocated(cls, nodes)
    added, unsure = set(), set()
    while True:
        rest = nodes - main - unsure
        if not rest:
            break
        # nearest other piece: BFS from the main piece over empty nodes, counting shortest ways
        dist = {n: 0 for n in main}
        ways = {n: 1 for n in main}
        prev = {n: None for n in main}
        q = deque(sorted(main))
        hit = None
        while q:
            n = q.popleft()
            if hit is not None and dist[n] >= dist[hit]:
                break
            if dist[n] > gap:
                break
            for m in sorted(tree.adj.get(n, ())):
                if m in walls or m in unsure:
                    continue
                if m in dist:
                    if dist[m] == dist[n] + 1 and m not in main:
                        ways[m] += ways[n]
                    continue
                dist[m], ways[m], prev[m] = dist[n] + 1, ways[n], n
                if m in rest:
                    if hit is None:
                        hit = m
                    continue
                q.append(m)
        if hit is None:
            break
        comp = _piece(tree, rest, hit)
        hits = [k for k in comp if k in dist and dist[k] == dist[hit]]
        if sum(ways[k] for k in hits) != 1:
            unsure |= comp                                  # two or more equally short ways: don't guess
            continue
        path = []
        n = prev[hit]
        while n is not None and n not in main:
            path.append(n)
            n = prev[n]
        added |= set(path)
        nodes |= set(path)
        main = tree.reachable_allocated(cls, nodes)
    loose = set()
    if len(main) - 1 >= main_min:
        rest = nodes - main
        seen = set()
        for k in sorted(rest, key=int):
            if k in seen:
                continue
            comp = _piece(tree, rest, k)
            seen |= comp
            if len(comp) <= small:
                loose |= comp
    return nodes | other, added, loose


def _piece(tree, among, k):
    comp, q = {k}, deque([k])
    while q:
        n = q.popleft()
        for m in tree.adj.get(n, ()):
            if m in among and m not in comp:
                comp.add(m)
                q.append(m)
    return comp


def add_node(tree, cls, plan, key) -> set:
    """Click on a node that is not in the plan: take it plus the shortest path to it."""
    key = str(key)
    path = tree.path_to(cls, plan, key)
    if path is None:
        return set(plan)
    return set(plan) | set(path)


def remove_node(tree, cls, plan, key) -> set:
    """Click on a planned node: drop it and whatever hangs only on it."""
    rest = set(plan) - {str(key)}
    return connected(tree, cls, rest)


def toggle(tree, cls, plan, key) -> set:
    return remove_node(tree, cls, plan, key) if str(key) in plan else add_node(tree, cls, plan, key)


def full_nodes(tree, build_nodes, normal_nodes):
    """Node list for PoB: the build's non-tree-walk nodes (ascendancy etc., not readable from the screen) +
    the given normal tree nodes."""
    keep = [str(n) for n in build_nodes if str(n) not in tree.normal]
    out = keep + [k for k in sorted({str(n) for n in normal_nodes}, key=int) if k not in keep]
    return out


def frontier(tree, cls, nodes, limit=None) -> list:
    """Every tree node one point away from these nodes (adjacent to the part joined to the class start), not
    taken yet: the choices for the NEXT single passive point (user list 2026-12-29 #3). Sorted by key."""
    start = tree.start_of(cls)
    walls = set(tree.starts.values())
    have = tree.reachable_allocated(cls, nodes)
    out = set()
    for n in have:
        for m in tree.adj.get(n, ()):
            if m not in have and m not in walls and m != start and m in tree.normal and m in tree.nodes:
                out.add(m)
    return sorted(out, key=lambda k: int(k) if str(k).isdigit() else 0)[:limit]   # limit None = all


def has_socketed_jewels(xml) -> bool:
    """Does the build put a jewel in a tree socket? Radius jewels can change nodes near them, so two nodes with
    the same text may then differ (review eb79b97): each is calculated on its own."""
    import re
    if not xml:
        return False
    text = xml.decode('utf-8', 'replace') if isinstance(xml, bytes) else str(xml)
    return any(m != '0' for m in re.findall(r'<Socket\b[^>]*\bitemId="(\d+)"', text))


def same_effect(tree, keys) -> dict:
    """{representative key: [keys with exactly the same stat lines]}: one PoB2 run answers for all of them
    (159 neighbours of a level-90 tree are ~100 different effects)."""
    out, by = {}, {}
    for k in keys:
        sig = tuple(tree.nodes[k].stats) if k in tree.nodes else (k,)
        if not sig:
            sig = ('<empty>', bool(tree.nodes[k].socket))
        rep = by.setdefault(sig, k)
        out.setdefault(rep, []).append(k)
    return out


def best_single(results, keys) -> dict:
    """results = engine rows for [base] + one per key. {'rows': [(key, dps%, ehp%)], 'dps': key|None,
    'ehp': key|None}; a best is only named when it really adds something (> 0.05%)."""
    out = {'rows': [], 'dps': None, 'ehp': None, 'valid': {'dps': 0, 'ehp': 0}, 'unmeasured': 0}
    if not results or results[0].get('error'):
        return out
    base = results[0].get('stats') or {}
    for k, r in zip(keys, results[1:]):
        if not r or r.get('error'):
            continue
        s = r.get('stats') or {}
        row = (k, pct(s.get('CombinedDPS'), base.get('CombinedDPS')), pct(s.get('TotalEHP'), base.get('TotalEHP')))
        if row[1] is None and row[2] is None:      # nothing measured: not a pick (review 9fc1ae9)
            out['unmeasured'] = out.get('unmeasured', 0) + 1
            continue
        out['rows'].append(row)
    for what, i in (('dps', 1), ('ehp', 2)):
        out['valid'][what] = sum(1 for r in out['rows'] if r[i] is not None)   # measured on this axis
        got = [r for r in out['rows'] if r[i] is not None and r[i] > 0.05]
        if got:
            out[what] = max(got, key=lambda r: r[i])[0]
    out['rows'].sort(key=lambda r: -(r[1] or 0))
    return out


def candidates(tree, cls, plan, max_cost=6, limit=24):
    """Notables / keystones not taken yet, nearest first: [(key, path)]. One BFS from the plan."""
    start = tree.start_of(cls)
    walls = set(tree.starts.values()) - {start}
    have = tree.reachable_allocated(cls, plan)
    prev = {n: None for n in have}
    dist = {n: 0 for n in have}
    q = deque(sorted(have))
    found = []
    while q:
        n = q.popleft()
        if dist[n] >= max_cost:
            continue
        for m in sorted(tree.adj.get(n, ())):
            if m in prev or m in walls:
                continue
            prev[m], dist[m] = n, dist[n] + 1
            q.append(m)
            nd = tree.nodes.get(m)
            if nd is not None and (nd.notable or nd.keystone):
                path = [m]
                while prev[path[-1]] not in have:
                    path.append(prev[path[-1]])
                found.append((m, list(reversed(path))))
    found.sort(key=lambda f: (len(f[1]), f[0]))
    return found[:limit]


def pct(new, old):
    try:
        return (float(new) / float(old) - 1) * 100 if old else None
    except (TypeError, ValueError):
        return None


def deltas(base: dict, new: dict):
    """[(name, text, good?)] for the stats that changed."""
    out = []
    for key, name, as_pct in DELTA_STATS:
        a, b = base.get(key), new.get(key)
        if a is None or b is None:
            continue
        try:
            a, b = float(a), float(b)
        except (TypeError, ValueError):
            continue
        if abs(b - a) < 1e-6:
            continue
        if as_pct and a:
            p = (b / a - 1) * 100
            out.append((name, f'{p:+.1f}% ({a:,.0f} → {b:,.0f})', p > 0))
        else:
            out.append((name, f'{b - a:+,.0f} ({a:,.0f} → {b:,.0f})', b > a))
    return out


def rank(results, names):
    """results = engine rows for [base] + variants, names = [(key, label, cost)] for the variants.
    Returns [(label, cost, dps%, ehp%, key)] best DPS per point first (failed rows left out)."""
    if not results:
        return []
    base = results[0].get('stats') or {}
    rows = []
    for (key, label, cost), r in zip(names, results[1:]):
        if not r or r.get('error'):
            continue
        s = r.get('stats') or {}
        d = pct(s.get('CombinedDPS'), base.get('CombinedDPS'))
        e = pct(s.get('TotalEHP'), base.get('TotalEHP'))
        rows.append((label, cost, d, e, key))
    rows.sort(key=lambda r: -((r[2] or 0) / max(1, r[1])))
    return rows
