"""Make app/poe2coach/data/temple/ (Atziri's Temple rooms + icons) from the research data file.

    python tools/temple_data.py <atziri_temple_1.0.json> [icons dir]

Input: room list with KR/EN names, tiers, effect lines and icon paths (game data via poe2db.tw; room and
medallion art (c) Grinding Gear Games). Output: data/temple/temple.json (rooms grouped by type, Korean effect
lines cleaned up) and data/temple/icons/*.png (Tk opens PNG without Pillow). Run once; the result is committed.
"""
import json
import re
import sys
from pathlib import Path

OUT = Path(__file__).resolve().parents[1] / 'app' / 'poe2coach' / 'data' / 'temple'

# raw stat ids the source left untranslated -> Korean (# = the number in [..])
RAW = [
    (r'map hidden chest amount \+% \[(\d+)\]', '숨겨진 상자 수 {}% 증가'),
    (r'map golemworks increased effect of incursion temple rooms \[(\d+)\]', '골렘 가공소 방 효과 {}% 증가'),
    (r'map spymaster increased effect of incursion temple rooms \[(\d+)\]', '첩보대장 방 효과 {}% 증가'),
    (r'map thaumaturge increased effect of incursion temple rooms \[(\d+)\]', '마석학자 방 효과 {}% 증가'),
    (r'map number of rare packs \+% \[(\d+)\]', '희귀 몬스터 무리 수 {}% 증가'),
    (r'map number of magic packs \+% \[(\d+)\]', '마법 몬스터 무리 수 {}% 증가'),
    (r'map rare monster modifiers chance % \[(\d+)\]', '희귀 몬스터 추가 속성 확률 {}%'),
]

# which types the player gets as room cards, and which only after the Architect (restricted) or never (fixed)
FIXED = {'Entrance', "Atziri's Chamber"}
RESTRICTED = {'Currency Vault', 'Lineage Gems Vault', 'Augments Vault', 'Tablets Vault', 'Uniques Vault',
              'Royal Access Chamber', 'Extraction Chamber', 'Terraforming Research'}


def clean(line: str) -> list:
    if line.startswith('Upgraded by'):
        return []                       # the app writes its own upgrade text from the rules
    line = line.replace('Requires 1 발전기', '발전기 1개 범위 안이어야 작동')
    line = line.replace('Requires 2 발전기', '발전기 2개 범위 안이어야 작동')
    for pat, ko in RAW:
        m = re.search(pat, line)
        if m:
            line = line[:m.start()] + ko.format(m.group(1)) + line[m.end():]
    # the source glues "... 포함 주앗탈로틀리의 메달리온 ..." into one line: split the medallion part off
    line = re.sub(r'\s+', ' ', line).strip()
    m = re.search(r'\S+의 메달리온', line)
    if m and m.start() > 0 and line.endswith('나올 수 있음'):
        return [line[:m.start()].strip(), line[m.start():].strip()]
    return [line] if line else []


def main(src, icons=None):
    d = json.loads(Path(src).read_text(encoding='utf-8'))
    icons = Path(icons) if icons else Path(src).parent / 'icons'
    types, seen = {}, set()
    for r in d['rooms']:
        key = (r['en'], r['tier'])
        if key in seen:
            continue
        seen.add(key)
        t = r['type_en']
        if r['en'] == 'Sacrifice Room':
            t = 'Sacrifice Room'
        if t == 'Terraforming Research':
            t = r['en']                 # each biome is its own card
        e = types.setdefault(t, {'en': t, 'kr': r['type_kr'] if r['type_kr'] not in ('Path', 'Entrance') else r['kr'],
                                 'icon': Path(r['icon']).stem + '.png' if r.get('icon') else None,
                                 'kind': ('fixed' if t in FIXED else
                                          'restricted' if r['type_en'] in RESTRICTED else
                                          'special' if t in ("Architect's Chamber", 'Sacrifice Room', 'Treasure Vault')
                                          else 'room'),
                                 'tiers': {}})
        if t == 'Sacrifice Room':
            e['kr'] = r['kr']
        if r['en'].startswith('Terraforming'):
            e['kr'] = r['kr']
        lines = []
        for ln in r.get('effects_kr') or []:
            lines += clean(ln)
        e['tiers'][str(r['tier'])] = {'en': r['en'], 'kr': r['kr'], 'effects': lines}
    out = {
        '_about': '앗지리의 사원 방 자료 (게임 자료, poe2db.tw 기준). 1.0에서 방 수치 변경은 못 찾았지만 게임에서 확인 전까지 추정.',
        'grid': 9,
        'generator_range': {'1': 3, '2': 4, '3': 5, '4': 5},
        'types': types,
        'medallions': [{'en': m['en'], 'kr': m['kr'], 'effect': m['effect_kr'],
                        'icon': Path(m['icon']).stem + '.png'} for m in d.get('medallions', [])],
    }
    OUT.mkdir(parents=True, exist_ok=True)
    (OUT / 'temple.json').write_text(json.dumps(out, ensure_ascii=False, indent=1), encoding='utf-8')
    from PIL import Image
    (OUT / 'icons').mkdir(exist_ok=True)
    wanted = {e['icon'] for e in types.values() if e['icon']} | {m['icon'] for m in out['medallions']}
    for name in sorted(wanted):
        im = Image.open(icons / name.replace('.png', '.webp')).convert('RGBA')
        if im.width > 64:
            im = im.resize((64, 64), Image.LANCZOS)
        im.save(OUT / 'icons' / name)
    print(len(types), 'types,', len(wanted), 'icons')


if __name__ == '__main__':
    main(*sys.argv[1:])
