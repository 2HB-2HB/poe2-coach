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
    rate = (prices or {}).get('_ex_per_div') if prices else None
    rate = rate or instill().get('meta', {}).get('ex_per_div') or 0
    return total, (total * rate if rate else None)


def by_name(kr_or_en: str) -> list:
    return [r for r in instill().get('recipes', []) if kr_or_en in (r.get('kr'), r.get('en'))]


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
