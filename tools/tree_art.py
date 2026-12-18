"""Build the in-app passive tree art (node icons + frames) from Path of Building 2's TreeData/1_0.

    python tools/tree_art.py <pob2>/src/TreeData/1_0  [tree-1.0.0.json]

Needs Pillow (build machine only; the app reads plain PNGs with Tk). Writes app/poe2coach/data/tree_art/:
icons.png (each icon used on the normal tree, circle-cut, a bright and a dim copy), frames.png and art.json
(where each picture sits). Art: Grinding Gear Games, as shipped by Path of Building Community (PoB2).
"""
from __future__ import annotations

import json
import re
import sys
from pathlib import Path

from PIL import Image, ImageDraw, ImageEnhance

ICON = 76          # icon tile (px): 112 x 0.68, the game's icon-to-frame size, so icon and frame share size steps
FRAME = 112        # frame tile (px)
FRAMES = ['PSSkillFrame', 'PSSkillFrameActive', 'PSSkillFrameHighlighted',
          'NotableFrameUnallocated', 'NotableFrameAllocated', 'NotableFrameCanAllocate',
          'KeystoneFrameUnallocated', 'KeystoneFrameAllocated', 'KeystoneFrameCanAllocate',
          'JewelFrameUnallocated', 'JewelFrameAllocated', 'JewelFrameCanAllocate']
QUIET = {'PSSkillFrame', 'NotableFrameUnallocated', 'KeystoneFrameUnallocated', 'JewelFrameUnallocated'}
OUT = Path(__file__).resolve().parents[1] / 'app' / 'poe2coach' / 'data' / 'tree_art'


def sprite_table(lua: str, sheet: str) -> dict:
    i = lua.index(f'["{sheet}"]={{', lua.index('spriteCoords={'))
    j = lua.find('\n\t\t["', i + 10)
    part = lua[i:j if j > 0 else len(lua)]
    out = {}
    for m in re.finditer(r'(?:\["([^"]+)"\]|(\w+))=\{\s*h=(\d+),\s*w=(\d+),\s*x=(\d+),\s*y=(\d+)', part):
        out[m.group(1) or m.group(2)] = tuple(int(v) for v in m.groups()[2:])     # h, w, x, y
    return out


def circle(size):
    m = Image.new('L', (size, size), 0)
    ImageDraw.Draw(m).ellipse((0, 0, size - 1, size - 1), fill=255)
    return m


def main(src: Path, tree_json: Path | None):
    lua = (src / 'tree.lua').read_text(encoding='utf-8')
    skills = Image.open(src / 'skills.webp').convert('RGBA')
    frames = Image.open(src / 'frame.webp').convert('RGBA')
    sk, fr = sprite_table(lua, 'skills.webp'), sprite_table(lua, 'frame.webp')
    if tree_json:
        nodes = json.loads(tree_json.read_text(encoding='utf-8'))['nodes'].values()
        want = sorted({n['icon'] for n in nodes if n.get('icon') and not n.get('ascendancyId')} & set(sk))
    else:
        want = sorted(sk)
    cols = 32
    rows = (len(want) * 2 + cols - 1) // cols
    sheet = Image.new('RGBA', (cols * ICON, rows * ICON), (0, 0, 0, 0))
    mask = circle(ICON)
    where = {}
    for i, name in enumerate(want):
        h, w, x, y = sk[name]
        im = skills.crop((x, y, x + w, y + h)).resize((ICON, ICON), Image.LANCZOS)
        a = Image.new('RGBA', (ICON, ICON), (0, 0, 0, 0))
        a.paste(im, (0, 0), Image.composite(im.getchannel('A'), Image.new('L', (ICON, ICON), 0), mask))
        dim = ImageEnhance.Brightness(ImageEnhance.Color(a).enhance(0.0)).enhance(0.32)   # untaken: grey, dark
        for j, pic in enumerate((a, dim)):
            k = i * 2 + j
            sheet.paste(pic, ((k % cols) * ICON, (k // cols) * ICON))
        where[name] = [(i * 2 % cols) * ICON, (i * 2 // cols) * ICON, ((i * 2 + 1) % cols) * ICON,
                       ((i * 2 + 1) // cols) * ICON]
    fsheet = Image.new('RGBA', (len(FRAMES) * FRAME, FRAME), (0, 0, 0, 0))
    fwhere = {}
    for i, name in enumerate(FRAMES):
        h, w, x, y = fr[name]
        f = frames.crop((x, y, x + w, y + h)).resize((FRAME, FRAME), Image.LANCZOS)
        if name in QUIET:                     # untaken frames: grey and dark, so the taken path stands out
            f = ImageEnhance.Brightness(ImageEnhance.Color(f).enhance(0.0)).enhance(0.45)
        fsheet.paste(f, (i * FRAME, 0))
        fwhere[name] = [i * FRAME, 0]
    OUT.mkdir(parents=True, exist_ok=True)
    sheet.quantize(colors=256, method=Image.Quantize.FASTOCTREE).save(OUT / "icons.png", optimize=True)
    fsheet.save(OUT / 'frames.png')
    (OUT / 'art.json').write_text(json.dumps({'icon': ICON, 'frame': FRAME, 'icons': where, 'frames': fwhere,
                                              'credit': 'Grinding Gear Games art, from Path of Building 2 TreeData'},
                                             ensure_ascii=False, separators=(',', ':')), encoding='utf-8')
    print(f'{len(want)} icons, {len(FRAMES)} frames -> {OUT}')


if __name__ == '__main__':
    main(Path(sys.argv[1]), Path(sys.argv[2]) if len(sys.argv) > 2 else None)
