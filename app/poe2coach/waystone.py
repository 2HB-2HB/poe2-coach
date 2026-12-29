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


def known(line: str) -> bool:
    """The line is a waystone line the game data knows (poe2db pairs, Korean or English), danger or not."""
    if _bonus(line) or any(p.search(line) for r in _rules() for p in r['pats']):
        return True
    k = _key(KEYNUM.sub('#', line))
    return k in _pairs() or k in _pairs_kr()


@lru_cache(maxsize=1)
def _pairs_kr() -> set:
    return set(_pairs().values())


ELE = (('Fire', '화염'), ('Cold', '냉기'), ('Lightning', '번개'))


def _num(line: str):
    m = re.search(r'(\d+(?:\.\d+)?)', line or '')
    return float(m.group(1)) if m else None


NEEDED = ('FireResist', 'ColdResist', 'LightningResist', 'MissingFireResist', 'MissingColdResist',
          'MissingLightningResist', 'CritChance', 'TotalEHP')


def complete(stats: dict) -> bool:
    """Only a full set of my build's numbers may stand in for the Ice Shot research's 'fits this build'
    (review b3e5c92: any non-empty stats opened the green light)."""
    return bool(stats) and all(isinstance(stats.get(k), (int, float)) for k in NEEDED)


def personal(hit: dict, stats: dict) -> tuple:
    """(severity change, "내 빌드" reason) for one danger line from MY build's PoB2 numbers (user list 2026-12-29
    #2 "내 빌드에 치명적인 경로석 옵션"). (0, '') when the build's numbers say nothing about it. Only numbers PoB2
    gives are used; how much a mod hurts beyond them is not guessed."""
    if not stats:
        return 0, ''
    rid = hit['id']
    if rid == 'max_res':
        # A lower MAXIMUM caps the resist at (max - x) whatever the overcap: 75% with 30% over -> 65% (review
        # b3e5c92). Overcap only helps against resist REDUCTION (curses, exposure), not against a lower maximum.
        x = _num(hit.get('line'))
        rows = []
        for en, ko in ELE:
            final, total, miss = (stats.get(f'{en}Resist'), stats.get(f'{en}ResistTotal'),
                                  stats.get(f'Missing{en}Resist'))
            over = stats.get(f'{en}ResistOverCap')
            if final is None or x is None:
                return 0, ''
            if miss is not None:
                mx = final + miss
            elif over is not None and over > 0:
                mx = final                                     # capped: the effective value is the maximum
            else:
                return 0, ''                                   # maximum unknown: no number, no lower danger
            unc = total if total is not None else final + (over or 0)
            rows.append((ko, final, min(unc, mx - x)))
        drops = [f'{k} {a:.0f}%→{b:.0f}%' for k, a, b in rows if b < a]
        if not drops:
            return 0, '내 저항은 이 감소 뒤에도 그대로예요'
        return 1, '내 저항이 떨어져요: ' + ', '.join(drops)
    if rid == 'ele_weak':                       # a curse that LOWERS resists: here the overcap does help
        over = {ko: stats.get(f'{en}ResistOverCap') for en, ko in ELE}
        if any(v is None for v in over.values()):
            return 0, ''
        low = min(over.values())
        weakest = min(over, key=over.get)
        if low < 10:
            return 1, f'내 {weakest} 초과 저항 {low:.0f}%: 저주로 깎이면 바로 상한 아래'
        return 0, f'내 초과 저항 최소 {low:.0f}%'
    if rid == 'crit_reduced':
        c = stats.get('CritChance')
        if c is None:
            return 0, ''
        if c >= 30:
            return 1, f'내 치명타 확률 {c:.0f}%: 딜이 크게 줄어요'
        if c < 10:
            return -2, f'내 치명타 확률 {c:.0f}%: 거의 상관없어요'
        return 0, f'내 치명타 확률 {c:.0f}%'
    if rid == 'evasive':
        h = stats.get('HitChance')
        if h is None:                           # missing is not proof of a spell (review b3e5c92)
            return 0, '명중 수치 없음 (확인 필요)'
        if h < 90:
            return 1, f'내 명중 확률 {h:.0f}%: 더 빗나가요'
        return 0, f'내 명중 확률 {h:.0f}%'
    if rid in ('extra_ele', 'monster_damage', 'crit_monster'):
        hits = {ko: stats.get(f'{en}MaximumHitTaken') for en, ko in ELE + (('Physical', '물리'),)}
        hits = {k: v for k, v in hits.items() if isinstance(v, (int, float)) and v > 0}
        if not hits:
            return 0, ''
        k = min(hits, key=hits.get)
        return 0, f'내가 버티는 가장 약한 한 방: {k} {hits[k]:,.0f}'
    return 0, ''


def check(text: str, first_boss=False, build_fit=None, stats=None, stats_mine=False) -> dict:
    """Danger check of a copied waystone for the build (rules are Ice Shot Deadeye's, research note).

    stats_mine: the numbers are MY character's (build ticked 내 캐릭터, not a guide file). Reference-build numbers
    may only make a line MORE dangerous, never open the green light or calm a line (review 9fc1ae9).

    verdict: 'go' (들어가도 돼) / 'care' (부활 여유 확인) / 'stop' (들어가지 마 / 낮춰) ; plus clear-speed warning."""
    lines = mod_lines(text)
    hits, seen, unknown = [], set(), []
    for line in lines:
        if not known(line):
            unknown.append(korean(line))
        for r in _rules():
            if r['id'] in seen:
                continue
            if any(p.search(line) for p in r['pats']):
                hits.append({'id': r['id'], 'cat': r['cat'], 'sev': r['sev'], 'short': r['short'], 'note': r.get('note', ''),
                             'line': korean(line)})
                seen.add(r['id'])
                break
    who = '내 빌드' if stats_mine else '참고 빌드'
    if stats:                                  # my build's own numbers move each line up or down (and say why)
        for h in hits:
            d, why = personal(h, stats)
            if not stats_mine and d < 0:       # a guide's numbers never make MY run look safer
                d, why = 0, ''
            if not stats_mine:
                why = why.replace('내 ', '이 빌드 ')
            h['base_sev'] = h['sev']
            h['sev'] = max(0, h['sev'] + d)
            h['mine'] = why
            h['who'] = who
            h['worse'] = d > 0
        if stats_mine and build_fit is not True and complete(stats):
            build_fit = 'mine'
    lg = data().get('logic', {})
    surv = sum(h['sev'] for h in hits if h['cat'] == 'survival')
    clear = sum(h['sev'] for h in hits if h['cat'] == 'clear')
    notes = []
    if {'max_res', 'ele_pen'} <= seen:
        surv += lg.get('res_pen_bonus', 2)
        notes.append('최대 저항 감소 + 저항 관통이 같이 있어서 위험 +2')
    danger = [ln for ln in lines if not _bonus(ln)]
    n_mods = len(danger)                       # danger lines seen, not the real number of prefixes/suffixes
    stop, care = lg.get('survival_stop', 5), lg.get('survival_care', 3)
    verdict = 'stop' if surv >= stop else ('care' if surv >= care else 'go')
    if verdict == 'go' and (unknown or not lines or not _rules() or build_fit not in (True, 'mine')):
        verdict = 'check'                      # nothing known is dangerous, but that is not "safe" (review 2026-12-23)
    if not lines:
        notes.append('속성 줄을 못 읽었어요 (복사가 덜 됐을 수 있어요)')
    if unknown:
        notes.append(f'모르는 줄 {len(unknown)}개는 판정에 안 들어갔어요: 직접 확인')
    if stats and stats_mine:
        notes.append('내 빌드 숫자(PoB2: 저항·치명타·명중·한 방)로 위험도를 올리고 내렸어요. 점수 기준선은 연구 정리값(추정)')
    elif stats:
        notes.append('참고 빌드(가이드·남의 빌드) 숫자예요: 더 위험한 줄만 올렸고, 안전하다는 판단엔 안 썼어요. '
                     '내 빌드 탭에서 "내 캐릭터"로 표시한 빌드여야 내 숫자로 봐요')
    elif build_fit is False:
        notes.append('지금 빌드는 이 기준(아이스 샷 데드아이)과 달라요: 참고만')
    elif build_fit is None:
        notes.append('빌드를 안 불러와서 이 기준이 맞는지 몰라요: 참고만')
    if first_boss and verdict != 'stop':                 # first try of a boss map: one step stricter
        verdict = 'stop' if verdict == 'care' else 'care'
        notes.append('처음 도전하는 보스 지도라 한 단계 더 조심')
    revives = _prop(text, '부활 횟수', '부활', 'Revives', 'Revives Available')
    six = n_mods >= 6
    if revives == 0:
        notes.append('부활 0번 경로석이에요: 한 번 죽으면 끝')
        if verdict in ('go', 'check'):
            verdict = 'care'
    elif six:
        if verdict in ('go', 'check'):
            verdict = 'care'
        notes.append('위험 줄 6개 이상: 부활이 0번일 수 있어요 (커뮤니티 정리, 1.0 확인 필요)')
    return {'tier': tier(text), 'mods': n_mods, 'lines': [korean(x) for x in lines], 'hits': hits,
            'survival': surv, 'clear': clear, 'clear_warn': clear >= lg.get('clear_warn', 4), 'verdict': verdict,
            'notes': notes, 'six': six, 'revives': revives, 'unknown': unknown, 'build_fit': build_fit,
            'mine': bool(stats) and bool(stats_mine), 'ref_stats': bool(stats) and not stats_mine,
            'quantity': _prop(text, '아이템 수량', 'Item Quantity'), 'rarity': _prop(text, '아이템 희귀도', 'Item Rarity'),
            'corrupted': bool(re.search(r'^(타락|Corrupted)\s*$', text or '', re.M))}


VERDICT_KR = {'go': '알아본 옵션엔 위험 없음', 'check': '직접 확인 필요 (모르는 것 있음)', 'care': '부활 여유 보고 들어가기',
              'stop': '들어가지 마세요 (낮은 티어로)'}
VERDICT_STYLE = {'go': 'good', 'check': 'dim', 'care': 'warn', 'stop': 'bad'}
BASIS = '아이스 샷 데드아이 기준 · 알아본 옵션만 본 추정'
BASIS_MINE = '내 빌드 숫자(PoB2) 반영 · 알아본 옵션만 본 추정'
BASIS_REF = '참고 빌드 숫자(PoB2)는 위험 쪽만 반영 · 알아본 옵션만 본 추정'


def basis(res) -> str:
    return BASIS_MINE if res.get('mine') else (BASIS_REF if res.get('ref_stats') else BASIS)


def build_fit(xml) -> bool | None:
    """Is the loaded build the one these rules were made for (Deadeye that uses Ice Shot)? None when no build is
    loaded. A Deadeye with another main skill is not it (review 0da6284)."""
    if not xml:
        return None
    s = xml.decode('utf-8', 'ignore') if isinstance(xml, bytes) else str(xml)
    m = re.search(r'ascendClassName="([^"]*)"', s)
    return bool(m and m.group(1) == 'Deadeye' and _ice_shot_active(s))


def _ice_shot_active(s: str) -> bool:
    """An enabled Ice Shot gem in an enabled skill of the active skill set (a switched-off or other-set gem is not
    the main skill, review 0cbc3cc)."""
    import xml.etree.ElementTree as ET
    try:
        root = ET.fromstring(s)
    except ET.ParseError:
        return False                       # unreadable build: not known to be the one (review 9c47927)
    skills = root.find('Skills')
    if skills is None:
        return False
    sets = skills.findall('SkillSet')
    if sets:
        act = skills.get('activeSkillSet') or sets[0].get('id')
        holders = [x for x in sets if x.get('id') == act]       # an unknown set id is not guessed
    else:
        holders = [skills]
    for h in holders:
        for sk in h.iter('Skill'):
            if sk.get('enabled', 'true') == 'false':
                continue
            if any(g.get('nameSpec') == 'Ice Shot' and g.get('enabled', 'true') != 'false' for g in sk.iter('Gem')):
                return True
    return False


def band(t):
    for b in data().get('bands', []):
        lo, hi = b['tiers']
        if t is not None and lo <= t <= hi:
            return b
    return None


# ------------------------------------------------------------------ 맵 기록 → 안정 / 도전 티어
def usable(m: dict, profile=None) -> bool:
    """A finished map whose result the player filled in, of this character (build profile), not closed by itself."""
    return bool(m.get('end') and m.get('tier') and m.get('confirmed') and not m.get('auto_closed')
                and m.get('profile') and (profile is None or m.get('profile') == profile))


def tier_table(maps: list, profile=None) -> dict:
    """Per tier, its last N finished maps (rule: research stable_push_rule): runs, deaths, failed, waystones back.
    Only maps with a filled-in result of this character count (review 2026-12-23)."""
    rule = data().get('stable', {}) or {}
    last = int(rule.get('min_runs', 10))
    by = {}
    for m in maps:
        if not usable(m, profile):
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


def stable_push(maps: list, profile=None) -> dict:
    """안정 티어 = 기준을 넘는 가장 높은 티어 (10판이 안 되면 '임시'), 도전 = 안정 + 1 (강한 지도 보스 지도에서만).
    T16 is not a normal step up (only by corrupting a T15, research): push stops at 15."""
    table = tier_table(maps, profile)
    need = int((data().get('stable', {}) or {}).get('min_runs', 10))
    sure = [t for t, r in table.items() if r['ok'] and r['enough']]
    temp = [t for t, r in table.items() if r['ok'] and r['runs'] >= 3]
    stable = max(sure) if sure else None
    provisional = False
    if temp and (stable is None or max(temp) > stable):
        stable, provisional = max(temp), True
    push = stable + 1 if stable and stable < 15 else None
    other = sum(1 for m in maps if m.get('end') and not usable(m, profile))
    return {'stable': stable, 'push': push, 'provisional': provisional, 'table': table, 'need': need,
            'not_counted': other, 'top': stable == 15}
