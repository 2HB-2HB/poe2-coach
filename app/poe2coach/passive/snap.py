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


TAKEN_BRIGHT = 180       # red level of a taken line's middle on a 1440 px game at the fixed zoom (home screenshots)
TAKEN_BRIGHT_MIN = 145   # never lower: the dim brown of a free line stays far below (about 105)


def taken_floor(scale=None):
    """How bright a taken line's middle must be at this tree scale (px per world unit). A smaller game (1080p) or
    a zoomed-out tree draws the line thinner, and the game smooths its edges, so its brightest pixel stays below
    the 1440 value: a fixed 180 dropped real taken lines there, more or fewer each read depending on where the line
    fell between pixels (same tree, different counts). The floor goes down with the line width; colour ratios and
    the thin-line contrast check stay the same."""
    if not scale:
        return TAKEN_BRIGHT
    k = scale / FIXED_SCALE_1440
    if k >= 1:
        return TAKEN_BRIGHT
    return max(TAKEN_BRIGHT_MIN, int(TAKEN_BRIGHT - 140 * (1 - k)))


def is_taken_colour(r, g, b, floor=TAKEN_BRIGHT):
    """The bright cream of an allocated line (not the dim brown of a free line, not the orange of a glow)."""
    return r >= floor and 0.78 * r <= g <= 0.98 * r and 0.48 * r <= b <= 0.9 * r


NEAR3 = [(dx, dy) for dx in range(-3, 4) for dy in range(-3, 4) if dx * dx + dy * dy <= 10]
GLOW_WORLD = 190          # notables / keystones / jewel sockets glow about this far (world units) when taken
NODE_WORLD = 60           # a small node's icon + ring covers about this far around its centre


LINE_CONTRAST = 8         # a taken line is this much brighter than the picture 5 px to its side
HALO_CONTRAST = 25        # ...and this much where a notable's glow lights both (home screenshots 2026-12-21)


def _stands_out(pixel, width, height, pts, use, need=LINE_CONTRAST):
    """A taken line is a thin bright stroke: brighter than both its sides. A notable's glow or the bright
    'can take' highlight is bright on the line AND beside it, so it fails here (home screenshots 2026-12-21:
    a lit notable's halo made the untaken notable next to it look taken)."""
    def lum(x, y):
        x, y = int(x), int(y)
        if not (0 <= x < width and 0 <= y < height):
            return 0
        r, g, b = pixel(x, y)
        return (r + g + b) / 3

    keep = set(map(tuple, use))
    good = total = 0
    for (x, y), (x2, y2) in zip(pts, pts[1:]):
        if (x, y) not in keep:
            continue
        dx, dy = x2 - x, y2 - y
        ln = (dx * dx + dy * dy) ** 0.5 or 1.0
        nx, ny = -dy / ln, dx / ln
        on = max(lum(x + ex, y + ey) for ex in (-1, 0, 1) for ey in (-1, 0, 1))
        side = max(lum(x + nx * 5, y + ny * 5), lum(x - nx * 5, y - ny * 5))
        total += 1
        good += on - side >= need
    return total == 0 or good * 2 >= total


def _can_take_ring(pixel, width, height, p, scale):
    """With unspent points the game rings every untaken node next to the tree in orange ('can take'). A taken
    node's frame is cream, never this orange (home screenshot 2026-12-21: 0.57+ vs at most 0.30)."""
    import math
    best = 0.0
    for world in (35, 42, 49, 56, 63):
        r = scale * world
        m = max(12, int(2 * math.pi * r))
        c = 0
        for i in range(m):
            a = 2 * math.pi * i / m
            x, y = int(round(p[0] + r * math.cos(a))), int(round(p[1] + r * math.sin(a)))
            if 0 <= x < width and 0 <= y < height:
                R, G, B = pixel(x, y)
                c += R > 100 and 0.35 * R < G < 0.68 * R and B < 0.4 * R
        best = max(best, c / m)
    return best >= 0.5


ICON_WORLD = 18            # the middle of a node icon, world units
ICON_LIT = 120            # median brightness (max of r, g, b) of a taken icon's middle; untaken icons are dim


def _icon_lit(pixel, width, height, p, scale):
    r = max(2, int(scale * ICON_WORLD))
    vals = []
    for dx in range(-r, r + 1):
        for dy in range(-r, r + 1):
            x, y = int(p[0]) + dx, int(p[1]) + dy
            if dx * dx + dy * dy <= r * r and 0 <= x < width and 0 <= y < height:
                vals.append(max(pixel(x, y)))
    if not vals:
        return False
    vals.sort()
    return vals[len(vals) // 2] >= ICON_LIT


def _edge_lit(tree, fit_, pixel, width, height, a, b, pa, pb, glow):
    """Is the line a-b drawn in the 'taken' colour? Points inside a glowing notable's halo don't count (the
    halo is cream too); an edge that is all halo must look like a thin line (sides not cream)."""
    length = ((pa[0] - pb[0]) ** 2 + (pa[1] - pb[1]) ** 2) ** 0.5
    pts = [fit_.to_screen(p) for p in tree.edge_points(a, b, count=max(5, int(length / 8)))]
    rad = fit_.scale * GLOW_WORLD
    halo = [q for k, q in ((a, pa), (b, pb)) if k in glow]

    def in_halo(p):
        return any((p[0] - q[0]) ** 2 + (p[1] - q[1]) ** 2 < rad * rad for q in halo)

    floor = taken_floor(fit_.scale)

    def cream_near(x, y):
        x, y = int(x), int(y)
        return any(is_taken_colour(*pixel(x + dx, y + dy), floor) for dx, dy in NEAR3
                   if 0 <= x + dx < width and 0 <= y + dy < height)

    ring = fit_.scale * NODE_WORLD

    def on_icon(p):                          # the node icons cover the line ends
        return any((p[0] - q[0]) ** 2 + (p[1] - q[1]) ** 2 < ring * ring for q in (pa, pb))

    use = [p for p in pts if not in_halo(p) and not on_icon(p)]
    all_halo = len(use) < 2
    if all_halo:                             # still leave out the icons themselves when something is left
        use = [p for p in pts if not on_icon(p)]
        if len(use) < 2:
            use = pts
    hits = sum(1 for x, y in use if cream_near(x, y))
    if hits < len(use) - max(1, len(use) // 6):
        return False
    icons = []

    def icons_lit():                         # a taken line can run through a glow too; then both icons are lit
        if not icons:                        # (an untaken icon stays dim on top of a glow)
            icons.append(_icon_lit(pixel, width, height, pa, fit_.scale)
                         and _icon_lit(pixel, width, height, pb, fit_.scale))
        return icons[0]

    if not _stands_out(pixel, width, height, pts, use,
                       HALO_CONTRAST if (all_halo or any(in_halo(p) for p in use)) else LINE_CONTRAST):
        return False                         # cream everywhere = a glow, not a line drawn over it
    if all_halo:
        side = total = 0
        for (x, y), (x2, y2) in zip(pts, pts[1:]):
            dx, dy = x2 - x, y2 - y
            ln = (dx * dx + dy * dy) ** 0.5 or 1.0
            nx, ny = -dy / ln, dx / ln
            for s in (6, -6):
                sx, sy = int(x + nx * s), int(y + ny * s)
                if 0 <= sx < width and 0 <= sy < height:
                    total += 1
                    side += is_taken_colour(*pixel(sx, sy), floor)
        if side > total * 0.25:
            return False                     # a wide cream blob = a halo, not a line
    return True


def read_allocated(tree, class_name, fit_, pixel, width, height, margin=6, known=()):
    """Allocated nodes seen on one screenshot: an edge counts as taken when the line the game draws for it
    (straight, or the curve the tree data gives) is bright cream along its length; then keep what connects to
    the class start (or to nodes already known).

    pixel(x, y) -> (r, g, b). Returns (taken keys, keys checked on screen)."""
    start = tree.start_of(class_name)
    lit_edges = []
    seen = set()
    glow = {k for k, n in tree.nodes.items() if n.notable or n.keystone or getattr(n, 'jewel', False)}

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
            if _edge_lit(tree, fit_, pixel, width, height, a, b, pa, pb, glow):
                lit_edges.append((a, b))
    # a small node ringed orange is one you COULD take next, not a taken one (its line can look lit inside a
    # neighbour's glow). Notables glow orange themselves, so only small nodes are checked.
    ends = {k for e in lit_edges for k in e if not (tree.nodes[k].notable or tree.nodes[k].keystone)}
    untaken = {k for k in ends if _can_take_ring(pixel, width, height,
                                                 fit_.to_screen((tree.nodes[k].x, tree.nodes[k].y)), fit_.scale)}
    lit_edges = [(a, b) for a, b in lit_edges if a not in untaken and b not in untaken]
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
    # the start's own short links sit under the class-start mark on the portrait rim and can't be read:
    # a neighbour of the start that has a lit line is taken (the tree always grows from the start)
    # the rim of the class portrait is gold too, so a line to the start itself proves nothing: the neighbour
    # needs a lit line to another node (home screenshot 2026-12-21: an untaken node beside the start was read)
    first = {n for n in tree.adj.get(start, ()) if adj.get(n, set()) - {start}}
    known = {str(k) for k in known} | {start} | first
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


def visible_nodes(tree, fit_, width, height, margin=40, box=None):
    """Tree-walk nodes that were well inside the GAME WINDOW in this screenshot (their taken / not-taken answer
    from it counts). box = the game window (l, t, r, b) in the picture; None = the whole picture. A node outside
    the game window (other monitor, desktop beside a windowed game) is not 'seen' (review 2026-12-19)."""
    l, t, r, b = box if box else (0, 0, width, height)
    l, t, r, b = max(0, l), max(0, t), min(width, r), min(height, b)
    gh = b - t
    out = set()
    for k in tree.normal:
        n = tree.nodes.get(k)
        if n is None:
            continue
        x, y = fit_.to_screen((n.x, n.y))
        if l + margin <= x < r - margin and t + gh * 0.06 + margin <= y < t + gh * 0.86 - margin:
            out.add(k)
    return out


def inside_picture(tree, fit_, width, height, box=None, keys=None):
    """Tree nodes (of keys, default all normal ones) drawn inside the game window of this picture."""
    l, t, r, b = box if box else (0, 0, width, height)
    out = set()
    for k in (keys if keys is not None else tree.normal):   # ascendancy nodes are not on this screen
        n = tree.nodes.get(k)
        if n is None:
            continue
        x, y = fit_.to_screen((n.x, n.y))
        if l <= x < r and t <= y < b:
            out.add(k)
    return out


def game_box(shot):
    return getattr(shot, 'game', None)


def _agree(tree, fit_, keep, known, w, h, box=None):
    """Share of the already known nodes on this screen that this read also found (None when too few to say)."""
    exp = {str(k) for k in known} & visible_nodes(tree, fit_, w, h, box=box)
    if len(exp) < 8:
        return -1.0
    return len(exp & set(keep)) / len(exp)


def _looks_off(tree, fit_, keep, known, w, h, box=None):
    a = _agree(tree, fit_, keep, known, w, h, box=box)
    return len(keep) < 12 or 0 <= a < 0.5


def read_tree(tree, class_name, fit_, shot, known=(), rounds=2, bgra=True):
    """Read the taken nodes from a screenshot (width, height, BGRA bytes), refining the alignment on the way.
    Returns (taken keys, refined Fit)."""
    w, h, data = shot
    box = game_box(shot)
    pixel = rgb_reader(w, h, data, bgra)
    if box:                                # pixels outside the game window are never node colour (review 19de2cd)
        _inner, (bl, bt, br, bb) = pixel, box

        def pixel(x, y, _p=_inner):
            return _p(x, y) if bl <= x < br and bt <= y < bb else (0, 0, 0)
    # line up on this very picture (no build needed): the all-lines vote gets close, the taken-path (cream) vote
    # makes it exact; candidates are compared by how well their read agrees with what we knew, else by size
    cands = [fit_]
    for kw in (dict(zoom_range=0.06, radius=60), dict()):
        try:
            g = auto_fit(tree, fit_, shot, bgra=bgra, **kw)
        except Exception:                  # noqa: BLE001 - a failed polish keeps the user's alignment
            g = None
        if g is not None:
            cands.append(g)
        if kw and g is not None:
            k0, _s = read_allocated(tree, class_name, g, pixel, w, h, known=known)
            if not _looks_off(tree, g, k0, known, w, h, box=box):
                break                      # the quick polish is fine: skip the wide search
    best = None
    for c in list(cands):
        try:
            cf = cream_fit(tree, c, shot, bgra=bgra)
        except Exception:                  # noqa: BLE001
            cf = None
        for f in ((c, cf) if cf is not None else (c,)):
            keep, _seen = read_allocated(tree, class_name, f, pixel, w, h, known=known)
            score = (_agree(tree, f, keep, known, w, h, box=box), len(keep))
            if best is None or score > best[0]:
                best = (score, f, keep)
    _score, fit_, keep = best
    for _ in range(rounds):
        samples = straight_edge_samples(tree, keep | {tree.start_of(class_name)})
        if len(samples) < 6:
            break
        pts = [fit_.to_screen(p) for p in samples]
        xs, ys = [p[0] for p in pts], [p[1] for p in pts]
        area = (min(xs) - 60, min(ys) - 60, max(xs) + 60, max(ys) + 60)
        if box:
            area = (max(area[0], box[0]), max(area[1], box[1]), min(area[2], box[2]), min(area[3], box[3]))
        mask = PathMask(w, h, data, area, bgra=bgra)
        better = snap(fit_, samples, mask, shift=12, zoom=0.02)
        if better is None:
            break
        fit_ = better
        keep, _seen = read_allocated(tree, class_name, fit_, pixel, w, h, known=set(known) | keep)
    return keep, fit_


def _band(w, h, box, top, bottom):
    """x range and y range of the tree area inside the game window (the whole picture when box is None)."""
    l, t, r, b = box if box else (0, 0, w, h)
    l, t, r, b = max(0, int(l)), max(0, int(t)), min(w, int(r)), min(h, int(b))
    return range(l, r), (t + int((b - t) * top), t + int((b - t) * bottom))


def _gold_points(w, h, data, step=3, bgra=True, box=None):
    """Path-coloured pixels on the tree area (game HUD at the top/bottom left out), inside the game window."""
    bpp = 4 if bgra else 3
    pts = []
    xs, (y0, y1) = _band(w, h, box, 0.06, 0.86)
    for y in range(y0, y1, step):
        row = y * w
        for x in range(xs.start, xs.stop, step):
            o = (row + x) * bpp
            if bgra:
                b, g, r = data[o], data[o + 1], data[o + 2]
            else:
                r, g, b = data[o], data[o + 1], data[o + 2]
            if r > 75 and 0.72 * r < g < 0.95 * r and 0.4 * r < b < 0.86 * r:
                pts.append((x, y))
    return pts


# The player keeps the game tree at ONE zoom (user 2026-12-21). At 1440 px game height that zoom draws the tree at
# this many px per world unit (two home screenshots: 0.14393 both); other heights scale with the game height.
FIXED_SCALE_1440 = 0.14393
FIXED_GUESS_1440 = (225.0, 125.0)    # where world (0, 0) (the class portrait centre) usually sits, px
FIXED_RADIUS_1440 = 400              # the tree may be moved this far from the usual place (tested +-300 px, 2 shots)


def locate_fixed(tree, shot, bgra=True):
    """Find the tree on one screenshot, assuming the fixed zoom: a coarse search over EVERY shift (the tree can be
    dragged anywhere, even with the portrait off screen: home 2026-12-22 shot was 550 px from the usual place),
    then the usual fine line-up around the best one. ~3 s, pure Python. Returns a Fit or None."""
    w, h, _data = shot
    l, t, r, b = game_box(shot) or (0, 0, w, h)
    k = max(1, b - t) / 1440.0
    scale = FIXED_SCALE_1440 * k
    rough = coarse_shift(tree, shot, scale, bgra=bgra)
    if rough is not None:
        f = auto_fit(tree, Fit(scale, rough[0], rough[1], 0), shot, bgra=bgra, zoom_range=0.0, radius=int(40 * k) + 8)
        if f is not None:
            return f
    guess = Fit(scale, l + FIXED_GUESS_1440[0] * k, t + FIXED_GUESS_1440[1] * k, 0)
    return auto_fit(tree, guess, shot, bgra=bgra, zoom_range=0.0, radius=int(FIXED_RADIUS_1440 * k))


def coarse_shift(tree, shot, scale, cell=10, bgra=True):
    """Where world (0, 0) sits on screen at a known scale, to ~cell px: gold pixels and tree lines are put on a
    cell grid (one Python int per row as a bit set), and every shift is scored by how many cells overlap.
    Returns (dx, dy) or None."""
    w, h, data = shot
    box = game_box(shot)
    gold = _gold_points(w, h, data, bgra=bgra, box=box)
    if len(gold) < 40:
        return None
    c = cell
    grid = [0] * (h // c + 1)
    for x, y in gold:
        grid[y // c] |= 1 << (x // c)
    pts = set()
    for a in tree.adj:
        if a not in tree.nodes or a not in tree.normal:
            continue
        for b in tree.adj[a]:
            if b <= a or b not in tree.nodes or b not in tree.normal:
                continue
            for p in tree.edge_points(a, b, 6):
                pts.add((int(p[0] * scale // c), int(p[1] * scale // c)))
    if not pts:
        return None
    minx, miny = min(p[0] for p in pts), min(p[1] for p in pts)
    maxx, maxy = max(p[0] for p in pts), max(p[1] for p in pts)
    rows = {}
    for x, y in pts:
        rows[y - miny] = rows.get(y - miny, 0) | 1 << (x - minx)
    l, t, r, b = box or (0, 0, w, h)
    y0, y1 = int(t + (b - t) * 0.04) // c, int(t + (b - t) * 0.88) // c
    best = (0, None)
    # the tree must still cover the screen: origin between (screen - tree extent) and (screen + tree extent)
    for oy in range(-maxy - 1, (h // c) - miny + 1):
        pairs = [(grid[r_], rows.get(r_ - oy - miny, 0)) for r_ in range(y0, y1)]
        pairs = [(g, s_) for g, s_ in pairs if g and s_]
        if len(pairs) < 3:
            continue
        for ox in range(-maxx - 1, (w // c) - minx + 1):
            sh = ox + minx
            tot = 0
            if sh >= 0:
                for g, s_ in pairs:
                    tot += ((s_ << sh) & g).bit_count()
            else:
                for g, s_ in pairs:
                    tot += ((s_ >> -sh) & g).bit_count()
            if tot > best[0]:
                best = (tot, (ox * c + c / 2, oy * c + c / 2))
    return best[1]


def auto_fit(tree, fit_, shot, bgra=True, zoom_range=0.16, radius=90):
    """Line up from the screen alone (no build needed): every tree line that is drawn gold on screen votes for
    the shift that would put the tree there; the shift most lines agree on wins (per zoom step), then a fine pass.
    Returns a Fit or None."""
    w, h, data = shot
    gold = _gold_points(w, h, data, bgra=bgra, box=game_box(shot))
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
    xs, (y0, y1) = _band(w, h, game_box(shot), 0.04, 0.88)     # the game window's tree area (review 8b9b88c)
    mask = PathMask(w, h, data, (xs.start, y0, xs.stop, y1), bgra=bgra)
    hits = []
    for p in samples:
        if mask.on(*rough.to_screen(p)):
            hits.append(p)
    if len(hits) < 12:
        return None
    return snap(rough, hits, mask, shift=10, zoom=0.03)


def _cream_points(w, h, data, step=2, bgra=True, box=None, floor=TAKEN_BRIGHT):
    """Pixels in the bright 'taken' colour (the allocated path only), tree area inside the game window."""
    bpp = 4 if bgra else 3
    pts = []
    xs, (y0, y1) = _band(w, h, box, 0.04, 0.88)
    for y in range(y0, y1, step):
        row = y * w
        for x in range(xs.start, xs.stop, step):
            o = (row + x) * bpp
            if bgra:
                b, g, r = data[o], data[o + 1], data[o + 2]
            else:
                r, g, b = data[o], data[o + 1], data[o + 2]
            if r >= floor and 0.78 * r <= g <= 0.98 * r and 0.48 * r <= b <= 0.9 * r:
                pts.append((x, y))
    return pts


def cream_fit(tree, fit_, shot, bgra=True, zoom_range=0.05, zstep=0.005, radius=30):
    """Fine line-up on the taken path only: tree lines vote for the small shift (per zoom step) that puts them on
    bright cream pixels. The taken path is the only cream thing, so this is sharp where the all-lines vote is
    blurred by the many dim free lines. Returns a Fit or None."""
    w, h, data = shot
    cream = _cream_points(w, h, data, bgra=bgra, box=game_box(shot), floor=taken_floor(fit_.scale))
    if len(cream) < 30:
        return None
    cell = 16
    grid = {}
    for x, y in cream:
        grid.setdefault((x // cell, y // cell), []).append((x, y))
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
            if not (0 < pa[0] < w and 0 < pa[1] < h):
                continue
            if abs(pa[0] - pb[0]) + abs(pa[1] - pb[1]) < 14:
                continue
            samples.extend(tree.edge_points(a, b, 3))
    cx, cy = w / 2, h / 2
    q = 2
    rc = radius // cell + 1
    best = None
    steps = int(round(zoom_range / zstep))
    for k in range(-steps, steps + 1):
        sc = fit_.scale * (1 + zstep * k)
        f = Fit(sc, cx - sc / fit_.scale * (cx - fit_.dx), cy - sc / fit_.scale * (cy - fit_.dy), 0)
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
        key, v = max(votes.items(), key=lambda kv: kv[1])
        if best is None or v > best[0]:
            best = (v, Fit(f.scale, f.dx + key[0] * q, f.dy + key[1] * q, 0))
    return best[1] if best else None


def track(fit_, samples, shot, bgra=True, radius=420, zooms=(-0.04, -0.02, 0.0, 0.02, 0.04)):
    """Follow the tree after the player panned/zoomed it: the taken path's line samples vote for the shift
    (up to `radius` px) that puts them on gold pixels. Returns (Fit, share of samples on gold) or (None, 0)."""
    w, h, data = shot
    if len(samples) < 6:
        return None, 0.0
    if len(samples) > 160:
        samples = samples[::len(samples) // 160 + 1]
    gold = _gold_points(w, h, data, step=4, bgra=bgra, box=game_box(shot))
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
    area = (min(xs) - 30, min(ys) - 30, max(xs) + 30, max(ys) + 30)
    box = game_box(shot)
    if box:
        area = (max(area[0], box[0]), max(area[1], box[1]), min(area[2], box[2]), min(area[3], box[3]))
    mask = PathMask(w, h, data, area, bgra=bgra)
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
