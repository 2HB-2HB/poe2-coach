"""Build app/poe2coach/data/unique_lines_ko.json: Korean text for unique-item mod lines our stat translations miss.

Source: poe2db.tw unique pages, English (/us/) and Korean (/kr/) of the same item. Their mod lines come in the same
order, so they pair one to one (only when both pages have the same number of lines). Numbers are matched by value,
so the Korean line keeps the item's own numbers/ranges in its own word order. Nothing is guessed: a line that does
not pair up stays out.

Run by hand when a patch changes uniques (needs network to poe2db.tw; ~1 request a second):
    python tools/poe2db_unique_lines.py NAMES.json      (a JSON list of English unique names)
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

from poe2coach.textutil import clean, template          # noqa: E402

OUT = ROOT / 'app' / 'poe2coach' / 'data' / 'unique_lines_ko.json'
TOKEN = re.compile(r'[+-]?\(-?[\d.]+-[\d.]+\)|[+-]?[\d.]+')
MOD = re.compile(r"class=['\"]?(?:implicitMod|explicitMod)['\"]?>(.*?)</div>", re.S)


def slug(name: str) -> str:
    return urllib.parse.quote(re.sub(r"[^\w\s-]", '', name).strip().replace(' ', '_'))


def get(lang: str, name: str) -> str:
    req = urllib.request.Request(f'https://poe2db.tw/{lang}/{slug(name)}', headers={'User-Agent': 'poe2-coach data tool'})
    with urllib.request.urlopen(req, timeout=60) as r:
        return r.read().decode('utf-8', 'replace')


def blocks(page: str) -> list:
    """Whole mods (a mod the page breaks over two lines stays one), for pages whose line counts differ."""
    out = []
    for m in MOD.finditer(page):
        t = clean(html.unescape(re.sub(r'<[^>]+>', '', re.sub(r'<br\s*/?>', ' ', m.group(1)))))
        if t:
            out.append(t)
    return out


def lines(page: str) -> list:
    out = []
    for m in MOD.finditer(page):
        t = re.sub(r'<br\s*/?>', '\n', m.group(1))
        t = html.unescape(re.sub(r'<[^>]+>', '', t))
        for part in t.split('\n'):
            part = clean(part)
            if part:
                out.append(part)
    return out


BULLET = re.compile(r'•\s*<span class="KeywordPopups"[^>]*>([^<]+)</span>')


def bullets(page: str) -> list:
    """Keyword lists ('• Legacy of Amethyst' ...): the names a mod line can roll to, same order on both pages."""
    return [clean(html.unescape(t)) for t in BULLET.findall(page)]


def ko_template(en: str, ko: str) -> str | None:
    """Korean line with #1, #2 ... where the English line's 1st, 2nd ... number goes; None if an English number has
    no place. A number only the Korean text has stays as it is (the game's '최근 4초 이내' for 'Recently',
    '1초마다' for 'per second')."""
    en_t = TOKEN.findall(en)
    used = set()

    def pos(m):
        tok = m.group(0)
        for i, e in enumerate(en_t):
            if i not in used and e.lstrip('+') == tok.lstrip('+'):
                used.add(i)
                return f'#{i + 1}'
        return tok
    t = TOKEN.sub(pos, ko)
    return t if len(used) == len(en_t) else None


def main(names_file):
    names = json.loads(Path(names_file).read_text(encoding='utf-8'))
    data = json.loads(OUT.read_text(encoding='utf-8')) if OUT.exists() else {}
    paired = skipped = 0
    for name in names:
        try:
            pu, pk = get('us', name), get('kr', name)
            us, kr = lines(pu), lines(pk)
            bu, bk = bullets(pu), bullets(pk)
        except Exception as exc:                                   # noqa: BLE001
            print('skip', name, exc)
            skipped += 1
            continue
        time.sleep(1.0)
        if bu and len(bu) == len(bk):
            for en, ko in zip(bu, bk):
                if re.search('[가-힣]', ko) and not TOKEN.search(en):
                    data.setdefault(template(en), ko)
                    paired += 1
        pairs = list(zip(us, kr)) if us and len(us) == len(kr) else []
        cu, ck = blocks(pu), blocks(pk)
        if cu and len(cu) == len(ck):
            pairs += list(zip(cu, ck))                 # whole mods too: ninja joins a broken line back up
        if not pairs:
            print('no pair', name, len(us), len(kr))
            skipped += 1
            continue
        for en, ko in pairs:
            kt = ko_template(en, ko)
            if kt and re.search('[가-힣]', kt):
                data.setdefault(template(en), kt)
                paired += 1
    OUT.write_text(json.dumps(dict(sorted(data.items())), ensure_ascii=False, indent=0), encoding='utf-8')
    print(f'{len(names)} uniques, {paired} lines paired, {skipped} skipped -> {len(data)} entries')


if __name__ == '__main__':
    main(sys.argv[1])
