"""Build data/weapon_bases.json from the bundled PoB2 source: base weapon damage per base name.

usage: python tools/weapon_bases.py <pob2 folder>  (the folder that holds src/Data/Bases)
Output: {"Recurve Bow": [phys_min, phys_max, crit_chance, attacks_per_second], ...}
"""
import json
import re
import sys
from pathlib import Path

BLOCK = re.compile(r'itemBases\["[^"]+"\]\s*=\s*\{(.*?)\n\}', re.S)
NAME = re.compile(r'\bname\s*=\s*"([^"]+)"')
WEAPON = re.compile(r'\bweapon\s*=\s*\{([^}]*)\}')
FIELD = re.compile(r'(\w+)\s*=\s*([-\d.]+)')


def main(pob):
    out = {}
    for f in sorted((Path(pob) / 'src' / 'Data' / 'Bases').glob('*.lua')):
        for block in BLOCK.findall(f.read_text(encoding='utf-8')):
            n, w = NAME.search(block), WEAPON.search(block)
            if not n or not w:
                continue
            v = {k: float(x) for k, x in FIELD.findall(w.group(1))}
            if 'AttackRateBase' not in v:
                continue
            out[n.group(1)] = [v.get('PhysicalMin', 0), v.get('PhysicalMax', 0), v.get('CritChanceBase', 0),
                               v['AttackRateBase']]
    dst = Path(__file__).resolve().parents[1] / 'app' / 'poe2coach' / 'data' / 'weapon_bases.json'
    dst.write_text(json.dumps(out, ensure_ascii=False, sort_keys=True, indent=0), encoding='utf-8')
    print(len(out), 'weapon bases ->', dst)


if __name__ == '__main__':
    main(sys.argv[1])
