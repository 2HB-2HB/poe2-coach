"""Build app/poe2coach/data/keywords_ko.json: the game's keyword explanations (the popups the game shows when Alt
is held over an underlined word, e.g. "비취의 유산"), English and Korean.

Source: poe2db.tw Keywords page, /us/ and /kr/ (game data table KeywordPopups). Entries pair by their link name
(same entry on both pages); an entry missing on either page stays out. Nothing is written by us.

Run by hand after a patch (2 requests):
    python tools/poe2db_keywords.py
"""
from __future__ import annotations

import html
import json
import re
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / 'app' / 'poe2coach' / 'data' / 'keywords_ko.json'
ENTRY = re.compile(r'<a href="([^"]+)" class="strong fontinSmallCaps">(.*?)</a><div class="fontinRegular">(.*?)'
                   r'</div></div></div></div>', re.S)


def get(lang: str) -> str:
    req = urllib.request.Request(f'https://poe2db.tw/{lang}/Keywords', headers={'User-Agent': 'poe2-coach data tool'})
    with urllib.request.urlopen(req, timeout=60) as r:
        return r.read().decode('utf-8', 'replace')


def clean(t: str) -> str:
    t = re.sub(r'<br\s*/?>', '\n', t)
    t = html.unescape(re.sub(r'<[^>]+>', '', t))
    t = re.sub(r'\[([^|\]]+)\|([^\]]+)\]', r'\2', t)          # [Evasion|회피] -> 회피 (game markup)
    t = re.sub(r'\[([^\]|]+)\]', r'\1', t)
    lines = [re.sub(r'[ \t]+', ' ', x).strip() for x in t.split('\n')]
    out = '\n'.join(lines)
    out = re.sub(r'\n{2,}(?=• )', '\n', out)                    # bullet lists one per line
    return re.sub(r'\n{3,}', '\n\n', out).strip()


def entries(page: str) -> dict:
    return {h: (clean(n), clean(b)) for h, n, b in ENTRY.findall(page)}


def build(us_page: str, kr_page: str) -> dict:
    us, kr = entries(us_page), entries(kr_page)
    out = {}
    for href, (en, en_text) in us.items():
        if href not in kr:
            continue
        # monster modifiers ("Fire Resistant" = 화염 저항 on a MONSTER) and untranslated placeholders (DNT) would
        # explain a player's item line wrongly (화염 저항 +12% on a jewel): left out
        if en_text.startswith(('Monster ', 'Monsters ', 'DNT')) or kr[href][1].startswith('DNT'):
            continue
        ko, ko_text = kr[href]
        if not ko or not ko_text or ko in out:
            continue
        out[ko] = {'en': en, 'ko_text': ko_text, 'en_text': en_text, 'page': href}
    return out


def main():
    data = build(get('us'), get('kr'))
    OUT.write_text(json.dumps({'_source': 'https://poe2db.tw/kr/Keywords (game KeywordPopups)', 'keywords': data},
                              ensure_ascii=False, indent=0, sort_keys=True), encoding='utf-8')
    print(len(data), 'keywords ->', OUT)


if __name__ == '__main__':
    main()
