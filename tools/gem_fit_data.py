"""Build app/poe2coach/data/gem_fit.json: which support gems can support which skills (PoB2's own rules).

    python tools/gem_fit_data.py <pob2>/src/Data/Skills

For every granted effect in PoB2's skill files: its skill types, and for supports the require / exclude type
expressions (postfix, with AND / OR / NOT), the types it adds, its gem families (one per family per skill,
like CalcSetup addBestSupport) and plus-version / lineage flags. ui/gem_board.py checks a support against a
skill the way PoB2's calcLib.canGrantedEffectSupportActiveSkill does.
"""
from __future__ import annotations

import json
import re
import sys
from pathlib import Path

OUT = Path(__file__).resolve().parents[1] / 'app' / 'poe2coach' / 'data' / 'gem_fit.json'


def _list(block: str, key: str) -> list:
    m = re.search(r'\n\t' + key + r' = \{([^}]*)\}', block)
    return re.findall(r'SkillType\.(\w+)', m.group(1)) if m else []


def _types(block: str, key: str) -> list:
    m = re.search(r'\n\t' + key + r' = \{([^}]*)\}', block)
    return re.findall(r'\[SkillType\.(\w+)\] = true', m.group(1)) if m else []


def main(skills_dir: Path):
    out = {}
    for f in sorted(skills_dir.glob('*.lua')):
        text = f.read_text(encoding='utf-8', errors='replace')
        parts = re.split(r'\nskills\["([^"]+)"\] = \{', text)
        for i in range(1, len(parts), 2):
            sid, block = parts[i], parts[i + 1]
            e = {}
            if re.search(r'\n\tsupport = true', block):
                e['support'] = 1
                e['require'] = _list(block, 'requireSkillTypes')
                e['exclude'] = _list(block, 'excludeSkillTypes')
                e['add'] = _list(block, 'addSkillTypes')
                if re.search(r'\n\tignoreMinionTypes = true', block):
                    e['ignore_minion'] = 1
                fam = re.search(r'\n\tgemFamily = \{([^}]*)\}', block)
                if fam:
                    e['family'] = re.findall(r'"([^"]+)"', fam.group(1))
                plus = re.search(r'\n\tplusVersionOf = "([^"]+)"', block)
                if plus:
                    e['plus_of'] = plus.group(1)
                if re.search(r'\n\tisLineage = true', block):
                    e['lineage'] = 1
            else:
                e['types'] = _types(block, 'skillTypes')
                mt = _types(block, 'minionSkillTypes')
                if mt:
                    e['minion'] = mt
                if re.search(r'\n\tcannotBeSupported = true', block):
                    e['no_support'] = 1
            out[sid] = e
    OUT.write_text(json.dumps({'_source': 'Path of Building 2 (PoB2 Community) src/Data/Skills, MIT',
                               'skills': out}, separators=(',', ':')), encoding='utf-8')
    print(len(out), 'effects ->', OUT)


if __name__ == '__main__':
    main(Path(sys.argv[1]))
