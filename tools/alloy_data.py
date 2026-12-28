"""Build data/alloys.json: what each Verisium alloy adds per item class (poe2db.tw us + kr pages).

An alloy "removes a random modifier and augments a Rare item with a new guaranteed modifier"; the guaranteed mod
depends on the item class. Rows are matched to PoB2 mod ids (moddb Alloy* mods) by their lines. Rerun after patches:
    python tools/alloy_data.py
"""
import html
import json
import re
import sys
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'app'))
from poe2coach.craft import moddb, sim          # noqa: E402

NAMES = ['Adaptive Alloy', 'Celestial Alloy', 'Cyclonic Alloy', 'Expansive Alloy', 'Mystic Alloy', 'Prismatic Alloy',
         'Protective Alloy', 'Runic Alloy', 'Sovereign Alloy', 'Swift Alloy', "The Runebinder's Alloy",
         "The Runefather's Alloy", 'Transcendent Alloy']
CLASSES = {v: k for k, v in sim.CLASS_NAME.items()}


def page(lang, name):
    slug = re.sub(r"[^\w\s-]", '', name).strip().replace(' ', '_')
    req = urllib.request.Request(f'https://poe2db.tw/{lang}/{slug}', headers={'User-Agent': 'poe2-coach data tool'})
    with urllib.request.urlopen(req, timeout=60) as r:
        return r.read().decode('utf-8')


def text(s):
    return html.unescape(re.sub(r'\s+', ' ', re.sub(r'<[^>]+>', ' ', s)))


def tpl(line):
    return re.sub(r'[-+]?\(?[\d.]+(?:\s*[—-]\s*[\d.]+)?\)?', '#', line).replace(' ', '').casefold()


def main():
    alloys = [m for m in moddb._data()['mods'] if m.id.startswith('Alloy')]
    out = {}
    for name in NAMES:
        us, kr = page('us', name), page('kr', name)
        t = text(us)
        ko = re.search(r'<title>([^<|-]+)', kr)
        rows = {}
        body = t.split('Class Modifier Pre/Suf Required Level', 1)[-1]
        body = re.split(r'(Forge Recipe|Currency Exchange|NoteCode)', body)[0]
        names = sorted(CLASSES, key=len, reverse=True)
        pat = '(' + '|'.join(re.escape(n) for n in names) + r') (.+?) (Prefix|Suffix) (\d+)'
        for cls, mod, side, lvl in re.findall(pat, body):
            key = tpl(mod)
            hit = [m for m in alloys if m.type == side and tpl(' '.join(m.lines)) == key]
            if not hit:
                print('no mod for', name, cls, mod)
                continue
            rows[CLASSES[cls]] = hit[0].id
        out[name] = {'ko': (ko.group(1).strip() if ko else ''), 'by_type': rows}
        print(name, out[name]['ko'], len(rows))
    p = ROOT / 'app' / 'poe2coach' / 'data' / 'alloys.json'
    p.write_text(json.dumps({'source': 'poe2db.tw us/kr alloy pages', 'alloys': out}, ensure_ascii=False, indent=1),
                 encoding='utf-8')


if __name__ == '__main__':
    main()
