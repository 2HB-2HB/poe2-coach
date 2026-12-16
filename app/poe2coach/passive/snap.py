"""Fine-tune a rough overlay alignment from one screenshot of the open passive tree (pure Python, no numpy).

The player has already lined things up roughly (2 clicks). The tree lines between the nodes they took are
drawn by the game in a light gold-brown colour. We look for that colour only around where the route
should be, and try small moves/zooms until the most sample points of the taken path land on it.
The screenshot is taken once, only when the player presses the button, and never leaves the PC.
"""
from __future__ import annotations

from .overlay_math import Fit


def is_path_colour(r, g, b):
    """Light gold-brown of the game's allocated tree lines (also when our dim window is over it)."""
    return r > 75 and 0.72 * r < g < 0.95 * r and 0.4 * r < b < 0.86 * r


def straight_edge_samples(tree, taken_keys, per_edge=3):
    """World points along taken edges that the game draws as straight lines (not orbit arcs)."""
    keys = {str(k) for k in taken_keys}
    out = []
    for a in keys:
        ra = tree.raw.get(a, {})
        for b in tree.adj.get(a, ()):
            if b not in keys or not a < b or a not in tree.nodes or b not in tree.nodes:
                continue
            rb = tree.raw.get(b, {})
            if ra.get('group') == rb.get('group') and ra.get('orbit') == rb.get('orbit') and ra.get('orbit'):
                continue                                   # same ring = drawn as an arc
            na, nb = tree.nodes[a], tree.nodes[b]
            for i in range(1, per_edge + 1):
                f = i / (per_edge + 1)
                out.append((na.x + (nb.x - na.x) * f, na.y + (nb.y - na.y) * f))
    return out


class PathMask:
    """Path-coloured pixels inside a box of a BGRA (or RGB) screenshot, at 1/step resolution, grown by `grow`."""

    def __init__(self, width, height, data, box, step=2, grow=3, bgra=True):
        self.step = step
        x0, y0, x1, y1 = (int(max(0, box[0])), int(max(0, box[1])), int(min(width, box[2])), int(min(height, box[3])))
        self.x0, self.y0 = x0, y0
        self.w = max(0, (x1 - x0) // step)
        self.h = max(0, (y1 - y0) // step)
        bpp = 4 if bgra else 3
        raw = bytearray(self.w * self.h)
        for j in range(self.h):
            row = (y0 + j * step) * width
            for i in range(self.w):
                o = (row + x0 + i * step) * bpp
                if bgra:
                    b, g, r = data[o], data[o + 1], data[o + 2]
                else:
                    r, g, b = data[o], data[o + 1], data[o + 2]
                if is_path_colour(r, g, b):
                    raw[j * self.w + i] = 1
        self.count = sum(raw)
        # graded: exact pixel = grow + 1, one cell away = grow, ... so closer fits score higher
        cells = bytearray(v * (grow + 1) for v in raw)
        for level in range(grow, 0, -1):
            nxt = bytearray(cells)
            for idx in range(len(cells)):
                if cells[idx] > level:
                    j, i = divmod(idx, self.w)
                    for n in ((idx - 1) if i > 0 else -1, (idx + 1) if i < self.w - 1 else -1,
                              (idx - self.w) if j > 0 else -1, (idx + self.w) if j < self.h - 1 else -1):
                        if n >= 0 and nxt[n] < level:
                            nxt[n] = level
            cells = nxt
        self.cells = cells
        self.top = grow + 1

    def on(self, x, y):
        """0 = no path here, higher = closer to a path pixel."""
        i = int((x - self.x0) / self.step)
        j = int((y - self.y0) / self.step)
        if 0 <= i < self.w and 0 <= j < self.h:
            return self.cells[j * self.w + i]
        return 0


def score(fit_, samples, mask):
    s, dx, dy = fit_.scale, fit_.dx, fit_.dy
    return sum(mask.on(s * x + dx, s * y + dy) for (x, y) in samples)


def snap(fit_: Fit, samples, mask: PathMask, shift=80, zoom=0.07):
    """Best nearby alignment, or None when the taken path can't be seen on the screenshot."""
    if len(samples) < 6 or mask.count < 30:
        return None
    best = (score(fit_, samples, mask), fit_)
    # coarse: scales in 1% steps, shifts in 4 px steps (the mask is graded, so near misses still count), scaling around the samples' centre
    cx = sum(p[0] for p in samples) / len(samples)
    cy = sum(p[1] for p in samples) / len(samples)
    sx, sy = fit_.to_screen((cx, cy))

    def around(scale, ox, oy):
        # keep the samples' centre at (sx + ox, sy + oy) while changing the scale
        return Fit(scale, sx + ox - scale * cx, sy + oy - scale * cy, 0.0)

    n = int(zoom / 0.01)
    for k in range(-n, n + 1):
        sc = fit_.scale * (1 + 0.01 * k)
        for ox in range(-shift, shift + 1, 4):
            for oy in range(-shift, shift + 1, 4):
                f = around(sc, ox, oy)
                v = score(f, samples, mask)
                if v > best[0]:
                    best = (v, f)
    # fine: 1 px and 0.25 % around the best
    f0 = best[1]
    c0x, c0y = f0.to_screen((cx, cy))
    for k in range(-4, 5):
        sc = f0.scale * (1 + 0.0025 * k)
        for ox in range(-4, 5):
            for oy in range(-4, 5):
                f = Fit(sc, c0x + ox - sc * cx, c0y + oy - sc * cy, 0.0)
                v = score(f, samples, mask)
                if v > best[0]:
                    best = (v, f)
    hits = sum(1 for (x, y) in samples if mask.on(*best[1].to_screen((x, y))))
    if hits < max(6, 0.45 * len(samples)):
        return None
    return best[1]


NEAR = [(dx, dy) for dx in range(-4, 5) for dy in range(-4, 5) if dx * dx + dy * dy <= 17]


def read_allocated(tree, class_name, fit_, pixel, width, height, margin=6, known=()):
    """Allocated nodes seen on one screenshot: an edge counts as taken when most points along the line the game
    draws for it have the gold-brown 'taken' colour; then keep what connects to the class start.

    pixel(x, y) -> (r, g, b). Returns (taken keys, keys checked on screen)."""
    start = tree.start_of(class_name)
    lit_edges = []
    seen = set()

    def on_screen(p):
        return margin <= p[0] < width - margin and margin <= p[1] < height - margin

    for a in tree.adj:
        if a not in tree.nodes:
            continue
        for b in tree.adj[a]:
            if b <= a or b not in tree.nodes:
                continue
            pa = fit_.to_screen((tree.nodes[a].x, tree.nodes[a].y))
            pb = fit_.to_screen((tree.nodes[b].x, tree.nodes[b].y))
            if not (on_screen(pa) and on_screen(pb)):
                continue
            if abs(pa[0] - pb[0]) + abs(pa[1] - pb[1]) < 10:
                continue
            seen.add(a)
            seen.add(b)
            pts = [fit_.to_screen(p) for p in tree.edge_points(a, b)]
            hits = 0
            for x, y in pts:
                if any(is_path_colour(*pixel(int(x) + dx, int(y) + dy))
                       for dx, dy in NEAR
                       if 0 <= int(x) + dx < width and 0 <= int(y) + dy < height):
                    hits += 1
            if hits >= len(pts) - 1:
                lit_edges.append((a, b))
    adj = {}
    for a, b in lit_edges:
        adj.setdefault(a, set()).add(b)
        adj.setdefault(b, set()).add(a)
    # keep the parts that touch the start, or (start off screen) the biggest connected piece
    comps, done = [], set()
    for n in adj:
        if n in done:
            continue
        comp, stack = set(), [n]
        while stack:
            m = stack.pop()
            if m in comp:
                continue
            comp.add(m)
            stack.extend(adj.get(m, ()))
        done |= comp
        comps.append(comp)
    known = {str(k) for k in known} | {start}
    keep = set()
    for comp in comps:
        if comp & known:
            keep |= comp
    if not keep and comps:
        keep = max(comps, key=len) if len(max(comps, key=len)) >= 3 else set()
    keep.discard(start)
    return keep, seen


def rgb_reader(width, height, data, bgra=True):
    bpp = 4 if bgra else 3

    def pixel(x, y):
        o = (y * width + x) * bpp
        if bgra:
            return data[o + 2], data[o + 1], data[o]
        return data[o], data[o + 1], data[o + 2]
    return pixel


def visible_nodes(tree, fit_, width, height, margin=40):
    """Tree-walk nodes that were well inside this screenshot (their taken / not-taken answer from it counts)."""
    out = set()
    for k in tree.normal:
        n = tree.nodes.get(k)
        if n is None:
            continue
        x, y = fit_.to_screen((n.x, n.y))
        if margin <= x < width - margin and height * 0.06 + margin <= y < height * 0.86 - margin:
            out.add(k)
    return out


def read_tree(tree, class_name, fit_, shot, known=(), rounds=2, bgra=True):
    """Read the taken nodes from a screenshot (width, height, BGRA bytes), refining the alignment on the way.
    Returns (taken keys, refined Fit)."""
    w, h, data = shot
    pixel = rgb_reader(w, h, data, bgra)
    keep, _seen = read_allocated(tree, class_name, fit_, pixel, w, h, known=known)
    for _ in range(rounds):
        samples = straight_edge_samples(tree, keep | {tree.start_of(class_name)})
        if len(samples) < 6:
            break
        pts = [fit_.to_screen(p) for p in samples]
        xs, ys = [p[0] for p in pts], [p[1] for p in pts]
        mask = PathMask(w, h, data, (min(xs) - 60, min(ys) - 60, max(xs) + 60, max(ys) + 60), bgra=bgra)
        better = snap(fit_, samples, mask, shift=12, zoom=0.02)
        if better is None:
            break
        fit_ = better
        keep, _seen = read_allocated(tree, class_name, fit_, pixel, w, h, known=set(known) | keep)
    return keep, fit_


def _gold_points(w, h, data, step=3, bgra=True):
    """Path-coloured pixels on the tree area (game HUD at the top/bottom left out)."""
    bpp = 4 if bgra else 3
    pts = []
    for y in range(int(h * 0.06), int(h * 0.86), step):
        row = y * w
        for x in range(0, w, step):
            o = (row + x) * bpp
            if bgra:
                b, g, r = data[o], data[o + 1], data[o + 2]
            else:
                r, g, b = data[o], data[o + 1], data[o + 2]
            if r > 75 and 0.72 * r < g < 0.95 * r and 0.4 * r < b < 0.86 * r:
                pts.append((x, y))
    return pts


def auto_fit(tree, fit_, shot, bgra=True, zoom_range=0.16, radius=90):
    """Line up from the screen alone (no build needed): every tree line that is drawn gold on screen votes for
    the shift that would put the tree there; the shift most lines agree on wins (per zoom step), then a fine pass.
    Returns a Fit or None."""
    w, h, data = shot
    gold = _gold_points(w, h, data, bgra=bgra)
    if len(gold) < 40:
        return None
    cell = 32
    grid = {}
    for x, y in gold:
        grid.setdefault((x // cell, y // cell), []).append((x, y))
    # sample points on every line of the tree that could be on screen
    samples = []
    for a in tree.adj:
        if a not in tree.nodes:
            continue
        na = tree.nodes[a]
        for b in tree.adj[a]:
            if b <= a or b not in tree.nodes:
                continue
            nb = tree.nodes[b]
            pa, pb = fit_.to_screen((na.x, na.y)), fit_.to_screen((nb.x, nb.y))
            if not (-200 < pa[0] < w + 200 and -200 < pa[1] < h + 200):
                continue
            if abs(pa[0] - pb[0]) + abs(pa[1] - pb[1]) < 14:
                continue
            samples.extend(tree.edge_points(a, b, 3))
    if len(samples) < 30:
        return None
    cx, cy = w / 2, h / 2
    best = None
    q = 3                                       # vote bin size in px
    r_cells = radius // cell + 1
    steps = int(round(zoom_range / 0.02))
    for k in range(-steps, steps + 1):
        f = Fit(fit_.scale * (1 + 0.02 * k), 0, 0, 0)
        f = Fit(f.scale, cx - f.scale / fit_.scale * (cx - fit_.dx), cy - f.scale / fit_.scale * (cy - fit_.dy), 0)
        votes = {}
        n_on = 0
        for p in samples:
            sx, sy = f.scale * p[0] + f.dx, f.scale * p[1] + f.dy
            if not (0 <= sx < w and h * 0.04 <= sy < h * 0.88):
                continue
            n_on += 1
            gx, gy = int(sx) // cell, int(sy) // cell
            mine = set()
            for i in range(gx - r_cells, gx + r_cells + 1):
                for j in range(gy - r_cells, gy + r_cells + 1):
                    for x, y in grid.get((i, j), ()):
                        key = (round((x - sx) / q), round((y - sy) / q))
                        if key not in mine:
                            mine.add(key)
            for key in mine:
                votes[key] = votes.get(key, 0) + 1
        if not votes:
            continue
        # a line sample counts for the bins around too (pixels are 3 apart)
        key, v = max(votes.items(), key=lambda kv: kv[1] + 0.5 * sum(votes.get((kv[0][0] + i, kv[0][1] + j), 0)
                                                                     for i in (-1, 0, 1) for j in (-1, 0, 1)
                                                                     if i or j))
        score = v + 0.5 * sum(votes.get((key[0] + i, key[1] + j), 0) for i in (-1, 0, 1) for j in (-1, 0, 1) if i or j)
        score /= max(1.0, n_on) ** 0.5          # zoomed out = more lines on screen = more chance hits
        score *= 1 - 1.5 * abs(0.02 * k)         # the player's two clicks are usually close: prefer nearby zooms
        if best is None or score > best[0]:
            best = (score, Fit(f.scale, f.dx + key[0] * q, f.dy + key[1] * q, 0))
    if best is None:
        return None
    rough = best[1]
    # fine pass on the lines that are gold at the rough fit
    mask = PathMask(w, h, data, (0, int(h * 0.04), w, int(h * 0.88)), bgra=bgra)
    hits = []
    for p in samples:
        if mask.on(*rough.to_screen(p)):
            hits.append(p)
    if len(hits) < 12:
        return None
    return snap(rough, hits, mask, shift=10, zoom=0.03)


def track(fit_, samples, shot, bgra=True, radius=420, zooms=(-0.04, -0.02, 0.0, 0.02, 0.04)):
    """Follow the tree after the player panned/zoomed it: the taken path's line samples vote for the shift
    (up to `radius` px) that puts them on gold pixels. Returns (Fit, share of samples on gold) or (None, 0)."""
    w, h, data = shot
    if len(samples) < 6:
        return None, 0.0
    if len(samples) > 160:
        samples = samples[::len(samples) // 160 + 1]
    gold = _gold_points(w, h, data, step=4, bgra=bgra)
    if len(gold) < 20:
        return None, 0.0
    cell = 64
    grid = {}
    for x, y in gold:
        grid.setdefault((x // cell, y // cell), []).append((x, y))
    rc = radius // cell + 1
    cx, cy = w / 2, h / 2
    best = None
    q = 4
    for z in zooms:
        k = 1 + z
        f = Fit(fit_.scale * k, cx - k * (cx - fit_.dx), cy - k * (cy - fit_.dy), 0)
        votes = {}
        for p in samples:
            sx, sy = f.scale * p[0] + f.dx, f.scale * p[1] + f.dy
            gx, gy = int(sx) // cell, int(sy) // cell
            mine = set()
            for i in range(gx - rc, gx + rc + 1):
                for j in range(gy - rc, gy + rc + 1):
                    for x, y in grid.get((i, j), ()):
                        dx, dy = x - sx, y - sy
                        if dx * dx + dy * dy <= radius * radius:
                            mine.add((round(dx / q), round(dy / q)))
            for key in mine:
                votes[key] = votes.get(key, 0) + 1
        if not votes:
            continue

        def area(key):
            return sum(votes.get((key[0] + i, key[1] + j), 0) for i in (-1, 0, 1) for j in (-1, 0, 1))
        key = max(votes, key=area)
        sc = area(key)
        if best is None or sc > best[0]:
            best = (sc, Fit(f.scale, f.dx + key[0] * q, f.dy + key[1] * q, 0))
    if best is None:
        return None, 0.0
    rough = best[1]
    pts = [rough.to_screen(p) for p in samples]
    xs, ys = [p[0] for p in pts], [p[1] for p in pts]
    mask = PathMask(w, h, data, (min(xs) - 30, min(ys) - 30, max(xs) + 30, max(ys) + 30), bgra=bgra)
    fine = snap(rough, samples, mask, shift=6, zoom=0.01) or rough
    on = sum(1 for p in samples if mask.on(*fine.to_screen(p)))
    share = on / len(samples)
    return (fine, share) if share >= 0.45 else (None, share)


def relocate(tree, fit_, samples, shot, bgra=True):
    """After the player moved/zoomed the tree: find it again in ONE screenshot, starting from the last alignment.
    Wide shift + zoom vote on the taken path first, then a small polish on all gold lines. Returns a Fit or None
    (None = not sure; the app then asks to mark nodes again instead of guessing)."""
    got = None
    if len(samples) >= 6:
        zooms = tuple(z / 100 for z in range(-45, 50, 5))
        got, share = track(fit_, samples, shot, bgra=bgra, radius=1300, zooms=zooms)
        if got is not None and share < 0.35:
            got = None
    try:
        polished = auto_fit(tree, got or fit_, shot, bgra=bgra,
                            zoom_range=0.04 if got else 0.16, radius=40 if got else 90)
    except Exception:
        polished = None
    return polished or got
