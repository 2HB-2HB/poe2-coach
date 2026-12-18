"""Build the in-app gem and item icons (skill / support gems, item bases, uniques).

    python tools/game_icons.py [cache dir] [pob2 src dir]

Pictures are Path of Exile 2 game art (c) Grinding Gear Games, as served by poe2db.tw (cdn.poe2db.tw). The list
pages (Skill_Gems, Support_Gems, Bows, Rings, ...) give each gem / base / unique name with its icon path. Needs
Pillow (build machine only; the app reads plain PNGs with Tk). Downloads are cached, with a pause between
requests. Writes app/poe2coach/data/game_icons/: gems.png (GEM x GEM tiles), items.png (item art scaled to CELL
px per inventory cell, packed in rows) and icons.json (name -> where), plus currency.png / currency.json (crafting currency, omens, bones).
With the PoB2 source given, every gem / item base / unique PoB2 knows is checked too: a missing one is filled from
PoB2's own skill icon sheet (Data/Skills/gem-icons_64_64_BC1.dds.zst, needs zstandard) or from its poe2db page,
and what is still missing is listed in icons.json under "missing".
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


def pob_names(src: Path):
    """(gem name -> skill icon path, item base names, unique names) from PoB2's data files."""
    gems = {}
    eff_icon = {}
    for f in (src / 'Data' / 'Skills').glob('*.lua'):
        for sid, block in re.findall(r'\nskills\["([^"]+)"\] = \{(.*?)\n\}', f.read_text(encoding='utf-8', errors='replace'),
                                     re.S):
            m = re.search(r'\n\ticon = "([^"]*)"', block)
            if m and m.group(1):
                eff_icon[sid] = m.group(1)
    text = (src / 'Data' / 'Gems.lua').read_text(encoding='utf-8')
    for name, eff in re.findall(r'\n\t\tname = "([^"]+)",.*?grantedEffectId = "([^"]+)"', text, re.S):
        if '{' not in name:
            gems.setdefault(name, eff_icon.get(eff, ''))
    bases, uniques = set(), set()
    skip = {'Transcendent Limb', 'Fishing Rod'}
    for f in (src / 'Data' / 'Bases').glob('*.lua'):
        for name, typ in re.findall(r'\n\tname = "([^"]+)",\n\ttype = "([^"]+)"', f.read_text(encoding='utf-8')):
            if typ not in skip:
                bases.add(name)
    for f in list((src / 'Data' / 'Uniques').glob('*.lua')) + list((src / 'Data' / 'Uniques' / 'Special').glob('*.lua')):
        uniques |= {m.strip() for m in re.findall(r'\[\[\s*\n\s*([^\n]+)\n', f.read_text(encoding='utf-8'))}
    return gems, bases, uniques


def pob_sheet(src: Path):
    """PoB2's 64 px skill icon array: icon path -> PIL image."""
    import zstandard
    raw = zstandard.ZstdDecompressor().decompressobj().decompress(
        (src / 'Data' / 'Skills' / 'gem-icons_64_64_BC1.dds.zst').read_bytes())
    count = int.from_bytes(raw[140:144], 'little')
    body = raw[148:]
    per = len(body) // count
    lua = (src / 'Data' / 'Skills' / 'SkillAssets.lua').read_text(encoding='utf-8')
    part = lua[lua.index('["gem-icons_64_64_BC1.dds.zst"]'):]
    where = {k: int(v) for k, v in re.findall(r'\["([^"]+)"\]=(\d+)', part)}

    def get(path):
        n = where.get(path)
        if not n:
            return None
        return Image.frombytes('RGBA', (64, 64), body[(n - 1) * per:(n - 1) * per + 2048], 'bcn', 1)
    return get


def page_image(name: str, cache: Path):
    """Icon url from an item / gem's own poe2db page (its og:image), or None."""
    try:
        s = page(name.replace(' ', '_').replace("'", ''), cache)
    except Exception:                         # noqa: BLE001 - no page
        return None
    m = re.search(r'og:image" content="(https://cdn\.poe2db\.tw/image/[^"]+\.webp)"', s)
    return m.group(1) if m else None


def currency_sheet(cache: Path):
    """currency.png: one GEM x GEM tile per crafting currency / omen / bone the craft coach names (by English name,
    from data/craft_rules.json), for the "가진 징조·재료" check grid. Bones get the rib picture of their grade."""
    rules = json.loads((OUT.parent / 'craft_rules.json').read_text(encoding='utf-8'))
    names = [v['en'] for v in list(rules['omens'].values()) + list(rules['currencies'].values()) if v.get('en')]
    names += [f'{g.capitalize()} Rib' for g in rules['bones']['grades']]
    index, tiles, at = {}, [], {}
    for name in names:
        url = page_image(name, cache)
        if not url:
            continue
        if url not in index:
            im = picture(url, cache)
            if im is None:
                continue
            index[url] = len(tiles)
            tiles.append(im.resize((GEM, GEM), Image.LANCZOS))
        at[name] = index[url]
    cols = 8
    sheet = Image.new('RGBA', (cols * GEM, ((len(tiles) + cols - 1) // cols) * GEM), (0, 0, 0, 0))
    for i, im in enumerate(tiles):
        sheet.paste(im, ((i % cols) * GEM, (i // cols) * GEM))
    sheet.save(OUT / 'currency.png', optimize=True)
    (OUT / 'currency.json').write_text(json.dumps(
        {'size': GEM, 'at': {n: [(i % cols) * GEM, (i // cols) * GEM] for n, i in at.items()},
         'missing': [n for n in names if n not in at]}, ensure_ascii=False, separators=(',', ':'), sort_keys=True),
        encoding='utf-8')
    print(len(at), 'currency names /', len(tiles), 'pictures; missing', [n for n in names if n not in at])


def main(cache: Path, src: Path | None = None):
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
    extra_pics, missing = {}, {'gems': [], 'items': []}
    if src:
        pgems, bases, uniques = pob_names(src)
        sheet = pob_sheet(src)
        low_g = {k.casefold() for k in gems}
        for name, icon in sorted(pgems.items()):
            if name.casefold() in low_g or (name + ' Support').casefold() in low_g:
                continue
            im = sheet(icon) if icon else None
            if im is not None:
                extra_pics[name] = im
                continue
            url = page_image(name, cache)
            if url:
                gems[name] = url
            else:
                missing['gems'].append(name)
        low_i = {k.casefold() for k in items}
        for name in sorted(bases | uniques):
            if name.casefold() in low_i:
                continue
            url = page_image(name, cache)
            if url:
                items[name] = url
            else:
                missing['items'].append(name)
        print('filled', len(extra_pics), 'from PoB2;', 'still missing', {k: len(v) for k, v in missing.items()})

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
    for name, im in sorted(extra_pics.items()):
        gem_at[name] = len(tiles)
        tiles.append(im.resize((GEM, GEM), Image.LANCZOS))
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
        'gem': GEM, 'cell': CELL, 'gems': gem_xy, 'items': item_xy, 'missing': missing,
        'credit': 'Path of Exile 2 art (c) Grinding Gear Games, from poe2db.tw'},
        ensure_ascii=False, separators=(',', ':'), sort_keys=True), encoding='utf-8')
    print(f'{len(gem_xy)} gem names / {n} pictures, {len(item_xy)} item names / {len(placed)} pictures -> {OUT}')
    currency_sheet(cache)


BIG = 64                  # px per inventory cell for the large item pictures (craft coach work bench)


def big_sheet(cache: Path):
    """items_big.webp + items_big.json: base items (not uniques) at BIG px per cell, full colour (no palette),
    for the craft coach's large item picture. WebP keeps it small; Pillow reads it (Tk alone can't)."""
    items = {}
    for p in ITEM_PAGES:
        for url, name in BASE_ROW.findall(page(p, cache)):
            items.setdefault(html.unescape(name).strip(), url)
    done, xy, placed = {}, {}, []
    x = y = shelf = 0
    W = 2048
    for name, url in sorted(items.items()):
        if url not in done:
            im = picture(url, cache)
            if im is None:
                continue
            cw, ch = max(1, round(im.width / 106)), max(1, round(im.height / 106))
            im = im.convert('RGBA').resize((cw * BIG, ch * BIG), Image.LANCZOS)
            if x + im.width > W:
                x, y, shelf = 0, y + shelf, 0
            placed.append((im, x, y))
            done[url] = [x, y, im.width, im.height]
            x += im.width
            shelf = max(shelf, im.height)
        xy[name] = done[url]
    sheet = Image.new('RGBA', (W, y + shelf), (0, 0, 0, 0))
    for im, px, py in placed:
        sheet.paste(im, (px, py))
    sheet.save(OUT / 'items_big.webp', 'WEBP', quality=88, method=6)
    (OUT / 'items_big.json').write_text(json.dumps({'cell': BIG, 'items': xy,
                                                    'credit': 'Path of Exile 2 art (c) Grinding Gear Games, from poe2db.tw'},
                                                   ensure_ascii=False, separators=(',', ':'), sort_keys=True),
                                        encoding='utf-8')
    print(len(xy), 'base names /', len(placed), 'pictures ->', OUT / 'items_big.webp', sheet.size)


if __name__ == '__main__':
    if len(sys.argv) > 1 and sys.argv[1] == 'big':
        big_sheet(Path(sys.argv[2]) if len(sys.argv) > 2 else Path('/tmp/poe2db_icons'))
        sys.exit(0)
    main(Path(sys.argv[1]) if len(sys.argv) > 1 else Path('/tmp/poe2db_icons'),
         Path(sys.argv[2]) if len(sys.argv) > 2 else None)
