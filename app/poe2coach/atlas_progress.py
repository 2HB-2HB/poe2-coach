"""Atlas progress kept in the app: fixed endgame objectives with a manual state, plus a reward log where each
claimed reward (one-time or per clear) is its own entry. Nothing is ticked automatically: no screen reads here.

States: 미확인 -> 발견 -> 완료 -> 보상 수령 (the player moves them). Saved per progress profile
(league + mode + profile name), so two leagues / characters never mix."""
import json
import time
import uuid
from pathlib import Path

from . import paths

STATES = ('미확인', '발견', '완료', '보상 수령')
PATCH = '1.0.0b'

# Fixed objectives of the 1.0 endgame storyline (order of play). Points are not claimed here: the game shows
# them, the player records what was really received in the reward log.
OBJECTIVES = [
    ('doryani', '지구라트 피난처: 도리아니와 대화 (선도자의 유산) → 첫 지도'),
    ('first_tower', '첫 선도자 탑 완료 → 타락한 선도자 봉화 작동'),
    ('gate_west', '서쪽 관문 (선도자 분리자)'),
    ('gate_east', '동쪽 관문 (선도자 분리자)'),
    ('vault_west', '서쪽 수수께끼 석실'),
    ('vault_east', '동쪽 수수께끼 석실'),
    ('crisis', '위기 파편 → 불타는 거석 (재의 중재자)'),
    ('patriarch', '가부장의 전당'),
    ('matriarch', '가모장의 전당'),
    ('origin', '기원 핵 → 신성의 중재자 (요새 최종 보스)'),
    ('league_abyss', '리그 거점: 영혼의 우물 (심연) 주위 지도'),
    ('league_breach', '리그 거점: 수호자들의 수도원 (균열) 주위 지도'),
    ('league_delirium', '리그 거점: 시든 버드나무 (환영) 주위 지도'),
    ('league_ritual', '리그 거점: 캐어 타르스 (의식) 주위 지도'),
    ('league_temple', '리그 거점: 바알 유적 (사원) 주위 지도'),
]

TREES = ('기본 아틀라스', '심연', '균열', '환영', '의식', '사원', '탐험', '바릭(정복자)')

SOURCES = [
    ('poe2db 엔드게임 퀘스트 (한국어)', 'https://poe2db.tw/kr/EndGame'),
    ('poe2db 아틀라스 패시브', 'https://poe2db.tw/kr/Atlas_passive_skill'),
    ('1.0.0b 패치노트 (poe2db)', 'https://poe2db.tw/kr/Version_1.0.0B'),
]


def _path() -> Path:
    return paths.user_dir() / 'atlas_progress.json'


def _read() -> dict:
    try:
        d = json.loads(_path().read_text(encoding='utf-8'))
        if isinstance(d, dict) and isinstance(d.get('profiles'), dict):
            return d
    except (OSError, ValueError):
        pass
    return {'profiles': {}}


def _write(d):
    p = _path()
    tmp = p.with_suffix('.tmp')
    tmp.write_text(json.dumps(d, ensure_ascii=False, indent=1), encoding='utf-8')
    tmp.replace(p)


def profile_key(league, mode, name) -> str:
    return ' | '.join(s.strip() or '-' for s in (league or '', mode or '', name or ''))


def _profile(d, key):
    return d['profiles'].setdefault(key, {'states': {}, 'rewards': [], 'last_hub': ''})


def load(key) -> dict:
    d = _read()
    p = d['profiles'].get(key) or {'states': {}, 'rewards': [], 'last_hub': ''}
    return {'states': dict(p.get('states', {})), 'rewards': list(p.get('rewards', [])),
            'last_hub': p.get('last_hub', '')}


def profiles() -> list:
    return sorted(_read()['profiles'])


def state_of(key, obj_id) -> str:
    return load(key)['states'].get(obj_id, {}).get('state', STATES[0])


def set_state(key, obj_id, state):
    """Manual only. Moving back is allowed (a misclick), every change is time-stamped."""
    if state not in STATES:
        raise ValueError(state)
    d = _read()
    p = _profile(d, key)
    p['states'][obj_id] = {'state': state, 'at': int(time.time())}
    _write(d)


def next_state(key, obj_id) -> str:
    cur = state_of(key, obj_id)
    nxt = STATES[(STATES.index(cur) + 1) % len(STATES)]
    set_state(key, obj_id, nxt)
    return nxt


def add_reward(key, what, tree, amount, repeat, note='', patch=PATCH) -> str:
    """One claimed reward = one entry (a repeat reward is logged per clear, never merged by boss name)."""
    amount = int(amount)
    if amount <= 0:
        raise ValueError('받은 포인트는 1 이상')
    d = _read()
    p = _profile(d, key)
    rid = uuid.uuid4().hex[:10]
    p['rewards'].append({'id': rid, 'what': what.strip(), 'tree': tree, 'amount': amount,
                         'repeat': bool(repeat), 'note': note.strip(), 'patch': patch, 'at': int(time.time())})
    _write(d)
    return rid


def remove_reward(key, rid):
    d = _read()
    p = _profile(d, key)
    p['rewards'] = [r for r in p['rewards'] if r.get('id') != rid]
    _write(d)


def totals(key) -> dict:
    """Points recorded per tree (only what the player logged)."""
    out = {}
    for r in load(key)['rewards']:
        out[r['tree']] = out.get(r['tree'], 0) + int(r['amount'])
    return out


def set_hub(key, hub):
    d = _read()
    _profile(d, key)['last_hub'] = hub.strip()
    _write(d)
