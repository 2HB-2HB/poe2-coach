"""Fill Korean names the app still lacks from poe2db.tw Korean pages (the page title is the client's Korean name).

    python tools/poe2db_missing_names.py gems       (gems in data/pob_items.json without a Korean name)

Adds to app/poe2coach/data/ko_gem_names_poe2db.json; a page whose title is not Korean is skipped (no guessing).
~1 request a second.
"""
from __future__ import annotations

import html
import json
import re
import sys
import time
import urllib.parse
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'app'))
from poe2coach import datastore            # noqa: E402

DATA = ROOT / 'app' / 'poe2coach' / 'data'
TITLE = re.compile(r'<title>([^<]+?) - PoE2DB')


def slug(name: str) -> str:
    return urllib.parse.quote(re.sub(r"[^\w\s-]", '', name).strip().replace(' ', '_'))


def kr_title(name: str):
    req = urllib.request.Request(f'https://poe2db.tw/kr/{slug(name)}', headers={'User-Agent': 'poe2-coach data tool'})
    with urllib.request.urlopen(req, timeout=60) as r:
        m = TITLE.search(r.read().decode('utf-8', 'replace'))
    t = html.unescape(m.group(1)).strip() if m else ''
    return t if re.search('[가-힣]', t) else None


def main():
    items = json.loads((DATA / 'pob_items.json').read_text(encoding='utf-8'))['gems']
    names = [x.get('name') if isinstance(x, dict) else x for x in (items.values() if isinstance(items, dict) else items)]
    missing = sorted({n for n in names if n and not re.search('[가-힣]', datastore.ko_name(n) or '')})
    f = DATA / 'ko_gem_names_poe2db.json'
    data = json.loads(f.read_text(encoding='utf-8'))
    got = 0
    for n in missing:
        try:
            ko = kr_title(n)
        except Exception as exc:              # noqa: BLE001
            print('skip', n, exc)
            ko = None
        time.sleep(1.0)
        if ko:
            data[n] = ko
            got += 1
        else:
            print('no Korean page', n)
    f.write_text(json.dumps(data, ensure_ascii=False, indent=0), encoding='utf-8')
    print(f'{len(missing)} missing, {got} added')


if __name__ == '__main__':
    main()
