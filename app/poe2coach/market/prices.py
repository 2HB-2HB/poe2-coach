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

import json
import re
import statistics
import time
import urllib.parse
import urllib.request
from dataclasses import dataclass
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


def _get(url, timeout=12):
    now = time.time()
    hit = _cache.get(url)
    if hit and now - hit[0] < 600:
        return hit[1]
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


def currency_rates(league: str) -> dict:
    """{'Divine Orb': chaos_value, ...} from poe.ninja (exalted/chaos based, whatever the API reports)."""
    q = urllib.parse.urlencode({'league': league, 'type': 'Currency'})
    data = _get(f'{NINJA}/poe2/api/economy/exchange/current/overview?{q}')
    out = {}
    for row in _lines(data):
        name = row.get('currencyTypeName') or row.get('name') or row.get('id')
        value = row.get('chaosEquivalent') or row.get('chaosValue') or row.get('primaryValue')
        if isinstance(name, str) and isinstance(value, (int, float)):
            out[name] = float(value)
    if not out:
        raise MarketError('환율 데이터를 읽지 못했어요. (poe.ninja 형식이 바뀌었을 수 있어요)')
    return out


def unique_price(league: str, item: Item):
    kind = UNIQUE_TYPES.get(item.item_class)
    if not kind:
        raise MarketError('이 종류의 고유 아이템은 공개 시세를 찾지 않아요.')
    q = urllib.parse.urlencode({'league': league, 'type': kind})
    data = _get(f'{NINJA}/poe2/api/economy/stash/current/item/overview?{q}')
    for row in _lines(data):
        if row.get('name') == item.name:
            return {'name': item.name, 'value': row.get('chaosValue') or row.get('primaryValue'),
                    'listings': row.get('listingCount') or row.get('count'), 'source': 'poe.ninja',
                    'checked': datetime.now().strftime('%H:%M')}
    raise MarketError('공개 시세에 이 고유 아이템이 없어요.')


def loot_price(league: str, item: Item):
    """Price of a picked-up item from poe.ninja, for the in-game card and the loot log.
    Returns {'value', 'unit', 'source', 'note'}; value None when there is no public price (rares: trade site)."""
    if item.rarity == 'Unique':
        r = unique_price(league, item)
        return {'value': r['value'], 'unit': 'ninja', 'source': 'poe.ninja 고유', 'note': f'매물 {r.get("listings") or "?"}개'}
    if item.rarity == 'Currency' or (item.item_class or '').lower().startswith(('stackable', 'currency')):
        rates = currency_rates(league)
        for key in (item.name, item.base):
            if key and key in rates:
                stack = getattr(item, 'stack', None) or 1
                return {'value': rates[key] * stack, 'unit': 'ninja', 'source': 'poe.ninja 화폐',
                        'note': f'{stack}개' if stack > 1 else ''}
        raise MarketError('공개 시세에 없는 화폐예요.')
    return {'value': None, 'unit': '', 'source': '', 'note': '희귀·마법 장비는 공개 시세가 없어요 (앱의 거래소 버튼으로 비슷한 매물 확인)'}


# ------------------------------------------------------------------ trade links

def stat_filters(item: Item, keep=0.9, limit=6):
    """Official trade filters for the item's explicit mods (mods we can map to a trade id)."""
    filters = []
    if not item.base or not moddb.base(item.base):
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
            f['value'] = {'min': round(value * keep, 1)}
        filters.append(f)
        if len(filters) >= limit:
            break
    return filters


def trade_query(item: Item, keep=0.9):
    query = {'status': {'option': 'online'}, 'stats': [{'type': 'and', 'filters': stat_filters(item, keep)}]}
    if item.rarity == 'Unique' and item.name:
        query['name'] = item.name
        query['type'] = item.base
    elif item.base:
        query['type'] = item.base
    if item.item_level and item.rarity != 'Unique':
        query['filters'] = {'misc_filters': {'filters': {'ilvl': {'min': max(1, item.item_level - 5)}}}}
    return {'query': query, 'sort': {'price': 'asc'}}


def target_query(base_name: str, targets, ilvl=None):
    """Finished items with the wanted mods (any tier unless a minimum tier was chosen): for "buy instead"."""
    filters = []
    for t in targets:
        if t.group.startswith('훼손:'):
            continue
        tiers = moddb.tiers(base_name).get((t.group, t.side)) or []
        if not tiers:
            continue
        pick = tiers[min(len(tiers), t.min_tier) - 1] if t.min_tier else tiers[-1]
        if not pick.hashes:
            continue
        f = {'id': 'explicit.stat_' + pick.hashes[0], 'disabled': False}
        lows = [float(a) for a in re.findall(r'\((-?[\d.]+)-', pick.lines[0])] if pick.lines else []
        if lows and t.min_tier:
            f['value'] = {'min': lows[0]}
        filters.append(f)
    query = {'status': {'option': 'online'}, 'type': base_name,
             'stats': [{'type': 'and', 'filters': filters}]}
    return {'query': query, 'sort': {'price': 'asc'}}


def target_url(base_name: str, targets, league: str, korean=False):
    base = TRADE_KR if korean else TRADE
    q = json.dumps(target_query(base_name, targets), ensure_ascii=False, separators=(',', ':'))
    return base + urllib.parse.quote(league) + '?q=' + urllib.parse.quote(q)


def trade_url(item: Item, league: str, korean=False, keep=0.9):
    base = TRADE_KR if korean else TRADE
    q = json.dumps(trade_query(item, keep), ensure_ascii=False, separators=(',', ':'))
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
