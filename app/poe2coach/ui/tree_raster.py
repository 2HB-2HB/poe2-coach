"""Passive tree background drawn as ONE picture (Pillow) instead of ~9,000 canvas items.

Why: a Tk canvas redraws every line and circle it holds on each zoom step, drag step and window resize. With the
whole tree (about 5,000 links + 4,300 nodes) that was the lag on office PCs. Now the links and plain node circles
are painted into one image of the visible area (plus a margin for dragging) and the canvas holds that one image,
plus the few pictures/numbers/cards for the nodes in view. Without Pillow the old canvas drawing is used.

Also keeps simple frame-time numbers and writes them to log.txt as "[perf]" lines, so slow PCs can be measured.
Nothing here reads the screen or the game.
"""
from __future__ import annotations

import os
import time

IMPORT_ERROR = ''
try:                                  # bundled with the app from 1.0.66; older installs fall back to the canvas
    from PIL import Image, ImageDraw, ImageTk
except Exception as exc:              # pragma: no cover - depends on the install
    Image = ImageDraw = ImageTk = None
    IMPORT_ERROR = f'{type(exc).__name__}: {str(exc)[:120]}'


def available(mode: str = 'picture') -> bool:
    if os.environ.get('POE2COACH_TREE_CANVAS') or mode == 'canvas' or IMPORT_ERROR:
        return False
    return Image is not None


def tk_arc_to_pil(start, extent):
    """Tk arcs go counter-clockwise from 3 o'clock (y up); Pillow goes clockwise (y down)."""
    a, b = start, start + extent
    return -max(a, b), -min(a, b)


class Perf:
    """Frame times by kind ('render', 'zoom', 'drag', 'resize'); one summary line in the log now and then."""

    def __init__(self, name, every=30.0):
        self.name, self.every = name, every
        self.data = {}
        self.last = time.monotonic()

    def add(self, kind, ms):
        n, tot, mx = self.data.get(kind, (0, 0.0, 0.0))
        self.data[kind] = (n + 1, tot + ms, max(mx, ms))
        if time.monotonic() - self.last >= self.every:
            self.flush()

    def flush(self):
        if not self.data:
            return
        parts = [f'{k} n={n} avg={tot / n:.0f}ms max={mx:.0f}ms' for k, (n, tot, mx) in sorted(self.data.items())]
        print(f'[perf] {self.name}: ' + ' | '.join(parts), flush=True)
        self.data = {}
        self.last = time.monotonic()


class Raster:
    """Paints links + node circles of the visible area into one canvas image (tag 'bg', always lowest)."""

    MARGIN = 0.1          # extra picture around the view (share of width/height) so short drags need no repaint

    def __init__(self, canvas, bg):
        self.c = canvas
        self.bg = bg
        self.photo = None
        self.im = None
        self.fast = False
        self.item = None
        self.size = None
        self.last_ms = 0.0

    def covers(self):
        """True while the current picture still fills the whole visible canvas (after drags)."""
        if self.item is None or self.size is None:
            return False
        try:
            x, y = self.c.coords(self.item)
        except Exception:
            return False
        w, h = self.c.winfo_width(), self.c.winfo_height()
        return x <= 0 and y <= 0 and x + self.size[0] >= w and y + self.size[1] >= h

    def render(self, scale, origin, edges, nodes, fast=False):
        """edges: [(geometry, colour, width)] in drawing order; geometry = ('line', x1, y1, x2, y2) or
        ('arc', cx, cy, r, start, extent) in world units. nodes: [(x, y, radius, fill, outline)] world units."""
        t0 = time.perf_counter()
        c = self.c
        w, h = max(1, c.winfo_width()), max(1, c.winfo_height())
        mx, my = (0, 0) if fast else (int(w * self.MARGIN), int(h * self.MARGIN))   # fast = mid-zoom, no margin
        self.fast = fast
        W, H = w + 2 * mx, h + 2 * my
        ox, oy = origin[0] + mx, origin[1] + my          # picture pixel of world (0, 0)
        if self.im is not None and self.im.size == (W, H):
            im = self.im
            im.paste(self.bg, (0, 0, W, H))                     # reuse the buffer (no new allocation)
        else:
            im = self.im = Image.new('RGB', (W, H), self.bg)
        d = ImageDraw.Draw(im)
        core = d.draw
        inks = {}

        def ink(col):
            got = inks.get(col)
            if got is None:
                got = inks[col] = d._getink(col)[0]
            return got
        s = scale
        line, arc, ellipse = core.draw_lines, core.draw_arc, core.draw_ellipse
        for g, col, width in edges:
            if g[0] == 'line':
                x1, y1, x2, y2 = g[1] * s + ox, g[2] * s + oy, g[3] * s + ox, g[4] * s + oy
                if (x1 < 0 and x2 < 0) or (x1 > W and x2 > W) or (y1 < 0 and y2 < 0) or (y1 > H and y2 > H):
                    continue
                line(((x1, y1), (x2, y2)), ink(col), width)
            else:
                cx, cy, r = g[1] * s + ox, g[2] * s + oy, g[3] * s
                if cx + r < 0 or cx - r > W or cy + r < 0 or cy - r > H or r < 0.5:
                    continue
                a0, a1 = tk_arc_to_pil(g[4], g[5])
                arc((cx - r, cy - r, cx + r, cy + r), a0, a1, ink(col), width)
        for x, y, r, fill, outline in nodes:
            X, Y, R = x * s + ox, y * s + oy, r * s
            if R < 1.5:
                R = 1.5
            if X + R < 0 or X - R > W or Y + R < 0 or Y - R > H:
                continue
            box = (X - R, Y - R, X + R, Y + R)
            fi = ink(fill)
            ellipse(box, fi, 1)
            if outline != fill:
                ellipse(box, ink(outline), 0, 2 if R > 3 else 1)
        if self.photo is not None and self.size == (W, H):
            self.photo.paste(im)
        else:
            self.photo = ImageTk.PhotoImage(im, master=c)
            self.size = (W, H)
        if self.item is None:
            self.item = c.create_image(-mx, -my, image=self.photo, anchor='nw', tags=('bg',))
        else:
            c.itemconfigure(self.item, image=self.photo)
            c.coords(self.item, -mx, -my)
        c.tag_lower(self.item)
        self.last_ms = (time.perf_counter() - t0) * 1000
        return self.last_ms
