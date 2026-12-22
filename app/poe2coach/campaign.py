"""Campaign zone guide: where am I (area id from the game log), who to kill here, which permanent rewards
(passive points, resistances, spirit, life) this zone gives, where it leads, and this act's main quests.

Data: data/campaign.json, game facts from poe2db.tw (EN + KR), built by tools/campaign_data.py.
The current zone comes only from Client.txt (a file the game writes), never from the screen.
"""
from __future__ import annotations

import json
import re
from functools import lru_cache
from pathlib import Path

DATA = Path(__file__).resolve().parent / 'data' / 'campaign.json'
AREA = re.compile(rb'Generating level (\d+) area "([^"]+)"')
TAIL = 512 * 1024

KIND_KR = {'passive': '패시브 포인트', 'res': '저항', 'spirit': '정신력', 'life': '생명력', 'other': '영구 보상',
           'choice': '하나 선택', 'charm': '호신부', 'ascend': '전직 시련', 'unlock': '해금'}


@lru_cache(maxsize=1)
def data() -> dict:
    try:
        d = json.loads(DATA.read_text(encoding='utf-8'))
    except (OSError, ValueError):
        return {'areas': {}, 'quests': []}
    try:
        from . import tips
        tips.campaign_fixes(d.setdefault('areas', {}), d.setdefault('quests', []))
    except Exception:
        pass
    return d


def zone(area_id: str):
    """The campaign zone for an area id from the log, or None (maps, hideouts, unknown ids)."""
    return data()['areas'].get(area_id or '')


def act_label(z: dict) -> str:
    if z.get('interlude'):
        return '막간'
    return f'{z["act"]}장' if z.get('act') else ''


def last_area(path, tail: int = TAIL):
    """(area id, area level) of the last area line in the end of the log file, or None. A file read only."""
    try:
        with open(path, 'rb') as f:
            f.seek(0, 2)
            size = f.tell()
            f.seek(max(0, size - tail))
            buf = f.read()
    except OSError:
        return None
    last = None
    for m in AREA.finditer(buf):
        last = m
    if last is None:
        return None
    return last.group(2).decode('utf-8', 'replace'), int(last.group(1))


def reward_line(r: dict) -> str:
    text = r.get('kr') or r.get('en', '')
    if r.get('choice'):
        text = f'{text}: ' + ' / '.join(r['choice'])
    if r.get('how_kr'):
        return f'{text} — {r["how_kr"]}'
    src = r.get('from_kr') or r.get('from_en', '')
    return f'{text} — {src}에서 받아요' if src else text


def key_rewards(z: dict) -> list:
    """Rewards worth going out of the way for: passive points, resistances, spirit, life (others are pick-one buffs)."""
    return [r for r in z.get('rewards', []) if r.get('kind') != 'other']


def act_zones(z: dict) -> list:
    """(area id, zone) for the zones of the same act (or interlude), in data order."""
    return [(k, a) for k, a in data()['areas'].items()
            if a.get('act') == z.get('act') and bool(a.get('interlude')) == bool(z.get('interlude'))]


def act_rewards(z: dict) -> list:
    """(area id, zone, reward) for every key reward of this act, in zone order."""
    return [(k, a, r) for k, a in act_zones(z) for r in key_rewards(a)]


def required_quests(z: dict) -> list:
    """Korean names of this act's main (Normal) quests, once each, in order."""
    if z.get('interlude'):
        return []
    want = f'Act {z.get("act")}'
    out = []
    for q in data()['quests']:
        if q.get('act') == want and q.get('required'):
            name = q.get('kr') or q.get('en')
            if name and name not in out:
                out.append(name)
    return out
