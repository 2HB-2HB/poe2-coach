"""Build data/ko_ee2_names.json (English -> official Korean item names) from Exiled-Exchange-2's
renderer/public/data/ko/items.ndjson (MIT, see LICENSES/Exiled-Exchange-2_LICENSE.txt). Names only.

    curl -o /tmp/ee2/items.ndjson https://raw.githubusercontent.com/Kvan7/Exiled-Exchange-2/master/renderer/public/data/ko/items.ndjson
    python tools/ee2_names.py /tmp/ee2/items.ndjson"""
import json
import sys
from pathlib import Path

OUT = Path(__file__).resolve().parents[1] / 'app' / 'poe2coach' / 'data' / 'ko_ee2_names.json'
EXTRA = {   # uniques missing there, Korean names from poe2db.tw/kr page titles (2026-12-21)
    'Horns of Brynden': '브린덴의 뿔', 'Vow of Naoma': '나오마의 맹세', 'The Biting Gale': '살을 에는 강풍',
    'Molten Tenet': '녹아내린 신조',
}


def main(src):
    out = {}
    for line in Path(src).read_text(encoding='utf-8').splitlines():
        try:
            d = json.loads(line)
        except ValueError:
            continue
        en, ko = d.get('refName'), d.get('name')
        if en and ko and en != ko and d.get('namespace') in ('ITEM', 'UNIQUE', 'GEM'):
            out.setdefault(en, ko)
    out.update(EXTRA)
    data = {'_source': 'Exiled-Exchange-2 data/ko/items.ndjson (MIT, Copyright (c) 2020 Alexander Drozdov); '
                       'a few names from poe2db.tw/kr', 'names': dict(sorted(out.items()))}
    OUT.write_text(json.dumps(data, ensure_ascii=False, separators=(',', ':')), encoding='utf-8')
    print(len(out), 'names')


if __name__ == '__main__':
    main(sys.argv[1])
