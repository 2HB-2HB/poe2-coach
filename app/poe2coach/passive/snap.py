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
    return r > 75 and 0.72 * r < g < 0.95 * r and 0.4 * r < b < 0.8 * r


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
