"""경로석: "이 경로석으로 들어가도 될까?" 위험 검사 + 맵 기록으로 보는 안정 티어 / 도전 티어.

현빈 2026-12-22 ("경로석 관련해서 뭐 하기로하지않았나"). 기준은 연구 문서
research/poe2-endgame-farming-1.0.md 4·5장과 atlas-data/endgame_strategy_1.0.json (아이스 샷 데드아이 기준).
속성 줄의 한국어/영어 낱말은 poe2db us/kr 경로석 페이지(게임 자료)에서 왔어요. 점수와 기준선(5점, 3점, 4점)은
연구 정리값이라 게임 숫자가 아니고, 속성 수에 따른 부활 횟수(6속성 = 0회)는 커뮤니티 정리라 "확인 필요"로 보여요.

복사한 글(F7 한 번 = 복사 한 번)만 읽어요. 화면은 읽지 않아요.
"""
from __future__ import annotations

import json
import re
from functools import lru_cache
from pathlib import Path

DATA = Path(__file__).resolve().parent / 'data' / 'waystone.json'
SEP = re.compile(r'^-{4,}\s*$', re.M)
KEYNUM = re.compile(r'\(?[+-]?\d+(?:\.\d+)?(?:-\d+(?:\.\d+)?)?\)?')    # how the poe2db pair keys were made
NUM = re.compile(r'[+-]?\(?\d+(?:\.\d+)?(?:\s*[-—–~]\s*\d+(?:\.\d+)?)?\)?%?')


@lru_cache(maxsize=1)
def data() -> dict:
    try:
        return json.loads(DATA.read_text(encoding='utf-8'))
    except (OSError, ValueError):
        return {'rules': [], 'logic': {}, 'stable': {}, 'bands': [], 'pairs': {}}


def _pat(word: str):
    parts = [re.escape(p) for p in word.split('#')]
    return re.compile(r'\S*'.join(parts), re.I)


@lru_cache(maxsize=1)
def _rules():
    out = []
    for r in data()['rules']:
        out.append(dict(r, pats=[_pat(w) for w in (r.get('kr') or []) + (r.get('en') or [])]))
    return out


def is_waystone(text: str) -> bool:
    head = '\n'.join((text or '').splitlines()[:4])
    return bool(re.search(r'(아이템 종류|Item Class)\s*:\s*(경로석|Waystones?)\b', head))


def tier(text: str):
    for pat in (r'(?:경로석 등급|Waystone Tier)\s*:\s*(\d+)', r'\((\d+)\s*등급\)', r'\(Tier\s*(\d+)\)', r'(\d+)\s*등급'):
        m = re.search(pat, text or '')
        if m:
            return int(m.group(1))
    return None


def _prop(text, *names):
    for n in names:
        m = re.search(rf'^{n}\s*:\s*([+-]?\d+)', text or '', re.M)
        if m:
            return int(m.group(1))
    return None


def _norm(line: str) -> str:
    line = re.sub(r'\s*\((?:implicit|enchant|rune|crafted|desecrated|fractured)\)\s*$', '', line.strip())
    return re.sub(r'\{[^}]*\}', '', line).strip()


def mod_lines(text: str) -> list:
    """The waystone's modifier lines: the sections after the header/properties, minus item level and notes."""
    secs = [s.strip() for s in SEP.split(text or '') if s.strip()]
    out = []
    for s in secs[1:]:
        lines = [_norm(x) for x in s.splitlines() if x.strip()]
        if not lines or all(re.match(r'^[^:]{1,20}:\s', x) for x in lines):      # properties / item level
            continue
        if any(x.startswith(('경로석 등급', 'Waystone Tier', '아이템 레벨', 'Item Level')) for x in lines):
            continue
        if len(lines) == 1 and len(lines[0]) > 60 and not re.search(r'\d', lines[0]):   # flavour / usage note
            continue
        out += [x for x in lines if x and not x.startswith(('{', '('))]
    return out


def _bonus(line: str) -> bool:
    d = data()
    return any(_pat(w).search(line) for w in d.get('bonus_kr', []) + d.get('bonus_en', []))


def korean(line: str) -> str:
    """English waystone line -> the game's Korean line (poe2db pairs), numbers kept. Korean lines come back as is."""
    if re.search(r'[가-힣]', line):
        return line
    nums = KEYNUM.findall(line)
    ko = _pairs().get(_key(KEYNUM.sub('#', line)))
    if not ko or ko.count('#') != len(nums):
        return line
    it = iter(nums)
    return re.sub('#', lambda _m: next(it), ko)


def _key(s: str) -> str:
    return s.replace('#-#', '#').replace('+#', '#').replace('-#', '#')


@lru_cache(maxsize=1)
def _pairs() -> dict:
    return {_key(k): _key(v) for k, v in data().get('pairs', {}).items()}


def check(text: str, first_boss=False) -> dict:
    """Danger check of a copied waystone for the build (rules are Ice Shot Deadeye's, research note).

    verdict: 'go' (들어가도 돼) / 'care' (부활 여유 확인) / 'stop' (들어가지 마 / 낮춰) ; plus clear-speed warning."""
    lines = mod_lines(text)
    hits, seen = [], set()
    for line in lines:
        for r in _rules():
            if r['id'] in seen:
                continue
            if any(p.search(line) for p in r['pats']):
                hits.append({'id': r['id'], 'cat': r['cat'], 'sev': r['sev'], 'short': r['short'], 'note': r.get('note', ''),
                             'line': korean(line)})
                seen.add(r['id'])
                break
    lg = data().get('logic', {})
    surv = sum(h['sev'] for h in hits if h['cat'] == 'survival')
    clear = sum(h['sev'] for h in hits if h['cat'] == 'clear')
    notes = []
    if {'max_res', 'ele_pen'} <= seen:
        surv += lg.get('res_pen_bonus', 2)
        notes.append('최대 저항 감소 + 저항 관통이 같이 있어서 위험 +2')
    danger = [ln for ln in lines if not _bonus(ln)]
    n_mods = len(danger)
    stop, care = lg.get('survival_stop', 5), lg.get('survival_care', 3)
    verdict = 'stop' if surv >= stop else ('care' if surv >= care else 'go')
    if first_boss and verdict != 'stop':                 # first try of a boss map: one step stricter
        verdict = 'care' if verdict == 'go' else 'stop'
        notes.append('처음 도전하는 보스 지도라 한 단계 더 조심')
    six = n_mods >= 6
    if six and verdict == 'go':
        verdict = 'care'
    if six:
        notes.append('속성 6개: 부활이 0번일 수 있어요 (커뮤니티 정리, 1.0 확인 필요)')
    revives = _prop(text, '부활 횟수', '부활', 'Revives', 'Revives Available')
    return {'tier': tier(text), 'mods': n_mods, 'lines': [korean(x) for x in lines], 'hits': hits,
            'survival': surv, 'clear': clear, 'clear_warn': clear >= lg.get('clear_warn', 4), 'verdict': verdict,
            'notes': notes, 'six': six, 'revives': revives,
            'quantity': _prop(text, '아이템 수량', 'Item Quantity'), 'rarity': _prop(text, '아이템 희귀도', 'Item Rarity'),
            'corrupted': bool(re.search(r'^(타락|Corrupted)\s*$', text or '', re.M))}


VERDICT_KR = {'go': '들어가도 돼요', 'care': '부활 여유 보고 들어가기', 'stop': '들어가지 마세요 (낮은 티어로)'}
VERDICT_STYLE = {'go': 'good', 'care': 'warn', 'stop': 'bad'}


def band(t):
    for b in data().get('bands', []):
        lo, hi = b['tiers']
        if t is not None and lo <= t <= hi:
            return b
    return None


# ------------------------------------------------------------------ 맵 기록 → 안정 / 도전 티어
def tier_table(maps: list) -> dict:
    """Per tier, its last N finished maps (rule: research stable_push_rule): runs, deaths, failed, waystones back."""
    rule = data().get('stable', {}) or {}
    last = int(rule.get('min_runs', 10))
    by = {}
    for m in maps:
        if not m.get('end') or not m.get('tier'):
            continue
        by.setdefault(int(m['tier']), []).append(m)
    out = {}
    for t, ms in by.items():
        ms = ms[-last:]
        deaths = sum(int(m.get('deaths', 0) or 0) for m in ms)
        failed = sum(1 for m in ms if m.get('failed'))
        back = sum(int(m.get('back', 0) or 0) for m in ms)
        ret = back / len(ms) if ms else 0
        ok = (deaths <= rule.get('max_deaths', 1) and failed <= rule.get('max_failed_bosses', 0)
              and ret >= rule.get('min_waystone_return', 1.0))
        out[t] = {'runs': len(ms), 'deaths': deaths, 'failed': failed, 'back': back, 'return': ret, 'ok': ok,
                  'enough': len(ms) >= last}
    return out


def stable_push(maps: list) -> dict:
    """안정 티어 = 기준을 넘는 가장 높은 티어 (10판이 안 되면 '임시'), 도전 = 안정 + 1 (강한 지도 보스 지도에서만)."""
    table = tier_table(maps)
    need = int((data().get('stable', {}) or {}).get('min_runs', 10))
    sure = [t for t, r in table.items() if r['ok'] and r['enough']]
    temp = [t for t, r in table.items() if r['ok'] and r['runs'] >= 3]
    stable = max(sure) if sure else None
    provisional = False
    if temp and (stable is None or max(temp) > stable):
        stable, provisional = max(temp), True
    push = min(16, stable + 1) if stable else None
    return {'stable': stable, 'push': push, 'provisional': provisional, 'table': table, 'need': need}
