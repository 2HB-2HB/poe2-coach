"""Prices: public aggregate data, official trade-site search links, and prices the player checked.

* Currency / unique prices: poe.ninja public economy API (only when the user presses a button,
  cached for 10 minutes). Endpoints follow poe.ninja's PoE2 economy pages and are marked
  unverified until checked at home.
* Rare items have no reliable automatic price. The app builds an official trade search link
  with the item's base and main mods (values slightly lowered) so the player can look at real
  listings, then type the asking prices back in; we show median / range / sample count.
* exile.kr (Korean community site, no public API) is opened in the browser only.
"""
from __future__ import annotations

import dataclasses
import json
import re
import statistics
import time
import urllib.parse
import urllib.request
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path
from datetime import datetime

from ..craft import moddb
from ..items.model import Item

NINJA = 'https://poe.ninja'
TRADE = 'https://www.pathofexile.com/trade2/search/poe2/'
TRADE_KR = 'https://poe.kakaogames.com/trade2/search/poe2/'
EXILE_KR = {
    '시세(아이템)': 'https://exile.kr/poe2/economy/items',
    '환율': 'https://exile.kr/poe2/economy/rates',
    '시세 흐름': 'https://exile.kr/poe2/economy/trends',
    'PoB 아틀라스': 'https://exile.kr/poe2/builds/pob-atlas',
}
UNIQUE_TYPES = {
    'Tablet': 'UniqueTablets', 'Tablets': 'UniqueTablets', 'Precursor Tablet': 'UniqueTablets',
    'Bows': 'UniqueWeapons', 'Crossbows': 'UniqueWeapons', 'Wands': 'UniqueWeapons', 'Staves': 'UniqueWeapons',
    'Quarterstaves': 'UniqueWeapons', 'Sceptres': 'UniqueWeapons', 'One Hand Maces': 'UniqueWeapons',
    'Two Hand Maces': 'UniqueWeapons', 'Spears': 'UniqueWeapons', 'Flails': 'UniqueWeapons', 'Daggers': 'UniqueWeapons',
    'Body Armours': 'UniqueArmours', 'Helmets': 'UniqueArmours', 'Gloves': 'UniqueArmours', 'Boots': 'UniqueArmours',
    'Shields': 'UniqueArmours', 'Bucklers': 'UniqueArmours', 'Foci': 'UniqueArmours',
    'Amulets': 'UniqueAccessories', 'Rings': 'UniqueAccessories', 'Belts': 'UniqueAccessories',
    'Quivers': 'UniqueAccessories', 'Life Flasks': 'UniqueFlasks', 'Mana Flasks': 'UniqueFlasks',
    'Charms': 'UniqueCharms', 'Jewels': 'UniqueJewels',
}
_cache = {}


class MarketError(RuntimeError):
    pass


_refreshing = set()


def _refresh_later(url, timeout):
    """Fetch a stale list again in the background (network only, nothing read from the screen)."""
    import threading
    if url in _refreshing:
        return
    _refreshing.add(url)

    def go():
        try:
            _fetch(url, timeout)
        except Exception:                              # noqa: BLE001 - the old list stays
            pass
        finally:
            _refreshing.discard(url)
    threading.Thread(target=go, name='price-refresh', daemon=True).start()


def _get(url, timeout=12, stale_ok=False):
    return _get_at(url, timeout, stale_ok)[0]


def _get_at(url, timeout=12, stale_ok=False):
    """(payload, fetched at) taken together from ONE cache entry, so a background refresh finishing meanwhile can't
    put a new time on old numbers (review ffe1d51). stale_ok: a list older than 10 min is still answered at once
    (F6 must not wait up to 14 downloads) and fetched again in the background for the next press; up to 2 hours."""
    now = time.time()
    hit = _cache.get(url)
    if hit and now - hit[0] < 600:
        return hit[1], hit[0]
    if stale_ok and hit and now - hit[0] < 7200:
        _refresh_later(url, timeout)
        return hit[1], hit[0]
    data = _fetch(url, timeout)
    return data, now


def _fetch(url, timeout=12):
    now = time.time()
    req = urllib.request.Request(url, headers={'User-Agent': 'POE2-Coach/1.0 (personal tool)',
                                               'Accept': 'application/json'})
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            data = json.loads(r.read(6_000_000))
    except Exception as exc:          # network, HTTP, JSON
        raise MarketError(f'시세 서버에 연결하지 못했어요: {exc}') from exc
    _cache[url] = (now, data)
    return data


def _lines(payload):
    if isinstance(payload, dict):
        for key in ('lines', 'items', 'currencyDetails'):
            if isinstance(payload.get(key), list):
                return payload[key]
    return []


EXCHANGE_TYPES = ('Currency', 'Fragments', 'Ritual', 'Essences', 'Abyss', 'Breach', 'Delirium', 'Expedition',
                  'Runes', 'SoulCores', 'Idols', 'UncutGems', 'LineageSupportGems', 'Verisium', 'Forgemarks')
UNIT_KO = {'divine': '디바인', 'exalted': '엑잘', 'chaos': '카오스'}


_RESOLVED = {}          # chosen league -> the poe.ninja league its prices were really asked for (this run)


def known_league(league: str) -> str:
    """ninja_league's last answer for this setting, without any network call (craft costs read saved prices)."""
    return _RESOLVED.get(league, league)


def ninja_league(league: str) -> str:
    """The league to ask poe.ninja for: the chosen one if poe.ninja indexes it, else the current trade league
    (the default 'Standard' is not indexed, so prices came back empty)."""
    try:
        data = _get(f'{NINJA}/poe2/api/data/index-state')
        leagues = [x for x in data.get('economyLeagues') or [] if isinstance(x, dict)]
    except MarketError:
        return league
    for x in leagues:
        if league and league.lower() in (str(x.get('name', '')).lower(), str(x.get('url', '')).lower()) and x.get('indexed'):
            _RESOLVED[league] = x['name']
            return x['name']
    for x in leagues:
        if x.get('indexed') and not x.get('hardcore'):
            _RESOLVED[league] = x['name']
            return x['name']
    return league


def league_list() -> list:
    """Trade leagues poe.ninja has prices for, current season first (softcore before hardcore)."""
    data = _get(f'{NINJA}/poe2/api/data/index-state')
    rows = [x for x in data.get('economyLeagues') or [] if isinstance(x, dict) and x.get('name')]
    rows.sort(key=lambda x: (not x.get('indexed'), bool(x.get('hardcore'))))
    return [x['name'] for x in rows]


def current_league() -> str | None:
    """The season league (first indexed softcore one), or None when poe.ninja can't be reached."""
    try:
        data = _get(f'{NINJA}/poe2/api/data/index-state')
    except MarketError:
        return None
    for x in data.get('economyLeagues') or []:
        if isinstance(x, dict) and x.get('indexed') and not x.get('hardcore') and x.get('name'):
            return x['name']
    return None


def exchange(league: str, kind: str = 'Currency', stale_ok=False) -> dict:
    """{'Regal Orb': value, ...} in the primary unit (poe.ninja 2025+ format: lines carry ids, items carry names),
    plus '_unit' (e.g. 'divine') and '_rates' ({'exalted': 195.5, ...} = how many of each per 1 primary)."""
    q = urllib.parse.urlencode({'league': league, 'type': kind})
    url = f'{NINJA}/poe2/api/economy/exchange/current/overview?{q}'
    if stale_ok:
        data, fetched = _get_at(url, stale_ok=True)
    else:
        data = _get(url)
        hit = _cache.get(url)
        fetched = hit[0] if hit and hit[1] is data else time.time()
    names = {i.get('id'): i.get('name') for i in (data.get('items') or []) if isinstance(i, dict)}
    core = data.get('core') or {}
    for i in core.get('items') or []:
        names.setdefault(i.get('id'), i.get('name'))
    out = {}
    spark = {}
    for row in data.get('lines') or []:
        name = names.get(row.get('id')) or row.get('currencyTypeName') or row.get('name')
        value = row.get('primaryValue') or row.get('chaosEquivalent') or row.get('chaosValue')
        if isinstance(name, str) and isinstance(value, (int, float)):
            out[name] = float(value)
            sp = row.get('sparkline') or row.get('sparkLine') or {}
            if isinstance(sp, dict):
                spark[name] = (sp.get('totalChange'), [x for x in (sp.get('data') or []) if isinstance(x, (int, float))])
    out['_spark'] = spark                      # 7-day change % and daily points, for the F7 window
    out['_unit'] = core.get('primary') or 'chaos'
    out['_rates'] = dict(core.get('rates') or {})
    out['_at'] = fetched                            # when THESE numbers were fetched (an old list may be answered)
    return out


def currency_rates(league: str) -> dict:
    """{'Divine Orb': chaos value, ...} for the Currency tab and the build designer."""
    table = exchange(ninja_league(league), 'Currency')
    to_chaos = 1.0 if table['_unit'] == 'chaos' else table['_rates'].get('chaos')
    if not to_chaos:
        raise MarketError('환율 데이터를 읽지 못했어요. (poe.ninja 형식이 바뀌었을 수 있어요)')
    # kept in chaos for the older screens (Divine Orb = chaos per divine)
    out = {k: v * to_chaos for k, v in table.items() if not k.startswith('_')}
    if not out:
        raise MarketError('환율 데이터를 읽지 못했어요. (poe.ninja 형식이 바뀌었을 수 있어요)')
    return out


def find_exchange_price(league: str, names) -> dict | None:
    """Look the item up in every poe.ninja exchange tab (cached 10 min each). None when nowhere."""
    lg = ninja_league(league)
    names = [n for n in names if n]
    for kind in EXCHANGE_TYPES:
        try:
            table = exchange(lg, kind)
        except MarketError:
            continue
        for n in names:
            if n in table:
                change, spark = (table.get('_spark') or {}).get(n, (None, []))
                return {'value': table[n], 'unit': table['_unit'], 'rates': table['_rates'], 'league': lg,
                        'kind': kind, 'change': change, 'spark': spark}
    return None


def _num(x: float) -> str:
    return f'{x:,.0f}' if abs(x) >= 1000 else f'{x:.3g}'


def to_small(value, unit: str, rates: dict):
    """(value, 'exalted'|'chaos') for a divine amount under 1 when the rates are known, else None."""
    if unit != 'divine' or value is None or value >= 1 or not rates:
        return None
    # always exalted: in POE2 a chaos orb is worth MORE than an exalted (~12 ex), so chaos would give a smaller,
    # harder number (review 2026-12-24)
    ex = rates.get('exalted')
    return (value * ex, 'exalted') if ex else None


def say_price(value: float, unit: str, rates: dict) -> str:
    """'1.2 디바인 (≈ 380 엑잘)'; under 1 divine the price is said in exalted ('11.8 엑잘'), user 2026-12-24."""
    small = to_small(value, unit, rates)
    if small:
        return f'{_num(small[0])} 엑잘' if small[0] >= 0.1 else '0.1 엑잘 미만'
    main = f'{_num(value)} {UNIT_KO.get(unit, unit)}'
    ex = rates.get('exalted') if unit != 'exalted' else None
    if ex and value * ex >= 0.1:
        return main + f' (≈ {_num(value * ex)} 엑잘)'
    return main


def say_short(value: float, unit: str, rates: dict) -> str:
    """Short form for a small tag: '9.7 ex', '1 div (412 ex)', '0.3 c'."""
    ex = rates.get('exalted') if unit != 'exalted' else 1.0
    if unit == 'divine':
        if value >= 1:
            return f'{_num(value)} div' + (f' ({_num(value * ex)} ex)' if ex else '')
        if ex:
            v = value * ex
            return f'{_num(v)} ex' if v >= 0.1 else '0.1 ex 미만'
    return f'{_num(value)} {UNIT_KO.get(unit, unit)}'


def unique_price(league: str, item: Item):
    kind = UNIQUE_TYPES.get(item.item_class)
    if not kind:
        raise MarketError('이 종류의 고유 아이템은 공개 시세를 찾지 않아요.')
    lg = ninja_league(league)
    q = urllib.parse.urlencode({'league': lg, 'type': kind})
    data = _get(f'{NINJA}/poe2/api/economy/stash/current/item/overview?{q}')
    core = data.get('core') or {}
    unit, rates = core.get('primary') or 'chaos', dict(core.get('rates') or {})
    to_chaos = 1.0 if unit == 'chaos' else rates.get('chaos')
    for row in _lines(data):
        if row.get('name') == item.name:
            v = row.get('primaryValue') or row.get('chaosValue')
            if not isinstance(v, (int, float)):
                break
            return {'name': item.name, 'value': v * to_chaos if to_chaos else None, 'primary': v, 'unit': unit,
                    'rates': rates,
                    'text': say_price(v, unit, rates),
                    'listings': row.get('listingCount') or row.get('count'), 'source': f'poe.ninja · {lg}', 'league': lg,
                    'change': (row.get('sparkLine') or row.get('sparkline') or {}).get('totalChange'),
                    'spark': [x for x in ((row.get('sparkLine') or row.get('sparkline') or {}).get('data') or [])
                              if isinstance(x, (int, float))],
                    'mods': [m.get('text', '') for m in (row.get('explicitModifiers') or []) if isinstance(m, dict)],
                    'checked': datetime.now().strftime('%H:%M')}
    raise MarketError('공개 시세에 이 고유 아이템이 없어요.')


STACK = re.compile(r'(?:Stack Size|중첩 개수)\s*:\s*([\d,.]+)')


def stack_size(item: Item) -> int:
    """How many are in the copied stack ('Stack Size: 12/20'); 1 when the text has no stack line."""
    m = STACK.search(item.raw or '')
    if not m:
        return 1
    try:
        return max(1, int(re.sub(r'[,.]', '', m.group(1))))
    except ValueError:
        return 1


def loot_price(league: str, item: Item):
    """Price of a picked-up item from poe.ninja, for the in-game card and the loot log.
    Returns {'value', 'unit', 'source', 'note'}; value None when there is no public price (rares: trade site)."""
    if item.rarity == 'Unique':
        r = unique_price(league, item)
        return {'value': r['primary'], 'unit': r['unit'], 'source': r['source'], 'text': r['text'],
                'rates': r.get('rates') or {},
                'league': r.get('league'), 'listings': r.get('listings'), 'change': r.get('change'),
                'spark': r.get('spark') or [], 'mods': r.get('mods') or [],
                'note': f'매물 {r.get("listings") or "?"}개'}
    stackable = (item.item_class or '').lower().startswith(('stackable', 'currency'))
    if item.rarity == 'Currency' or stackable:
        hit = find_exchange_price(league, (item.name, item.base))
        if not hit:
            raise MarketError('poe.ninja 공개 시세에 없는 물건이에요.')
        stack = stack_size(item)
        one, unit = hit['value'], hit['unit']
        note = f'1개 {say_price(one, unit, hit["rates"])}'
        if stack > 1:
            note = f'{stack}개 = {say_price(one * stack, unit, hit["rates"])} · ' + note
        return {'value': one * stack, 'unit': unit, 'source': f'poe.ninja · {hit["league"]}', 'note': note,
                'league': hit['league'], 'one': one, 'stack': stack, 'change': hit.get('change'),
                'rates': hit.get('rates') or {},
                'spark': hit.get('spark') or [],
                'text': say_price(one * stack, unit, hit['rates'])}
    return {'value': None, 'unit': '', 'source': '', 'note': '희귀·마법 장비는 공개 시세가 없어요 (앱의 거래소 버튼으로 비슷한 매물 확인)'}


# ------------------------------------------------------------------ trade links

@lru_cache(maxsize=1)
def trade_stats() -> dict:
    """Trade site stat ids by wording (data/trade_stats.json from PoB2's TradeSiteStats.lua, tools/trade_stats.py),
    plus a second index with plural words cut ('modifiers' -> 'modifier'), for items outside our craft mod data."""
    try:
        d = json.loads((Path(__file__).resolve().parents[1] / 'data' / 'trade_stats.json').read_text(encoding='utf-8'))
    except (OSError, ValueError):
        d = {}
    for kind in ('explicit', 'implicit', 'pseudo'):
        table = d.setdefault(kind, {})
        d['_' + kind] = {_singular(k): v for k, v in table.items()}
    return d


def _singular(key: str) -> str:
    return ' '.join(w[:-1] if len(w) > 3 and w.endswith('s') and not w.endswith('ss') else w for w in key.split())


def trade_stat_id(line: str, kind='explicit'):
    """Trade id for one mod line by its wording, or None."""
    from ..textutil import template
    d = trade_stats()
    key = template(line).casefold()
    hit = d.get(kind, {}).get(key) or d.get('_' + kind, {}).get(_singular(key))
    if not hit and re.search(r'(?<![\d.])1 additional', line):   # "1 additional Shrines" = "an additional Shrine"
        key = key.replace('# additional', 'an additional')
        hit = d.get(kind, {}).get(key) or d.get('_' + kind, {}).get(_singular(key))
    return hit


def min_value(value, keep, nums):
    """Search minimum for a mod value. Small whole numbers (skill levels, charges: +2) step by 1, so a % of them
    makes no sense (+2 at 80% = 1.6 still left +1 out, review f8aeea1): loose (< 90%) allows one less, otherwise
    the same number. Other values: value x keep."""
    if value <= 5 and all(float(n).is_integer() for n in nums):
        return max(1, int(value) - 1) if keep < 0.9 and value > 1 else int(value)
    return round(value * keep, 1)


USES = re.compile(r'(\d+)\s+uses?\s+remaining', re.I)


def generic_filters(item: Item, keep=0.9, limit=6):
    """Trade filters for items our craft mod data doesn't know (Precursor Tablets, …): wording -> trade id."""
    filters = []
    for m in item.mods:
        if m.kind not in ('explicit', 'fractured', 'desecrated', 'implicit'):
            continue
        u = USES.search(m.text)
        if u:
            filters.append({'id': 'pseudo.pseudo_number_of_uses_remaining', 'disabled': False,
                            'value': {'min': int(u.group(1))}})
            continue
        sid = trade_stat_id(m.text, 'implicit' if m.kind == 'implicit' else 'explicit')
        if not sid:
            continue
        f = {'id': sid, 'disabled': False}
        nums = [float(x) for x in re.findall(r'-?\d+(?:\.\d+)?', m.text)]
        if nums:
            value = sum(nums) / len(nums) if len(nums) == 2 else nums[0]
            f['value'] = {'min': min_value(value, keep, nums)}
        filters.append(f)
        if len(filters) >= limit:
            break
    return filters


def generic_unmapped(item: Item) -> list:
    """Explicit lines of a base our mod data doesn't know (tablets, ...) that have no trade id. A search built
    without them (e.g. only 'uses remaining') is not a comparable listing (review 2026-12-21)."""
    if not item.base or moddb.base(item.base):
        return []
    out = []
    for m in item.mods:
        if m.kind not in ('explicit', 'fractured', 'desecrated') or USES.search(m.text):
            continue
        if not trade_stat_id(m.text, 'explicit'):
            out.append(m.text)
    return out


# search profiles for "similar listings" (F7 / price tab): how close the numbers must be
PROFILES = {'loose': (0.8, '느슨하게 (수치 80% 이상)'), 'normal': (0.9, '보통 (수치 90% 이상)'),
            'strict': (1.0, '엄격하게 (수치 같거나 이상)')}


def filter_rows(item: Item, keep=0.9, limit=8) -> list:
    """[(mod text, trade filter)] for the mods a search can use, in item order (the price tab lists them with a
    check box each: "옵션 눌러 거르기")."""
    out = []
    if not item.base:
        return out
    if not moddb.base(item.base):
        mods = [m for m in item.mods if m.kind in ('explicit', 'fractured', 'desecrated', 'implicit')]
        for m in mods:
            f = generic_filters(dataclasses.replace(item, mods=[m]), keep, 1)
            if f:
                out.append((m.text, f[0]))
            if len(out) >= limit:
                break
        return out
    for m in item.mods:
        if m.kind not in ('explicit', 'implicit', 'fractured', 'desecrated'):
            continue
        mdef, _ = moddb.match_line(item.base, m.text, m.affix, m.affix_name)
        if not mdef or not mdef.hashes:
            continue
        nums = [float(x) for x in re.findall(r'-?\d+(?:\.\d+)?', m.text)]
        f = {'id': ('implicit' if m.kind == 'implicit' else 'explicit') + '.stat_' + mdef.hashes[0], 'disabled': False}
        if nums:
            value = sum(nums) / len(nums) if len(nums) == 2 else nums[0]
            f['value'] = {'min': min_value(value, keep, nums)}
        out.append((m.text, f))
        if len(out) >= limit:
            break
    return out


def stat_filters(item: Item, keep=0.9, limit=6):
    """Official trade filters for the item's explicit mods (mods we can map to a trade id)."""
    filters = []
    if item.base and not moddb.base(item.base):
        return generic_filters(item, keep, limit)
    if not item.base:
        return filters
    for m in item.mods:
        if m.kind not in ('explicit', 'implicit', 'fractured', 'desecrated'):
            continue
        mdef, _ = moddb.match_line(item.base, m.text, m.affix, m.affix_name)
        if not mdef or not mdef.hashes:
            continue
        nums = [float(x) for x in re.findall(r'-?\d+(?:\.\d+)?', m.text)]
        f = {'id': ('implicit' if m.kind == 'implicit' else 'explicit') + '.stat_' + mdef.hashes[0], 'disabled': False}
        if nums:
            value = sum(nums) / len(nums) if len(nums) == 2 else nums[0]
            f['value'] = {'min': min_value(value, keep, nums)}
        filters.append(f)
        if len(filters) >= limit:
            break
    return filters


def _local(name, korean):
    """The Korean trade site (Kakao) matches item names in Korean: an English "type" there gives "검색 상태를 불러오는
    데 실패했습니다" in the browser and HTTP 400 from the API (home 1.7.3). Stat ids are the same on both sites."""
    if not korean or not name:
        return name
    from .. import datastore
    try:
        return datastore.ko_name(name) or name
    except Exception:                                   # noqa: BLE001
        return name


def trade_query(item: Item, keep=0.9, filters=None, korean=False):
    """filters = a chosen list (price tab check boxes); None = the default first mods. korean = for the Kakao site."""
    if filters is None:
        filters = stat_filters(item, keep)
    query = {'status': {'option': 'online'}, 'stats': [{'type': 'and', 'filters': filters}]}
    if item.rarity == 'Unique' and item.name:
        query['name'] = _local(item.name, korean)
        query['type'] = _local(item.base, korean)
    elif item.base:
        query['type'] = _local(item.base, korean)
    if item.item_level and item.rarity != 'Unique' and item.base and moddb.base(item.base):
        query['filters'] = {'misc_filters': {'filters': {'ilvl': {'min': max(1, item.item_level - 5)}}}}
    return {'query': query, 'sort': {'price': 'asc'}}


def target_query(base_name: str, targets, ilvl=None, korean=False):
    """Finished items with the wanted mods (any tier unless a minimum tier was chosen): for "buy instead"."""
    return target_search(base_name, targets, korean)[0]


def target_search(base_name: str, targets, korean=False):
    """(query, missing) for "buy instead": only the 꼭 (must) targets are required (AND); 선택 (optional) ones are
    left out so a finished item with just the must lines counts (review 37b1cfe). missing = labels of must targets
    the trade search can't express (desecrated / no stat id): the player has to check those lines by eye."""
    filters, missing = [], []
    for t in targets:
        if getattr(t, 'optional', False):
            continue
        label = getattr(t, 'label', '') or t.group
        if t.group.startswith('훼손:'):
            missing.append(label)
            continue
        tiers = moddb.tiers(base_name).get((t.group, t.side)) or []
        if not tiers:
            missing.append(label)
            continue
        pick = tiers[min(len(tiers), t.min_tier) - 1] if t.min_tier else tiers[-1]
        if not pick.hashes:
            missing.append(label)
            continue
        f = {'id': 'explicit.stat_' + pick.hashes[0], 'disabled': False}
        lows = [float(a) for a in re.findall(r'\((-?[\d.]+)-', pick.lines[0])] if pick.lines else []
        if lows and t.min_tier:
            f['value'] = {'min': lows[0]}
        filters.append(f)
    query = {'status': {'option': 'online'}, 'type': _local(base_name, korean),
             'stats': [{'type': 'and', 'filters': filters}]}
    return {'query': query, 'sort': {'price': 'asc'}}, missing


def target_url(base_name: str, targets, league: str, korean=False):
    return target_link(base_name, targets, league, korean)[0]


def target_link(base_name: str, targets, league: str, korean=False):
    """(url, missing must labels) of the "buy instead" search."""
    base = TRADE_KR if korean else TRADE
    query, missing = target_search(base_name, targets, korean)
    q = json.dumps(query, ensure_ascii=False, separators=(',', ':'))
    return base + urllib.parse.quote(league) + '?q=' + urllib.parse.quote(q), missing


def trade_url(item: Item, league: str, korean=False, keep=0.9, filters=None):
    base = TRADE_KR if korean else TRADE
    q = json.dumps(trade_query(item, keep, filters, korean=korean), ensure_ascii=False, separators=(',', ':'))
    return base + urllib.parse.quote(league) + '?q=' + urllib.parse.quote(q)


# ------------------------------------------------------------------ prices the player checked

UNITS = {'ex': 'ex', '엑잘': 'ex', '엑': 'ex', 'exalt': 'ex', 'exalted': 'ex',
         'div': 'div', '디바인': 'div', '디브': 'div', '신성': 'div', 'divine': 'div',
         'c': 'chaos', 'chaos': 'chaos', '카오스': 'chaos'}


@dataclass
class QuoteStats:
    count: int
    median_ex: float
    low_ex: float
    high_ex: float
    skipped: int


def parse_quotes(text: str, div_in_ex: float | None = None, chaos_in_ex: float | None = None) -> QuoteStats:
    """One asking price per line, e.g. '12 ex', '1.5 div', '30 카오스'. Converted to exalted."""
    values, skipped = [], 0
    for line in (text or '').splitlines():
        line = line.strip()
        if not line:
            continue
        m = re.search(r'(\d+(?:\.\d+)?)\s*([A-Za-z가-힣]+)?', line)
        if not m:
            skipped += 1
            continue
        amount = float(m.group(1))
        unit = UNITS.get((m.group(2) or 'ex').casefold(), None)
        if unit == 'ex':
            values.append(amount)
        elif unit == 'div' and div_in_ex:
            values.append(amount * div_in_ex)
        elif unit == 'chaos' and chaos_in_ex:
            values.append(amount * chaos_in_ex)
        else:
            skipped += 1
    if not values:
        raise ValueError('읽을 수 있는 가격이 없어요. 예: "12 ex", "1.5 div" (디바인 환율이 필요해요)')
    values.sort()
    return QuoteStats(len(values), statistics.median(values), values[0], values[-1], skipped)
