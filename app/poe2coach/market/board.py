"""시세표 (market table) model: every exchange item by category, prices in exalted and divine, 1-day / 1-week /
1-month change, how much trades, favourites. Pure data, no Tk.

Source: poe.ninja's public economy API (it rebuilds its pages every hour from GGG's official currency-exchange
data), uniques from poe.ninja's stash overview. Each category is fetched at most once per hour; the answer is kept
on disk so a restart doesn't fetch again. The 1-day and 1-month changes come from our own history (one price per
item per hour / per day, saved locally), the 1-week line from poe.ninja's 7-day sparkline.
Not affiliated with or endorsed by Grinding Gear Games. Network only: nothing here reads the screen or the game."""
from __future__ import annotations

import re
import json
import time
import urllib.parse
from datetime import datetime, timezone

from .. import datastore, paths
from . import prices

HOUR = 3600

# (key, Korean label, how to fill it). 'ninja' = exchange overview type; 'vaal' = the Vaal items inside Currency
# (temple currency); 'unique' = poe.ninja unique stash types; 'trade' = no exchange data: search the trade site.
CATEGORIES = [
    ('all', '전체 보기', None),
    ('fav', '즐겨찾기', None),
    ('currency', '화폐', ('ninja', 'Currency', 'not-vaal')),
    ('forgemarks', '제련의 징표', ('ninja', 'Forgemarks', None)),
    ('runes', '룬', ('ninja', 'Runes', None)),
    ('ritual', '의식', ('ninja', 'Ritual', None)),
    ('expedition', '탐험', ('ninja', 'Expedition', None)),
    ('lineage', '혈통 보조 젬', ('ninja', 'LineageSupportGems', None)),
    ('uncut', '미가공 젬', ('ninja', 'UncutGems', None)),
    ('unique', '고유 아이템', ('unique', None, None)),
    ('fragments', '조각', ('ninja', 'Fragments', None)),
    ('delirium', '환영', ('ninja', 'Delirium', None)),
    ('bases', '일반 베이스', ('trade', None, None)),
    ('breach', '균열', ('ninja', 'Breach', None)),
    ('temple', '앗지리의 사원', ('ninja', 'Currency', 'vaal')),
    ('essences', '에센스', ('ninja', 'Essences', None)),
    ('idols', '우상', ('ninja', 'Idols', None)),
    ('abyss', '심연', ('ninja', 'Abyss', None)),
    ('tablets', '서판', ('trade', None, None)),
    ('soulcores', '영혼 핵', ('ninja', 'SoulCores', None)),
    ('verisium', '베리시움 합금', ('ninja', 'Verisium', None)),
]
CAT_KO = {k: ko for k, ko, _ in CATEGORIES}
UNIQUE_KINDS = ('UniqueWeapons', 'UniqueArmours', 'UniqueAccessories', 'UniqueFlasks', 'UniqueCharms',
                'UniqueJewels', 'UniqueTablets')
# sort = 'column:dir'. Column headers in the table toggle the direction (user 2026-12-21).
SORTS = [('stock:desc', '거래량 많은 순'), ('stock:asc', '거래량 적은 순'), ('price:desc', '가격 높은 순'),
         ('price:asc', '가격 낮은 순'), ('day:desc', '하루 오른 순'), ('day:asc', '하루 내린 순'),
         ('week:desc', '일주일 오른 순'), ('week:asc', '일주일 내린 순'), ('month:desc', '한 달 오른 순'),
         ('month:asc', '한 달 내린 순'), ('name:asc', '이름 순')]
OLD_SORTS = {'stock': 'stock:desc', 'price_hi': 'price:desc', 'price_lo': 'price:asc', 'up': 'week:desc',
             'down': 'week:asc', 'name': 'name:asc'}
SOURCE_NOTE = ('poe.ninja 공개 시세 (공식 거래소 집계를 1시간마다 정리). 1시간에 한 번만 새로 받아요. '
               'GGG와 무관한 개인 도구예요.')


def _cache_file(league: str, kind: str):
    d = paths.user_dir() / 'market_cache'
    d.mkdir(parents=True, exist_ok=True)
    safe = ''.join(c if c.isalnum() else '_' for c in f'{league}_{kind}')
    return d / f'{safe}.json'


def fetch(league: str, kind: str, unique=False, now=None, force=False, info=None, cached_only=False
          ) -> tuple[dict, float]:
    """(payload, fetched_at). One network call per category per hour; the disk copy is used otherwise.
    force only refetches when the copy is older than 5 minutes (a button must not hammer the site).
    info (a dict) gets 'stale': True when a refresh failed and the old copy is shown instead (review 12-21)."""
    if info is not None:
        info['stale'] = False
    now = now or time.time()
    f = _cache_file(league, kind)
    old = None
    try:
        old = json.loads(f.read_text(encoding='utf-8'))
    except (OSError, ValueError):
        pass
    if old and (cached_only or now - old.get('at', 0) < (300 if force else HOUR)):
        return old.get('data') or {}, old.get('at', 0)
    if cached_only:
        raise prices.MarketError('no saved copy yet')
    q = urllib.parse.urlencode({'league': league, 'type': kind})
    url = (f'{prices.NINJA}/poe2/api/economy/stash/current/item/overview?{q}' if unique else
           f'{prices.NINJA}/poe2/api/economy/exchange/current/overview?{q}')
    try:
        data = prices._get(url, timeout=15)
    except prices.MarketError:
        if old:
            if info is not None:
                info['stale'] = True                              # shown as "갱신 실패, 이전 값", never recorded
            return old.get('data') or {}, old.get('at', 0)       # keep showing the last good copy with its time
        raise
    try:
        f.write_text(json.dumps({'at': now, 'data': data}, ensure_ascii=False), encoding='utf-8')
    except OSError:
        pass
    return data, now


def _ko(en: str) -> str:
    k = datastore.ko_name(en) if en else ''
    return k if k and k != en else ''


def exchange_rows(data: dict, cat: str, part=None) -> list:
    """Rows of one exchange overview. Prices are kept in poe.ninja's primary unit and converted with its rates."""
    items = {i.get('id'): i for i in (data.get('items') or []) if isinstance(i, dict)}
    core = data.get('core') or {}
    unit = core.get('primary') or 'divine'
    rates = dict(core.get('rates') or {})
    rows = []
    for line in data.get('lines') or []:
        it = items.get(line.get('id')) or {}
        name = it.get('name') or line.get('name')
        v = line.get('primaryValue')
        if not name or not isinstance(v, (int, float)) or v <= 0:
            continue
        vaal = it.get('category') == 'Vaal' and cat in ('currency', 'temple')
        if part == 'vaal' and not vaal or part == 'not-vaal' and vaal:
            continue
        sp = line.get('sparkline') or line.get('sparkLine') or {}
        vol = line.get('volumePrimaryValue')
        rows.append({'id': line.get('id') or name, 'en': name, 'ko': _ko(name), 'cat': cat,
                     'value': float(v), 'unit': unit, 'rates': rates, 'image': it.get('image') or '',
                     'week': sp.get('totalChange') if isinstance(sp.get('totalChange'), (int, float)) else None,
                     'spark': [x for x in (sp.get('data') or []) if isinstance(x, (int, float))],
                     'stock': round(vol / v) if isinstance(vol, (int, float)) and v else None,
                     'stock_kind': '하루 거래량'})
    return rows


def unique_rows(data: dict) -> list:
    core = data.get('core') or {}
    unit = core.get('primary') or 'divine'
    rates = dict(core.get('rates') or {})
    rows = []
    for line in data.get('lines') or []:
        v = line.get('primaryValue')
        name = line.get('name')
        if not name or not isinstance(v, (int, float)) or v <= 0:
            continue
        sp = line.get('sparkLine') or line.get('sparkline') or {}
        base = line.get('baseType') or ''
        rows.append({'id': f'u:{line.get("detailsId") or name}', 'en': name, 'ko': _ko(name), 'cat': 'unique',
                     'base': base, 'value': float(v), 'unit': unit, 'rates': rates, 'image': line.get('icon') or '',
                     'week': sp.get('totalChange') if isinstance(sp.get('totalChange'), (int, float)) else None,
                     'spark': [x for x in (sp.get('data') or []) if isinstance(x, (int, float))],
                     'stock': line.get('listingCount'), 'stock_kind': '매물 수',
                     'corrupted': bool(line.get('corrupted')),
                     'implicits': [m.get('text', '') for m in line.get('implicitModifiers') or [] if isinstance(m, dict)],
                     'mods': [m.get('text', '') for m in line.get('explicitModifiers') or [] if isinstance(m, dict)]})
    return rows


def in_units(row) -> tuple:
    """(exalted, divine) for one row, None where the rate is unknown."""
    v, unit, rates = row['value'], row.get('unit'), row.get('rates') or {}
    # poe.ninja rates = how many of X per 1 primary unit
    ex = v if unit == 'exalted' else (v * rates['exalted'] if rates.get('exalted') else None)
    dv = v if unit == 'divine' else (v * rates['divine'] if rates.get('divine') else None)
    return ex, dv


def price_texts(row) -> tuple[str, str]:
    """Exalted column, divine column. The divine column is always a count of divines, 2 decimals, 0.xxx when
    cheaper than one divine (under 0.001 says so - the exalted column has the exact value). User 2026-12-21."""
    ex, dv = in_units(row)
    a = num(ex) if ex is not None else '—'
    return a, dv_text(dv)


def dv_text(dv) -> str:
    if dv is None:
        return '—'
    if dv >= 1000:
        return f'{dv:,.0f}'
    if dv >= 1:
        return f'{dv:,.2f}'
    if dv >= 0.001:
        return f'{dv:.3f}'                       # 0.xxx divine (user's own words)
    return '0.001 미만'


def num(x: float) -> str:
    if x >= 1000:
        return f'{x:,.1f}'
    if x >= 10:
        return f'{x:.1f}'
    if x >= 1:
        return f'{x:.2f}'.rstrip('0').rstrip('.') if x != int(x) else f'{x:.0f}'
    return f'{x:.3f}'.rstrip('0').rstrip('.')


# ---------------------------------------------------------------- our own history (1 day / 1 month)
def _hist_file():
    return paths.user_dir() / 'market_history.json'


def load_history() -> dict:
    try:
        return json.loads(_hist_file().read_text(encoding='utf-8'))
    except (OSError, ValueError):
        return {}


def save_history(h: dict):
    try:
        _hist_file().write_text(json.dumps(h, ensure_ascii=False), encoding='utf-8')
    except OSError:
        pass


KEEP_HOURS = 48          # hourly points: enough for the 1-day trend
KEEP_DAYS = 90           # daily points: the 1-month trend (and a bit more)


def _sig(x: float) -> float:
    """4 significant digits: plenty for a trend line, and the file stays small."""
    return float(f'{x:.4g}')


def record(hist: dict, league: str, rows: list, at: float):
    """One price per item per hour (last 48 kept) and per UTC day (last 90 kept), in divine. Items not seen
    for 90 days are dropped, so the file stays a few MB at most (user 2026-12-21: no growing forever)."""
    lg = hist.setdefault(league, {})
    for r in rows:
        if r.get('stale'):
            continue                      # an old copy shown again after a failed refresh is not a new price
        t = r.get('at') or at
        hour = int(t // HOUR) * HOUR
        day = datetime.fromtimestamp(t, timezone.utc).strftime('%Y-%m-%d')
        _, dv = in_units(r)
        if dv is None:
            continue
        dv = _sig(dv)
        e = lg.setdefault(r['id'], {'h': [], 'd': []})
        if not e['h'] or e['h'][-1][0] != hour:
            e['h'].append([hour, dv])
        else:
            e['h'][-1][1] = dv
        e['h'] = [p for p in e['h'] if hour - p[0] < KEEP_HOURS * HOUR]
        if not e['d'] or e['d'][-1][0] != day:
            e['d'].append([day, dv])
            del e['d'][:-KEEP_DAYS]
        else:
            e['d'][-1][1] = dv
    prune(hist, at)


def prune(hist: dict, at: float):
    """Drop items (and leagues) with no price in the last KEEP_DAYS days."""
    cut = datetime.fromtimestamp(at - KEEP_DAYS * 86400, timezone.utc).strftime('%Y-%m-%d')
    for lg in list(hist):
        items = hist[lg]
        for k in list(items):
            d = items[k].get('d') or []
            if not d or d[-1][0] < cut:
                del items[k]
        if not items:
            del hist[lg]


def storage() -> dict:
    """Bytes on disk: {'history', 'cache', 'icons'} (shown in Settings)."""
    root = paths.user_dir()

    def size(p):
        try:
            if p.is_file():
                return p.stat().st_size
            return sum(f.stat().st_size for f in p.iterdir() if f.is_file()) if p.is_dir() else 0
        except OSError:
            return 0
    return {'history': size(_hist_file()) + size(root / 'market_feed.json.gz'), 'cache': size(root / 'market_cache'),
            'icons': size(root / 'market_icons')}


def clear_storage():
    """시세 기록 지우기: price history, the hourly copies and the icons (all made again when needed)."""
    import shutil
    root = paths.user_dir()
    for f in (_hist_file(), root / 'market_feed.json.gz'):
        try:
            f.unlink()
        except OSError:
            pass
    for d in ('market_cache', 'market_icons'):
        shutil.rmtree(root / d, ignore_errors=True)


def day_change(hist: dict, league: str, row, now=None):
    """(% vs about 24 hours ago, hourly points) from our history; else from poe.ninja's daily points."""
    now = now or time.time()
    e = (hist.get(league) or {}).get(row['id']) or {}
    h = [p for p in e.get('h', []) if now - p[0] <= 26 * HOUR]
    if len(h) >= 2 and now - h[0][0] >= 20 * HOUR and h[0][1]:
        return (h[-1][1] / h[0][1] - 1) * 100, [p[1] for p in h]
    sp = row.get('spark') or []
    if len(sp) >= 2:
        a, b = 1 + sp[-2] / 100, 1 + sp[-1] / 100
        if a > 0:
            return (b / a - 1) * 100, [p[1] for p in h] if len(h) >= 3 else []
    return None, [p[1] for p in h] if len(h) >= 3 else []


def month_change(hist: dict, league: str, row, today=None):
    """(% vs about 30 days ago, daily points) once we have 28+ days of our own history, else (None, points)."""
    e = (hist.get(league) or {}).get(row['id']) or {}
    d = e.get('d', [])
    pts = [p[1] for p in d]
    if len(d) < 2:
        return None, pts
    today = today or datetime.now(timezone.utc).date()
    first = datetime.strptime(d[0][0], '%Y-%m-%d').date()
    if (today - first).days < 28 or not d[0][1]:
        return None, pts
    return (d[-1][1] / d[0][1] - 1) * 100, pts


TREND_FLAT = 5.0       # |7-day change| under this = 거의 그대로 (our threshold, not poe.ninja's)
TREND_TURN = 3.0       # last day moved this much against the week = 꺾임


def trend(change, spark=None) -> dict | None:
    """시세 흐름 (user list 2026-12-29 #6) in words from poe.ninja's 7-day change and daily sparkline points:
    {'dir': 'up'|'down'|'flat', 'turn': bool, 'text', 'style'}; None when there is no change number."""
    if not isinstance(change, (int, float)):
        return None
    sp = [x for x in (spark or []) if isinstance(x, (int, float))]
    last = None
    if len(sp) >= 2 and 1 + sp[-2] / 100 > 0:
        last = ((1 + sp[-1] / 100) / (1 + sp[-2] / 100) - 1) * 100
    if abs(change) < TREND_FLAT:
        d, text, style = 'flat', f'― 거의 그대로 (7일 {change:+.0f}%)', 'dim'
    elif change > 0:
        d, text, style = 'up', f'▲ 오르는 중 (7일 {change:+.0f}%)', 'up'
    else:
        d, text, style = 'down', f'▼ 내리는 중 (7일 {change:+.0f}%)', 'down'
    turn = last is not None and ((d == 'up' and last <= -TREND_TURN) or (d == 'down' and last >= TREND_TURN))
    if turn:
        text += f' · 마지막 하루는 {last:+.0f}% {"내림" if d == "up" else "오름"}'
    elif d == 'flat' and last is not None and abs(last) >= TREND_TURN:
        text += f' · 마지막 하루 {last:+.0f}%'
    return {'dir': d, 'turn': turn, 'last': last, 'text': text, 'style': style}


def week_points(row) -> list:
    """poe.ninja's 7-day sparkline as relative points (1.0 = a week ago)."""
    return [1 + x / 100 for x in row.get('spark') or []]


# ---------------------------------------------------------------- the table view
def search_terms(text: str) -> list:
    """'신성, 엑잘' -> ['신성', '엑잘']: several names at once (comma / | separated)."""
    return [t.strip().casefold() for t in text.replace('|', ',').split(',') if t.strip()]


SLOT_KO = {'Body Armour': '갑옷', 'Helmet': '투구', 'Gloves': '장갑', 'Boots': '장화', 'Jewel': '주얼',
           'Charm': '호신부', 'Flask': '플라스크'}
ALL_SLOTS = '모든 부위'


def slot_of(row: dict) -> str:
    """The item's slot / kind in Korean (투구, 장갑, 활 ...) from its base; '' when it has no base (currency ...)."""
    base = row.get('base') or ''
    if not base:
        return ''
    if base.endswith('Tablet'):
        return '서판'
    from ..craft import moddb
    b = moddb.base(base)
    if b is None:
        return '기타'
    from ..ui.base_picker import KIND_KO
    return SLOT_KO.get(b.type) or KIND_KO.get(b.type) or '기타'


def slots(rows: list) -> list:
    """Slot labels present in these rows, most items first (for the "부위" picker)."""
    from collections import Counter
    c = Counter(slot_of(r) for r in rows)
    c.pop('', None)
    return [k for k, _n in c.most_common()]


def view(rows: list, cat='all', query='', sort='stock:desc', favs=(), picked=(), only_picked=False,
         change=None, slot='') -> list:
    """Rows to show. change(row, 'day'|'month') -> % (from history) for those sorts; rows without a value
    always go last, whatever the direction."""
    favs, picked = set(favs), set(picked)
    terms = search_terms(query)
    out = []
    for r in rows:
        if cat == 'fav' and r['id'] not in favs:
            continue
        if cat not in ('all', 'fav') and r['cat'] != cat:
            continue
        if only_picked and r['id'] not in picked:
            continue
        if slot and slot != ALL_SLOTS and slot_of(r) != slot:
            continue
        if terms and not any(t in r['en'].casefold() or t in (r.get('ko') or '').casefold() for t in terms):
            continue
        out.append(r)
    sort = OLD_SORTS.get(sort, sort)
    col, _, way = sort.partition(':')
    desc = way != 'asc'

    def value(r):
        if col == 'price':
            return in_units(r)[1]
        if col == 'stock':
            return r.get('stock')
        if col == 'week':
            return r.get('week')
        if col in ('day', 'month'):
            return change(r, col) if change else None
        return None

    if col == 'name':
        out.sort(key=lambda r: (r.get('ko') or r['en']).casefold(), reverse=desc)
    else:
        have = [r for r in out if value(r) is not None]
        none = [r for r in out if value(r) is None]
        have.sort(key=value, reverse=desc)
        out = have + none
    out.sort(key=lambda r: r['id'] not in picked)            # picked rows on top, together
    return out


def counts(rows: list, favs=()) -> dict:
    c = {'all': len(rows), 'fav': len(set(favs) & {r['id'] for r in rows})}
    for r in rows:
        c[r['cat']] = c.get(r['cat'], 0) + 1
    return c


def when_text(at: float, now=None) -> str:
    if not at:
        return '아직 안 받았어요'
    now = now or time.time()
    mins = int((now - at) // 60)
    t = datetime.fromtimestamp(at).strftime('%H:%M')
    return f'{t} 기준 ({mins}분 전)' if mins < 120 else f'{t} 기준 ({mins // 60}시간 전)'


def load(league: str, uniques=False, force=False, now=None, cached_only=False) -> dict:
    """{'rows', 'at' (oldest fetch time used), 'failed' [labels], 'cats' {key: {'at', 'stale'}}} for every
    exchange category (and uniques when asked). Each category = at most one request per hour; the same item
    listed under two types is kept once. Every row carries its own category's fetch time and stale flag."""
    rows, seen, failed, ats, cats = [], set(), [], [], {}
    fetched = {}
    for key, ko, how in CATEGORIES:
        if not how or how[0] == 'trade' or (how[0] == 'unique' and not uniques):
            continue
        try:
            if how[0] == 'unique':
                got, at, stale = [], None, False
                for kind in UNIQUE_KINDS:
                    info = {}
                    data, a = fetch(league, kind, unique=True, now=now, force=force, info=info,
                                    cached_only=cached_only)
                    at = a if at is None else min(at, a)
                    stale = stale or info['stale']
                    got += unique_rows(data)
            else:
                if how[1] not in fetched:
                    info = {}
                    data, a = fetch(league, how[1], now=now, force=force, info=info, cached_only=cached_only)
                    fetched[how[1]] = (data, a, info['stale'])
                data, at, stale = fetched[how[1]]
                got = exchange_rows(data, key, how[2])
        except prices.MarketError:
            failed.append(ko)
            cats[key] = {'at': 0, 'stale': True}
            continue
        ats.append(at)
        cats[key] = {'at': at, 'stale': stale}
        for r in got:
            if r['id'] not in seen:
                seen.add(r['id'])
                r['at'], r['stale'] = at, stale
                rows.append(r)
    return {'rows': rows, 'at': min(ats) if ats else 0, 'failed': failed, 'cats': cats}


def cat_status(cats: dict, key: str, now=None) -> str:
    """'11:00 기준 (12분 전)' / '08:00 · 갱신 실패, 이전 값' / '시세 없음' for one category."""
    c = cats.get(key)
    if key in ('all', 'fav') or c is None:
        return ''
    if not c.get('at'):
        return '시세 없음 (못 받았어요)'
    text = when_text(c['at'], now)
    return text + (' · 갱신 실패, 이전 값' if c.get('stale') else '')


def base_search_url(text: str, league: str, korean=True, ilvl: int | None = None, normal=True) -> str | None:
    """Official trade search for a base type typed in Korean or English (일반 베이스 / 서판). None if unknown."""
    import json as _json
    name = text.strip()
    if not name:
        return None
    ko_en = {ko: en for en, ko in datastore.en_to_ko_names().items()}
    en = ko_en.get(name) or name
    known = set(datastore.en_to_ko_names()) | set(datastore.poe2db_bases())
    if en not in known:
        low = en.casefold()
        hits = [e for e in known if low and (low == e.casefold())] or \
               [e for e in ko_en if name and name in e and ko_en[e] in known]
        if not hits:
            return None
        en = ko_en.get(hits[0], hits[0])
    query = {'status': {'option': 'online'}, 'type': en, 'stats': [{'type': 'and', 'filters': []}]}
    filt = {}
    if normal:
        filt['type_filters'] = {'filters': {'rarity': {'option': 'normal'}}}
    if ilvl:
        filt.setdefault('misc_filters', {'filters': {}})['filters']['ilvl'] = {'min': int(ilvl)}
    if filt:
        query['filters'] = filt
    q = _json.dumps({'query': query, 'sort': {'price': 'asc'}}, ensure_ascii=False, separators=(',', ':'))
    return (prices.TRADE_KR if korean else prices.TRADE) + urllib.parse.quote(league) + '?q=' + urllib.parse.quote(q)


def tablet_bases() -> list[dict]:
    """The Precursor Tablet base types (data/tablet_bases.json from tools/tablet_bases.py, poe2db kr): en, ko,
    effect, uses, icon (bundled file as a file: URL)."""
    import json as _json
    f = paths.PACKAGE / 'data' / 'tablet_bases.json'
    try:
        rows = _json.loads(f.read_text(encoding='utf-8'))['tablets']
    except (OSError, ValueError, KeyError):
        return []
    for r in rows:
        icon = paths.PACKAGE / 'data' / r.get('file', '')
        r['image'] = icon.as_uri() if r.get('file') and icon.is_file() else r.get('icon', '')
    return rows


def unique_search_url(name: str, base: str, league: str, korean=True) -> str:
    """Official trade search for one unique by name + base, no mod filters, cheapest first."""
    import json as _json
    q = {'query': {'status': {'option': 'online'}, 'name': name, 'type': base,
                   'stats': [{'type': 'and', 'filters': []}]}, 'sort': {'price': 'asc'}}
    q = _json.dumps(q, ensure_ascii=False, separators=(',', ':'))
    return (prices.TRADE_KR if korean else prices.TRADE) + urllib.parse.quote(league) + '?q=' + urllib.parse.quote(q)


# ---------------------------------------------------------------- shared history from GitHub
FEED_URL = 'https://raw.githubusercontent.com/2HB-2HB/poe2-coach/price-data/history.json.gz'


def merge(into: dict, other: dict):
    """Add other's points to into (same hour / same day: into wins). Used for the GitHub feed."""
    for lg, items in (other or {}).items():
        mine = into.setdefault(lg, {})
        for k, e in items.items():
            m = mine.setdefault(k, {'h': [], 'd': []})
            h = {p[0]: p for p in e.get('h') or []}
            h.update({p[0]: p for p in m.get('h') or []})
            d = {p[0]: p for p in e.get('d') or []}
            d.update({p[0]: p for p in m.get('d') or []})
            m['h'] = [h[t] for t in sorted(h)][-KEEP_HOURS:]
            m['d'] = [d[t] for t in sorted(d)][-KEEP_DAYS:]


def feed_history(now=None) -> dict | None:
    """The history the hourly GitHub job collects (also while this PC is off). Downloaded at most once per hour
    and kept on disk; None when it can't be had (then only this PC's own history is used)."""
    import gzip
    import urllib.request
    now = now or time.time()
    f = paths.user_dir() / 'market_feed.json.gz'
    try:
        if f.exists() and now - f.stat().st_mtime < HOUR:
            return json.loads(gzip.decompress(f.read_bytes()))
    except (OSError, ValueError):
        pass
    try:
        req = urllib.request.Request(FEED_URL, headers={'User-Agent': 'POE2-Coach (personal tool)'})
        with urllib.request.urlopen(req, timeout=15) as r:
            raw = r.read(30_000_000)
        data = json.loads(gzip.decompress(raw))
        f.write_bytes(raw)
        return data
    except Exception:                                   # noqa: BLE001 - optional extra
        try:
            return json.loads(gzip.decompress(f.read_bytes()))
        except (OSError, ValueError):
            return None


_tips = None


def tip(en: str) -> dict:
    """Korean game text for the hover card: {'ko', 'kind', 'effect': [...], 'use'} ({} when unknown)."""
    global _tips
    if _tips is None:
        try:
            _tips = datastore.load('market_tips.json').get('items') or {}
        except (OSError, ValueError):
            _tips = {}
    return _tips.get(en) or {}


_STAT_ID = re.compile(r'^[a-z][a-z0-9 _+%/-]*\[[-\d., ]+\]$')


def _no_stat_ids(lines) -> list:
    """poe2db's Korean text leaves some internal stat ids untranslated ('wall maximum length +% [65]'): those are
    no game text in any language, so the card drops them (price tab scan 2026-12-28)."""
    out = []
    for ln in lines:
        ln = re.sub(r'\[[^\]|]*\|([^\]]*)\]', r'\1', str(ln))                     # [Crush|타쇄] -> 타쇄
        ln = re.sub(r',\s*[a-z][a-z0-9 _+%/-]*\[[-\d., ]+\]', '', ln)                 # ', local maximum mods allowed + [1]'
        keep = '\n'.join(x for x in ln.split('\n') if not _STAT_ID.match(x.strip()))
        if keep.strip():
            out.append(keep)
    return out


def card(row: dict) -> dict:
    """What the hover card shows for one row (pure, testable)."""
    from ..craft import moddb
    t = tip(row['en'])
    a, b = price_texts(row)
    st = row.get('stock')
    lines = {'name': row.get('ko') or t.get('ko') or row['en'], 'en': row['en'],
             'kind': t.get('kind') or CAT_KO.get(row['cat'], ''), 'ex': a, 'dv': b,
             'stock': (f'{row.get("stock_kind", "거래량")} {st:,}' if isinstance(st, int) else ''),
             'effect': _no_stat_ids(t.get('effect') or []), 'use': t.get('use') or '', 'image': row.get('image', ''),
             'trend': trend(row.get('week'), row.get('spark'))}
    if row['cat'] == 'unique':
        base = row.get('base') or ''
        lines['kind'] = (datastore.ko_name(base) if base else '') or '고유 아이템'
        lines['effect'] = [moddb.ko_line(x) for x in row.get('implicits') or []] + \
                          [moddb.ko_line(x) for x in row.get('mods') or []]
        lines['use'] = ''
        lines['note'] = '옵션 수치는 범위예요. 실제 아이템은 굴림·타락·소켓에 따라 값이 달라요.'
    else:
        lines['note'] = '게임 공통 정보예요. 실제 아이템의 개별 옵션과 다를 수 있어요.'
    return lines
