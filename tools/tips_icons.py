"""Build the pictures for the 팁 tab: liquid emotions and the campaign reward items.

    python tools/tips_icons.py [cache dir]

Path of Exile 2 game art (c) Grinding Gear Games, as served by poe2db.tw (cdn.poe2db.tw): the first item picture
on each item's poe2db page. Needs Pillow (build machine only). Writes app/poe2coach/data/game_icons/tips.png
(SIZE x SIZE tiles) and tips.json ({'size', 'at': {English name: [x, y]}}).
"""
from __future__ import annotations

import json
import re
import sys
from io import BytesIO
from pathlib import Path

from PIL import Image

sys.path.insert(0, str(Path(__file__).resolve().parent))
import game_icons as G    # noqa: E402  (shared cached downloader)

SIZE = 64
OUT = Path(__file__).resolve().parents[1] / 'app' / 'poe2coach' / 'data' / 'game_icons'
REWARD_ITEMS = ['Book of Specialisation', 'Djinn Barya', 'Inscribed Ultimatum', 'Thawing Charm',
                'Omen of Amelioration', 'Strange Reflection']
IMG = re.compile(r'https://cdn\.poe2db\.tw/image/Art/2DItems/[^"]+\.webp')


def main():
    cache = Path(sys.argv[1] if len(sys.argv) > 1 else '.cache/tips_icons')
    cache.mkdir(parents=True, exist_ok=True)
    emotions = json.loads((OUT.parent / 'instill.json').read_text(encoding='utf-8'))['emotions']
    names = list(emotions) + REWARD_ITEMS
    tiles, at = [], {}
    for name in names:
        s = G.page(name.replace(' ', '_').replace("'", ''), cache)
        m = IMG.search(s)
        if not m:
            print('no picture', name)
            continue
        im = Image.open(BytesIO(G.get(m.group(0), cache))).convert('RGBA')
        im.thumbnail((SIZE, SIZE), Image.LANCZOS)
        tile = Image.new('RGBA', (SIZE, SIZE))
        tile.paste(im, ((SIZE - im.width) // 2, (SIZE - im.height) // 2))
        at[name] = [len(tiles) * SIZE, 0]
        tiles.append(tile)
    sheet = Image.new('RGBA', (SIZE * len(tiles), SIZE))
    for i, t in enumerate(tiles):
        sheet.paste(t, (i * SIZE, 0))
    sheet.save(OUT / 'tips.png')
    (OUT / 'tips.json').write_text(json.dumps({'size': SIZE, 'at': at}, ensure_ascii=False), encoding='utf-8')
    print(len(at), 'pictures; missing', [n for n in names if n not in at])


if __name__ == '__main__':
    main()
