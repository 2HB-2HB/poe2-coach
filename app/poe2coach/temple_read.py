"""Reading the Atziri's Temple console from ONE picture (taken by one key press): groundwork.

Not switched on yet (READY False): it still needs real 1.0 console screenshots at the player's resolution to
check the grid position guess, the icon size inside a cell and the score limits. What is here and tested on
made-up pictures:

- Diamond: where the 9x9 grid sits on the picture, from its 4 outer corners (or from the top and bottom corner
  plus a width/height ratio). Cell (r, c) uses the planner's layout: (0, 0) = top corner, (8, 8) = bottom,
  (8, 0) = left, (0, 8) = right. A slight camera tilt is fine (the 4 corners need not form a perfect diamond).
- classify_cell: one cell -> empty / path / room type, by comparing the middle of the cell with the bundled room
  icons (data/temple/icons, drawn over the cell's own background colour, a few icon sizes), and the corridor's
  sandy colour for paths. Pure Pillow, no numpy.
- read_grid: all 81 cells -> {(r, c): (kind, score)}; to_grid turns it into a temple.Grid for the planner.
- cards_from_lines: the card names read beside the grid (Korean or English) -> room types.

Rule (GGG policy, same as every read in the coach): this module never takes a picture itself. It only looks at the
one picture the key press already took (win/winapi.grab), and nothing here runs on a timer.
"""
from __future__ import annotations

import re
from functools import lru_cache

from . import paths, temple

try:
    from PIL import Image, ImageChops, ImageFilter, ImageStat
except ImportError:                      # the read is optional
    Image = ImageChops = ImageFilter = ImageStat = None

READY = False
N = temple.N
CMP = 28                                 # what was found in a cell and each icon are compared at CMP x CMP
REGION = 0.62                            # share of the cell width looked at around its centre (upright square)
WORK = 64                                # that square is first brought to WORK x WORK pixels
INK = 20                                 # brightness difference from the cell's own colour that counts as "something"
MATCH_MAX = 30.0                         # mean difference under the icon (0-255): above = not that icon
MATCH_CLEAR = 0.10                       # and beat the next-best icon by this share (else 'unknown')
MATCH_GAIN = 0.35                        # must beat "plain background" by this share, else not that icon
PATH_SHARE = 0.18                        # share of sandy corridor pixels that makes a cell a path
MIN_INK = 0.01                           # less than this share of "something" = empty cell
# Where the grid probably is inside the game window (fractions of the window). From a 0.5 video picture only:
# replaced by measured values once real screenshots arrive. The player can always mark the corners instead.
GUESS = {'cx': 0.62, 'top': 0.10, 'bottom': 0.90, 'aspect': 1.0}


# ------------------------------------------------------------------------------------------------ geometry
class Diamond:
    """The grid's 4 outer corners on the picture: top, right, bottom, left (x, y)."""

    def __init__(self, top, right, bottom, left):
        self.top, self.right, self.bottom, self.left = (tuple(map(float, p)) for p in (top, right, bottom, left))

    @classmethod
    def from_two(cls, top, bottom, aspect=1.0) -> 'Diamond':
        """Top + bottom corner; the side corners sit halfway down, half the height * aspect to each side."""
        (tx, ty), (bx, by) = top, bottom
        mx, my = (tx + bx) / 2, (ty + by) / 2
        half = abs(by - ty) / 2 * aspect
        return cls(top, (mx + half, my), bottom, (mx - half, my))

    @classmethod
    def guess(cls, game_box, guess=None) -> 'Diamond':
        """A first guess from the game window box (l, t, r, b), before anything was marked."""
        g = dict(GUESS, **(guess or {}))
        l, t, r, b = game_box
        w, h = r - l, b - t
        x = l + w * g['cx']
        return cls.from_two((x, t + h * g['top']), (x, t + h * g['bottom']), g['aspect'])

    def point(self, u, v):
        """u = 0..1 along the columns (top -> right side), v = 0..1 along the rows (top -> left side)."""
        tx, ty = self.top
        rx, ry = self.right
        bx, by = self.bottom
        lx, ly = self.left
        return (tx + u * (rx - tx) + v * (lx - tx) + u * v * (bx - rx - lx + tx),
                ty + u * (ry - ty) + v * (ly - ty) + u * v * (by - ry - ly + ty))

    def centre(self, r, c):
        return self.point((c + 0.5) / N, (r + 0.5) / N)

    def cell_size(self) -> float:
        """Width of one cell's diamond on screen (corner to corner, left to right)."""
        return abs(self.right[0] - self.left[0]) / N

    def cell_at(self, x, y):
        """The cell under a picture point (None outside), by a few steps of inverting point()."""
        u, v = 0.5, 0.5
        for _ in range(20):
            px_, py_ = self.point(u, v)
            ex, ey = x - px_, y - py_
            # numerical Jacobian
            ux, uy = (a - b for a, b in zip(self.point(u + 1e-3, v), (px_, py_)))
            vx, vy = (a - b for a, b in zip(self.point(u, v + 1e-3), (px_, py_)))
            det = ux * vy - uy * vx
            if abs(det) < 1e-12:
                return None
            du = (ex * vy - ey * vx) / det * 1e-3
            dv = (ux * ey - uy * ex) / det * 1e-3
            u, v = u + du, v + dv
        if not (0 <= u < 1 and 0 <= v < 1):
            return None
        return int(v * N), int(u * N)

    def to_dict(self) -> dict:
        return {'top': list(self.top), 'right': list(self.right), 'bottom': list(self.bottom), 'left': list(self.left)}

    @classmethod
    def from_dict(cls, d) -> 'Diamond | None':
        try:
            return cls(d['top'], d['right'], d['bottom'], d['left'])
        except (KeyError, TypeError, ValueError):
            return None


# ------------------------------------------------------------------------------------------------ pictures
def shot_image(shot):
    """win/winapi Shot (width, height, BGRA bytes) -> RGB picture (no new capture)."""
    w, h, raw = shot[0], shot[1], shot[2]
    return Image.frombuffer('RGBA', (w, h), bytes(raw), 'raw', 'BGRA', 0, 1).convert('RGB')


@lru_cache(maxsize=1)
def icon_files() -> dict:
    """room type -> RGBA icon picture (only types the player can see on the grid)."""
    out = {}
    if Image is None:
        return out
    for t, e in temple.types().items():
        f = e.get('icon')
        p = paths.DATA / 'temple' / 'icons' / f if f else None
        if p is not None and p.is_file():
            try:
                out[t] = Image.open(p).convert('RGBA')
            except OSError:
                continue
    return out


@lru_cache(maxsize=256)
def _alpha_box(t):
    """The icon's visible part, made square around its middle (on the 64 px icon)."""
    ic = icon_files()[t]
    a = ic.getchannel('A').point(lambda v: 255 if v > 96 else 0)
    return _square(a.getbbox() or (0, 0) + ic.size, None, pad=0.0)


@lru_cache(maxsize=256)
def _icon_tight(t):
    return icon_files()[t].crop(_alpha_box(t)).resize((CMP, CMP), Image.LANCZOS)


@lru_cache(maxsize=256)
def _icon_mask(t):
    return _icon_tight(t).getchannel('A').point(lambda v: 255 if v > 96 else 0)


@lru_cache(maxsize=8192)
def _icon_ink_box(t, bg):
    """Which part of the icon would stand out from this cell colour (what the cell search finds)."""
    ic = icon_files()[t]
    comp = Image.new('RGB', ic.size, bg)
    comp.paste(ic, (0, 0), ic)
    ink = ImageChops.difference(comp, Image.new('RGB', ic.size, bg)).convert('L').point(
        lambda v: 255 if v > INK else 0).filter(ImageFilter.MedianFilter(3))
    return ink.getbbox()


def _square(box, size, pad=0.06):
    """A box made square around its middle, a little bigger (may reach past the picture: crop pads it)."""
    l, t, r, b = box
    side = max(r - l, b - t) * (1 + pad)
    cx, cy = (l + r) / 2, (t + b) / 2
    return tuple(int(round(v)) for v in (cx - side / 2, cy - side / 2, cx + side / 2, cy + side / 2))


def _region_box_for(t, found, bg):
    """Where icon t would sit in the cell picture if `found` (what stood out) is its standing-out part."""
    ib = _icon_ink_box(t, bg)
    if not ib:
        return None
    fw, fh = found[2] - found[0], found[3] - found[1]
    iw, ih = ib[2] - ib[0], ib[3] - ib[1]
    k = max(fw, fh) / max(iw, ih, 1)                  # icon pixels -> cell picture pixels
    al, at, ar, ab = _alpha_box(t)
    fx, fy = (found[0] + found[2]) / 2, (found[1] + found[3]) / 2
    ix, iy = (ib[0] + ib[2]) / 2, (ib[1] + ib[3]) / 2
    return tuple(int(round(v)) for v in (fx + (al - ix) * k, fy + (at - iy) * k, fx + (ar - ix) * k,
                                          fy + (ab - iy) * k))


def _background(patch):
    """The cell's plain colour: the median of a thin ring at the edge of the square."""
    w, h = patch.size
    px = patch.load()
    ring = [px[x, y] for x in range(w) for y in (0, 1, h - 2, h - 1)] + \
           [px[x, y] for y in range(2, h - 2) for x in (0, 1, w - 2, w - 1)]
    return tuple(sorted(p[i] for p in ring)[len(ring) // 2] for i in range(3))


def _sandy(p) -> bool:
    """Corridor colour: warm brown/tan (red > green > blue, clearly warm, not dark, not bright white)."""
    r, g, b = p[:3]
    return r >= g >= b and r - b >= 28 and 55 <= r <= 225


def cell_region(img, diamond: Diamond, r, c):
    """An upright square around the cell's centre (REGION of the cell width), at WORK x WORK."""
    x, y = diamond.centre(r, c)
    half = diamond.cell_size() * REGION / 2
    box = tuple(int(round(v)) for v in (x - half, y - half, x + half, y + half))
    return img.crop(box).resize((WORK, WORK), Image.BILINEAR)


def classify_region(region, types=None):
    """-> (kind, score): kind = room type, 'path' or 'empty'; score 0..1 (how sure).
    Finds the thing in the square first (what differs from the cell's own colour), so an icon a bit off-centre
    or a bit bigger/smaller than expected still lines up with the bundled icon before comparing."""
    bg = _background(region)
    bgq = tuple(v // 8 * 8 + 4 for v in bg)
    ink = ImageChops.difference(region, Image.new('RGB', region.size, bgq)).convert('L').point(
        lambda v: 255 if v > INK else 0).filter(ImageFilter.MedianFilter(3))    # specks go
    share = ImageStat.Stat(ink).mean[0] / 255
    found = ink.getbbox()
    if share < MIN_INK or not found:
        return 'empty', 1.0
    px = region.load()
    w, h = region.size
    pixels = [px[x, y] for x in range(0, w, 2) for y in range(0, h, 2)]
    sandy = sum(1 for p in pixels if _sandy(p)) / len(pixels)
    # a corridor runs out of the cell on at least two sides; an icon sits inside it
    edges = sum((found[0] <= 1, found[1] <= 1, found[2] >= w - 1, found[3] >= h - 1))
    if sandy >= PATH_SHARE and edges >= 2:
        return 'path', round(min(1.0, sandy / (PATH_SHARE * 2)), 3)
    flat = Image.new('RGB', (CMP, CMP), bgq)
    best = (None, 1e9, 0.0)
    second = 1e9
    for t in (types or icon_files()):
        if t not in icon_files():
            continue
        mask = _icon_mask(t)
        box = _region_box_for(t, found, bgq)
        if box is None or not mask.getbbox():
            continue
        obj = region.crop(box).resize((CMP, CMP), Image.BILINEAR).filter(ImageFilter.GaussianBlur(0.8))
        comp = flat.copy()
        ic = _icon_tight(t)
        comp.paste(ic, (0, 0), ic)
        comp = comp.filter(ImageFilter.GaussianBlur(0.8))
        diff = ImageStat.Stat(ImageChops.difference(obj, comp).convert('L'), mask).mean[0]
        if diff < best[1]:
            base = ImageStat.Stat(ImageChops.difference(obj, flat).convert('L'), mask).mean[0]
            second = best[1]
            best = (t, diff, base)
        elif diff < second:
            second = diff
    t, diff, base = best
    gain = (base - diff) / base if base > 0 else 0.0
    clear = (second - diff) / second if second < 1e9 else 1.0      # clearly better than the next icon
    if t is not None and diff <= MATCH_MAX and gain >= MATCH_GAIN and clear >= MATCH_CLEAR:
        return t, round(min(1.0, gain), 3)
    if sandy >= PATH_SHARE:
        return 'path', round(min(1.0, sandy / (PATH_SHARE * 2)), 3)
    return 'unknown', round(max(0.0, min(1.0, gain)), 3)


def read_grid(img, diamond: Diamond, skip=()) -> dict:
    """Every cell of the grid -> {(r, c): (kind, score)}; kind 'unknown' = something there the coach can't name.
    Cells in skip (entrance, Atziri) are left out."""
    out = {}
    for r in range(N):
        for c in range(N):
            if (r, c) in skip:
                continue
            out[(r, c)] = classify_region(cell_region(img, diamond, r, c))
    return out

def to_grid(cells: dict, base: 'temple.Grid | None' = None, min_score=0.0) -> 'temple.Grid':
    """Read cells -> a planner grid (entrance / Atziri / tier limit kept from base). Tiers are left to the planner."""
    g = temple.Grid() if base is None else temple.Grid(base.entrance, base.atziri, base.max_tier)
    for cell, (kind, score) in cells.items():
        if kind in ('empty', 'unknown') or score < min_score or cell in (g.entrance, g.atziri):
            continue
        t = 'Path' if kind == 'path' else kind
        if t in temple.types() and temple.types()[t]['kind'] != 'fixed':
            g.cells[cell] = {'type': t, 'tier': None}
    return g


def _norm(s: str) -> str:
    return re.sub(r'[\s·:\'’`-]+', '', (s or '').casefold())


def cards_from_lines(lines) -> list:
    """Card names read beside the grid -> room types, in order. OCR noise is tolerated: exact name first, then a
    name that contains / is contained in the line (at least 2 letters)."""
    names = []
    for t, e in temple.types().items():
        names.append((_norm(t), t))
        names.append((_norm(e['kr']), t))
        for tier in e['tiers'].values():
            names += [(_norm(tier['en']), t), (_norm(tier['kr']), t)]
    names = [(n, t) for n, t in names if n]
    out = []
    for line in lines or []:
        s = _norm(line)
        if not s:
            continue
        hit = next((t for n, t in names if n == s), None)
        if hit is None and len(s) >= 2:
            cands = [(len(n), t) for n, t in names if len(n) >= 2 and (n in s or s in n)]
            hit = max(cands)[1] if cands else None
        if hit is not None and temple.types()[hit]['kind'] != 'fixed':
            out.append(hit)
    return out
