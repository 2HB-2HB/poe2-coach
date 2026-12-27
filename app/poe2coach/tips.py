"""팁 탭 자료: 막별 영구 보상, 전직 포인트, 엔드게임 영구 보상, 각종 팁, 목걸이 주입(환영 액체 감정) 조합.

data/tips.json and data/instill.json are our own Korean wording of game data (poe2db.tw) and 1.0 guides, with
source links (research 2026-12-22). Prices in the files are a snapshot: the tab recomputes them from poe.ninja
only when asked. Nothing here reads the game screen, the clipboard or game memory.
"""
from __future__ import annotations

import json
import re
from functools import lru_cache
from pathlib import Path

DATA = Path(__file__).resolve().parent / 'data'
CONF_KR = {'game': '', 'guides': '가이드 기준', 'unsure': '확인 필요'}
STAGE_KR = {'campaign': '캠페인', 'endgame_entry': '지도 들어가기 전', 'endgame': '엔드게임', 'any': '언제나'}
TIER_KR = {'main': '1순위', 'cheap': '싸게', 'defense': '방어', 'defence': '방어', 'later': '나중에'}
RAW = re.compile(r'[A-Za-z_]{3,}')


@lru_cache(maxsize=1)
def tips() -> dict:
    try:
        return json.loads((DATA / 'tips.json').read_text(encoding='utf-8'))
    except (OSError, ValueError):
        return {'campaign_rewards': {'acts': []}, 'tips': [], 'ascendancy_points': [], 'endgame_permanent': []}


@lru_cache(maxsize=1)
def instill() -> dict:
    try:
        return json.loads((DATA / 'instill.json').read_text(encoding='utf-8'))
    except (OSError, ValueError):
        return {'emotions': {}, 'recipes': [], 'deadeye_ice_shot_picks': []}


def source_url(key: str) -> str:
    return (tips().get('meta', {}).get('sources') or {}).get(key) or \
        (instill().get('meta', {}).get('sources') or {}).get(key) or ''


def source_label(key: str) -> str:
    """Site name for a source link (poe2db.tw, gameclubz.com ...), not our internal key."""
    from urllib.parse import urlparse
    host = urlparse(source_url(key)).netloc
    return host[4:] if host.startswith('www.') else (host or key)


def conf_label(c) -> str:
    return CONF_KR.get(c or '', '')


# ------------------------------------------------------------------ amulet instil (환영 액체 감정)
def emotion_kr(en: str) -> str:
    return (instill().get('emotions', {}).get(en) or {}).get('kr') or en


def effect_lines(recipe: dict) -> list:
    """Korean effect lines with game markup removed. A line the data left untranslated (raw stat id or English)
    is hidden rather than shown in English (research: about 11 recipes)."""
    from .craft import moddb
    out = []
    for line in recipe.get('effect_kr') or []:
        line = moddb.plain(line)
        if line and not RAW.search(line):
            out.append(line)
    return out


def recipe_cost(recipe: dict, prices: dict | None = None):
    """(divine, exalted) for the three emotions. prices = {english name: divine} from poe.ninja; None -> the
    file's snapshot. (None, None) when an emotion has no price."""
    em = instill().get('emotions', {})
    total = 0.0
    for name in recipe.get('emotions') or []:
        v = (prices or {}).get(name) if prices else (em.get(name) or {}).get('price_div')
        if v is None:
            return None, None
        total += float(v)
    # live prices use only their own rate: an old bundled rate is never mixed in (review 2026-12-22)
    rate = (prices.get('_ex_per_div') if prices else instill().get('meta', {}).get('ex_per_div')) or 0
    return total, (total * rate if rate else None)


def by_name(kr_or_en: str) -> list:
    return [r for r in instill().get('recipes', []) if kr_or_en in (r.get('kr'), r.get('en'))]


# per-character picks from real usage data (poe.ninja build pages); a class with none gets None, never another's
PICKS = {
    ('Ranger', 'Deadeye'): ('deadeye_ice_shot_picks', '얼음 사격 데드아이 추천 (poe.ninja 사용 비율 기준)'),
}


def picks_for(cls, asc):
    """{'title', 'picks'} for this character, or None when the coach has no usage data for it."""
    key = PICKS.get((cls, asc))
    if not key:
        return None
    picks = instill().get(key[0]) or []
    return {'title': key[1], 'picks': picks} if picks else None


def ninja_builds_url(asc_or_class: str) -> str:
    """poe.ninja builds page of this ascendancy (opened in the player's browser, never fetched by the coach)."""
    from urllib.parse import quote
    lg = (instill().get('meta') or {}).get('league', 'Conquerors of Wraeclast').replace(' ', '').lower()
    return f'https://poe.ninja/poe2/builds/{lg}' + (f'?class={quote(asc_or_class)}' if asc_or_class else '')


def search(q: str, limit: int = 60) -> list:
    """Recipes whose Korean/English name, effect or emotion names contain q (case ignored)."""
    q = (q or '').strip().casefold()
    out = []
    for r in instill().get('recipes', []):
        hay = ' '.join([r.get('kr', ''), r.get('en', '')] + list(r.get('effect_kr') or []) +
                       [emotion_kr(e) for e in r.get('emotions') or []]).casefold()
        if not q or q in hay:
            out.append(r)
            if len(out) >= limit:
                break
    return out


def taken_note(recipe: dict, build_nodes=(), my_nodes=()) -> str:
    """A notable already on the tree gives nothing when instilled (research): say so."""
    ids = [str(i) for i in recipe.get('tree_ids') or []]
    if not ids:
        return ''
    b, m = {str(n) for n in build_nodes or ()}, {str(n) for n in my_nodes or ()}
    both = len(ids) > 1
    if any(i in m for i in ids):
        return '내 트리(F6)에 이미 찍혀 있어요: 주입해도 효과 없음' + (' (같은 이름 노드가 2개라 확인 필요)' if both else '')
    if any(i in b for i in ids):
        return '빌드 계획에 이미 있어요: 찍을 거면 주입은 다른 걸로' + (' (같은 이름 노드가 2개라 확인 필요)' if both else '')
    return ''


# ------------------------------------------------------------------ campaign data fixes
KIND_MAP = {'unlock': 'unlock', 'ascend': 'ascend', 'charm': 'charm', 'passive': 'passive', 'res': 'res',
            'spirit': 'spirit', 'life': 'life'}


def campaign_fixes(areas: dict, quests: list):
    """Apply the 1.0 research fixes to the zone guide data in place (research 2026-12-22, app_data_fixes):
    missing rewards (Journey's End +2, Doryani +2, Valley of the Titans charm slot, salvage bench, trial keys),
    pick-one rewards shown as one choice instead of separate rewards, removed 'Act 7' interlude quests hidden."""
    for act in tips().get('campaign_rewards', {}).get('acts', []):
        for r in act.get('rewards', []):
            a = areas.get(r.get('area') or '')
            if a is None:
                continue
            ch = r.get('choice') or {}
            opts = list(ch.get('options') or [])
            entry = {'kr': r.get('reward_kr', ''), 'kind': KIND_MAP.get(r.get('kind'), 'other'),
                     'how_kr': r.get('do_kr', ''), 'note_kr': r.get('note_kr') or '', 'fixed': True}
            if opts:
                entry['choice'] = opts
            if not r.get('in_app_data'):
                if not any(x.get('fixed') and x.get('kr') == entry['kr'] for x in a.setdefault('rewards', [])):
                    a['rewards'].append(entry)
            elif opts and r.get('kind') == 'other':
                # pick-one: the separate 'other' lines become one choice reward
                a['rewards'] = [x for x in a.get('rewards', []) if x.get('kind') != 'other']
                entry['kind'] = 'choice'
                a['rewards'].append(entry)
    quests[:] = [q for q in quests if q.get('act') != 'Act 7']


# ------------------------------------------------------------------ pictures for the act map
ELEMENT = (('화염', '#e0603a'), ('냉기', '#58b4e8'), ('번개', '#f2cf3a'), ('카오스', '#b06ad8'))


def reward_look(r: dict) -> dict:
    """How a campaign reward is drawn: {'item': picture name or None, 'color', 'glyph', 'short', 'choice': n}.
    Game pictures where the reward IS an item (book of specialisation, barya, ultimatum, charm); a coloured badge
    for stats (resistance colour by element, spirit, life, mana)."""
    text = r.get('reward_kr', '')
    kind = r.get('kind')
    opts = (r.get('choice') or {}).get('options') or []
    look = {'item': None, 'color': '#8a93a6', 'glyph': '', 'short': text.split(' (')[0].split(', 그리고')[0],
            'choice': len(opts)}
    num = re.search(r'[+-]?\d+%?', text)
    if kind == 'passive':
        look.update(item='Book of Specialisation', color='#e8b64c', short='패시브 ' + (num.group(0) if num else ''))
    elif kind == 'ascend':
        look.update(item='Djinn Barya' if '바리야' in text else 'Inscribed Ultimatum', color='#c8a2ff',
                    short='전직 시련 열쇠')
    elif kind == 'charm':
        look.update(item='Thawing Charm', color='#7fd1a8', short='호신부 슬롯 +1')
    elif kind == 'res':
        cols = [c for w, c in ELEMENT if w in text or any(w in o for o in opts)]
        look.update(color=cols[0] if len(cols) == 1 else '#e8b64c', glyph='저항' if not num else num.group(0),
                    colors=cols)
        if opts:
            look['short'] = '능력치 또는 저항'
    elif kind == 'spirit':
        look.update(color='#9d7bff', glyph=num.group(0) if num else '', short=text)
    elif kind == 'life' or '생명력' in text and kind not in ('other',):
        look.update(color='#e05555', glyph=num.group(0) if num else '', short=text)
    elif kind == 'unlock':
        look.update(color='#9aa4b5', glyph='⚒', short=text.replace(' 사용 가능', ''))
    elif '마나' in text:
        look.update(color='#4f8fe8', glyph=num.group(0) if num else '', short=text)
    if opts and kind == 'other':
        look.update(color='#e8b64c', glyph='◇', short=f'{len(opts)}개 중 하나 선택')
    return look


def act_path(act: dict) -> list:
    """Zones of one act in story order (campaign data order), each with its rewards from the tips data:
    [(area id, zone name, [reward, ...])]. Towns and side areas without rewards are kept as small stops so the
    path reads like the act's quest map."""
    from . import campaign
    want = {}
    for r in act.get('rewards', []):
        want.setdefault(r.get('area'), []).append(r)
    n = act.get('act')
    out, seen = [], set()
    for k, a in campaign.data().get('areas', {}).items():
        if a.get('act') != n or a.get('interlude') or a.get('town') or k.startswith('Expedition'):
            continue
        out.append((k, a.get('kr') or a.get('en', ''), want.get(k, [])))
        seen.add(k)
    for k, rs in want.items():                     # a reward zone the zone list lacks (endgame town) goes last
        if k not in seen:
            out.append((k, rs[0].get('zone_kr', ''), rs))
    return out


def act_totals(act: dict) -> list:
    """Short summary chips for an act: [('패시브', '+6', colour), ...]."""
    tot = {}
    for r in act.get('rewards', []):
        k = r.get('kind')
        m = re.search(r'\+(\d+)', r.get('reward_kr', ''))
        if k == 'passive' and m:
            tot['패시브'] = tot.get('패시브', 0) + int(m.group(1))
        elif k == 'spirit' and m:
            tot['정신력'] = tot.get('정신력', 0) + int(m.group(1))
        elif k == 'res':
            tot['저항'] = tot.get('저항', 0) + 1
        elif k == 'ascend':
            tot['전직 열쇠'] = tot.get('전직 열쇠', 0) + 1
        elif (r.get('choice') or {}).get('options'):
            tot['고르기'] = tot.get('고르기', 0) + 1
    col = {'패시브': '#e8b64c', '정신력': '#9d7bff', '저항': '#58b4e8', '전직 열쇠': '#c8a2ff', '고르기': '#7fd1a8'}
    return [(k, (f'+{v}' if k in ('패시브', '정신력') else f'{v}개'), col[k]) for k, v in tot.items()]


# ------------------------------------------------------------------ main-quest order (data/campaign_route.json)

def route_data() -> dict:
    """Main-quest order per act (research 2026-12-24, poe2db 1.0 quest steps): {'acts': [...], 'excluded_zones'}."""
    try:
        from . import datastore
        return datastore.load('campaign_route.json')
    except (OSError, ValueError):
        return {'acts': []}


def route_of(act_no) -> list:
    """The act's route: steps in order; an any_order group is {'any_order', 'title_kr', 'lanes': [[step...]], 'need'}.
    Matched by the act number, never by list position."""
    for a in route_data().get('acts', []):
        if a.get('act') == act_no:
            return a.get('route') or []
    return []


def rewards_of(act: dict, refs) -> list:
    """reward_refs (indexes into this act's tips rewards) -> reward dicts (bad indexes skipped)."""
    rs = act.get('rewards', [])
    return [rs[i] for i in refs or () if isinstance(i, int) and 0 <= i < len(rs)]


def step_category(st: dict, act: dict, side: bool = False) -> list:
    """Chips for one map card (user doc 2026-12-24): '영구 보상' / '전직' from its rewards; side trips without a
    permanent reward are '선택', or '추천 들르기' when the route data recommends them (전직 시련 ...). Story steps
    are shown by the gold border, not a chip."""
    out = []                                   # story = the gold card border itself (no chip, less clutter)
    kinds = {r.get('kind') for r in rewards_of(act, st.get('reward_refs'))}
    if 'ascend' in kinds:
        out.append('전직')
    if kinds - {'ascend', 'unlock'}:
        out.append('영구 보상')
    if side and not out and '전직' in (st.get('why_kr') or ''):
        out.append('전직')                     # an ascendancy trial side trip: say so (review 8796a8f)
    if side and not out and not (kinds - {'unlock'}):
        out.append('추천 들르기' if st.get('recommended') else '선택')
    return out


def _steps(route):
    for st in route:
        if st.get('lanes'):
            for lane in st['lanes']:
                yield from lane
        else:
            yield st


def _lane_name(g, i) -> str:
    lane = (g.get('lanes') or [])[i]
    info = (g.get('lane_info') or [])
    li = info[i] if i < len(info) else {}
    name = lane[0].get('zone_kr', '') if lane else ''
    return name + (f' ({li["unlock_short_kr"]})' if li.get('unlock_short_kr') else '')


def _group_names(g) -> str:
    return ' · '.join(_lane_name(g, i) for i, lane in enumerate(g.get('lanes') or []) if lane)


def _story_lanes(g):
    """Lanes the story needs when the group says so per lane (4장 섬); None = every lane counts."""
    info = g.get('lane_info') or []
    if not info or all(li.get('story') == 'required' for li in info):
        return None
    return [i for i, li in enumerate(info) if li.get('story') == 'required']


def group_rule(g) -> str:
    """What closes an any-order part, said apart from the recommended order (review a6bc89a)."""
    need = _story_lanes(g)
    if need is None:
        return '갈래는 아무 순서로, 모두 끝내면 아래로 합류'
    info = g.get('lane_info') or []
    unsure = [_lane_name(g, i) for i, li in enumerate(info) if li.get('story') == 'unconfirmed']
    extra = [_lane_name(g, i) for i, li in enumerate(info) if li.get('story') == 'no']
    out = f'스토리 필수 갈래 {len(need)}곳을 끝내면 합류'
    if unsure:                                   # never call these reward-only before it's known (review 5da5a6f)
        out += ' · 필수인지 미확인: ' + ', '.join(unsure)
    if extra:
        out += ' · 보상용: ' + ', '.join(extra)
    return out


def group_join(g) -> str:
    need = _story_lanes(g)
    if need is None:
        return '합류'
    return '합류: ' + ' · '.join(_lane_name(g, i) for i in need) + ' 끝낸 뒤'


def where_on_route(area: str):
    """Where the game log's area sits on the route: {'act', 'visits': [{'step', 'next', 'next_note'}]}, or None.
    Only the area id is known, not quest progress, so (review 21a7c78):
      - an area on the route twice (그렐우드, 타락한 광야 ...) gives every visit and no single next zone;
      - before an any-order group, or at the end of one of its lanes, the next stop is "any of these", not a guess;
      - towns don't count (every act passes them)."""
    for a in route_data().get('acts', []):
        route = a.get('route') or []
        visits = []

        def after(i):
            nxt = route[i + 1] if i + 1 < len(route) else None
            if nxt and nxt.get('lanes'):
                need = _story_lanes(nxt)
                return None, ('순서 자유: ' + _group_names(nxt) + ' 중 아무 데나'
                              + (' · 스토리 필수: ' + ', '.join(_lane_name(nxt, k) for k in need) if need else ''))
            return nxt, None

        for i, st in enumerate(route):
            if st.get('lanes'):
                for lane in st['lanes']:
                    for j, ls in enumerate(lane):
                        if ls.get('area') == area:
                            if j + 1 < len(lane):
                                visits.append({'step': ls, 'next': lane[j + 1], 'next_note': None})
                            else:
                                nx, _ = after(i)
                                rest = '순서 자유: 아직 안 간 곳 아무 데나'
                                locked = [_lane_name(st, k) for k, li in enumerate(st.get('lane_info') or [])
                                          if li.get('unlock_short_kr')]
                                if locked:
                                    rest += ' · 조건: ' + ', '.join(locked)
                                if nx:
                                    done_when = '스토리 필수 갈래를 끝냈으면' if _story_lanes(st) else '다 끝났으면'
                                    rest += f' ({done_when} {nx.get("zone_kr")})'
                                visits.append({'step': ls, 'next': None, 'next_note': rest})
                        for sd in ls.get('sides') or []:
                            if sd.get('area') == area:
                                visits.append({'step': dict(sd, sides=[]), 'next': ls, 'next_note': None})
                continue
            if st.get('area') == area and not st.get('town'):
                nx, note = after(i)
                visits.append({'step': st, 'next': nx, 'next_note': note})
            for sd in st.get('sides') or []:
                if sd.get('area') == area:
                    visits.append({'step': dict(sd, sides=[]), 'next': st, 'next_note': None})
        if visits:
            return {'act': a.get('act'), 'visits': visits}
    return None


def act_cumulative(act_no) -> dict:
    """Campaign passive points and spirit gathered up to the end of this act (from the reward list)."""
    pas = spi = 0
    for a in tips().get('campaign_rewards', {}).get('acts', []):
        if a.get('act', 99) > act_no:
            continue
        for r in a.get('rewards', []):
            m = re.search(r'\+(\d+)', r.get('reward_kr', ''))
            if r.get('kind') == 'passive' and m:
                pas += int(m.group(1))
            elif r.get('kind') == 'spirit' and m:
                spi += int(m.group(1))
    return {'passive': pas, 'spirit': spi} if (pas or spi) else {}
