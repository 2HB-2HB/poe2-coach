"""Reading the Atziri's Temple console from ONE picture (taken by one F6 press).

Measured on a real 1.0 console picture (2560x1440, home 2026-12-25):
- The 9x9 grid is a lattice of diamonds centred in the window: one cell step is (69.4, 59.4) px per 1440 px of
  window height, the top lattice corner 158.6 px below the window top. Cell (r, c) uses the planner's layout:
  (0, 0) = top corner, (8, 0) = left, (0, 8) = right, (8, 8) = bottom.
- The entrance pad sits OUTSIDE the grid in the middle of the lower-left side = (9, 4); Atziri's chamber sits
  outside in the middle of the upper-right side = (-1, 4).
- Empty cells are dark with a faint teal outline; path cells (and rooms joined to them) have a wooden floor;
  rooms show the bundled room icon at about 53 px (some drawn grey, so icons are compared in grey).
- The received cards are listed on the left: icon centres at x 380, y 345 + 141 k (k = 0..5), icon about 56 px;
  path cards show a wooden floor instead of an icon.

Finding the grid: the teal outlines at the measured place, searched a few pixels around (small UI differences).
Each cell: grey correlation against every room icon (best must be clear), else wooden floor = path, else empty.
Anything in between is 'unknown' (shown as "확인 필요", never guessed).

Rule (GGG policy, same as every read in the coach): this module never takes a picture itself. It only looks at the
one picture the key press already took (win/winapi.grab), and nothing here runs on a timer.
"""
from __future__ import annotations

import re
from functools import lru_cache

from . import paths, temple

try:
    from PIL import Image, ImageChops, ImageStat
except ImportError:                      # the read is optional
    Image = ImageChops = ImageStat = None

READY = True
N = temple.N
BASE_H = 1440.0                          # the measurements below are for a window this high
STEP_X, STEP_Y = 69.4, 59.4              # one cell step along a column / row, px at BASE_H
TOP_Y = 158.6                            # top lattice corner below the window top, px at BASE_H
OUTLINE = 0.9                            # the teal outline is the cell diamond shrunk to this share
ICON = 53                                # room icon size on the grid, px at BASE_H
CARD_ICON = 56                           # icon size on a card
CARD_X, CARD_Y0, CARD_DY, CARDS = 380, 345, 141, 6
ENTRANCE, ATZIRI = (9, 4), (-1, 4)       # outside the grid (measured), same as temple.DEFAULT_*
FIND_MIN = 0.70                          # share of outline samples that must look like outlines (grid found)
ROOM_MIN = 0.42                          # icon correlation that counts as that room
ROOM_GAP = 0.08                          # ... and beats the next icon by this much
NO_ICON = 0.30                           # below this nothing icon-like is there
WOOD_MIN = 0.35                          # share of wooden-floor pixels for a path / path card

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
    def measured(cls, game_box, dx=0.0, dy=0.0, k=1.0) -> 'Diamond':
        """Where the console grid sits in a game window box (l, t, r, b), from the measured 1.0 layout; dx, dy
        (px) and k (size) nudge it."""
        l, t, r, b = game_box
        s = (b - t) / BASE_H * k
        cx, top = (l + r) / 2 + dx, t + TOP_Y * (b - t) / BASE_H + dy
        sx, sy = STEP_X * s * N, STEP_Y * s * N
        return cls((cx, top), (cx + sx, top + sy), (cx, top + 2 * sy), (cx - sx, top + sy))

    @classmethod
    def guess(cls, game_box, guess=None) -> 'Diamond':
        """First guess before anything was found (kept for callers): the measured place."""
        return cls.measured(game_box)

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
    """room type -> RGBA icon picture (types that have a bundled icon)."""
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


def grid_kinds() -> list:
    """Room types that can stand on a grid cell (Atziri's chamber is outside the grid)."""
    return [t for t in icon_files() if temple.types()[t]['kind'] != 'fixed']


@lru_cache(maxsize=512)
def _template(t, size):
    """(grey icon, mask, mean, spread) of icon t at size x size, under its own visible part."""
    ic = icon_files()[t].resize((size, size), Image.LANCZOS)
    mask = ic.getchannel('A').point(lambda v: 255 if v > 128 else 0)
    grey = ic.convert('L')
    st = ImageStat.Stat(grey, mask)
    return grey, mask, st.mean[0], st.stddev[0]


def _corr(patch, tpl) -> float:
    """Grey correlation (-1..1) of a picture patch with an icon, under the icon's mask (colour and brightness free,
    so icons the game draws grey still match)."""
    grey, mask, m, sd = tpl
    ps = ImageStat.Stat(patch, mask)
    pm, psd = ps.mean[0], ps.stddev[0]
    if psd < 1 or sd < 1:
        return -1.0
    prod = ImageStat.Stat(ImageChops.multiply(patch, grey), mask).mean[0] * 255
    return (prod - pm * m) / (psd * sd)


def match_icon(grey_img, x, y, size, kinds, shift):
    """Best icons around (x, y): [(corr, type), ...] best first. Two steps: every icon on a coarse shift grid, then
    the 4 best on a fine one."""
    size = max(8, int(round(size)))
    half = size / 2

    def at(t, dx, dy):
        l, tp = int(round(x - half + dx)), int(round(y - half + dy))
        return _corr(grey_img.crop((l, tp, l + size, tp + size)), _template(t, size))

    coarse = max(2, int(round(shift / 2)))
    grid = sorted({-shift, -coarse, 0, coarse, shift}) if shift >= 8 else (-coarse, 0, coarse)
    first = []
    for t in kinds:
        best = max(at(t, dx, dy) for dx in grid for dy in grid)
        first.append((best, t))
    first.sort(reverse=True)
    step = max(1, int(round(size / 28)))
    fine = []
    for _b, t in first[:4]:
        fine.append(max((at(t, dx, dy), dx, dy, t) for dx in range(-shift, shift + 1, step)
                        for dy in range(-shift, shift + 1, step)))
    fine.sort(reverse=True)
    out = []
    for i, (b, bx, by, t) in enumerate(fine):
        if i < 2 and step > 1:                       # last pixel step for the two best
            b = max(b, max(at(t, bx + dx, by + dy) for dx in (-1, 0, 1) for dy in (-1, 0, 1)))
        out.append((round(b, 3), t))
    out.sort(reverse=True)
    return out + [(round(b, 3), t) for b, t in first[4:]]


def _warm(p) -> bool:
    """Wooden floor / gold trim: warm brown (red >= green >= blue, a little warm, not black)."""
    r, g, b = p[:3]
    return r >= g >= b and r - b >= 8 and r >= 22


def _shares(px, x, y, half, step):
    """(wooden share, bright share) of a square around (x, y)."""
    n = warm = bright = 0
    k = -half
    while k <= half:
        j = -half
        while j <= half:
            p = px[int(x + k), int(y + j)]
            n += 1
            warm += _warm(p)
            bright += (p[0] + p[1] + p[2]) > 180
            j += step
        k += step
    return warm / n, bright / n


# ------------------------------------------------------------------------------------------------ finding the grid
def _is_line(p) -> bool:
    r, g, b = p[:3]
    return min(g - r, b - r) >= 5 or (r - b >= 50 and r >= 110)      # teal outline, or a room's gold frame


def fit_score(px, size, dia: Diamond, top_cells=24) -> float:
    """How well the cell outlines of this diamond sit on outline pixels: the mean hit share of the best cells
    (rooms hide outlines, so only the clearest top_cells count)."""
    w, h = size
    hw = (dia.right[0] - dia.top[0]) / N * OUTLINE
    hh = (dia.right[1] - dia.top[1]) / N * OUTLINE
    shares = []
    for r in range(N):
        for c in range(N):
            x, y = dia.centre(r, c)
            hits = tot = 0
            for (ax, ay), (bx, by) in (((x, y - hh), (x + hw, y)), ((x + hw, y), (x, y + hh)),
                                       ((x, y + hh), (x - hw, y)), ((x - hw, y), (x, y - hh))):
                for f in (0.3, 0.5, 0.7):
                    X, Y = int(ax + (bx - ax) * f), int(ay + (by - ay) * f)
                    tot += 1
                    if 0 <= X < w and 2 <= Y < h - 2:
                        hits += any(_is_line(px[X, Y + o]) for o in (-2, -1, 0, 1, 2))
            shares.append(hits / tot)
    shares.sort(reverse=True)
    return sum(shares[:top_cells]) / top_cells


def locate(img, game_box):
    """(Diamond, fit) of the console grid in this picture: the measured place, searched a little around."""
    px = img.load()
    best = (-1.0, 0.0, 0.0, 1.0)
    s = (game_box[3] - game_box[1]) / BASE_H
    reach, step = int(round(24 * s)), max(2, int(round(4 * s)))
    for dx in range(-reach, reach + 1, step):
        for dy in range(-reach, reach + 1, step):
            f = fit_score(px, img.size, Diamond.measured(game_box, dx, dy))
            if f > best[0]:
                best = (f, dx, dy, 1.0)
    if best[0] < FIND_MIN - 0.2:
        return Diamond.measured(game_box, best[1], best[2]), round(best[0], 3)   # clearly not the console
    for k_set, span, st in (((0.99, 1.0, 1.01), step - 2, 2), ((None,), 1, 1)):
        _f, bx, by, bk = best
        for k in k_set:
            k = bk if k is None else k
            for dx in range(bx - span, bx + span + 1, st):
                for dy in range(by - span, by + span + 1, st):
                    f = fit_score(px, img.size, Diamond.measured(game_box, dx, dy, k))
                    if f > best[0]:
                        best = (f, dx, dy, k)
    f, dx, dy, k = best
    return Diamond.measured(game_box, dx, dy, k), round(f, 3)


# ------------------------------------------------------------------------------------------------ cells and cards
def classify_cell(img, grey, dia: Diamond, cell, kinds=None):
    """-> (kind, score): a room type, 'path', 'empty' or 'unknown' (something there the coach can't name)."""
    px = img.load()
    s = dia.cell_size() / (2 * STEP_X)
    x, y = dia.centre(*cell)
    wood, bright = _shares(px, x, y, max(4, int(24 * s)), max(2, int(4 * s)))
    if wood < 0.1 and bright < 0.02:
        return 'empty', 1.0
    hits = match_icon(grey, x, y, ICON * s, kinds or grid_kinds(), max(2, int(round(6 * s))))
    (b1, t1), b2 = hits[0], (hits[1][0] if len(hits) > 1 else -1.0)
    if b1 >= ROOM_MIN and b1 - b2 >= ROOM_GAP:
        return t1, b1
    if b1 < NO_ICON:
        return ('path', round(wood, 3)) if wood >= WOOD_MIN else ('empty', round(1 - wood, 3))
    return 'unknown', b1


def read_grid(img, diamond: Diamond, skip=(), grey=None) -> dict:
    """Every cell of the grid -> {(r, c): (kind, score)}."""
    grey = grey or img.convert('L')
    kinds = grid_kinds()
    return {(r, c): classify_cell(img, grey, diamond, (r, c), kinds)
            for r in range(N) for c in range(N) if (r, c) not in skip}


def read_cards(img, grey, game_box, k=1.0) -> list:
    """The received cards, top to bottom: [(kind, score)] with kind a room type, 'path' or 'unknown'. The list
    ends at the first empty place."""
    px = img.load()
    l, t, _r, b = game_box
    s = (b - t) / BASE_H * k
    kinds = grid_kinds()
    out = []
    for i in range(CARDS):
        x, y = l + CARD_X * s, t + (CARD_Y0 + CARD_DY * i) * s
        if y + 30 * s >= img.size[1]:
            break
        wood, bright = _shares(px, x, y, max(4, int(24 * s)), max(2, int(4 * s)))
        hits = match_icon(grey, x, y, CARD_ICON * s, kinds, max(2, int(round(10 * s))))
        (b1, t1), b2 = hits[0], (hits[1][0] if len(hits) > 1 else -1.0)
        if b1 >= ROOM_MIN and b1 - b2 >= ROOM_GAP:
            out.append((t1, b1))
        elif b1 < NO_ICON and wood >= WOOD_MIN:
            out.append(('path', round(wood, 3)))
        elif wood < 0.1 and bright < 0.02:
            break                                    # no card here: the list ended
        else:
            out.append(('unknown', b1))
    return out


def read_console(img, game_box) -> dict:
    """One console picture -> {'found', 'fit', 'atziri', 'diamond', 'cells', 'cards'}. found needs the outlines in
    place AND Atziri's chamber icon above the grid, so another screen with teal lines is not taken for it."""
    dia, fit = locate(img, game_box)
    out = {'found': False, 'fit': fit, 'atziri': 0.0, 'diamond': dia, 'cells': {}, 'cards': []}
    if fit < FIND_MIN:
        return out
    grey = img.convert('L')
    s = dia.cell_size() / (2 * STEP_X)
    x, y = dia.centre(*ATZIRI)
    atz = "Atziri's Chamber"
    hits = match_icon(grey, x, y, ICON * s, [atz] + grid_kinds(), max(2, int(round(6 * s))))
    out['atziri'] = next(b for b, t in hits if t == atz)
    if hits[0][1] != atz or out['atziri'] < ROOM_MIN:
        return out
    out['found'] = True
    out['cells'] = read_grid(img, dia, grey=grey)
    k = (dia.cell_size() / (2 * STEP_X)) / ((game_box[3] - game_box[1]) / BASE_H)
    out['cards'] = read_cards(img, grey, game_box, k)
    return out


def summary(res) -> dict:
    """Counts for logs (numbers only): rooms, paths, unknown cells, cards, unknown cards."""
    cells = res.get('cells') or {}
    kinds = [k for k, _s in cells.values()]
    return {'fit': res.get('fit'), 'atziri': res.get('atziri'),
            'rooms': sum(1 for k in kinds if k not in ('path', 'empty', 'unknown')),
            'paths': kinds.count('path'), 'unknown': kinds.count('unknown'),
            'cards': len(res.get('cards') or []),
            'unknown_cards': sum(1 for k, _s in res.get('cards') or [] if k == 'unknown')}


def to_grid(cells: dict, base: 'temple.Grid | None' = None, min_score=0.0) -> 'temple.Grid':
    """Read cells -> a planner grid (tier limit kept from base; entrance / Atziri at the measured places).
    Tiers are left to the planner."""
    cap = base.max_tier if base is not None else 3
    g = temple.Grid(ENTRANCE, ATZIRI, cap)
    for cell, (kind, score) in cells.items():
        if kind in ('empty', 'unknown') or score < min_score or cell in (g.entrance, g.atziri):
            continue
        t = 'Path' if kind == 'path' else kind
        if t in temple.types() and temple.types()[t]['kind'] != 'fixed':
            g.cells[cell] = {'type': t, 'tier': None}
    return g


def card_types(cards) -> list:
    """Read cards -> planner card types (unknown ones left out)."""
    return ['Path' if k == 'path' else k for k, _s in cards if k != 'unknown' and (k == 'path' or k in temple.types())]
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
