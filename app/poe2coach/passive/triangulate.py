"""Line the tree up from 3 nodes the player picks and clicks (any big nodes they can see clearly).

The game's tree view is zoom + pan only, so two clicked nodes fix scale and offset, and the third one checks it.
We don't ask which nodes they are: every pair of big tree nodes whose direction matches the first two clicks is
tried, the third click must land on a big node too, and the best candidates are ranked by how well they fit
(and, with a screenshot, by how many tree lines then sit on the game's drawn lines).
"""
from __future__ import annotations

import math

from .overlay_math import Fit


def big_nodes(tree):
    """Nodes that are easy to see and click: notables, keystones, class starts (ascendancy nodes left out)."""
    starts = set(tree.starts.values())
    out = []
    for n in tree.nodes.values():
        raw = tree.raw.get(n.key, {})
        if raw.get('ascendancyId'):
            continue
        if n.notable or n.keystone or n.key in starts:
            out.append(n)
    return out


def snap_click(x, y, pixel, width, height, radius=22):
    """Move a click to the centre of the bright node icon under it (brightness-weighted centre)."""
    pts = []
    for dy in range(-radius, radius + 1, 2):
        for dx in range(-radius, radius + 1, 2):
            if dx * dx + dy * dy > radius * radius:
                continue
            px, py = int(x + dx), int(y + dy)
            if 0 <= px < width and 0 <= py < height:
                r, g, b = pixel(px, py)
                pts.append((px, py, r + g + b))
    if not pts:
        return x, y
    top = max(v for _x, _y, v in pts)
    if top < 120:
        return x, y
    keep = [(px, py, v) for px, py, v in pts if v >= top * 0.55]
    tot = sum(v for *_xy, v in keep)
    cx = sum(px * v for px, _py, v in keep) / tot
    cy = sum(py * v for _px, py, v in keep) / tot
    if math.hypot(cx - x, cy - y) > radius * 0.8:
        return x, y
    return cx, cy


def candidates(tree, clicks, scale_range=(0.05, 0.6), angle_tol=0.06, tol_px=14.0, limit=40, nodes=None):
    """[(residual px, Fit, (node a, node b, node c))] best first, for 3 screen clicks on big nodes."""
    (x1, y1), (x2, y2), (x3, y3) = clicks
    d12 = math.hypot(x2 - x1, y2 - y1)
    if d12 < 30 or math.hypot(x3 - x1, y3 - y1) < 30 or math.hypot(x3 - x2, y3 - y2) < 30:
        raise ValueError('세 점이 너무 가까워요. 서로 떨어진 노드 3개를 눌러 주세요.')
    area = abs((x2 - x1) * (y3 - y1) - (x3 - x1) * (y2 - y1))
    if area < 0.04 * d12 * d12:
        raise ValueError('세 점이 거의 한 줄이에요. 삼각형이 되게 골라 주세요.')
    nodes = nodes or big_nodes(tree)
    ang12 = math.atan2(y2 - y1, x2 - x1)
    cell = 400.0
    grid = {}
    for n in nodes:
        grid.setdefault((int(n.x // cell), int(n.y // cell)), []).append(n)
    out = []
    lo, hi = d12 / scale_range[1], d12 / scale_range[0]
    for a in nodes:
        for b in nodes:
            if a is b:
                continue
            vx, vy = b.x - a.x, b.y - a.y
            dw = math.hypot(vx, vy)
            if not lo <= dw <= hi:
                continue
            da = abs((math.atan2(vy, vx) - ang12 + math.pi) % (2 * math.pi) - math.pi)
            if da > angle_tol:
                continue
            s = d12 / dw
            # where the third click is in the world, then the closest big node there
            wx, wy = a.x + (x3 - x1) / s, a.y + (y3 - y1) / s
            tol = tol_px / s
            best = None
            gx, gy = int(wx // cell), int(wy // cell)
            r = int(tol // cell) + 1
            for i in range(gx - r, gx + r + 1):
                for j in range(gy - r, gy + r + 1):
                    for c in grid.get((i, j), ()):
                        e = math.hypot(c.x - wx, c.y - wy) * s
                        if e <= tol_px and c is not a and c is not b and (best is None or e < best[0]):
                            best = (e, c)
            if best is None:
                continue
            c = best[1]
            fit_ = least_squares([(a.x, a.y), (b.x, b.y), (c.x, c.y)], clicks)
            res = max(math.hypot(fit_.to_screen(p)[0] - q[0], fit_.to_screen(p)[1] - q[1])
                      for p, q in zip([(a.x, a.y), (b.x, b.y), (c.x, c.y)], clicks))
            out.append((res, fit_, (a, b, c)))
    out.sort(key=lambda t: t[0])
    return out[:limit]


def least_squares(world, screen):
    n = len(world)
    mx = sum(p[0] for p in world) / n
    my = sum(p[1] for p in world) / n
    ms = sum(q[0] for q in screen) / n
    mt = sum(q[1] for q in screen) / n
    num = sum((p[0] - mx) * (q[0] - ms) + (p[1] - my) * (q[1] - mt) for p, q in zip(world, screen))
    den = sum((p[0] - mx) ** 2 + (p[1] - my) ** 2 for p in world) or 1.0
    s = num / den
    return Fit(s, ms - s * mx, mt - s * my, 0.0)


def line_score(tree, fit_, shot_pixel, width, height, is_line):
    """How many tree lines (sampled) sit on drawn tree lines in the screenshot, per sqrt(lines on screen)."""
    hits = n = 0
    for a in tree.adj:
        if a not in tree.nodes:
            continue
        for b in tree.adj[a]:
            if b <= a or b not in tree.nodes:
                continue
            p = tree.edge_points(a, b, 1)[0]
            x, y = fit_.to_screen(p)
            if not (4 <= x < width - 4 and height * 0.05 <= y < height * 0.87):
                continue
            n += 1
            if any(is_line(*shot_pixel(int(x) + dx, int(y) + dy)) for dx, dy in ((0, 0), (2, 0), (-2, 0), (0, 2), (0, -2))):
                hits += 1
    return hits / max(1.0, n) ** 0.5


def is_any_line(r, g, b):
    """Tree lines, taken (gold) or not (dim grey-brown), are brighter and warmer than the dark background."""
    return r + g + b > 75 and r >= b - 6


def solve(tree, clicks, shot=None, prefer=(), bgra=True):
    """Best Fit for 3 clicks. Returns (Fit, residual px, [Korean names], how many other answers were close)."""
    cands = candidates(tree, clicks)
    if not cands:
        raise ValueError('누른 세 점에 맞는 노드를 못 찾았어요. 특출·핵심처럼 큰 노드의 가운데를 눌러 주세요.')
    prefer = {str(k) for k in prefer}
    scored = []
    if shot:
        from .snap import rgb_reader
        w, h, data = shot
        pixel = rgb_reader(w, h, data, bgra)
        for res, f, abc in cands[:25]:
            sc = line_score(tree, f, pixel, w, h, is_any_line)
            bonus = sum(1 for n in abc if n.key in prefer)
            scored.append((sc * (1 + 0.15 * bonus) - 0.02 * res, res, f, abc))
        scored.sort(key=lambda t: -t[0])
        best = scored[0]
        close = sum(1 for t in scored[1:] if t[0] >= best[0] * 0.95)
        return best[2], best[1], [n.label for n in best[3]], close
    best = min(cands, key=lambda t: t[0] - 2.0 * sum(1 for n in t[2] if n.key in prefer))
    close = sum(1 for t in cands if t is not best and t[0] <= best[0] + 2)
    return best[1], best[0], [n.label for n in best[2]], close


# ------------------------------------------------------------------ marks: hovered node + its tooltip name (OCR)

def _norm(s):
    return ''.join(ch for ch in (s or '') if ch.isalnum()).casefold()


def name_index(tree):
    idx = {}
    for n in tree.nodes.values():
        if tree.raw.get(n.key, {}).get('ascendancyId') or n.key not in tree.normal:
            continue
        for nm in {n.ko, n.name}:
            if nm:
                idx.setdefault(_norm(nm), []).append(n)
    return idx


def nodes_from_ocr(tree, text, idx=None, fuzzy=True):
    """Tree nodes whose name is a line of the OCR'd tooltip (exact first, then close matches)."""
    import difflib
    import re
    idx = idx or name_index(tree)
    lines = [_norm(ln) for ln in (text or '').splitlines() if not re.search('[?？□■口]', ln)]
    lines = [ln for ln in lines if 2 <= len(ln) <= 30]
    exact = []
    for ln in lines:
        if ln in idx:
            exact.append((len(ln), idx[ln]))
    if exact:
        return max(exact, key=lambda t: (t[0], -len(t[1])))[1]      # longest name = the tooltip title
    # only after every exact line (review 08cbb16): a letter OCR could not read ("굳센 ?") stands for exactly one
    # syllable; the name counts only when exactly one node name fits (user 2026-12-25, same rule as reward names)
    for raw in (text or '').splitlines():
        marked = re.sub('[?？□■口]', '\0', raw)
        if '\0' not in marked:
            continue
        core = ''.join(ch for ch in marked if ch.isalnum() or ch == '\0').casefold()
        if not 3 <= len(core) <= 30 or core.count('\0') > max(1, len(core) // 4):
            continue
        pat = re.compile('^' + ''.join('[가-힣]' if ch == '\0' else re.escape(ch) for ch in core) + '$')
        fits = [k for k in idx if pat.match(k)]
        if len(fits) == 1:
            return idx[fits[0]]
    keys = list(idx)
    for ln in lines:
        if len(ln) < 3:
            continue
        m = difflib.get_close_matches(ln, keys, n=1, cutoff=0.84)
        if m:
            return idx[m[0]]
    # short Korean names (3-6 letters) with ONE letter misread, e.g. 굳센 피 read as 굳센 미: every node one edit
    # away is a candidate; the 3-mark geometry picks the right one (or none), so a wrong guess cannot misplace it
    near = []
    for ln in (lines if fuzzy else []):
        if not 3 <= len(ln) <= 6:
            continue
        for k in keys:
            if abs(len(k) - len(ln)) <= 1 and len(k) >= 3 and _one_edit(ln, k):
                near.extend(n for n in idx[k] if n not in near)
    return near if 0 < len(near) <= 8 else []


def _one_edit(a, b):
    """True when a and b differ by exactly one letter changed, added or removed."""
    if a == b:
        return False
    if len(a) > len(b):
        a, b = b, a
    i = 0
    while i < len(a) and a[i] == b[i]:
        i += 1
    if len(a) == len(b):
        return a[i + 1:] == b[i + 1:]
    return a[i:] == b[i + 1:]


def solve_marks(tree, marks, scale_range=(0.05, 0.6), tol_px=16.0):
    """marks = [((sx, sy), [candidate nodes] or [] when the name was not read)].
    Returns (Fit, residual px, chosen nodes) or raises ValueError."""
    if len(marks) < 3:
        raise ValueError('노드 3개가 필요해요.')
    big = big_nodes(tree)
    sets = [c if c else big for _p, c in marks]
    pts = [p for p, _c in marks]
    (x1, y1), (x2, y2), (x3, y3) = pts[:3]
    d12 = math.hypot(x2 - x1, y2 - y1)
    if d12 < 25 or math.hypot(x3 - x1, y3 - y1) < 25 or math.hypot(x3 - x2, y3 - y2) < 25:
        raise ValueError('세 노드가 너무 붙어 있어요. 조금씩 떨어진 노드로 해 주세요.')
    ang12 = math.atan2(y2 - y1, x2 - x1)
    ang_tol = math.atan2(10, d12) + 0.03          # mouse a few px off the centre turns short pairs a lot
    best = None
    others = []
    for a in sets[0]:
        for b in sets[1]:
            if a is b:
                continue
            vx, vy = b.x - a.x, b.y - a.y
            dw = math.hypot(vx, vy)
            if dw <= 0:
                continue
            s = d12 / dw
            if not scale_range[0] <= s <= scale_range[1]:
                continue
            if abs((math.atan2(vy, vx) - ang12 + math.pi) % (2 * math.pi) - math.pi) > ang_tol:
                continue
            wx, wy = a.x + (x3 - x1) / s, a.y + (y3 - y1) / s
            for c in sets[2]:
                e = math.hypot(c.x - wx, c.y - wy) * s
                if e > tol_px or c is a or c is b:
                    continue
                f = least_squares([(a.x, a.y), (b.x, b.y), (c.x, c.y)], pts[:3])
                res = max(math.hypot(f.to_screen((n.x, n.y))[0] - q[0], f.to_screen((n.x, n.y))[1] - q[1])
                          for n, q in zip((a, b, c), pts[:3]))
                others.append((res, f, (a, b, c)))
                if best is None or res < best[0]:
                    best = (res, f, (a, b, c))
    if best is None:
        raise ValueError('세 노드의 위치가 트리와 맞지 않아요. 노드 가운데에 마우스를 올리고 다시 해 주세요.')
    # several different places fit as well (e.g. three "능력치" nodes): not sure which part of the tree it is
    rivals = [o for o in others if o[0] <= best[0] + 2.0
              and abs(o[1].dx - best[1].dx) + abs(o[1].dy - best[1].dy) > 30]
    if rivals:
        raise ValueError('같은 이름 노드가 많아서 어딘지 확실하지 않아요. 이름이 다른 노드(특출 노드면 더 좋아요)로 해 주세요.')
    return best[1], best[0], best[2]
