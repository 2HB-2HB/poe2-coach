"""Stat icons drawn as vector lines on a canvas (home 2026-12-23: one silhouette style and size for every stat,
quiet tinted tiles instead of bright filled circles). Pure canvas lines, so they stay sharp at any Windows scale."""
from __future__ import annotations

import math

from .common import COLORS

# key -> (line colour, shape name)
TINT = {
    'dps_rare': ('#d9b66a', 'sword'), 'dps_boss': ('#d9b66a', 'crown'),
    'Life': ('#e07a7a', 'heart'), 'EnergyShield': ('#8cb8e8', 'diamond'),
    'Evasion': ('#86c79c', 'wind'), 'Armour': ('#b8bec8', 'shield'),
    'FireResist': ('#e38a62', 'flame'), 'ColdResist': ('#7cc0e6', 'snow'),
    'LightningResist': ('#e6cf6a', 'bolt'), 'ChaosResist': ('#b98ad8', 'chaos'),
}


def mix(a: str, b: str, t: float) -> str:
    """Colour between a (t=0) and b (t=1)."""
    pa = [int(a[i:i + 2], 16) for i in (1, 3, 5)]
    pb = [int(b[i:i + 2], 16) for i in (1, 3, 5)]
    return '#' + ''.join(f'{round(x + (y - x) * t):02x}' for x, y in zip(pa, pb))


def _round_rect(c, x0, y0, x1, y1, r, **kw):
    pts = [x0 + r, y0, x1 - r, y0, x1, y0, x1, y0 + r, x1, y1 - r, x1, y1, x1 - r, y1, x0 + r, y1, x0, y1,
           x0, y1 - r, x0, y0 + r, x0, y0]
    return c.create_polygon(pts, smooth=True, **kw)


def _glyph(c, shape, x, y, s, col, w, tags):
    """Shape in the box (x, y, s, s), line width w."""
    P = lambda *xy: [v * s + (x if i % 2 == 0 else y) for i, v in enumerate(xy)]      # noqa: E731
    line = dict(fill=col, width=w, capstyle='round', joinstyle='round', tags=tags)
    if shape == 'sword':
        c.create_line(*P(0.24, 0.76, 0.76, 0.24), **line)
        c.create_line(*P(0.24, 0.52, 0.48, 0.76), **line)
        c.create_line(*P(0.76, 0.24, 0.62, 0.26), **line)
    elif shape == 'crown':
        c.create_line(*P(0.2, 0.72, 0.2, 0.34, 0.37, 0.52, 0.5, 0.26, 0.63, 0.52, 0.8, 0.34, 0.8, 0.72, 0.2, 0.72),
                      **line)
    elif shape == 'heart':
        c.create_line(*P(0.5, 0.78, 0.22, 0.5, 0.2, 0.32, 0.34, 0.22, 0.5, 0.34, 0.66, 0.22, 0.8, 0.32, 0.78, 0.5,
                         0.5, 0.78), smooth=True, **line)
    elif shape == 'diamond':
        c.create_line(*P(0.5, 0.18, 0.8, 0.5, 0.5, 0.82, 0.2, 0.5, 0.5, 0.18), **line)
        c.create_line(*P(0.5, 0.36, 0.64, 0.5, 0.5, 0.64, 0.36, 0.5, 0.5, 0.36), fill=col, width=max(1, w - 1),
                      tags=tags)
    elif shape == 'wind':
        for yy, x1 in ((0.32, 0.72), (0.5, 0.82), (0.68, 0.62)):
            c.create_line(*P(0.18, yy, x1 - 0.1, yy, x1, yy - 0.08), smooth=True, **line)
    elif shape == 'shield':
        c.create_line(*P(0.5, 0.18, 0.78, 0.28, 0.76, 0.52, 0.5, 0.82, 0.24, 0.52, 0.22, 0.28, 0.5, 0.18),
                      smooth=False, **line)
    elif shape == 'flame':
        c.create_line(*P(0.5, 0.8, 0.26, 0.62, 0.32, 0.4, 0.44, 0.48, 0.5, 0.18, 0.66, 0.4, 0.74, 0.62, 0.5, 0.8),
                      smooth=True, **line)
    elif shape == 'snow':
        for a in (90, 30, -30):
            dx, dy = 0.32 * math.cos(math.radians(a)), 0.32 * math.sin(math.radians(a))
            c.create_line(*P(0.5 - dx, 0.5 - dy, 0.5 + dx, 0.5 + dy), **line)
    elif shape == 'bolt':
        c.create_line(*P(0.58, 0.16, 0.3, 0.54, 0.5, 0.54, 0.42, 0.84, 0.72, 0.44, 0.52, 0.44, 0.58, 0.16), **line)
    elif shape == 'chaos':
        pts = []
        for i in range(26):
            t = i / 25
            a, r = t * 2.2 * math.pi, 0.06 + 0.28 * t
            pts += [0.5 + r * math.cos(a), 0.5 + r * math.sin(a)]
        c.create_line(*P(*pts), smooth=True, **line)


def draw(c, key: str, x: float, y: float, size: float, tags=(), tile=True):
    """Tile with the stat's glyph; (x, y) = top-left. Returns the size used."""
    col, shape = TINT.get(key, ('#a7b0bf', 'diamond'))
    if tile:
        _round_rect(c, x, y, x + size, y + size, size * 0.28, fill=mix(COLORS['bg'], col, 0.16),
                    outline=mix(COLORS['bg'], col, 0.45), width=1, tags=tags)
    w = max(1.5, size / 13)
    _glyph(c, shape, x + size * 0.08, y + size * 0.08, size * 0.84, col, w, tags)
    return size
