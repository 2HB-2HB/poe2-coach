"""Write COVERAGE.md and slots/<slot>.md from data/*.json (generated, do not edit by hand)."""
import json
import re
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
D = ROOT / 'data'


def load(n):
    return json.loads((D / n).read_text(encoding='utf-8'))


LV = {'low': '저자본', 'mid': '중자본', 'high': '고자본', 'mirror': '미러급'}
MARK = {'real_craft': '실제', 'author_guide': '가이드', 'simulation': '계산기', 'theory': '이론', 'none': '설계안', 'adjacent': '응용', 'n/a': '-'}
rec, cov, cases, tpl = load('recipes.json')['recipes'], load('coverage.json'), load('cases.json')['cases'], load('templates.json')
C = {c['id']: c for c in cases}
T = {t['id']: t['name_ko'] for t in tpl['templates']}
SK = {r['slot']: r['slot_ko'] for r in rec}

out = ['# 부위별 현황', '', '자동으로 만든 표예요(`tools/report.py`). 칸의 뜻:', '',
       '- **실제**: 1.0 이후 직접 만든 기록이 그 부위·목적에 있음', '- **가이드**: 글 가이드만 있음', '- **계산기 / 이론**: 시뮬레이터 계산 또는 예시만 있음',
       '- **응용**: 이 옵션 사례는 없지만 같은 부위·같은 자본의 다른 옵션 사례가 있어서 순서를 응용함', '- **설계안**: 사례를 못 찾아서, 1.0.1 옵션 데이터와 확인된 규칙으로 짠 안', '- **-**: 그 단계가 없음(마법 등급까지만 있는 아이템 등)', '']
tot = Counter()
for s, ps in cov['slots'].items():
    n = [c for c in cases if s in c['slots']]
    out += [f'## {SK[s]} (`{s}`)', '', f'모은 사례 {len(n)}건 (실제 제작 {sum(c["evidence"] == "real_craft" for c in n)}건) · [상세](slots/{s}.md)', '',
            '| 목적 | 저자본 | 중자본 | 고자본 | 미러급 |', '|---|---|---|---|---|']
    ko = {r['purpose']: r['purpose_ko'] for r in rec if r['slot'] == s}
    for p, l in ps.items():
        out.append(f'| {ko[p]} | ' + ' | '.join(MARK[l[k]] for k in LV) + ' |')
        tot.update(l.values())
    out.append('')
(ROOT / 'COVERAGE.md').write_text('\n'.join(out) + '\n', encoding='utf-8')

(ROOT / 'slots').mkdir(exist_ok=True)
for s in cov['slots']:
    md = [f'# {SK[s]}', '', '자동으로 만든 문서예요. 데이터 원본은 `data/recipes.json`, 단계 설명은 `TEMPLATES.md`, 사례 전문은 `data/cases.json`이에요.',
          '등급은 **1등급이 최고**로 적었어요(게임 복사본의 숫자와 반대). 확률은 공식 값이 없어서 모두 **미확인**이에요. 재료비는 1회분(베이스·재시도 제외), 2026-12-28 시세예요.', '']
    ps = list(dict.fromkeys(r['purpose'] for r in rec if r['slot'] == s))
    for p in ps:
        rs = {r['level']: r for r in rec if r['slot'] == s and r['purpose'] == p}
        r0 = rs['low']
        md += [f'## {r0["purpose_ko"]}', '']
        if r0.get('note'):
            md += [r0['note'], '']
        if r0.get('base_candidates'):
            md += ['베이스 예: ' + ', '.join(f'{b["ko"] or b["name"]}' for b in r0['base_candidates']), '']
        for lv, r in rs.items():
            if not r['applicable']:
                md += [f'**{LV[lv]}**: {r["reason"]}', '']
                continue
            md += [f'### {LV[lv]}', '', f'시작: 아이템 레벨 {r["start"]["item_level_min"]} 이상, {r["start"]["rarity"]}' + (
                f' · 마지막 칸: {"접두" if r["affix_plan"].get("reserve_last") == "prefix" else "접미"} 예약' if r['affix_plan'].get('reserve_last') else ''), '',
                '| 목표 | 쪽 | 받아들일 등급 | 구분 |', '|---|---|---|---|']
            for t in r['targets']:
                src = {'normal': '', 'rune_unlocked': f' (룬: {t.get("rune_ko") or t.get("rune")})', 'desecrated': f' (훼손: {t.get("lord_ko") or ""})', 'crafted': f' (제작: {t.get("currency_ko") or t.get("currency")})'}[t['source']]
                text = t['ko'].replace('|', '/')
                md.append(f'| {text}{src} | {"접두" if t["side"] == "prefix" else "접미"} | {t.get("accept_tiers", "고정")} | {"필수" if t["required"] else "선택"} |')
            c = r['cost']
            md += ['', '순서: ' + ' → '.join(T[x] for x in r['route']), '',
                   *[f'- {int(i) + 1}번째({T[r["route"][int(i)]]}): {v["note"]}' for i, v in r.get('route_steps', {}).items()], *([''] if r.get('route_steps') else []),
                   f'재료 1회분: 약 {c["one_pass_divine"]} 디바인' + (f' (시세 못 읽은 재료 {len(c["unpriced"])}종 제외)' if c.get('unpriced') else '') + f' · 멈춤: {r["stop_rule"]}', '']
            if r.get('alternative_routes'):
                md += ['다른 길:'] + [f'- {x["when"]}: ' + ' → '.join(T[y] for y in x['route']) for x in r['alternative_routes']] + ['']
            ids = [i for k in ('real_craft', 'author_guide', 'simulation', 'theory') for i in r.get('evidence', {}).get(k, [])]
            md += ['근거: ' + r['evidence_note']]
            for i in ids[:6]:
                x = C[i]
                u = x['source'].get('url')
                bad = ' · 원문 순서 중 1.0.1에서 안 되는 단계 있음(고친 내용은 cases.json)' if x['verification']['rule_violations'] else ''
                md.append(f'- {MARK[x["evidence"]]}: ' + (f'[{x["title"]}]({u})' if u else x['title']) + f' ({x["source"].get("published") or x["source"].get("updated") or "날짜 없음"}){bad}')
            md.append('')
    (ROOT / 'slots' / f'{s}.md').write_text('\n'.join(md) + '\n', encoding='utf-8')

md = ['# 범용 제작 템플릿', '', '자동으로 만든 문서예요. 원본은 `data/templates.json`(손으로 쓴 원고: `tools/templates_src.py`).', '`{...}`는 부위와 자본에 따라 레시피가 채우는 값이에요.', '']
for t in tpl['templates']:
    md += [f'## {t["id"]} · {t["name_ko"]}', '', f'언제: {t["use_when"]}', '', f'규칙 근거: `{t["rule_status"]}`' + (f' · 제작 옵션 칸 {t["uses_crafted_slot"]}개 사용' if t['uses_crafted_slot'] else ''), '']
    for s in t['steps']:
        md.append(f'{s["n"]}. {s["do"]}')
        if s['omens']:
            md.append(f'   - 징조: {", ".join(s["omens"])}')
        md.append(f'   - 성공: {s["on_success"]}')
        for f in s['on_fail']:
            md.append(f'   - 실패({f["if"]}): {f["then"]}')
        if s['can_lose'] != '없음':
            md.append(f'   - 지워질 수 있는 것: {s["can_lose"]}')
    md.append('')
    if t['stop_rule']:
        md += [f'**멈춤:** {t["stop_rule"]}', '']
    if t['unconfirmed']:
        md += ['**미확인:** ' + ' / '.join(t['unconfirmed']), '']
    refs = [f'[{i}]({C[i]["source"]["url"]})' if i in C and C[i]['source'].get('url') else i for i in t['evidence_cases']]
    if refs:
        md += ['사례: ' + ', '.join(refs), '']
md += ['## 실패했을 때 고르는 표', '', '| 상태 | 다음 | 잃을 수 있는 것 |', '|---|---|---|']
md += [f'| {x["state"]} | {x["next"]} | {x["can_lose"]} |' for x in tpl['recovery_table']]
(ROOT / 'TEMPLATES.md').write_text('\n'.join(md) + '\n', encoding='utf-8')
print(tot, len(cov['slots']))
