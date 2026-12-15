"""Line a world-coordinate tree up with the game screen from points the user clicks.

The game's tree view is a uniform zoom + pan (no rotation), so screen = s * world + (dx, dy).
Two clicked anchors give s/dx/dy; a third is used as a check. Works for the character tree
(world coords from the official export) and for user-recorded atlas plans (see atlas.py).
"""
from __future__ import annotations

import math
from dataclasses import dataclass


@dataclass(frozen=True)
class Fit:
    scale: float
    dx: float
    dy: float
    error: float

    def to_screen(self, p):
        return self.scale * p[0] + self.dx, self.scale * p[1] + self.dy

    def to_world(self, q):
        return (q[0] - self.dx) / self.scale, (q[1] - self.dy) / self.scale


def fit(world, screen, max_error=14.0) -> Fit:
    if len(world) != len(screen) or len(world) < 2:
        raise ValueError('기준점이 최소 2개 필요해요.')
    for pts in (world, screen):
        if not all(len(p) == 2 and all(math.isfinite(v) for v in p) for p in pts):
            raise ValueError('좌표가 올바르지 않아요.')
    (x0, y0), (x1, y1) = world[0], world[1]
    (s0, t0), (s1, t1) = screen[0], screen[1]
    dw = math.hypot(x1 - x0, y1 - y0)
    ds = math.hypot(s1 - s0, t1 - t0)
    if dw < 1e-6 or ds < 40:
        raise ValueError('두 기준점이 화면에서 너무 가까워요. 조금 더 떨어진 노드를 보이게 하고 다시 찍어 주세요.')
    # least squares for scale with translation, using all points
    n = len(world)
    mx = sum(p[0] for p in world) / n
    my = sum(p[1] for p in world) / n
    ms = sum(q[0] for q in screen) / n
    mt = sum(q[1] for q in screen) / n
    num = sum((p[0] - mx) * (q[0] - ms) + (p[1] - my) * (q[1] - mt) for p, q in zip(world, screen))
    den = sum((p[0] - mx) ** 2 + (p[1] - my) ** 2 for p in world)
    if den <= 0 or num <= 0:
        raise ValueError('기준점 순서가 바뀌었거나 위치가 맞지 않아요.')
    s = num / den
    dx, dy = ms - s * mx, mt - s * my
    err = max(math.hypot(s * p[0] + dx - q[0], s * p[1] + dy - q[1]) for p, q in zip(world, screen))
    if err > max_error:
        raise ValueError(f'기준점이 서로 맞지 않아요 (오차 {err:.0f}px). 노드 가운데를 다시 정확히 찍어 주세요.')
    return Fit(s, dx, dy, err)


def nudge(f: Fit, dx=0.0, dy=0.0) -> Fit:
    """Move the whole drawing by (dx, dy) screen pixels."""
    return Fit(f.scale, f.dx + dx, f.dy + dy, f.error)


def zoom(f: Fit, factor, cx, cy) -> Fit:
    """Scale the drawing around the screen point (cx, cy), which stays put."""
    factor = max(0.2, min(5.0, factor))
    return Fit(f.scale * factor, cx - factor * (cx - f.dx), cy - factor * (cy - f.dy), f.error)


def view_box(points, focus, min_span=1800.0, max_span=5200.0):
    """World box (x0, y0, x1, y1) for a small preview: the points around `focus`, square-ish, focus inside."""
    fx, fy = focus
    near = [p for p in points if abs(p[0] - fx) < max_span and abs(p[1] - fy) < max_span] + [focus]
    x0, x1 = min(p[0] for p in near), max(p[0] for p in near)
    y0, y1 = min(p[1] for p in near), max(p[1] for p in near)
    span = max(min_span, x1 - x0, y1 - y0) * 1.15
    span = min(span, max_span * 2)
    cx, cy = (x0 + x1) / 2, (y0 + y1) / 2
    # keep the focus well inside the box
    cx = min(max(cx, fx - span * 0.38), fx + span * 0.38)
    cy = min(max(cy, fy - span * 0.38), fy + span * 0.38)
    return cx - span / 2, cy - span / 2, cx + span / 2, cy + span / 2


def arrows(fit_: Fit, steps, start_points):
    """Screen arrows for route steps: [(from_xy, to_xy, number)]. start_points[i] is where step i comes from."""
    out = []
    for i, (a, b) in enumerate(zip(start_points, steps), 1):
        out.append((fit_.to_screen(a), fit_.to_screen(b), i))
    return out
