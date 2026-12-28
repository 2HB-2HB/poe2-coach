"""Compare the coach's existing recipes.json with this research. Reads the app, never writes to it.

    python tools/compare_app.py --app <repo>/app --label <version>
"""
import argparse
import json
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
ap = argparse.ArgumentParser()
ap.add_argument('--app', required=True)
ap.add_argument('--label', required=True)
a = ap.parse_args()
app = json.loads((Path(a.app) / 'poe2coach/data/recipes.json').read_text(encoding='utf-8'))
cov = json.loads((ROOT / 'data/coverage.json').read_text(encoding='utf-8'))['slots']

SLOT = {'Bow': ['bow'], 'Quiver': ['quiver'], 'Body Armour': ['body_armour'], 'Helmet': ['helmet'], 'Gloves': ['gloves'], 'Boots': ['boots'], 'Ring': ['ring'], 'Amulet': ['amulet'],
        'Belt': ['belt'], 'Jewel': ['jewel'], 'Wand/Staff/Focus': ['wand', 'staff', 'focus'], 'Wand/Staff': ['wand', 'staff'], 'Sceptre': ['sceptre'], 'Shield': ['shield'],
        'Two Hand Sword': ['two_hand_sword'], 'Flask': ['flask'], 'Charm': ['charm'],
        'Martial Weapon': ['dagger', 'spear', 'one_hand_sword', 'two_hand_sword', 'one_hand_mace', 'two_hand_mace', 'quarterstaff', 'crossbow']}
MAGIC = re.compile(r'^ess:g_')
SECOND = re.compile(r'^ess:(p_|hysteria|horror|delirium|insanity|breach)|_alloy$|^alloy')
SECOND_KO = re.compile(r'완벽한 [가-힣]+의? ?에센스|발작의 에센스|경악의 에센스|합금')
MARK = re.compile(r'(_iron|_hide|_gold)$|^bloodvial')
LORD = re.compile(r'omen_(liege|sovereign|blackblooded)$')
NOEXC = re.compile(r'(상위/완벽|완벽)[^.]*?(안 붙|아예)')

rows, problems = [], []
for x in app['recipes']:
    slot = SLOT.get(x['slot'], [])
    rows.append({'app_id': x['id'], 'app_slot': x['slot'], 'our_slots': slot,
                 'status': 'same_area' if slot else 'method_for_any_slot',
                 'our_purposes': {s: list(cov[s]) for s in slot}})
    text = json.dumps(x, ensure_ascii=False)
    if NOEXC.search(text):
        problems.append({'app_id': x['id'], 'rule': 'min_modifier_level_exception', 'where': NOEXC.search(text)[0][:80],
                         'why': '상위 엑잘의 최소 옵션 레벨은 35라 레벨 37 옵션은 원래 붙고, 완벽한 엑잘(50)도 그 종류가 통째로 막히면 예외로 붙어요.'})
    for t in x.get('tiers', []) + x.get('routes', []):
        name = t.get('tier') or t.get('route')
        used, first, frac, astrid = [], None, None, False
        for n, s in enumerate(t['steps'], 1):
            use = s.get('use') or []
            optional = '선택' in s['do'] or '없으면' in s['do']
            astrid |= any('astrid' in u for u in use)
            if first and not astrid and (any(SECOND.search(u) for u in use) or SECOND_KO.search(s['do'])):
                problems.append({'app_id': x['id'], 'route': name, 'step': n, 'rule': 'crafted_limit_1', 'optional_step': optional,
                                 'why': f'{first}단계의 상위 에센스가 이미 제작 옵션 칸을 써요. 아스트리드의 창의성 룬이 없으면 거절될 가능성이 커요(플레이어 보고, 공식 문장은 없음).'})
            if any(MAGIC.search(u) for u in use) and not first:
                first = n
            if frac and any(MARK.search(u) for u in use) and '교체 징표' not in s['do']:
                problems.append({'app_id': x['id'], 'route': name, 'step': n, 'rule': 'mark_after_fracture', 'optional_step': optional or '분열 없는' in s['do'],
                                 'why': f'{frac}단계에서 분열시킨 아이템에는 징표를 찍을 수 없어요.'})
            if 'fracture' in use and not frac:
                frac = n
            if x['slot'] in ('Body Armour', 'Helmet', 'Gloves', 'Boots', 'Shield') and any(LORD.search(o) for o in s.get('omen') or []):
                problems.append({'app_id': x['id'], 'route': name, 'step': n, 'rule': 'lord_omen_on_armour', 'optional_step': True,
                                 'why': '군주 징조는 무기·장신구 훼손에만 먹어요.'})
            if '완벽한' in s['do'] and any(MAGIC.search(u) for u in use) and '에센스' in s['do'] and not any(u.startswith('ess:p_') for u in use) and '상위' not in s['do']:
                problems.append({'app_id': x['id'], 'route': name, 'step': n, 'rule': 'text_and_currency_differ', 'optional_step': False,
                                 'why': '글은 완벽한 에센스인데 연결된 재화는 상위 에센스예요.'})
covered = {s for r in rows for s in r['our_slots']}
out = {'app_version': a.label, 'app_recipes': len(rows), 'our_recipes': sum(1 for s in cov.values() for p in s.values() for v in p.values() if v != 'n/a'),
       'rows': rows, 'problems': problems,
       'slots_only_in_research': sorted(set(cov) - covered),
       'slots_only_generic_in_app': SLOT['Martial Weapon'][:2] + SLOT['Martial Weapon'][2:3] + SLOT['Martial Weapon'][4:],
       'only_in_app': ['campaign_crimson_upgrade (액트 1~2 등급 상승 재련)'], 'note': '앱 데이터는 바꾸지 않았어요. 규칙 문제는 검토 대상 목록이에요.'}
(ROOT / 'data/app_comparison.json').write_text(json.dumps(out, ensure_ascii=False, indent=1), encoding='utf-8')
for p in problems:
    print(p['app_id'], p.get('route'), p.get('step'), p['rule'], 'opt' if p.get('optional_step') else '')
print(out['slots_only_in_research'])

LABEL = {'crafted_limit_1': '제작 옵션 2개', 'mark_after_fracture': '분열 뒤 징표', 'lord_omen_on_armour': '방어구에 군주 징조', 'text_and_currency_differ': '글과 재화가 다름',
         'min_modifier_level_exception': '최소 옵션 레벨 예외'}
md = ['# 기존 코치 제작법과 비교', '', f'앱 {a.label}의 `recipes.json` 43개와 비교했어요. 앱 파일은 바꾸지 않았고, 아래는 검토할 목록이에요.', '',
      '## 겹치는 것', '', f'기존 {len(rows)}개 중 {sum(r["status"] == "same_area" for r in rows)}개는 이 조사와 같은 부위를 다뤄요. 나머지 3개는 부위 상관없는 방식(초보 4옵, 액트 등급 상승 재련, 재련 마무리)이에요.',
      '겹치는 부위도 목적은 다르게 나뉘어요. 기존은 부위마다 1~4개, 이 조사는 목적과 자본 단계마다 따로 있어요.', '',
      '| 기존 제작법 | 이 조사의 부위 | 이 조사의 목적 수 |', '|---|---|---|']
md += [f'| `{r["app_id"]}` | {", ".join(r["our_slots"]) or "(방식)"} | {sum(len(v) for v in r["our_purposes"].values()) or "-"} |' for r in rows]
md += ['', '## 기존에 없던 것', '', '- **따로 된 제작법이 없는 부위:** 덫, 부적(변신 무기).', '- **"근접 무기" 하나로 묶여 있던 부위:** 단검, 창, 한손검, 한손·양손 철퇴, 육척봉, 석궁. 이 조사에는 부위별로 있어요.',
       '- **속성 구분:** 공격 피해 추가와 피해 증가(%)를 화염·냉기·번개·물리·카오스별로 나눴어요.', '- **합금 전체, 균열의 에센스, 훼손 반복, 두 번째 제작 옵션(아스트리드), 히네코라의 자물쇠** 방식.',
       '- **실패 복구 표**와 단계마다 지워질 수 있는 옵션.', '', '## 기존에만 있는 것', '', '- 액트 1~2 등급 상승 재련(`campaign_crimson_upgrade`). 이 조사는 1.0 후반 장비 중심이라 따로 템플릿을 안 만들었어요. 지우지 말고 두는 게 맞아요.',
       '- 소켓에 넣을 룬 추천과 특상품(3소켓) 베이스 안내. 이 조사에는 룬으로 열리는 옵션 묶음만 있어요.', '', '## 규칙과 안 맞는 단계', '',
       '| 제작법 | 길 | 단계 | 문제 | 이유 |', '|---|---|---|---|---|']
md += [f'| `{p["app_id"]}` | {p.get("route") or "-"} | {p.get("step") or "-"} | {LABEL[p["rule"]]}{" (선택 단계)" if p.get("optional_step") else ""} | {p["why"]} |' for p in problems]
md += ['', '`bow_cold_noncrit` 고자본은 4단계에 "분열 없는 아이템만"이라고 적혀 있지만 같은 길의 1단계가 분열이라, 이어서 따라 하면 막혀요. 갈림길로 나누는 게 좋아요.',
       '`body_evasion_life` 고자본과 `boots_ms` 중자본의 완벽한/발작의 에센스는, 재료가 된 아이템이 상위 에센스로 만들어졌으면 같은 문제가 생겨요.']
(ROOT / 'COMPARE_APP.md').write_text('\n'.join(md) + '\n', encoding='utf-8')
