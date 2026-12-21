"""Build data/market_tips.json: Korean game text for the 시세표 hover card (effect + how to use + metadata id).

Reads poe2db.tw/kr item pages (Korean game text, (c) Grinding Gear Games), one page per exchange item, cached in
CACHE so a re-run fetches nothing. Fetch with curl (poe2db answers urllib's default agent with 403; we don't fake
one).  python tools/market_tips.py NAMES.json   (NAMES = list of English item names)"""
from __future__ import annotations

import html
import json
import re
import subprocess
import sys
import time
import urllib.parse
from pathlib import Path

CACHE = Path('/tmp/poe2db_market')
OUT = Path(__file__).resolve().parents[1] / 'app' / 'poe2coach' / 'data' / 'market_tips.json'


def page(name: str) -> str:
    CACHE.mkdir(parents=True, exist_ok=True)
    slug = name.replace(' ', '_')
    f = CACHE / (re.sub(r'[^A-Za-z0-9_]', '-', slug) + '.html')
    if f.exists():
        return f.read_text(encoding='utf-8', errors='replace')
    url = 'https://poe2db.tw/kr/' + urllib.parse.quote(slug, safe="_'")
    r = subprocess.run(['curl', '-s', '-m', '25', url], capture_output=True)
    text = r.stdout.decode('utf-8', errors='replace')
    f.write_text(text, encoding='utf-8')
    time.sleep(0.4)
    return text


def clean(fragment: str) -> str:
    t = re.sub(r'<br\s*/?>', '\n', fragment)
    t = re.sub(r'<[^>]+>', '', t)
    t = html.unescape(t)
    return '\n'.join(x.strip() for x in t.splitlines() if x.strip())


def parse(text: str) -> dict | None:
    i = text.find('newItemPopup')
    if i < 0:
        return None
    end = text.find('itemboximage', i)
    pop = text[i:end if end > 0 else i + 6000]
    name = re.search(r'class="itemName[^"]*">\s*<span class="lc">(.*?)</span>', pop, re.S)
    props = [clean(x) for x in re.findall(r'<div class="property">(.*?)</div>', pop, re.S)]
    mods = [clean(x) for x in re.findall(r'<div class="(?:explicitMod|implicitMod|enchantMod)">(.*?)</div>', pop, re.S)]
    use = [clean(x) for x in re.findall(r'<div class="default fst-italic">(.*?)</div>', pop, re.S)]
    meta = re.search(r'<div class="name">Type</div>\s*<div class="value">([^<]+)</div>', text)
    return {'ko': clean(name.group(1)) if name else '', 'kind': props[0] if props else '',
            'effect': [m for m in mods if m], 'use': '\n'.join(u for u in use if u),
            'meta': meta.group(1).strip() if meta else ''}


def main(names_file):
    names = json.loads(Path(names_file).read_text(encoding='utf-8'))
    out, miss = {}, []
    for n in names:
        got = parse(page(n))
        if got and (got['effect'] or got['use']):
            out[n] = got
        else:
            miss.append(n)
    data = {'_source': 'poe2db.tw/kr (Korean game text, Path of Exile 2 (c) Grinding Gear Games)', 'items': out,
            '_missing': sorted(miss)}
    OUT.write_text(json.dumps(data, ensure_ascii=False, separators=(',', ':')), encoding='utf-8')
    print(len(out), 'items,', len(miss), 'missing:', miss[:20])


if __name__ == '__main__':
    main(sys.argv[1])
