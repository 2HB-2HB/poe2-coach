"""Build app/poe2coach/data/mod_weights.json: real spawn weights per item class.

Source: poe2db.tw (Korean pages, item class modifier tables; the site shows the game's own data).
PoB2 only says whether a mod CAN roll (weight 0/1); poe2db gives the weight ("DropChance") per item class.
Each poe2db row is matched to a PoB2 mod id by (prefix/suffix, mod level, mod family), then by Korean text.

Run by hand when a patch changes mods (needs network to poe2db.tw):
    python tools/fetch_poe2db_weights.py [--cache DIR]
"""
from __future__ import annotations

import argparse
import json
import re
import sys
import time
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'app'))

from poe2coach.craft import moddb          # noqa: E402

ARMOUR = {'str': 'Armour', 'dex': 'Evasion', 'int': 'Energy Shield', 'str_dex': 'Armour/Evasion',
          'str_int': 'Armour/Energy Shield', 'dex_int': 'Evasion/Energy Shield',
          'str_dex_int': 'Armour/Evasion/Energy Shield'}
PAGES = {}
for slot, typ in (('Body_Armours', 'Body Armour'), ('Boots', 'Boots'), ('Gloves', 'Gloves'), ('Helmets', 'Helmet')):
    for k, v in ARMOUR.items():
        PAGES[f'{slot}_{k}'] = (typ, v)
PAGES.update({
    'Tower_Shields': ('Shield', 'Armour'), 'Bucklers': ('Shield', 'Evasion'),
    'Crest_Shields': ('Shield', 'Armour/Energy Shield'), 'Targes': ('Shield', 'Armour/Evasion'),
    'Staves': ('Staff', None), 'Quarterstaves': ('Staff', 'Warstaff'), 'Amulets': ('Amulet', None),
    'Belts': ('Belt', None), 'Rings': ('Ring', None), 'Quivers': ('Quiver', None), 'Bows': ('Bow', None),
    'Crossbows': ('Crossbow', None), 'Claws': ('Claw', None), 'Daggers': ('Dagger', None), 'Flails': ('Flail', None),
    'Foci': ('Focus', None), 'Wands': ('Wand', None), 'Sceptres': ('Sceptre', None), 'Spears': ('Spear', None),
    'Talismans': ('Talisman', None), 'Traps': ('Trap', None), 'One_Hand_Axes': ('One Hand Axe', None),
    'One_Hand_Maces': ('One Hand Mace', None), 'One_Hand_Swords': ('One Hand Sword', None),
    'Two_Hand_Axes': ('Two Hand Axe', None), 'Two_Hand_Maces': ('Two Hand Mace', None),
    'Two_Hand_Swords': ('Two Hand Sword', None),
})


def fetch(page, cache: Path | None):
    if cache and (cache / f'{page}.html').is_file():
        return (cache / f'{page}.html').read_text(encoding='utf-8')
    req = urllib.request.Request(f'https://poe2db.tw/kr/{page}', headers={'User-Agent': 'poe2-coach data tool'})
    with urllib.request.urlopen(req, timeout=60) as r:
        text = r.read().decode('utf-8')
    if cache:
        cache.mkdir(parents=True, exist_ok=True)
        (cache / f'{page}.html').write_text(text, encoding='utf-8')
    time.sleep(1.5)                                   # be gentle with the site
    return text


def rows_of(html):
    i = html.index('ModsView(') + len('ModsView(')
    obj, _ = json.JSONDecoder().raw_decode(html[i:])
    out = []
    for m in obj.get('normal') or []:
        if m.get('ModGenerationTypeID') not in ('1', '2'):
            continue
        out.append({'side': 'prefix' if m['ModGenerationTypeID'] == '1' else 'suffix', 'fam': m['ModFamilyList'],
                    'lvl': int(m['Level']), 'w': int(m['DropChance']), 'ko': re.sub(r'<[^>]+>', '', m['str'])})
    return out


def norm(x):
    return re.sub(r'[\d\s()+\-—–~%.,/:]', '', x)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--cache', type=Path)
    args = ap.parse_args()
    bases = moddb._data()['bases'].values()
    weights, classes, report = {}, {}, {}
    for page, (typ, sub) in PAGES.items():
        cands = [b for b in bases if b.type == typ and b.sub_type == sub]
        if not cands:
            continue
        try:
            rows = rows_of(fetch(page, args.cache))
        except Exception as exc:                      # a missing page = that class keeps PoB's 0/1
            report[page] = f'skipped: {exc}'
            continue
        b = max(cands, key=lambda b: b.level)
        by_fam, by_text = {}, {}
        for m, _w in moddb.weighted_pool(b.name):
            by_fam.setdefault((m.side, m.level, m.group), []).append(m)
            by_text.setdefault((m.side, m.level, norm(moddb.ko_mod_text(m))), []).append(m)
        got, miss = {}, 0
        for r in rows:
            c = [m for f in r['fam'] for m in by_fam.get((r['side'], r['lvl'], f), [])]
            if not c:
                c = by_text.get((r['side'], r['lvl'], norm(r['ko'])), [])
            if not c:
                miss += 1
            for m in c:
                got.setdefault(m.id, r['w'])
        weights[page] = got
        classes[page] = [typ, sub]
        report[page] = f'{len(rows)} rows, {len(rows) - miss} matched'
    out = {'source': 'poe2db.tw (game data, Korean item class modifier tables)',
           'fetched': time.strftime('%Y-%m-%d'), 'classes': classes, 'weights': weights, 'report': report}
    dest = ROOT / 'app' / 'poe2coach' / 'data' / 'mod_weights.json'
    dest.write_text(json.dumps(out, ensure_ascii=False, separators=(',', ':')), encoding='utf-8')
    print(dest, sum(len(v) for v in weights.values()), 'weights')


if __name__ == '__main__':
    main()
