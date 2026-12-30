"""Build app/poe2coach/data/gem_tooltips.json: Korean game tooltips for skill / support gems.

    python tools/gem_tooltips.py [cache dir] [pob2 src dir] [game patch the pages show, e.g. 1.0.1]

Use an empty cache dir after a patch (cached pages keep the old text). The patch label is shown under every
tooltip in the app; check one changed gem on poe2db first (1.0.1: Multitrap throws 2 extra traps).

Source: poe2db.tw Korean gem list pages and their tooltip popups (game data text, Path of Exile 2 (c) Grinding
Gear Games). Level ranges come as "(5—20)". Internal stat ids (hidden on poe2db too) are dropped. Keyed by the
gem's English name (the popup's last line), which is how PoB names gems. Downloads are cached and paced.
With the PoB2 source given, gems PoB2 knows but the lists miss (unique / lineage skills) are read from their own
poe2db page, and the ones still missing are listed under "missing".
"""
from __future__ import annotations

import hashlib
import html
import json
import re
import sys
import time
import unicodedata
import urllib.request
from pathlib import Path

UA = {'User-Agent': 'poe2-coach data tool'}
OUT = Path(__file__).resolve().parents[1] / 'app' / 'poe2coach' / 'data' / 'gem_tooltips.json'
PAGES = ['Skill_Gems', 'Support_Gems', 'Spirit_Gems', 'Lineage_Supports', 'Meta_Skill_Gem']
HOVER = re.compile(r'<a class="gem\w*" data-hover="([^"]+)" href="/kr/[^"]+">')


def fold(name: str) -> str:
    """Name without accents, case-folded: poe2db writes "Mórrigan's Insight", PoB2 "Morrigan's Insight"."""
    return ''.join(c for c in unicodedata.normalize('NFKD', name) if not unicodedata.combining(c)).casefold()


def get(url: str, cache: Path) -> str:
    f = cache / hashlib.sha1(url.encode()).hexdigest()
    if f.exists():
        return f.read_text(encoding='utf-8')
    time.sleep(0.4)
    with urllib.request.urlopen(urllib.request.Request(url, headers=UA), timeout=30) as r:
        text = r.read().decode('utf-8', 'replace')
    f.write_text(text, encoding='utf-8')
    return text


def plain(frag: str) -> str:
    frag = re.sub(r'<br\s*/?>', ' ', frag)
    return re.sub(r'\s+', ' ', html.unescape(re.sub(r'<[^>]+>', '', frag))).strip()


def parse(h: str):
    """(english name, tooltip dict) from one popup."""
    name = re.search(r'<div class="itemName">\s*<span class="lc">(.*?)</span>', h, re.S)
    typ = re.search(r'<div class="itemName typeLine">\s*<span class="lc">(.*?)</span>\s*</div>', h, re.S)
    lines = []                                 # [kind, text]: prop / req / desc / head / mod / quality / sep
    pos = 0
    tok = re.compile(r'<div class="(property|requirements|secDescrText|explicitMod|qualityMod|separator|'
                     r'hybridHeader gemTabs|quality-text)"[^>]*>(.*?)</div>', re.S)
    for m in tok.finditer(h, pos):
        kind, body = m.group(1), m.group(2)
        if 'secondary collapse' in body:
            continue                            # internal stat ids
        t = plain(body)
        k = {'property': 'prop', 'requirements': 'req', 'secDescrText': 'desc', 'explicitMod': 'mod',
             'qualityMod': 'quality', 'separator': 'sep', 'hybridHeader gemTabs': 'head',
             'quality-text': 'qhead'}[kind]
        if k == 'sep':
            if lines and lines[-1][0] != 'sep':
                lines.append(['sep', ''])
            continue
        if t:
            lines.append([k, t])
    while lines and lines[-1][0] == 'sep':
        lines.pop()
    tail = re.search(r'</div>\s*<div>\s*([^<]+?)\s*</div>\s*</div>\s*</div>\s*<div class="itemboximage"', h, re.S)
    en = tail.group(1).strip() if tail else ''
    return en, {'ko': plain(name.group(1)) if name else '', 'type': plain(typ.group(1)) if typ else '',
                'lines': lines}


def main(cache: Path, src: Path | None = None, patch: str = ''):
    cache.mkdir(parents=True, exist_ok=True)
    urls = []
    for p in PAGES:
        for u in HOVER.findall(get(f'https://poe2db.tw/kr/{p}', cache)):
            u = html.unescape(u)
            urls.append(u if u.startswith('http') else 'https://poe2db.tw/kr/hover' + u)
    out = {}
    for u in dict.fromkeys(urls):
        en, tip = parse(get(u, cache))
        if en and tip['lines']:
            out.setdefault(en, tip)
    missing = []
    if src:
        sys.path.insert(0, str(Path(__file__).parent))
        from game_icons import pob_names
        low = {fold(k) for k in out}
        for name in sorted(pob_names(src)[0]):
            if fold(name) in low or fold(name + ' Support') in low:
                continue
            try:
                page = get('https://poe2db.tw/kr/' + name.replace(' ', '_').replace("'", ''), cache)
            except Exception:                       # noqa: BLE001 - no page
                page = ''
            got = None
            for m in re.finditer(r'<div class="newItemPopup GemPopup', page):
                end = page.find('<div class="itemboximage"', m.start())
                if end < 0:
                    continue
                en, tip = parse(page[m.start():end + 30])
                if en.casefold() == name.casefold() and tip['lines']:
                    got = tip
                    break
            if got:
                out[name] = got
            else:
                missing.append(name)
    OUT.write_text(json.dumps({'_source': 'poe2db.tw (Korean game text, Path of Exile 2 (c) Grinding Gear Games)',
                               '_patch': patch, '_fetched': time.strftime('%Y-%m-%d'),
                               'gems': out, 'missing': missing}, ensure_ascii=False, separators=(',', ':'), sort_keys=True),
                   encoding='utf-8')
    print(len(out), 'tooltips ->', OUT, '; still missing', len(missing))


if __name__ == '__main__':
    main(Path(sys.argv[1]) if len(sys.argv) > 1 else Path('/tmp/poe2db_tips'),
         Path(sys.argv[2]) if len(sys.argv) > 2 else None,
         sys.argv[3] if len(sys.argv) > 3 else '')
