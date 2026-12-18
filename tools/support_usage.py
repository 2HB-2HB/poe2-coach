"""Shrink the research file (support_recs_1.0.json) to what the app ships: poe.ninja usage only.

    python tools/support_usage.py <support_recs_1.0.json>

Keeps per skill (English PoB name): users and, per support, en / family / usage_pct (share of lvl 85+ characters on
poe.ninja who use that skill and link that support) and deadeye_pct where the research has it. Guide picks and the
mixed rank are dropped (no third-party guide content in the public repo); the app orders by usage_pct.
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

OUT = Path(__file__).resolve().parents[1] / 'app' / 'poe2coach' / 'data' / 'support_usage.json'


def main(src: Path):
    d = json.loads(src.read_text(encoding='utf-8'))
    meta = d['_meta']
    skills = {}
    for name, s in d['skills'].items():
        sups = []
        for x in s.get('supports', []):
            if x.get('usage_pct') is None:
                continue
            row = {'en': x['en'], 'family': x.get('family') or x['en'], 'usage_pct': x['usage_pct']}
            if x.get('deadeye_pct') is not None:
                row['deadeye_pct'] = x['deadeye_pct']
            sups.append(row)
        sups.sort(key=lambda r: -r['usage_pct'])
        if sups:
            skills[name] = {'users': s.get('users'), 'kind': s.get('kind'), 'supports': sups}
    OUT.write_text(json.dumps({
        '_meta': {'source': 'poe.ninja builds, ' + meta.get('league', ''), 'generated': meta.get('generated'),
                  'characters': meta.get('poe_ninja_total_characters'),
                  'note': 'usage_pct = share of characters using the skill that link this support (not a DPS claim)'},
        'skills': skills}, ensure_ascii=False, separators=(',', ':'), sort_keys=True), encoding='utf-8')
    print(len(skills), 'skills ->', OUT, OUT.stat().st_size, 'bytes')


if __name__ == '__main__':
    main(Path(sys.argv[1]))
