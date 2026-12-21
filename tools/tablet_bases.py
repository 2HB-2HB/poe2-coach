"""Build app/poe2coach/data/tablet_bases.json: the Precursor Tablet base types (official Korean name, icon, what
the tablet adds to a map, uses) for the market tab's 서판 list. Source: poe2db.tw/kr base pages (Korean game text,
(c) Grinding Gear Games), fetched with curl once into a cache dir.
Usage: python tools/tablet_bases.py <cache dir>"""
import html
import json
import re
import subprocess
import sys
from pathlib import Path

OUT = Path(__file__).resolve().parents[1] / 'app' / 'poe2coach' / 'data' / 'tablet_bases.json'
BASES = ['Irradiated Tablet', 'Breach Tablet', 'Delirium Tablet', 'Expedition Tablet', 'Ritual Tablet',
         'Abyss Tablet', 'Overseer Tablet', 'Temple Tablet']


def page(cache, base):
    f = Path(cache) / f'kr_{base.replace(" ", "_")}.html'
    if not f.exists():
        r = subprocess.run(['curl', '-s', '-m', '25', f'https://poe2db.tw/kr/{base.replace(" ", "_")}'],
                           capture_output=True, check=True)
        f.write_bytes(r.stdout)
    return f.read_text(encoding='utf-8')


def main(cache):
    Path(cache).mkdir(parents=True, exist_ok=True)
    out = []
    for en in BASES:
        s = page(cache, en)
        icon = re.search(r'https://cdn\.poe2db\.tw/image/Art/2DItems/Currency/PrecursorTablets/PrecursorTablet\w*?'
                         r'(?<!Unique\d)\.webp', s)
        title = re.search(r'<title>([^<]+?) - PoE2DB', s)
        ko = html.unescape(title.group(1)).strip() if title else en
        # the base's own card: "<name> | 서판 | <effect> | 잔여 사용 횟수 N 회 | 전용 지도 장치..."
        i = s.find('전용 지도 장치')
        seg = s[max(0, i - 2500):i]
        text = html.unescape(re.sub(r'<[^>]+>', '|', seg))
        parts = [p.strip() for p in text.split('|') if p.strip()]
        k = len(parts) - 1 - parts[::-1].index('서판')
        body = ' '.join(parts[k + 1:])
        uses = re.search(r'잔여 사용 횟수\s*(\d+)\s*회', body)
        effect = re.sub(r'[\s,]*잔여 사용 횟수.*$', '', body).strip()
        effect = re.sub(r'\s+', ' ', effect)
        row = {'en': en, 'ko': ko, 'icon': icon.group(0) if icon else '', 'effect': effect,
               'uses': int(uses.group(1)) if uses else None}
        if icon:                                       # bundled, so the list needs no image host
            name = icon.group(0).rsplit('/', 1)[1]
            (OUT.parent / 'tablet_icons').mkdir(exist_ok=True)
            subprocess.run(['curl', '-s', '-m', '25', '-o', str(OUT.parent / 'tablet_icons' / name), icon.group(0)],
                           check=True)
            row['file'] = 'tablet_icons/' + name
        out.append(row)
        print(en, ko, effect, uses and uses.group(1), bool(icon))
    OUT.write_text(json.dumps({'_source': 'poe2db.tw/kr base pages (game text (c) Grinding Gear Games)',
                               'tablets': out}, ensure_ascii=False, indent=1), encoding='utf-8')


if __name__ == '__main__':
    main(sys.argv[1] if len(sys.argv) > 1 else '/tmp/poe2db_tablets')
