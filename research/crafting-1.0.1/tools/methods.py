"""Write data/methods.json and TRENDS.md from tools/method_sources.json (reviewed by hand)."""
import json
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
src = json.loads((ROOT / 'tools/method_sources.json').read_text(encoding='utf-8'))
T = {t['id']: t['name_ko'] for t in json.loads((ROOT / 'data/templates.json').read_text(encoding='utf-8'))['templates']}
SEASON = {'forgemark_repair', 'magic_double_fracture', 'bulk_double_fracture', 'mark_redesecrate', 'block_and_reveal_before_reforge', 'low_level_gloves', 'bloodmark_then_fracture', 'timelost_mark_contempt'}
STAT = {'added': '새로 넣음', 'improved': '고침', 'had': '이미 있음'}
KIND = {'real_craft': '직접 제작', 'author_guide': '가이드', 'theory': '이론', 'discussion': '질문·토론', 'simulation': '계산기'}
for m in src['methods']:
    now = [s for s in m['sources'] if s['patch'].startswith('1.0')]
    dates = sorted(s['date'] for s in now if s['date'])
    m.update(independent_sources_1_0=len({s['origin'] for s in now}), real_craft_1_0=len({s['origin'] for s in now if s['kind'] == 'real_craft'}),
             first_seen=dates[0] if dates else None, last_seen=dates[-1] if dates else None, uses_1_0_season_material=m['id'] in SEASON)
src['meta']['count'] = dict(Counter(m['status'] for m in src['methods']))
src['meta']['how_to_read'] = 'independent_sources_1_0 = 1.0 기준 글(2026-12-08부터)에서 이 방식을 설명한 서로 다른 출처 수(같은 영상을 옮긴 글은 하나로 셈). 실제로 몇 명이 쓰는지를 뜻하지 않아요.'
(ROOT / 'data/methods.json').write_text(json.dumps(src, ensure_ascii=False, indent=1) + '\n', encoding='utf-8')


def d(x):
    return x[5:].replace('-', '/') if x else '날짜 없음'


def when(m):
    return d(m['last_seen']) if m['first_seen'] == m['last_seen'] else f'{d(m["first_seen"])}~{d(m["last_seen"])}'


def links(m, n=4):
    seen, out = set(), []
    for s in sorted(m['sources'], key=lambda s: (not s['patch'].startswith('1.0'), s['kind'] != 'real_craft', not s['reread'], s['date'] or '9')):
        if s['origin'] not in seen and len(out) < n:
            seen.add(s['origin'])
            old = '' if s['patch'].startswith('1.0') else ', 옛 패치'
            out.append(f'[{s["origin"]}]({s["url"].replace("(", "%28").replace(")", "%29")}) ({KIND.get(s["kind"], s["kind"])}{old})')
    return ', '.join(out)


def row(m):
    t = '<br>'.join(f'`{x}`' for x in m['templates'])
    return f'| {m["name_ko"]} | {m["independent_sources_1_0"]}곳 (직접 제작 {m["real_craft_1_0"]}) | {when(m)} | {t} | {links(m)} |'


by = {}
for m in src['methods']:
    by.setdefault(m['status'], []).append(m)
key = lambda m: (-m['independent_sources_1_0'], m['name_ko'])                # noqa: E731
HEAD = ['| 방식 | 출처 수 | 글 날짜 | 템플릿 | 출처 |', '|---|---|---|---|---|']
gear = [m for m in src['methods'] if m['scope'] == 'gear']
md = ['# 요즘 도는 제작법 한눈에', '', f'자동으로 만든 문서예요(`tools/methods.py`). 2026-12-28에 {src["meta"]["languages"]}개 언어로 {src["meta"]["searches"]}번 검색해서 나온 방식을 우리 템플릿과 하나씩 짝지었어요.', '',
      '**출처 수 읽는 법:** 1.0 기준 글(출시 직전인 12/8 글부터)에서 그 방식을 설명한 서로 다른 출처의 수예요. 같은 영상을 옮긴 글은 하나로 셌고, 17173의 장화 글은 Rogue Monk 영상과 단계가 거의 같아서 같은 출처로 봤어요(추정). 실제로 몇 명이 쓰는지는 알 수 없어서, "많이 쓰인다"가 아니라 "여러 곳에 나온다"로 읽어 주세요.', '',
      '## 1.0 시즌 재료 때문에 새로 생긴 방식', '', '제련의 징표와 피 약병이 1.0에 생기면서 나온 방식들이에요. 출처가 가장 많이 겹친 것도 이쪽이에요. 링크는 아래 표에 있어요.', '', '| 방식 | 출처 수 | 글 날짜 | 구분 |', '|---|---|---|---|']
md += [f'| {m["name_ko"]} | {m["independent_sources_1_0"]}곳 | {when(m)} | {STAT[m["status"]]} |' for m in sorted(gear, key=key) if m['uses_1_0_season_material'] and m['status'] != 'added_unproven']
md += ['', '## 이번에 새로 넣은 방식 (템플릿이 없던 것)', ''] + HEAD + [row(m) for m in sorted(by['added'], key=key)]
md += [''] + [f'- **{m["name_ko"]}**:{" " + m["note"] if m["note"] else ""}' + (f' 게임에서 볼 것: {m["check_in_game"]}.' if m['check_in_game'] else '') for m in sorted(by['added'], key=key) if m['note'] or m['check_in_game']]
md += ['', '### 확인이 더 필요한 것', '', '출처가 글 하나뿐이라 템플릿에 "확인 필요"로 표시했어요. 비싼 아이템에 먼저 쓰지 마세요.', ''] + HEAD + [row(m) for m in by['added_unproven']]
md += [''] + [f'- **{m["name_ko"]}**: 게임에서 볼 것: {m["check_in_game"]}.' for m in by['added_unproven']]
md += ['', '## 있던 템플릿을 고친 것', ''] + HEAD + [row(m) for m in sorted(by['improved'], key=key)]
md += [''] + [f'- **{m["name_ko"]}**: {m["note"]}' for m in sorted(by['improved'], key=key) if m['note']]
md += ['', '## 이미 있던 방식', ''] + HEAD + [row(m) for m in sorted(by['had'], key=key)]
md += ['', '## 장비 제작 밖이라 넣지 않은 것', ''] + [f'- **{m["name_ko"]}** ({m["independent_sources_1_0"]}곳){": " + m["note"] if m["note"] else ""} {links(m, 2)}' for m in by['outside']]
md += ['', '## 아직 돌아다니지만 1.0에서 안 되는 방식', ''] + [f'- **{x["what"]}**: {x["why"]}' for x in src['no_longer_works']]
md += ['', '## 못 본 곳', ''] + [f'- **{x["where"]}**: {x["why"]}' for x in src['not_seen']]
(ROOT / 'TRENDS.md').write_text('\n'.join(md) + '\n', encoding='utf-8')
bad = [(m['id'], t) for m in src['methods'] for t in m['templates'] if t not in T]
print(src['meta'], 'unknown templates', bad)
