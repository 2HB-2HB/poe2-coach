"""Build the in-app gem and item icons (skill / support gems, item bases, uniques).

    python tools/game_icons.py [cache dir]

Pictures are Path of Exile 2 game art (c) Grinding Gear Games, as served by poe2db.tw (cdn.poe2db.tw). The list
pages (Skill_Gems, Support_Gems, Bows, Rings, ...) give each gem / base / unique name with its icon path. Needs
Pillow (build machine only; the app reads plain PNGs with Tk). Downloads are cached, with a pause between
requests. Writes app/poe2coach/data/game_icons/: gems.png (GEM x GEM tiles), items.png (item art scaled to CELL
px per inventory cell, packed in rows) and icons.json (name -> where).
"""
from __future__ import annotations

import hashlib
import html
import json
import re
import sys
import time
import urllib.request
from pathlib import Path

from PIL import Image

GEM = 48
CELL = 30                 # px per inventory cell (a bow is 2 x 4 cells -> 60 x 120)
SHEET_W = 1024
UA = {'User-Agent': 'poe2-coach data tool'}
OUT = Path(__file__).resolve().parents[1] / 'app' / 'poe2coach' / 'data' / 'game_icons'
GEM_PAGES = ['Skill_Gems', 'Support_Gems', 'Spirit_Gems', 'Lineage_Supports', 'Meta_Skill_Gem']
ITEM_PAGES = ['Amulets', 'Belts', 'Body_Armours', 'Boots', 'Bows', 'Bucklers', 'Charms', 'Claws', 'Crest_Shields',
              'Crossbows', 'Daggers', 'Flails', 'Foci', 'Gloves', 'Helmets', 'Jewels', 'Life_Flasks', 'Mana_Flasks',
              'One_Hand_Axes', 'One_Hand_Maces', 'One_Hand_Swords', 'Quarterstaves', 'Quivers', 'Rings', 'Sceptres',
              'Spears', 'Staves', 'Talismans', 'Targes', 'Tower_Shields', 'Traps', 'Two_Hand_Axes', 'Two_Hand_Maces',
              'Two_Hand_Swords', 'Wands']
IMG = r'<img[^>]*src="(https://cdn\.poe2db\.tw/image/[^"]+\.webp)"[^>]*/></a>'
GEM_ROW = re.compile(r'<td><a[^>]*href="/us/[^"]+">' + IMG + r'<td><a[^>]*>([^<]+)</a>')
BASE_ROW = re.compile(IMG + r'</div><div class="flex-grow-1 ms-2"><a class="whiteitem[^"]*"[^>]*>([^<]+)</a>')
UNIQUE_ROW = re.compile(IMG + r'</div><div class="flex-grow-1 ms-2"><div><a class="UniqueItem"[^>]*>'
                        r'<span class="uniqueName">([^<]+)</span>')


def get(url: str, cache: Path) -> bytes:
    f = cache / hashlib.sha1(url.encode()).hexdigest()
    if f.exists():
        return f.read_bytes()
    time.sleep(0.4)
    with urllib.request.urlopen(urllib.request.Request(url, headers=UA), timeout=30) as r:
        data = r.read()
    f.write_bytes(data)
    return data


def page(name: str, cache: Path) -> str:
    return get(f'https://poe2db.tw/us/{name}', cache).decode('utf-8', 'replace')


def picture(url: str, cache: Path):
    from io import BytesIO
    try:
        return Image.open(BytesIO(get(url, cache))).convert('RGBA')
    except Exception as e:                   # a few list entries point at missing art: skip them
        print('skip', url, e)
        return None


def main(cache: Path):
    cache.mkdir(parents=True, exist_ok=True)
    gems = {}
    for p in GEM_PAGES:
        for url, name in GEM_ROW.findall(page(p, cache)):
            gems.setdefault(html.unescape(name).strip(), url)
    items = {}
    for p in ITEM_PAGES:
        s = page(p, cache)
        for url, name in BASE_ROW.findall(s) + UNIQUE_ROW.findall(s):
            items.setdefault(html.unescape(name).strip(), url)
    print(len(gems), 'gems,', len(items), 'items')

    # gems: one tile per distinct picture
    index, tiles, gem_at = {}, [], {}
    for name, url in sorted(gems.items()):
        if url not in index:
            im = picture(url, cache)
            if im is None:
                continue
            index[url] = len(tiles)
            tiles.append(im.resize((GEM, GEM), Image.LANCZOS))
        gem_at[name] = index[url]
    n = len(tiles)
    cols = SHEET_W // GEM
    gsheet = Image.new('RGBA', (cols * GEM, ((n + cols - 1) // cols) * GEM), (0, 0, 0, 0))
    for i, im in enumerate(tiles):
        gsheet.paste(im, ((i % cols) * GEM, (i // cols) * GEM))
    gem_xy = {name: [(i % cols) * GEM, (i // cols) * GEM] for name, i in gem_at.items()}

    # items: keep the game's cell size (art is ~106 px per cell), pack in shelves
    done, item_xy, placed = {}, {}, []
    x = y = shelf = 0
    for name, url in sorted(items.items()):
        if url not in done:
            im = picture(url, cache)
            if im is None:
                continue
            cw, ch = max(1, round(im.width / 106)), max(1, round(im.height / 106))
            im = im.resize((cw * CELL, ch * CELL), Image.LANCZOS)
            if x + im.width > SHEET_W:
                x, y, shelf = 0, y + shelf, 0
            placed.append((im, x, y))
            done[url] = [x, y, im.width, im.height]
            x += im.width
            shelf = max(shelf, im.height)
        item_xy[name] = done[url]
    isheet = Image.new('RGBA', (SHEET_W, y + shelf), (0, 0, 0, 0))
    for im, px, py in placed:
        isheet.paste(im, (px, py))

    OUT.mkdir(parents=True, exist_ok=True)
    gsheet.quantize(colors=256, method=Image.Quantize.FASTOCTREE).save(OUT / 'gems.png', optimize=True)
    isheet.quantize(colors=256, method=Image.Quantize.FASTOCTREE).save(OUT / 'items.png', optimize=True)
    (OUT / 'icons.json').write_text(json.dumps({
        'gem': GEM, 'cell': CELL, 'gems': gem_xy, 'items': item_xy,
        'credit': 'Path of Exile 2 art (c) Grinding Gear Games, from poe2db.tw'},
        ensure_ascii=False, separators=(',', ':'), sort_keys=True), encoding='utf-8')
    print(f'{len(gem_xy)} gem names / {n} pictures, {len(item_xy)} item names / {len(placed)} pictures -> {OUT}')


if __name__ == '__main__':
    main(Path(sys.argv[1]) if len(sys.argv) > 1 else Path('/tmp/poe2db_icons'))
