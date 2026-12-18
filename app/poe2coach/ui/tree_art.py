"""Node pictures for the in-app passive tree (icons in their game frames, like the website tree viewers).

data/tree_art/ is made once by tools/tree_art.py from Path of Building 2's tree art (Grinding Gear Games).
Tk can only shrink or grow a picture by whole steps, so each picture is kept in a few ready sizes and the
nearest one is used for the zoom. Without the art files the tree falls back to plain circles.
"""
from __future__ import annotations

import json
import tkinter as tk
from pathlib import Path

ART = Path(__file__).resolve().parents[1] / 'data' / 'tree_art'

# picture diameter in tree units (Path of Building's GetNodeTargetSize x 2)
ICON_WORLD = {'small': 74, 'notable': 108, 'keystone': 164, 'jewel': 0}
FRAME_WORLD = {'small': 108, 'notable': 160, 'keystone': 240, 'jewel': 152}
FRAME_NAME = {'small': ('PSSkillFrame', 'PSSkillFrameActive', 'PSSkillFrameHighlighted'),
              'notable': ('NotableFrameUnallocated', 'NotableFrameAllocated', 'NotableFrameCanAllocate'),
              'keystone': ('KeystoneFrameUnallocated', 'KeystoneFrameAllocated', 'KeystoneFrameCanAllocate'),
              'jewel': ('JewelFrameUnallocated', 'JewelFrameAllocated', 'JewelFrameCanAllocate')}
STATES = ('off', 'on', 'path')        # unallocated / allocated / can-allocate (planned, guide)


def kind_of(n, raw=None):
    if n.keystone:
        return 'keystone'
    if n.notable:
        return 'notable'
    if raw and raw.get('isJewelSocket'):
        return 'jewel'
    return 'small'


def steps_for(tile):
    """(pixel size, zoom, subsample) choices for a tile."""
    out = [(tile * z, z, 1) for z in (3, 2)] + [(tile, 1, 1)]
    out += [(tile // s, 1, s) for s in (2, 3, 4, 5, 6, 8)]
    return out


def nearest(tile, want):
    return min(steps_for(tile), key=lambda o: abs(o[0] - want))


class Art:
    """Loads the two picture sheets once (per Tk root) and hands out sized pictures, cached."""

    def __init__(self, root, folder=None):
        folder = Path(folder) if folder else ART
        self.root = root
        self.ok = False
        self.cache = {}
        try:
            meta = json.loads((folder / 'art.json').read_text(encoding='utf-8'))
            self.icon_tile, self.frame_tile = meta['icon'], meta['frame']
            self.icons, self.frames = meta['icons'], meta['frames']
            self.icon_sheet = tk.PhotoImage(master=root, file=str(folder / 'icons.png'))
            self.frame_sheet = tk.PhotoImage(master=root, file=str(folder / 'frames.png'))
            self.ok = True
        except (OSError, ValueError, KeyError, tk.TclError) as exc:
            print(f'[app] tree art not loaded: {str(exc)[:80]}', flush=True)

    def _cut(self, sheet, x, y, tile, px):
        _size, z, s = nearest(tile, px)
        key = (str(sheet), x, y, z, s)
        img = self.cache.get(key)
        if img is None:
            img = tk.PhotoImage(master=self.root)
            args = ['-from', x, y, x + tile, y + tile]
            if z > 1:
                args += ['-zoom', z]
            elif s > 1:
                args += ['-subsample', s]
            self.root.tk.call(img, 'copy', sheet, *args)
            self.cache[key] = img
        return img

    def icon(self, path, px, bright=True):
        pos = self.icons.get(path or '')
        if not self.ok or not pos or px < 6:
            return None
        x, y = (pos[0], pos[1]) if bright else (pos[2], pos[3])
        return self._cut(self.icon_sheet, x, y, self.icon_tile, px)

    def frame(self, kind, state, px):
        if not self.ok or px < 8:
            return None
        name = FRAME_NAME[kind][STATES.index(state)]
        if name not in self.frames:
            return None
        x, y = self.frames[name]
        return self._cut(self.frame_sheet, x, y, self.frame_tile, px)

    def node(self, kind, state, icon_path, frame_px, bright=True):
        """(frame picture, icon picture) that fit each other. The icon tile is 0.68 of the frame tile (the
        game's icon-to-frame size for every node kind), so both are cut with the SAME zoom/subsample step and
        always keep their proportions (picking each size on its own let icons spill over their frames)."""
        if not self.ok or frame_px < 8:
            return None, None
        _size, z, sub = nearest(self.frame_tile, frame_px)
        fimg = None
        name = FRAME_NAME[kind][STATES.index(state)]
        if name in self.frames:
            fx, fy = self.frames[name]
            fimg = self._cut_step(self.frame_sheet, fx, fy, self.frame_tile, z, sub)
        pos = self.icons.get(icon_path or '')
        if not pos or not ICON_WORLD.get(kind):
            return fimg, None
        x, y = (pos[0], pos[1]) if bright else (pos[2], pos[3])
        return fimg, self._cut_step(self.icon_sheet, x, y, self.icon_tile, z, sub)

    def _cut_step(self, sheet, x, y, tile, z, s):
        key = (str(sheet), x, y, z, s)
        img = self.cache.get(key)
        if img is None:
            img = tk.PhotoImage(master=self.root)
            args = ['-from', x, y, x + tile, y + tile]
            if z > 1:
                args += ['-zoom', z]
            elif s > 1:
                args += ['-subsample', s]
            self.root.tk.call(img, 'copy', sheet, *args)
            self.cache[key] = img
        return img

    def combo(self, frame_img, icon_img):
        """Icon with its frame on top, as ONE picture (half the picture items to draw when zoomed in)."""
        if frame_img is None or icon_img is None:
            return frame_img or icon_img
        key = ('combo', str(frame_img), str(icon_img))
        img = self.cache.get(key)
        if img is None:
            fw, fh = frame_img.width(), frame_img.height()
            iw, ih = icon_img.width(), icon_img.height()
            img = tk.PhotoImage(master=self.root, width=fw, height=fh)
            self.root.tk.call(img, 'copy', icon_img, '-to', max(0, (fw - iw) // 2), max(0, (fh - ih) // 2))
            self.root.tk.call(img, 'copy', frame_img, '-compositingrule', 'overlay')
            self.cache[key] = img
        return img

