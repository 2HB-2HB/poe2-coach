"""Korean gem names exactly as the current game client shows them, from poe2db.tw's Korean and English gem list
pages (Skill_Gems + Support_Gems; the same page slug pairs the two names). Writes app/poe2coach/data/
ko_gem_names_live.json. Rerun after a patch: renamed gems (e.g. Blind I -> Surprise Attack, "기습 공격") then show
their new name everywhere in the app.

    python3 tools/gem_names_live.py [folder with kr_/us_ Skill_Gems.html + Support_Gems.html]
"""
import html
import json
import re
import sys
import time
import urllib.request
from pathlib import Path

OUT = Path(__file__).resolve().parents[1] / 'app' / 'poe2coach' / 'data' / 'ko_gem_names_live.json'
PAGES = ('Skill_Gems', 'Support_Gems')


def page(lang, name, folder=None):
    if folder:
        return (Path(folder) / f'{lang}_{name}.html').read_text(encoding='utf-8')
    req = urllib.request.Request(f'https://poe2db.tw/{lang}/{name}')
    with urllib.request.urlopen(req, timeout=60) as r:
        return r.read().decode('utf-8')


def names(text, lang):
    out = {}
    for slug, label in re.findall(r'href="/%s/([A-Za-z0-9_%%\'-]+)">([^<]+)</a></figcaption>' % lang, text):
        out.setdefault(slug, html.unescape(label).strip())
    return out


def main():
    folder = sys.argv[1] if len(sys.argv) > 1 else None
    live = {}
    for p in PAGES:
        kr, us = names(page('kr', p, folder), 'kr'), names(page('us', p, folder), 'us')
        for slug, en in us.items():
            if slug in kr and kr[slug]:
                live[en] = kr[slug]
    if len(live) < 500:
        raise SystemExit(f'only {len(live)} names: page layout changed?')
    data = {'_source': 'poe2db.tw/kr + /us Skill_Gems, Support_Gems (game client names), fetched '
                       + time.strftime('%Y-%m-%d')}
    data.update(dict(sorted(live.items())))
    OUT.write_text(json.dumps(data, ensure_ascii=False, indent=0), encoding='utf-8')
    print(len(live), 'names ->', OUT)


if __name__ == '__main__':
    main()
