"""Socketables for the item pictures: which rune / soul core gives which line, and their pictures.

    python tools/rune_data.py [pob2 src dir] [cache dir]

Reads Path of Building 2's Data/ModRunes.lua (game data, (c) Grinding Gear Games) and writes
app/poe2coach/data/runes.json: {name: {'type': 'Rune'|'SoulCore'|..., 'lines': {slot group: [line, ...]}}}.
Pictures: the first item picture on each name's poe2db.tw page -> data/game_icons/runes.png + runes.json
(SIZE x SIZE tiles). Needs Pillow and network (poe2db, ~1 request a second, cached).
"""
from __future__ import annotations

import json
import re
import sys
from io import BytesIO
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / 'app' / 'poe2coach' / 'data'
SIZE = 48
IMG = re.compile(r'https://cdn\.poe2db\.tw/image/Art/2DItems/[^"]+\.webp')


def parse(src: Path) -> dict:
    text = (src / 'Data' / 'ModRunes.lua').read_text(encoding='utf-8')
    out = {}
    for m in re.finditer(r'\n\t\["([^"]+)"\] = \{(.*?)\n\t\},', text, re.S):
        name, body = m.group(1), m.group(2)
        ent = out.setdefault(name, {'type': '', 'lines': {}})
        for g in re.finditer(r'\n\t\t\["([^"]+)"\] = \{(.*?)\n\t\t\},', body, re.S):
            group, gb = g.group(1), g.group(2)
            gb = re.split(r'\n\t\t\t\tbonded = \{', gb)[0]
            t = re.search(r'type = "([^"]+)"', gb)
            if t:
                ent['type'] = t.group(1)
            lines = re.findall(r'\n\t\t\t\t"([^"]+)",', gb)
            if lines:
                ent['lines'][group] = lines
    return out


def pictures(names, cache: Path):
    from PIL import Image
    sys.path.insert(0, str(ROOT / 'tools'))
    import game_icons as G
    tiles, at = [], {}
    for name in names:
        try:
            s = G.page(name.replace(' ', '_').replace("'", ''), cache)
        except Exception as exc:                 # noqa: BLE001
            print('no page', name, exc)
            continue
        m = IMG.search(s)
        if not m:
            print('no picture', name)
            continue
        try:
            im = Image.open(BytesIO(G.get(m.group(0), cache))).convert('RGBA')
        except Exception as exc:                 # noqa: BLE001
            print('no picture', name, exc)
            continue
        im.thumbnail((SIZE, SIZE), Image.LANCZOS)
        tile = Image.new('RGBA', (SIZE, SIZE))
        tile.paste(im, ((SIZE - im.width) // 2, (SIZE - im.height) // 2))
        at[name] = [(len(tiles) % 32) * SIZE, (len(tiles) // 32) * SIZE]
        tiles.append(tile)
    rows = (len(tiles) + 31) // 32
    sheet = Image.new('RGBA', (32 * SIZE, max(1, rows) * SIZE))
    for i, t in enumerate(tiles):
        sheet.paste(t, ((i % 32) * SIZE, (i // 32) * SIZE))
    sheet.save(DATA / 'game_icons' / 'runes.png')
    (DATA / 'game_icons' / 'runes.json').write_text(json.dumps({'size': SIZE, 'at': at}, ensure_ascii=False),
                                                     encoding='utf-8')
    print(len(at), 'pictures')


def main():
    src = Path(sys.argv[1]) if len(sys.argv) > 1 else ROOT / 'pob2' / 'src'
    cache = Path(sys.argv[2]) if len(sys.argv) > 2 else Path('.cache/rune_icons')
    cache.mkdir(parents=True, exist_ok=True)
    data = parse(src)
    keep = {k: v for k, v in data.items() if v['type'] in ('Rune', 'SoulCore', 'AbyssalEye') and v['lines']}
    (DATA / 'runes.json').write_text(json.dumps(keep, ensure_ascii=False, indent=0), encoding='utf-8')
    print(len(keep), 'socketables')
    pictures(sorted(keep), cache)


if __name__ == '__main__':
    main()
