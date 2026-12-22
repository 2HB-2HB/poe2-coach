"""Price of a rare/magic item from the official trade site: ONE search + ONE fetch per key press.

Same idea as the open-source price checkers players use (Awakened PoE Trade / Exiled Exchange 2, MIT): the item's
own mods become trade filters, the cheapest online listings are fetched, and the asking prices are summarised.
No code is copied from them. The trade site's own rate limits are obeyed: the X-Rate-Limit-* headers it sends are
read, and while a limit is close we do not ask again (the card says so and the trade link still works).

Prices are what sellers ASK, not what items sell for: the card labels them that way.
"""
from __future__ import annotations

import json
import statistics
import time
import urllib.error
import urllib.parse
import urllib.request

from .prices import MarketError, generic_unmapped, trade_query

HOSTS = {True: 'https://poe.kakaogames.com', False: 'https://www.pathofexile.com'}
UA = 'POE2-Coach/1.0 (personal price check, one search per key press)'
_blocked_until = {'t': 0.0}
_last = {'t': 0.0}
MIN_SAME = 3           # fewer comparable listings in one currency than this: no price judgement
MIN_GAP = 5.0          # seconds between searches even when the site allows more (same default as EE2)


def _wait_state(headers) -> float:
    """Seconds to stay quiet, from the trade site's rate-limit headers ('hits:period:penalty,...')."""
    quiet = 0.0
    retry = headers.get('Retry-After')
    if retry:
        try:
            quiet = max(quiet, float(retry))
        except ValueError:
            pass
    for rule in (headers.get('X-Rate-Limit-Rules') or '').split(','):
        rule = rule.strip()
        if not rule:
            continue
        limits = (headers.get(f'X-Rate-Limit-{rule}') or '').split(',')
        states = (headers.get(f'X-Rate-Limit-{rule}-State') or '').split(',')
        for lim, st in zip(limits, states):
            try:
                max_hits, period, _pen = (int(x) for x in lim.split(':'))
                hits, _p, active = (int(x) for x in st.split(':'))
            except ValueError:
                continue
            if active > 0:
                quiet = max(quiet, float(active))
            elif hits >= max_hits - 1:              # one more would trip it: wait out the window
                quiet = max(quiet, float(period))
    return quiet


def _call(url, body=None, timeout=12):
    now = time.time()
    if now < _blocked_until['t']:
        raise MarketError(f'거래소가 잠시 쉬라고 해서 {int(_blocked_until["t"] - now) + 1}초 뒤에 다시 돼요.')
    data = json.dumps(body).encode('utf-8') if body is not None else None
    req = urllib.request.Request(url, data=data, method='POST' if data else 'GET',
                                 headers={'User-Agent': UA, 'Accept': 'application/json',
                                          'Content-Type': 'application/json'})
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            quiet = _wait_state(r.headers)
            payload = json.loads(r.read(4_000_000))
    except urllib.error.HTTPError as exc:
        quiet = _wait_state(exc.headers or {})
        if quiet:
            _blocked_until['t'] = time.time() + quiet
        if exc.code == 429:
            raise MarketError('거래소 요청 한도: 잠시 뒤 다시 눌러 주세요.') from exc
        raise MarketError(f'거래소 응답 오류 {exc.code}') from exc
    except Exception as exc:
        raise MarketError(f'거래소에 연결하지 못했어요: {exc}') from exc
    if quiet:
        _blocked_until['t'] = time.time() + quiet
    return payload


def summarise(listings) -> dict:
    """Asking prices of the cheapest listings -> {'count', 'low', 'median', 'unit', 'mixed'} (most common unit)."""
    prices = []
    for x in listings or []:
        p = ((x or {}).get('listing') or {}).get('price') or {}
        if isinstance(p.get('amount'), (int, float)) and p.get('currency'):
            prices.append((float(p['amount']), str(p['currency'])))
    if not prices:
        return {'count': 0}
    units = {}
    for _a, c in prices:
        units[c] = units.get(c, 0) + 1
    unit = max(units, key=units.get)
    same = sorted(a for a, c in prices if c == unit)
    return {'count': len(prices), 'same': len(same), 'low': same[0], 'high': same[-1],
            'median': statistics.median(same),
            'unit': unit, 'mixed': len(units) > 1, 'enough': len(same) >= MIN_SAME}


def price_rare(item, league: str, korean=True, keep=0.9, show=10) -> dict:
    """ONE search (similar items, cheapest first) + ONE fetch of the first `show` results."""
    if time.time() - _last['t'] < MIN_GAP:
        raise MarketError('거래소는 5초에 한 번만 물어봐요. 잠시 뒤 다시 눌러 주세요.')
    q = trade_query(item, keep, korean=korean)
    miss = generic_unmapped(item)
    if miss:
        raise MarketError(f'핵심 옵션 {len(miss)}줄을 거래소 조건으로 못 바꿔서 비교 보류해요 '
                          '(사용 횟수만 맞는 매물은 같은 물건이 아니에요). 거래소 버튼으로 직접 확인해 주세요.')
    if not q['query']['stats'][0]['filters'] and item.rarity != 'Unique':
        raise MarketError('거래소 조건으로 바꿀 수 있는 옵션이 없어요.')
    host = HOSTS[bool(korean)]
    _last['t'] = time.time()
    found = _call(f'{host}/api/trade2/search/poe2/{urllib.parse.quote(league)}', q)
    ids = list(found.get('result') or [])[:show]
    total = int(found.get('total') or 0)
    if not ids:
        return {'count': 0, 'total': total, 'query_id': found.get('id'), 'host': host}
    got = _call(f'{host}/api/trade2/fetch/{",".join(ids)}?query={urllib.parse.quote(str(found.get("id")))}')
    s = summarise(got.get('result'))
    s.update(total=total, query_id=found.get('id'), host=host, league=league, checked=time.strftime('%H:%M'))
    return s


UNIT_KO = {'divine': '디바인', 'exalted': '엑잘', 'chaos': '카오스', 'regal': '제왕', 'alch': '연금술',
           'annul': '소멸', 'vaal': '바알'}


def card_line(r) -> str:
    """Asking prices, with how many listings in the same currency they come from, the league and the time."""
    where = f'{r.get("league", "?")} · {r.get("checked", "")}'.strip(' ·')
    if not r.get('count'):
        return f'거래소({where}): 비슷한 매물 {r.get("total", 0)}개 · 가격 붙은 매물 없음 (조건이 너무 빡빡할 수 있어요)'
    u = UNIT_KO.get(r['unit'], r['unit'])
    if not r.get('enough'):
        return (f'거래소({where}): 같은 화폐로 비교할 매물이 {r.get("same", 0)}개뿐이라 가격 판단 보류 '
                f'(가져온 {r["count"]}개 · 검색 {r.get("total", 0)}개)')
    return (f'거래소 호가({where}, 판매자가 부른 값): 최저 {r["low"]:.3g} {u} · 중간 {r["median"]:.3g} {u} '
            f'(같은 화폐 {r["same"]}개/가져온 {r["count"]}개 · 검색 {r.get("total", 0)}개)')
