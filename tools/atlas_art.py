"""Build the in-app atlas tree data + pictures.

    python tools/atlas_art.py <dir with data_kr.json, atlas-skills-4.webp, atlas-frame-4.webp> <atlas_tree_1.0.json>

The pictures and the node layout come from poe2db.tw's 1.0 atlas tree (a game data extract; art by Grinding Gear
Games): https://poe2db.tw/data/atlas-skill-tree/1.0/data_kr.json. Needs Pillow (build machine only).
Writes app/poe2coach/data/atlas_tree.json and app/poe2coach/data/atlas_art/ (same layout as tree_art).
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

from PIL import Image, ImageDraw, ImageEnhance

ICON = 48
FRAME = 112
DATA = Path(__file__).resolve().parents[1] / 'app' / 'poe2coach' / 'data'


def main(src: Path, tree_file: Path):
    d = json.loads((src / 'data_kr.json').read_text(encoding='utf-8'))
    tree = json.loads(tree_file.read_text(encoding='utf-8'))
    icons = {}
    for kind in ('normalActive', 'notableActive', 'keystoneActive'):
        z = d['sprites'][kind]['0.5']
        sheet = Image.open(src / Path(z['filename']).name).convert('RGBA')
        for name, c in z['coords'].items():
            icons.setdefault(name, sheet.crop((c['x'], c['y'], c['x'] + c['w'], c['y'] + c['h'])))
    fz = d['sprites']['frame']['0.5']
    fsheet_src = Image.open(src / Path(fz['filename']).name).convert('RGBA')
    want = sorted({n.get('icon') for n in d['nodes'].values() if n.get('icon')} & set(icons))
    mask = Image.new('L', (ICON, ICON), 0)
    ImageDraw.Draw(mask).ellipse((0, 0, ICON - 1, ICON - 1), fill=255)
    cols = 16
    rows = (len(want) * 2 + cols - 1) // cols
    sheet = Image.new('RGBA', (cols * ICON, rows * ICON), (0, 0, 0, 0))
    where = {}
    for i, name in enumerate(want):
        im = icons[name].resize((ICON, ICON), Image.LANCZOS)
        a = Image.new('RGBA', (ICON, ICON), (0, 0, 0, 0))
        a.paste(im, (0, 0), Image.composite(im.getchannel('A'), Image.new('L', (ICON, ICON), 0), mask))
        dim = ImageEnhance.Brightness(ImageEnhance.Color(a).enhance(0.0)).enhance(0.32)   # untaken: grey, dark
        for j, pic in enumerate((a, dim)):
            k = i * 2 + j
            sheet.paste(pic, ((k % cols) * ICON, (k // cols) * ICON))
        where[name] = [(i * 2 % cols) * ICON, (i * 2 // cols) * ICON, ((i * 2 + 1) % cols) * ICON,
                       ((i * 2 + 1) // cols) * ICON]
    names = list(fz['coords'])
    frames = Image.new('RGBA', (len(names) * FRAME, FRAME), (0, 0, 0, 0))
    fwhere = {}
    for i, name in enumerate(names):
        c = fz['coords'][name]
        f = fsheet_src.crop((c['x'], c['y'], c['x'] + c['w'], c['y'] + c['h'])).resize((FRAME, FRAME), Image.LANCZOS)
        if name.endswith('Unallocated') or name == 'PSSkillFrame':     # untaken: grey and dark
            f = ImageEnhance.Brightness(ImageEnhance.Color(f).enhance(0.0)).enhance(0.45)
        frames.paste(f, (i * FRAME, 0))
        fwhere[name] = [i * FRAME, 0]
    out = DATA / 'atlas_art'
    out.mkdir(parents=True, exist_ok=True)
    sheet.quantize(colors=256, method=Image.Quantize.FASTOCTREE).save(out / 'icons.png', optimize=True)
    frames.save(out / 'frames.png')
    (out / 'art.json').write_text(json.dumps({'icon': ICON, 'frame': FRAME, 'icons': where, 'frames': fwhere,
                                              'credit': 'Grinding Gear Games art, via poe2db.tw atlas tree 1.0'},
                                             ensure_ascii=False, separators=(',', ':')), encoding='utf-8')
    raw = d['nodes']
    for n in tree['nodes']:
        n['icon'] = (raw.get(n['skill']) or {}).get('icon')
    tree['meta']['pictures'] = 'poe2db.tw/data/atlas-skill-tree/1.0 (Grinding Gear Games art)'
    (DATA / 'atlas_tree.json').write_text(json.dumps(tree, ensure_ascii=False, separators=(',', ':')),
                                          encoding='utf-8')
    print(f'{len(want)} icons, {len(names)} frames, {len(tree["nodes"])} nodes')


if __name__ == '__main__':
    main(Path(sys.argv[1]), Path(sys.argv[2]))
