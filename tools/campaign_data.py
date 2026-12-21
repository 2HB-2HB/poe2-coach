"""Build app/poe2coach/data/campaign.json (campaign zone guide) from poe2db research dumps.

Inputs (made once in research, poe2db.tw game-data pages, EN + KR):
  areas_raw_1.0.json   one record per campaign area: id, act, level, bosses, objectives (EN), KR page lines
  quest_lines_en.txt / quest_lines_kr.txt   the Quest page as text lines
Usage: python tools/campaign_data.py <research/campaign dir>
Only game facts go in (area names, bosses, quest names and permanent rewards); no guide text.
"""
import json
import re
import sys
from pathlib import Path

OUT = Path(__file__).resolve().parents[1] / 'app' / 'poe2coach' / 'data' / 'campaign.json'


def kind_of(text):
    t = text.lower()
    if 'passive skill point' in t or '패시브 스킬 포인트' in text:
        return 'passive'
    if 'resistance' in t or '저항' in text:
        return 'res'
    if 'spirit' in t or '정신력' in text:
        return 'spirit'
    if 'maximum life' in t or '최대 생명력' in text:
        return 'life'
    return 'other'


def kr_field(lines, label):
    try:
        i = lines.index(label)
    except ValueError:
        return []
    out = []
    for x in lines[i + 1:i + 30]:
        if x in ('Boss', 'Connected', 'Topologies', 'Tags', '레벨', 'Act', '거점', 'Town') or x.endswith('Attr'):
            break
        if x != ',':
            out.append(x)
    return out


def rewards(en, kr):
    """Permanent rewards: lines in braces ({+10% to Cold Resistance}); KR taken from the same position. The line two
    above a reward names what gives it (the boss or the objective, e.g. 연무 속의 왕)."""
    def pick(lines):
        out, last = [], ''
        for i, x in enumerate(lines):
            if x.startswith('{') and x.endswith('}'):
                src = lines[i - 2] if i >= 2 else ''
                if not src or src.startswith(('{', '...')):     # a pick-one list: same giver as the one above
                    src = last
                last = src
                out.append((x.strip('{}'), src))
        return out
    en_r, kr_r = pick(en), pick(kr)
    out = []
    for i, (e, src) in enumerate(en_r):
        k, ksrc = kr_r[i] if i < len(kr_r) else ('', '')
        if any(r['en'] == e for r in out):
            continue
        out.append({'en': e, 'kr': k, 'kind': kind_of(e), 'from_en': src, 'from_kr': ksrc})
    return out


def quests(lines):
    qs = []
    i = 0
    while i < len(lines) - 2:
        if lines[i + 1] in ('Normal', 'Optional') and re.match(r'(Act \d+|Interlude|\d+장)$', lines[i + 2]):
            act = re.sub(r'^(\d+)장$', r'Act \1', lines[i + 2])
            q = {'name': lines[i], 'type': lines[i + 1], 'act': act, 'reward': [], 'desc': ''}
            j = i + 3
            if j < len(lines) and lines[j] in ('Reward:', '보상:'):
                j += 1
                while j < len(lines) - 1 and lines[j + 1] not in ('Normal', 'Optional') and len(lines[j]) < 80 \
                        and not lines[j].rstrip().endswith('.'):
                    q['reward'].append(lines[j])
                    j += 1
            if j < len(lines) - 1 and len(lines[j]) >= 30 and lines[j + 1] not in ('Normal', 'Optional'):
                q['desc'] = lines[j]
                j += 1
            qs.append(q)
            i = j
            continue
        i += 1
    return qs


# Permanent rewards a quest ITEM gives that the area page doesn't list (checked on poe2db: quest page steps + the
# item's own text). Review c35f41a: Restoring the Supply -> Mysterious Vial (WaterWheelVial) "Grants 5% increased
# Maximum Life".
EXTRA = {
    'G5_3_1': [{'en': '5% increased maximum Life', 'kr': '최대 생명력 5% 증가', 'kind': 'life',
                'from_en': 'Mysterious Vial (Restoring the Supply)', 'from_kr': '수수께끼의 시약 (물자 복구)',
                'how_kr': '물레방아의 바퀴벌레 둥지 파괴 → 은신처 엘위니언에게 보상 → 수수께끼의 시약 사용'}],
}


def main(src):
    src = Path(src)
    raw = json.loads((src / 'areas_raw_1.0.json').read_text(encoding='utf-8'))
    areas = {}
    for r in raw:
        aid = r.get('id')
        if not aid or aid in areas or not r.get('name_kr'):
            continue
        krl = r.get('objectives_raw_kr') or []
        act = re.sub(r'\D', '', r['act_page']) or 'I'
        areas[aid] = {
            'en': r['name_en'], 'kr': r['name_kr'], 'act': int(act) if act.isdigit() else 0,
            'interlude': r['act_page'] == 'Interlude', 'level': int(r['level']) if str(r.get('level', '')).isdigit() else 0,
            'town': bool(r.get('town')) and not r.get('bosses'),
            'bosses_en': r.get('bosses') or [], 'bosses_kr': kr_field(krl, 'Boss'),
            'next_kr': kr_field(krl, 'Connected'),
            'rewards': rewards(r.get('objectives_raw') or [], krl) + EXTRA.get(aid, []),
        }
    en = quests((src / 'quest_lines_en.txt').read_text(encoding='utf-8').split('\n'))
    kr = quests((src / 'quest_lines_kr.txt').read_text(encoding='utf-8').split('\n'))
    qs = []
    for i, q in enumerate(en):
        k = kr[i] if i < len(kr) and kr[i]['act'] == q['act'] and kr[i]['type'] == q['type'] else {}
        qs.append({'act': q['act'], 'required': q['type'] == 'Normal', 'en': q['name'], 'kr': k.get('name', ''),
                   'desc_kr': k.get('desc', ''), 'reward_kr': ' '.join(k.get('reward', [])),
                   'passive': 'Passive Skill Point' in ' '.join(q['reward'])})
    out = {'meta': {'source': 'poe2db.tw (game data pages, EN + KR), fetched 2026-12-20', 'game_version': '1.0'},
           'areas': areas, 'quests': qs}
    OUT.write_text(json.dumps(out, ensure_ascii=False, indent=1), encoding='utf-8')
    print(OUT, len(areas), 'areas', len(qs), 'quests')


if __name__ == '__main__':
    main(sys.argv[1])
