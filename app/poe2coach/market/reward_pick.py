"""Which reward is worth the most? (Expedition remnant recipes and any other "pick one" list on screen.)

Works on text from ONE screenshot (the F6 key press): finds every name that poe.ninja has an exchange price for
(Korean or English client), reads a count next to it ("x3", "3x", "×3", "3개", "3 디바인 오브"), and ranks the
choices by count x unit price. Nothing here reads the screen; the caller hands in the OCR text.
"""
from __future__ import annotations

import re
from datetime import datetime
from functools import lru_cache

from .. import datastore
from . import prices

_SKIP = re.compile(r'[\s\-_·:;,.\'"`’!?|/\\]+')


def _norm(s: str) -> str:
    """OCR splits and joins Korean words freely: compare without spaces and punctuation, brackets kept loose."""
    s = _SKIP.sub('', s or '').lower()
    return s.replace('（', '(').replace('）', ')').replace('[', '(').replace(']', ')')


def priced_names(league: str) -> tuple[dict, dict, str]:
    """({english name: (value, kind)}, rates, unit) from every poe.ninja exchange tab (each cached 10 min)."""
    lg = prices.ninja_league(league)
    out, rates, unit, at = {}, {}, 'divine', None
    for kind in prices.EXCHANGE_TYPES:
        try:
            table = prices.exchange(lg, kind, stale_ok=True)    # older than 10 min: answer now, refresh behind
        except prices.MarketError:
            continue
        if table.get('_at'):
            at = table['_at'] if at is None else min(at, table['_at'])
        if not rates and table.get('_rates'):
            rates, unit = table['_rates'], table.get('_unit') or unit
        for name, value in table.items():
            if not name.startswith('_') and name not in out:
                out[name] = (value, kind)
    return out, {'rates': rates, 'unit': unit, 'league': lg, 'at': at}


# what players call things, when it differs from the game's own Korean name
ALIASES = {'디바인 오브': 'Divine Orb', '엑잘 오브': 'Exalted Orb'}


def name_forms(english_names) -> list[tuple[str, str, str]]:
    """[(normalised form, english, shown name)] for Korean and English spellings, longest first."""
    ko = {}
    for k, v in (datastore.ko_names().get('bases') or {}).items():
        ko.setdefault(v, []).append(k)
    # 1.0 items the old base list lacks (runes like Rune of Liberation = 해방의 룬, home 2026-12-24): official
    # Korean names from poe2db bases + Exiled-Exchange-2 data
    for en in english_names:
        if en not in ko:
            k = datastore.en_to_ko_names().get(en)
            if k and k != en:
                ko[en] = [k]
    for ko_name, en in ALIASES.items():
        if en in english_names:
            ko.setdefault(en, []).append(ko_name)
    forms = []
    for en in english_names:
        for shown in [en] + ko.get(en, []):
            n = _norm(shown)
            if len(n) >= 2:
                forms.append((n, en, ko[en][0] if ko.get(en) else en))
    forms.sort(key=lambda f: -len(f[0]))
    return forms


_COUNT_AFTER = re.compile(r'^\s*(?:[x×X*]\s*(\d{1,4})|(\d{1,4})\s*(?:개|[x×X]))')
_COUNT_BEFORE = re.compile(r'(?:(\d{1,4})\s*[x×X*]|[x×X]\s*(\d{1,4})|(\d{1,4}))\s*$')


# Windows OCR reads the game's "1x" as "lx", "Ix", "|x" or "1)(" (home 2026-12-24, expedition rune book)


def _fix_count(s: str) -> str:
    s = re.sub(r'(?<=\d)\)\(', 'x', s)
    return re.sub(r'(?:^|(?<=[^0-9a-z]))[li|!](?=[x×](?:[^a-z]|$))', '1', s)


def _count(before: str, after: str) -> int | None:
    before, after = _fix_count(before), _fix_count(after)
    m = _COUNT_AFTER.match(after)
    if m:
        return int(m.group(1) or m.group(2))
    m = _COUNT_BEFORE.search(before[-8:])
    if m:
        return int(next(g for g in m.groups() if g))
    return None


# ---------------------------------------------------------------- fuzzy names (OCR misreads one or two letters)
FUZZY_OK, FUZZY_SURE = 0.84, 0.92          # research 2026-12-19 (screen-reading survey of open POE tools)
_HANGUL = re.compile('[가-힣]')


def jamo(s: str) -> str:
    """Hangul syllables split into letters (한 -> ㅎㅏㄴ), so one misread stroke costs one letter, not a syllable."""
    out = []
    for ch in s:
        c = ord(ch) - 0xAC00
        if 0 <= c < 11172:
            out.append(chr(0x1100 + c // 588))
            out.append(chr(0x1161 + (c % 588) // 28))
            if c % 28:
                out.append(chr(0x11A7 + c % 28))
        else:
            out.append(ch)
    return ''.join(out)


def _lev(a: str, b: str, cap: int) -> int:
    if abs(len(a) - len(b)) > cap:
        return cap + 1
    prev = list(range(len(b) + 1))
    for i, ca in enumerate(a, 1):
        cur = [i] + [0] * len(b)
        best = i
        for j, cb in enumerate(b, 1):
            cur[j] = min(prev[j] + 1, cur[j - 1] + 1, prev[j - 1] + (ca != cb))
            best = min(best, cur[j])
        if best > cap:
            return cap + 1
        prev = cur
    return prev[-1]


def similarity(a: str, b: str) -> float:
    ja, jb = jamo(a), jamo(b)
    n = max(len(ja), len(jb), 1)
    cap = int(n * (1 - FUZZY_OK)) + 1
    return 1 - _lev(ja, jb, cap) / n


_DIGITS = re.compile(r'[0-9x×X*개]+')


FUZZY_GAP = 0.04          # the runner-up (another item) closer than this = can't tell them apart


def _scores(core, forms):
    chars = set(core)
    for n, en, shown in forms:
        if abs(len(n) - len(core)) > 3 or not _HANGUL.search(n) or '레벨' in n:
            continue
        if len(chars & set(n)) < 0.5 * len(set(n)):
            continue
        sc = similarity(core, n)
        if sc >= FUZZY_OK - FUZZY_GAP:
            yield sc, en, shown


def fuzzy_name(flat: str, forms):
    """(score, en, shown, ambiguous) of the closest Korean name to a line with no exact hit, or None. Gem names with
    a level are never guessed (a wrong level is a wrong price). Lines of 4+ letters, names within 3 syllables of the
    length. ambiguous = another item (also any known offline name, not just the priced list) scores within
    FUZZY_GAP: only one name may fit for a sure read (simulation 2026-12-25: 12.6% sure-but-wrong on one stroke)."""
    fixed = _fix_count(flat)
    m = _LEAD.match(fixed)
    core = _TAIL.sub('', fixed[m.end():] if m else fixed)   # only the count goes: X in "조각 XIII" is the name
    if len(core) < 4 or not _HANGUL.search(core) or '레벨' in core:
        return None
    best = None
    rivals = {}
    for sc, en, shown in _scores(core, forms):
        rivals[en] = max(rivals.get(en, 0), sc)
        if sc >= FUZZY_OK and (best is None or sc > best[0]):
            best = (sc, en, shown)
    if best is None:
        return None
    if forms is not _offline:
        for sc, en, shown in _scores(core, _offline_forms()):
            rivals[en] = max(rivals.get(en, 0), sc)
    second = max((v for k, v in rivals.items() if k != best[1]), default=0)
    return best + (best[0] - second < FUZZY_GAP,)


_TAIL = re.compile(r'(?:\d{1,4}(?:개|[x×])?|[x×]\d{1,4})$')   # a count after the name, never the name's own 개
_UNREAD = re.compile('[?？□■口�]')
_MARK = '\uFFFD'


def wild_name(flat: str, forms):
    """(text before, en, shown, sure) for a line where OCR left a mark for letters it could not read ("물?피해" =
    one syllable). Each mark stands for one syllable; sure only when exactly one known name fits (user 2026-12-25).
    The priced list AND every offline name are checked for rivals."""
    fixed = _fix_count(flat)
    m = _LEAD.match(fixed)
    core = fixed[m.end():] if m else fixed
    core = _TAIL.sub('', core)
    if len(core) < 3 or core.count(_MARK) > max(1, len(core) // 4) or not _HANGUL.search(core):
        return None
    pat = re.compile('^' + ''.join('[가-힣]' if ch == _MARK else re.escape(ch) for ch in core) + '$')
    hits = {(en, shown) for n, en, shown in forms if pat.match(n)}
    if not hits:
        return None
    every = {en for n, en, shown in list(forms) + list(_offline_forms()) if pat.match(n)}
    en, shown = sorted(hits)[0]
    return (fixed[:len(fixed) - len(core)], en, shown, len(hits) == 1 and len(every) == 1)


def _longer(flat, ns, forms):
    """A line whose exact hits ns leave letters over: is it really ONE longer name that contains a hit, misread or
    cut ("적응형 기폭" is not "기폭", "가속된 성장 I" is not "가속된 성장")? -> (en, shown, sure) of that longer
    name, or None when the hits alone explain the line."""
    fixed = _fix_count(flat)
    m = _LEAD.match(fixed)
    core = _TAIL.sub('', fixed[m.end():] if m else fixed)
    rest = core
    for n in sorted(ns, key=len, reverse=True):
        rest = rest.replace(n, '', 1)
    if not re.search('[가-힣a-z]', rest) and len(ns) < 2:
        return None                                    # one name and nothing else: it is that name
    short = min(len(n) for n in ns)
    cands = {}
    for f, en, shown in list(forms) + ([] if forms is _offline else list(_offline_forms())):
        if len(f) <= short or not _HANGUL.search(f) or not any(n in f and len(f) > len(n) for n in ns):
            continue
        if f.startswith(core) and len(f) - len(core) <= 2:
            sc = 0.95
        else:
            sc = similarity(core, f)
        if sc >= FUZZY_OK - FUZZY_GAP:
            cands[en] = max(cands.get(en, (0, shown))[0], sc), shown
    if not cands:
        return None
    ranked = sorted(cands.items(), key=lambda kv: -kv[1][0])
    en, (sc, shown) = ranked[0]
    second = ranked[1][1][0] if len(ranked) > 1 else 0
    in_forms = any(e == en for _f, e, _s in forms)
    return en, shown, sc >= FUZZY_SURE and sc - second >= FUZZY_GAP and in_forms


_LEAD = re.compile(r'^(?:\d{1,4}[x×*]|[x×]\d{1,4})')


def cut_name(flat: str, forms):
    """(text before the name, en, shown, sure) when the line is a name with its LAST one or two letters missing:
    Windows OCR drops a lone last syllable ("1x 공동화의 수호하는 룬" read as "lx 공동화의 수호하는", home 2026-12-24).
    sure=False when ANY known name (the priced list AND every offline name, review ec8bcf7) also starts that way:
    then the row is "이름 확인 필요", never priced, never the gold mark. Only Korean names of 4+ letters; a name with
    a level never (wrong level = wrong price)."""
    fixed = _fix_count(flat)
    m = _LEAD.match(fixed)
    core = fixed[m.end():] if m else fixed
    if len(core) < 4 or not _HANGUL.search(core) or '레벨' in core:
        return None
    hits = {(en, shown) for n, en, shown in forms if n.startswith(core) and 1 <= len(n) - len(core) <= 2
            and _HANGUL.search(n)}
    if not hits:
        return None
    every = {en for n, en, shown in list(forms) + list(_offline_forms()) if n.startswith(core)}
    en, shown = sorted(hits)[0]
    return (fixed[:len(fixed) - len(core)], en, shown, len(hits) == 1 and len(every) == 1)


def find_choices(text: str, forms) -> list[dict]:
    """Every known name in the text, one entry per line it appears on: {'en', 'shown', 'count', 'count_read'}.
    A line with no exact name may match one fuzzily ('fuzzy': score); below FUZZY_SURE it is shown as a guess."""
    found = []
    for line in (text or '').splitlines():
        flat = _norm(_UNREAD.sub(_MARK, line))
        if _MARK in flat:
            w = wild_name(flat, forms)
            if w:
                before, en, shown, sure = w
                c = _count(before, '')
                ch = {'en': en, 'shown': shown, 'count': c or 1, 'count_read': c is not None}
                if not sure:
                    ch.update(fuzzy=0.5, ambiguous=True)
                found.append(ch)
                continue
            flat = flat.replace(_MARK, '')
        if len(flat) < 2:
            continue
        taken = [False] * len(flat)
        hits = []
        for n, en, shown in forms:
            start = flat.find(n)
            while start >= 0:
                if not any(taken[start:start + len(n)]):
                    for i in range(start, start + len(n)):
                        taken[i] = True
                    hits.append((start, n, en, shown))
                start = flat.find(n, start + 1)
        if hits:
            lg = _longer(flat, [h[1] for h in hits], forms)
            if lg:
                c = _count(flat, '')
                ch = {'en': lg[0], 'shown': lg[1], 'count': c or 1, 'count_read': c is not None}
                if not lg[2]:
                    ch.update(fuzzy=0.5, ambiguous=True)
                found.append(ch)
                continue
        lead = flat[:min(h[0] for h in hits)] if hits else ''
        lead = _fix_count(lead)
        lead = lead[_LEAD.match(lead).end():] if _LEAD.match(lead) else lead
        # 2+ unread Korean letters stuck BEFORE the name: part of a longer name we could not make out ("키억의 조각
        # XIII" is not "조각 III"): the name is shown but not as sure (simulation 2026-12-25)
        rest = _TAIL.sub('', flat[max(h[0] + len(h[1]) for h in hits):]) if hits else ''
        # and the same for letters left AFTER the last name on its line (a name line has only the name + count)
        unsure_lead = len(_HANGUL.findall(lead)) >= 2 or len(_HANGUL.findall(rest)) >= 2
        for start, n, en, shown in sorted(hits):
            # the count sits in the raw line next to the name; find it in a spaces-free copy with digits kept
            before, after = flat[:start], flat[start + len(n):]
            c = _count(before, after)
            ch = {'en': en, 'shown': shown, 'count': c or 1, 'count_read': c is not None}
            if unsure_lead:
                ch.update(fuzzy=0.5, ambiguous=True)
            found.append(ch)
        if not hits:
            cut = cut_name(flat, forms)
            if cut:
                before, en, shown, sure = cut
                c = _count(before, '')
                ch = {'en': en, 'shown': shown, 'count': c or 1, 'count_read': c is not None}
                if not sure:
                    ch.update(fuzzy=0.5, ambiguous=True)
                found.append(ch)
                continue
            fz = fuzzy_name(flat, forms)
            if fz:
                c = _count(flat, '')
                ch = {'en': fz[1], 'shown': fz[2], 'count': c or 1, 'count_read': c is not None,
                      'fuzzy': round(fz[0], 2)}
                if fz[3]:
                    ch.update(fuzzy=min(ch['fuzzy'], 0.5), ambiguous=True)
                found.append(ch)
    return found


def rank(choices, table) -> list[dict]:
    """Highest total first. A choice whose count could not be read is not ranked (shown apart, review 1.0.47);
    when the same item was also read WITH a count, the count-less copy is dropped as a duplicate."""
    counted = {c['en'] for c in choices if c['count_read'] and not c.get('ambiguous')}
    out, seen = [], set()
    for ch in choices:
        if not ch['count_read'] and ch['en'] in counted and not ch.get('ambiguous'):
            continue
        # an unnamed (ambiguous) row is its own entry: never merged into, or merging away, a sure row of the same
        # guessed name, so the card still sees it and gives no ★ (review 147e86a)
        key = (ch['en'], ch['count'], ch['count_read'], bool(ch.get('ambiguous')))
        if key in seen:
            continue
        seen.add(key)
        value = None if ch.get('ambiguous') else table.get(ch['en'], (None, None))[0]
        out.append(dict(ch, each=value, total=value * ch['count'] if value is not None else None))
    out.sort(key=lambda r: (r['total'] is None, not r['count_read'], -(r['total'] or 0)))
    return out


_LEVEL = re.compile(r'\((\d{1,2})\s*레벨\)|\(Level (\d{1,2})\)')


def short_name(shown: str) -> str:
    """'마석학 유동체 (18레벨)' -> '마석학 유동체 (18Lv)' (the tag next to a row is small)."""
    return _LEVEL.sub(lambda m: f'({m.group(1) or m.group(2)}Lv)', shown or '')


def choices_of_tags(tags) -> list[dict]:
    """The card's list made from the SAME reward rows the tags sit on (review 2026-12-19 on 1.2.5): a same-name
    stack elsewhere on screen (inventory) can never become the card's ★."""
    out = []
    for g in tags:
        c = {'en': g['en'], 'shown': g.get('shown') or g.get('label') or g['en'], 'count': g['count'],
             'count_read': g['count_read']}
        if g.get('guess'):
            c['fuzzy'] = g.get('score', 0)
        if g.get('ambiguous'):
            c['ambiguous'] = True
        out.append(c)
    return out


def row_tags(rows, forms, table, meta, unpriced=True) -> list[dict]:
    """One price tag per reward row on screen, from the OCR lines WITH their positions (same picture).
    rows = [(left, top, right, bottom, text)]. A row gets a tag when a priced name is on it; the count on the
    row ('1x', '2x') and a gem level in the name ('(18레벨)' = its own poe.ninja entry) give the total.
    The single highest total gets best=True (only among rows whose count was read)."""
    unit, rates = meta.get('unit') or 'divine', meta.get('rates') or {}
    tags = []
    for l, t, r, b, text in rows:
        found = find_choices(text, forms)
        if not found and unpriced:
            known = find_choices(text, _offline_forms())       # a reward name poe.ninja has no price for
            if known:
                ch = known[0]
                tags.append({'box': (l, t, r, b), 'en': ch['en'], 'count': ch['count'], 'shown': ch['shown'],
                             'count_read': ch['count_read'], 'total': None,
                             'label': short_name(ch['shown']), 'price': '시세 없음'})
            continue
        if not found:
            continue
        ch = found[0]                                   # one reward per row
        if ch.get('ambiguous'):                         # cut name that more than one item starts with
            tags.append({'box': (l, t, r, b), 'en': ch['en'], 'count': ch['count'], 'count_read': ch['count_read'],
                         'shown': ch['shown'], 'total': None, 'guess': True, 'ambiguous': True, 'score': 0.5,
                         'label': '이름 확인 필요', 'price': '미확인'})
            continue
        each = table.get(ch['en'], (None, None))[0]
        total = each * ch['count'] if each is not None else None
        cnt = f'{ch["count"]}x ' if ch['count_read'] and ch['count'] > 1 else ''
        guess = bool(ch.get('fuzzy')) and ch['fuzzy'] < FUZZY_SURE
        tags.append({'box': (l, t, r, b), 'en': ch['en'], 'count': ch['count'], 'count_read': ch['count_read'],
                     'shown': ch['shown'], 'total': total, 'guess': guess, 'score': ch.get('fuzzy', 1.0),
                     'label': ('추정 ' if guess else '') + f'{cnt}{short_name(ch["shown"])}',
                     'price': prices.say_short(total, unit, rates) if total is not None else '시세 없음'})
    mark_best(tags)
    return tags


def mark_best(tags):
    """Gold mark on the single highest total, only among rows whose count was read, and only with 2+ rows."""
    for g in tags:
        g.pop('best', None)
    sure = [g for g in tags if g['total'] is not None and g['count_read'] and not g.get('guess')]
    if any(g.get('ambiguous') for g in tags):
        return tags                                 # a row we can't name could be the priciest: no gold mark
    if len(tags) >= 2 and sure:
        best = max(sure, key=lambda g: g['total'])
        # a guessed name priced higher than the best sure one: nobody gets the mark (could be the real best)
        if not any(g.get('guess') and g['total'] is not None and g['total'] > best['total'] for g in tags):
            best['best'] = True
    return tags


def one_list(tags, mouse, gap=2.5, reach=300):
    """Keep only the rows of the list under the mouse: same column as the row nearest the mouse and stacked
    without a big gap. An open inventory or stash beside the reward list then gets no tag and no gold mark.
    Returns (tags, sure); sure=False (and no tags) when no row is near the mouse."""
    if not tags or not mouse:
        return [], False
    mx, my = mouse

    def dist(g):
        l, t, r, b = g['box']
        return max(l - mx, 0, mx - r) + max(t - my, 0, my - b)
    a = min(tags, key=dist)
    if dist(a) > reach:
        return [], False
    al, at, ar, ab = a['box']

    def same_col(g):
        l, _t, r, _b = g['box']
        return min(r, ar) - max(l, al) >= 0.5 * max(1, min(r - l, ar - al))
    col = sorted((g for g in tags if same_col(g)), key=lambda g: g['box'][1])
    h = max(8, ab - at)
    i = col.index(a)
    lo = hi = i
    while lo > 0 and col[lo]['box'][1] - col[lo - 1]['box'][3] <= gap * h:
        lo -= 1
    while hi < len(col) - 1 and col[hi + 1]['box'][1] - col[hi]['box'][3] <= gap * h:
        hi += 1
    return mark_best(col[lo:hi + 1]), True


def single_list(tags):
    """F6 away from the list: the priced rows count as the reward list only when ALL of them stack in one column
    (nothing priced elsewhere on screen, e.g. an inventory). Returns (tags with best marked, sure)."""
    priced = [g for g in tags if g['total'] is not None]
    if len(priced) < 3:              # away from the mouse, two priced lines are too little to call it a list
        return [], False             # (review ec8bcf7); hover the list for short ones

    l, t, r, b = priced[0]['box']
    col, ok = one_list(tags, ((l + r) / 2, (t + b) / 2))
    # a no-price name elsewhere (zone name "대광장" holds 광장 = Expanse, home 2026-12-24) doesn't spoil the list;
    # a PRICED name elsewhere (inventory) still does
    if ok and all(any(g is c for c in col) for g in priced):
        return col, True
    return [], False


_offline = None


def _offline_forms():
    global _offline
    if _offline is None:
        names = set((datastore.ko_names().get('bases') or {}).values()) | set(ALIASES.values())
        names |= set(datastore.poe2db_bases()) | _ee2_items()
        _offline = name_forms(names)
    return _offline


def _ee2_items() -> set:
    """English names of the EE2 Korean list minus uniques/gems (currency, runes, omens, alloys...)."""
    try:
        names = datastore.load('ko_ee2_names.json')['names']
    except (OSError, KeyError):
        return set()
    k = datastore.ko_names()
    skip = set((k.get('uniques') or {}).values()) | set((k.get('gems') or {}).values())
    try:
        skip |= set(datastore.load('unique_names_ko.json'))
    except (OSError, ValueError):
        pass
    return {en for en in names if en not in skip and not en.startswith('_')}


def maybe_reward_text(text: str) -> bool:
    """Cheap check without the network: does the text name any currency-like thing we know in Korean/English?
    (Every base name; the priced list is fetched only when this says yes.)"""
    return bool(find_choices(text, _offline_forms()))


def looks_like_choice(text: str, forms) -> bool:
    """Two or more different priced names on screen = a list to pick from (one name = probably just a tooltip)."""
    return len({c['en'] for c in find_choices(text, forms)}) >= 2


def same_league(chosen: str, used: str) -> bool:
    """'Conquerors of Wraeclast' == 'conquerorsofwraeclast' (poe.ninja URL form); Standard != a season league."""
    a, b = (chosen or '').casefold().replace(' ', ''), (used or '').casefold().replace(' ', '')
    return bool(a) and a == b


def card_rows(ranked, meta, limit=8, settings_league=None, near=None, unsure=False) -> list[tuple[str, str]]:
    """near = names read next to the mouse. ★ only goes to one of those: the whole picture can hold inventory
    items too (review 2026-12-18); without near names (reward list away from the mouse) nothing gets a ★.
    unsure = the reward list's edges were not found (review 2026-12-19): no ★, a plain numbered list."""
    unit, rates = meta.get('unit') or 'divine', meta.get('rates') or {}
    rows = [('보상 시세 비교 (참고값)', 'title')]
    unclear = [r for r in ranked if r.get('ambiguous')]
    if unclear:
        rows.append((f'이름을 확실히 못 읽은 줄 {len(unclear)}개가 있어서 추천 표시 없이 보여줘요.', 'warn'))
    other = settings_league is not None and not same_league(settings_league, meta.get('league'))
    if other:
        rows.append((f'설정 리그({settings_league})와 다른 리그 시세라 추천 표시 없이 참고만 하세요. 시세 탭에서 리그를 바꿔 주세요.',
                     'warn'))
    if unsure and not unclear:
        rows.append(('보상 목록 범위를 확실히 못 찾아서 추천 표시 없이 읽은 이름만 보여줘요.', 'warn'))
    sure = [r for r in ranked if r['total'] is not None and r['count_read']]
    single = [r for r in ranked if r['total'] is not None and not r['count_read']]
    for r in ranked:
        if r.get('fuzzy') and r['fuzzy'] < FUZZY_SURE and '(추정' not in r['shown']:
            r['shown'] = f'{r["shown"]} (추정 {r["fuzzy"] * 100:.0f}%)'
    n = 0
    for r in sure[:limit]:
        n += 1
        cnt = f' ×{r["count"]}' if r['count'] > 1 else ''
        price = prices.say_price(r['total'], unit, rates)
        guess = r.get('fuzzy') and r['fuzzy'] < FUZZY_SURE
        if n == 1 and not other and not unsure and not unclear and near and r['en'] in near and not guess:
            rows.append((f'★ 개수까지 읽은 것 중 제일 비쌈: {r["shown"]}{cnt} = {price}{tier_note(r["en"])}', 'good'))
        else:
            away = '' if (near is None or r['en'] in near) else ' (마우스 근처 아님)'
            rows.append((f'{n}. {r["shown"]}{cnt} = {price}{tier_note(r["en"])}{away}', 'body'))
    if single:
        rows.append(('개수를 못 읽은 것 (1개 값, 순위 제외):', 'dim'))
        for r in single[:limit]:
            rows.append((f'· {r["shown"]} = 1개당 {prices.say_price(r["each"], unit, rates)}{tier_note(r["en"])}', 'body'))
    at = meta.get('at')
    when = datetime.fromtimestamp(at).strftime('%H:%M') if at else datetime.now().strftime('%H:%M')
    age = int((datetime.now().timestamp() - at) // 60) if at else 0
    rows.append((f'poe.ninja · {meta.get("league") or "?"} · {when} 시세 · 화면 글자로 읽은 이름만 비교해요',
                 'dim'))
    if age >= 15:                                   # an older list answered at once (2.2.7): say how old
        rows.append((f'{age}분 전 시세예요. 새 시세는 받는 중이라 다음 F6부터 반영돼요.', 'warn'))
    rows.append(('보상 목록 밖의 글자(인벤토리 등)가 섞일 수 있어요. 시세 없는 보상(은총·사가 등)은 빠져요.', 'dim'))
    return rows


def price_choices(text: str, league: str, rows=None):
    """Background work for the F6 key: (rows, n_priced) or (None, 0) when the text holds fewer than two choices.
    rows = whole-picture OCR line boxes: when every priced line stacks in ONE list, also (card rows, n, tags) with
    per-row price tags and the ★ allowed (review a10fd94: the list can be away from the mouse)."""
    try:
        table, meta = priced_names(league)
    except prices.MarketError:
        table, meta = {}, {}
    if not table:
        omens = tier_choices(text)
        if len(omens) >= 2:
            return tier_rows(omens, '시세 서버(poe.ninja)에 연결하지 못해서 범용 순서로 보여줘요.'), len(omens)
        raise prices.MarketError('시세 서버(poe.ninja)에 연결하지 못했어요.')
    forms = name_forms(table)
    choices = find_choices(text, forms)
    if len({c['en'] for c in choices}) < 2:
        omens = tier_choices(text)
        if len(omens) >= 2:
            return tier_rows(omens, '시세가 잡힌 이름이 2개 미만이라 범용 순서로 보여줘요.'), len(omens)
        return None, len(choices)
    ranked = rank(choices, table)
    if rows:
        tags, sure = single_list(row_tags(rows, forms, table, meta))
        if sure and same_league(league, meta.get('league')):
            near = {g['en'] for g in tags if not g.get('ambiguous')}
            listed = choices_of_tags(tags)          # the very rows the tags sit on (review 147e86a), not same names
            if len({c['en'] for c in listed}) >= 2:  # elsewhere on screen
                return card_rows(rank(listed, table), meta, settings_league=league, near=near), len(listed), tags
    return card_rows(ranked, meta, settings_league=league), len(ranked)


# ---------------------------------------------------------------- no price? a generic "which one" guide
TIER_ORDER = {'S': 0, 'A': 1, 'B': 2, 'C': 3, 'D': 4}


def _ko_bases() -> dict:
    """Korean name -> English name (game item names)."""
    return datastore.ko_names().get('bases') or {}


@lru_cache(maxsize=1)
def pick_tiers() -> dict:
    return datastore.load('pick_tiers.json')


def omen_tier(english: str) -> str | None:
    """'S 미루고 사기' etc. for a ritual omen, None when the guide does not list it."""
    for o in pick_tiers().get('omens') or []:
        if o['en'] == english:
            return o['tier']
    return None


def tier_choices(text: str) -> list[dict]:
    """Omens from the generic guide that appear in the text (Korean or English), best tier first."""
    names = [o['en'] for o in pick_tiers().get('omens') or []]
    seen, out = set(), []
    for c in find_choices(text, name_forms(names)):
        if c['en'] in seen:
            continue
        seen.add(c['en'])
        t = omen_tier(c['en']) or 'D'
        out.append(dict(c, tier=t))
    out.sort(key=lambda c: TIER_ORDER.get(c['tier'][:1], 9))
    return out


def tier_rows(choices, why='', near=None) -> list[tuple[str, str]]:
    """Card for a ritual list when prices are missing: the guide's order, plus how to use defer/reroll.
    Only names read next to the mouse get colour; others (maybe inventory) are shown dim and marked."""
    rows = [('의식 고르기 기준 (시세 없음 · 범용 순서)', 'title')]
    if why:
        rows.append((why, 'dim'))
    styles = {'S': 'good', 'A': 'gold', 'B': 'body', 'C': 'body', 'D': 'dim'}
    for c in choices[:8]:
        here = near is not None and c['en'] in near
        rows.append((f'{c["tier"][:1]}  {c["shown"]} · {c["tier"][2:]}' + ('' if here else ' (마우스 근처 아님)'),
                     styles.get(c['tier'][:1], 'body') if here else 'dim'))
    rows.append(('sep', 'sep'))
    for tip in (pick_tiers().get('ritual_tips') or [])[:2]:
        rows.append((tip, 'dim'))
    rows.append(('커뮤니티 가이드 기준(1.0 리그 초반) · 화면 글자로 읽은 이름만', 'dim'))
    return rows


def tier_note(english: str) -> str:
    t = omen_tier(english)
    return f' · 기준 {t[:1]}' if t else ''
