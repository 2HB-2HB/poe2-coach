"""Build app/poe2coach/data/atlas_recs.json from the research file (atlas_recs_1.0.json).

Keeps only node orders, our own Korean titles/notes, and the multi-choice picks. Source names (guide sites,
streamers) are dropped from every text so the public app ships no third-party guide content.
Usage: python tools/make_atlas_recs.py <atlas_recs_1.0.json>
"""
import json
import re
import sys
from pathlib import Path

OUT = Path(__file__).resolve().parents[1] / 'app' / 'poe2coach' / 'data' / 'atlas_recs.json'
NAMES = r'(ConquestCapped|conquestcapped|Fubgun|fubgun|EpicCarry|epiccarry|OutputLag|outputlag|aoeah|AOEAH|이전 조사)'
TITLES = {
    'core_starter_conquestcapped': ('메인 트리: 입문 순서', '리그 시작~75점. 경로석 유지 + 무리 규모'),
    'core_waystone_project': ('메인 트리: 경로석 우선', '경로석이 모자랄 때. 여러 의견에서 공통으로 먼저 찍는 노드'),
    'core_stable_east': ('메인 트리: 단계별 안정형 (동쪽 석실)', None),
    'core_stable_west': ('메인 트리: 단계별 안정형 (서쪽 석실 먼저)', None),
    'expedition_general': ('탐험 트리: 일반 탐험·일지', None),
    'expedition_grand_chests': ('탐험 트리: 대탐험 상자', None),
    'ritual_omens': ('의식 트리: 징조·벨트', None),
    'breach_consensus': ('균열 트리', None),
    'delirium_consensus': ('환영 트리', None),
    'abyss_consensus': ('심연 트리', None),
    'temple_basic': ('사원 트리 (자료 적음)', None),
}


def clean(text):
    if not text:
        return ''
    text = re.sub(r'\s*\([^()]*' + NAMES + r'[^()]*\)', '', text)     # "(ConquestCapped)" style credits
    parts = re.split(r'(?<=[.。])\s+', text)
    parts = [p for p in parts if not re.search(NAMES, p)]
    text = ' '.join(parts).strip()
    text = re.sub(r'\d곳 ?(모두|종합|공통)? ?', '', text).strip()
    return text


def choice_kr(ch):
    if not ch:
        return ''
    return ' / '.join(ch.get('kr') or ch.get('en') or [])


def main(src):
    d = json.loads(Path(src).read_text(encoding='utf-8'))
    presets = []
    for p in d['presets']:
        title, purpose = TITLES.get(p['id'], (re.sub(r'\s*\(.*?\)', '', p['title_kr']), None))
        steps = [{'skill': s['skill'], 'points': s.get('points_spent'), 'stage': clean(s.get('stage_kr')),
                  'choice': choice_kr(s.get('choice')), 'note': clean(s.get('note_kr'))} for s in p['steps']]
        presets.append({'id': re.sub('_?' + NAMES, '', p['id']) or p['tree'], 'tree': p['tree'], 'title': title,
                        'purpose': purpose or clean(p.get('purpose_kr')),
                        'order': list(p['allocation_order']), 'steps': steps,
                        'then': clean(p.get('then_rest_kr'))})
    choices = []
    for c in d.get('choice_presets', []):
        choices.append({'id': c['id'], 'tree': c['tree'], 'title': re.sub(r'\s*\(.*?\)', '', c['title_kr']),
                        'purpose': clean(c.get('purpose_kr')),
                        'picks': [{'skill': x['skill'], 'choice': choice_kr(x.get('choice')),
                                   'why': clean(x.get('why_kr'))} for x in c['choices']]})
    meta = {'what': '추천 아틀라스 트리 (여러 커뮤니티 의견 종합, 1.0 기준). 노드 키 = data/atlas_tree.json skill',
            'game_version': '1.0', 'generated': d.get('_meta', {}).get('generated', '')}
    out = {'meta': meta, 'presets': presets, 'choice_presets': choices}
    s = json.dumps(out, ensure_ascii=False, indent=1)
    assert not re.search(NAMES, s), re.search(NAMES, s)
    OUT.write_text(s, encoding='utf-8')
    print(OUT, len(presets), 'presets', len(choices), 'choice sets')


if __name__ == '__main__':
    main(sys.argv[1])
