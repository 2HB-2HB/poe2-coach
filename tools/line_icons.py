"""Menu icons as one family of line icons (home 2026-12-23: same stroke and size everywhere, quiet blue-grey,
gold only for the selected page). Drawn on a 24-unit grid at 8x and scaled down, so every size is sharp:
assets/line-<name>-<size>.png (normal) and line-<name>-sel-<size>.png (selected). Run: python tools/line_icons.py"""
from __future__ import annotations

import math
from pathlib import Path

from PIL import Image, ImageDraw

OUT = Path(__file__).resolve().parents[1] / 'app' / 'poe2coach' / 'assets'
SIZES = (18, 20, 24, 32)
COLS = {'': (143, 160, 184), '-sel': (232, 182, 76)}
SS = 8                                   # supersampling


def _icon(name, d, s, col):
    k = s * SS / 24.0
    w = max(2, round(1.8 * k))
    P = lambda pts: [(x * k, y * k) for x, y in pts]          # noqa: E731

    def line(pts, closed=False):
        pts = P(pts)
        if closed:
            pts = pts + [pts[0]]
        d.line(pts, fill=col, width=w, joint='curve')
        for x, y in (pts[0], pts[-1]):
            d.ellipse((x - w / 2, y - w / 2, x + w / 2, y + w / 2), fill=col)

    def circle(cx, cy, r, fill=False):
        box = (k * (cx - r), k * (cy - r), k * (cx + r), k * (cy + r))
        d.ellipse(box, outline=col, width=w, fill=col if fill else None)

    def arc(cx, cy, r, a0, a1):
        pts = [(cx + r * math.cos(math.radians(a)), cy + r * math.sin(math.radians(a))) for a in range(a0, a1 + 1, 6)]
        line(pts)

    if name == 'build':                  # stacked layers
        line([(12, 3.5), (21, 8), (12, 12.5), (3, 8)], closed=True)
        line([(3, 12), (12, 16.5), (21, 12)])
        line([(3, 16), (12, 20.5), (21, 16)])
    elif name == 'guide':                # route with a flag
        line([(4, 20), (9, 15), (13, 17), (18, 11)])
        line([(18, 11), (18, 3.5)])
        line([(18, 3.5), (21.5, 5.5), (18, 7.5)])
        circle(4, 20, 1.2, True)
    elif name == 'tips':                 # light bulb
        arc(12, 10, 6.5, 140, 400)
        line([(7, 14.5), (9, 17.5), (15, 17.5), (17, 14.5)])
        line([(9.5, 20.5), (14.5, 20.5)])
    elif name == 'gem':
        line([(7, 4), (17, 4), (21.5, 9), (12, 20.5), (2.5, 9)], closed=True)
        line([(2.5, 9), (21.5, 9)])
        line([(9.5, 4), (12, 9), (14.5, 4)])
        line([(12, 9), (12, 20.5)])
    elif name == 'design':               # drafting compass
        line([(12, 3), (12, 6)])
        circle(12, 7.5, 1.8)
        line([(10.8, 9), (5.5, 20.5)])
        line([(13.2, 9), (18.5, 20.5)])
        line([(7.5, 15.5), (16.5, 15.5)])
    elif name == 'item':                 # magnifier
        circle(10, 10, 6)
        line([(14.5, 14.5), (20.5, 20.5)])
    elif name == 'craft':                # hammer
        line([(4, 8), (12, 3.5), (15, 6), (7, 11)], closed=True)
        line([(11, 7.5), (20.5, 20)])
    elif name == 'market':               # rising chart
        line([(3.5, 3.5), (3.5, 20.5), (20.5, 20.5)])
        line([(7, 16), (11, 11.5), (14, 14), (20, 7)])
        line([(16, 7), (20, 7), (20, 11)])
    elif name == 'passive':              # node tree
        circle(12, 5, 2.2)
        circle(5.5, 18.5, 2.2)
        circle(18.5, 18.5, 2.2)
        circle(12, 13, 1.6, True)
        line([(12, 7.2), (12, 11.4)])
        line([(10.8, 14.2), (7.2, 16.8)])
        line([(13.2, 14.2), (16.8, 16.8)])
    elif name == 'atlas':                # folded map
        line([(3, 6), (9, 3.5), (15, 6), (21, 3.5), (21, 18), (15, 20.5), (9, 18), (3, 20.5)], closed=True)
        line([(9, 3.5), (9, 18)])
        line([(15, 6), (15, 20.5)])
    elif name == 'waystone':             # waystone: hexagon with a core
        pts = [(12 + 8.5 * math.cos(math.radians(a)), 12 + 8.5 * math.sin(math.radians(a))) for a in range(-90, 270, 60)]
        line(pts, closed=True)
        line([(12, 8), (15.5, 12), (12, 16), (8.5, 12)], closed=True)
    elif name == 'temple':               # temple front
        line([(3, 9), (12, 3.5), (21, 9)], closed=True)
        for x in (6.5, 12, 17.5):
            line([(x, 11.5), (x, 17.5)])
        line([(3, 20.5), (21, 20.5)])
    elif name == 'settings':             # sliders
        for y, x in ((6, 15), (12, 8), (18, 13)):
            line([(3.5, y), (20.5, y)])
            circle(x, y, 2.2, True)
    elif name == 'patch':                # document
        line([(6, 3), (14.5, 3), (19, 7.5), (19, 21), (6, 21)], closed=True)
        line([(14.5, 3), (14.5, 7.5), (19, 7.5)])
        for y in (11.5, 15, 18):
            line([(9, y), (16, y)])
    else:
        raise KeyError(name)


NAMES = ('build', 'guide', 'tips', 'gem', 'design', 'item', 'craft', 'market', 'passive', 'atlas', 'waystone',
         'temple', 'settings', 'patch')


def main():
    for name in NAMES:
        for suf, col in COLS.items():
            for s in SIZES:
                im = Image.new('RGBA', (s * SS, s * SS), (0, 0, 0, 0))
                _icon(name, ImageDraw.Draw(im), s, col + (255,))
                im.resize((s, s), Image.LANCZOS).save(OUT / f'line-{name}{suf}-{s}.png')
    print('written', len(NAMES) * len(COLS) * len(SIZES))


if __name__ == '__main__':
    main()
