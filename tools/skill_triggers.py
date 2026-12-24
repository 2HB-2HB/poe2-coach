"""Which skills another skill triggers (for patch-note matching: Ice-Tipped Arrows -> Ice Fragments).

    python tools/skill_triggers.py [pob2 src dir]

Reads Path of Building 2's Data/Skills/*.lua skill descriptions (game data, (c) Grinding Gear Games) and writes
app/poe2coach/data/skill_triggers.json: {skill: [triggered skill, ...]}. Only names that are themselves skills.
"""
from __future__ import annotations

import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / 'app' / 'poe2coach' / 'data' / 'skill_triggers.json'
BLOCK = re.compile(r'\n\tname = "([^"]+)",\n(?:.*\n){0,6}?\tdescription = "([^"]*)"')
TRIG = re.compile(r"Trigger(?:s|ing)? (?:the )?([A-Z][A-Za-z'-]+(?: [A-Z][A-Za-z'-]+)*)")


def parse(src: Path) -> dict:
    names, blocks = set(), []
    for f in sorted((src / 'Data' / 'Skills').glob('*.lua')):
        for m in BLOCK.finditer(f.read_text(encoding='utf-8')):
            names.add(m.group(1))
            blocks.append((m.group(1), m.group(2)))
    out = {}
    for name, desc in blocks:
        for m in TRIG.finditer(desc):
            x = m.group(1)
            while x and x not in names and ' ' in x:
                x = x.rsplit(' ', 1)[0]
            if x in names and x != name and x not in out.get(name, []):
                out.setdefault(name, []).append(x)
    return dict(sorted(out.items()))


def main():
    src = Path(sys.argv[1]) if len(sys.argv) > 1 else ROOT.parent / 'pob2' / 'src'
    data = parse(src)
    OUT.write_text(json.dumps({'_source': 'Path of Building 2 Data/Skills descriptions', 'triggers': data},
                              ensure_ascii=False, indent=1), encoding='utf-8')
    print(f'{len(data)} skills trigger others -> {OUT}')


if __name__ == '__main__':
    main()
