"""F7 price window model (user 2026-12-21: "PoE Overlay II 시세 창 표현 방식이 딱 원하는 거"; ideas only, that app is
closed source, nothing copied). Pure data, drawn by win/card.Card.show_view:

  header  = the game's tooltip again: rarity-coloured name band, item level / quality / requirement lines, mod
            lines with a tier column on the left (P1 / S3 = rank from the top of our mod data, 1 = best; uniques
            get the roll % once the poe.ninja row with its ranges arrives)
  value   = ONE box: a big "≈ number + currency" for uniques / currency (poe.ninja) and rares when the one trade
            search found enough listings; otherwise an honest verdict (no made-up machine-learning price, no ×)
  raises  = mods that make this slot's gear sell (money mods, green, with their rank)
  lowers  = the other explicit mods (grey: they don't add to the price)

Nothing here reads the screen or the clipboard: it only arranges what F7 already read.
"""
from __future__ import annotations

import re

from ..craft import moddb

RARITY_KO = {'Normal': '일반', 'Magic': '마법', 'Rare': '희귀', 'Unique': '고유', 'Currency': '화폐', 'Gem': '젬'}
UNIT_NAME = {'divine': 'Divine Orb', 'exalted': 'Exalted Orb', 'chaos': 'Chaos Orb'}
UNIT_KO = {'divine': '디바인', 'exalted': '엑잘', 'chaos': '카오스'}
NUM = re.compile(r'-?\d+(?:\.\d+)?')
RANGE = re.compile(r'\((-?\d+(?:\.\d+)?)-(-?\d+(?:\.\d+)?)\)')


def num(x: float) -> str:
    if x is None:
        return '?'
    if abs(x) >= 1000:
        return f'{x:,.0f}'
    if abs(x) >= 100:
        return f'{x:.0f}'
    if abs(x) >= 10:
        return f'{x:.1f}'.rstrip('0').rstrip('.')
    return f'{x:.3g}'


def is_currency(it) -> bool:
    return it.rarity == 'Currency' or (it.item_class or '').lower().startswith(('stackable', 'currency'))


def build(ev, league: str, title: str) -> dict:
    """The window as far as the copy itself tells (the price comes later through with_price)."""
    it = ev.item
    view = {'bar': f'시세 · {league}' if league else '시세', 'name': title, 'rarity': it.rarity or '',
            'base': '', 'info': [], 'mods': [], 'raises': [], 'lowers': [], 'missing': '', 'notes': [],
            'value': {'kind': 'wait', 'text': '시세 확인 중...'}, 'currency': is_currency(it)}
    try:
        from .. import datastore
        base = datastore.ko_name(it.base) if it.base and it.base.isascii() else (it.base or '')
    except Exception:
        base = it.base or ''
    if it.name and it.base and base and base != title:
        view['base'] = base
    if view['currency']:
        from .prices import stack_size
        view['stack'] = stack_size(it)
        view['info'].append(f'가진 개수: {view["stack"]}')
        return view
    info = [f'아이템 희귀도: {RARITY_KO.get(it.rarity, it.rarity)}']
    if it.item_level:
        info.append(f'아이템 레벨: {it.item_level}')
    lvl = (it.requirements or {}).get('Level') or (it.requirements or {}).get('level')
    if lvl:
        info.append(f'요구 레벨: {lvl}')
    if it.quality:
        info.append(f'품질: +{it.quality}%')
    view['info'] = info
    view['mods'] = mod_rows(it)
    view['dps'] = dps_box(it)
    unread = len(ev.unknown or [])
    if unread:
        view['notes'].append((f'못 읽은 줄 {unread}개: 판단 보류 (앱 아이템 평가 탭에서 확인)', 'warn'))
    if ev.value:
        view['raises'], view['lowers'], view['missing'] = value_lists(it, ev.value)
        view['verdict'] = (ev.value['verdict'], ev.value['style'])
    elif it.rarity in ('Normal', 'Magic') and ev.craft_note:
        view['verdict'] = ('제작 베이스 후보 · ' + ev.craft_note, 'gold')
    return view


def dps_box(it):
    """Weapon DPS for the F7 card (home 1.9.5: the app showed it, the in-game card did not):
    {'phys', 'ele', 'chaos', 'total', 'aps', 'game'} or None for anything that is not a weapon."""
    try:
        from ..craft import weapon_dps as W
        d = W.weapon_dps(it)
    except Exception:                                   # noqa: BLE001 (the card must still draw)
        return None
    if d is None or not d.total:
        return None
    return {'phys': d.phys, 'ele': d.ele, 'chaos': d.chaos, 'total': d.total, 'aps': d.aps, 'game': d.from_game}


def mod_rows(it) -> list:
    """[(tag, tag_style, text, style, english)]: implicits / runes first (no tag), then explicit mods with their
    rank from the top of our mod data (P = prefix, S = suffix; 1 = best). Unknown rank = '·'."""
    from . import value_mods
    out = []
    for m in it.mods:
        ko = moddb.ko_line(m.text)
        if m.kind in ('implicit', 'rune', 'enchant'):
            out.append(('', 'dim', ko, 'blue', m.text))
    for m in it.mods:
        if m.kind in ('implicit', 'rune', 'enchant'):
            continue
        ko = moddb.ko_line(m.text)
        side = m.affix
        rank = None
        if it.base and moddb.base(it.base):
            try:
                rank, _count = value_mods.top_rank(it, m)
                if side is None:
                    md = value_mods._match(it.base, m)
                    side = md.side if md else None
            except Exception:
                rank = None
        letter = {'prefix': 'P', 'suffix': 'S'}.get(side or '', '')
        known = bool(it.base and moddb.base(it.base))           # tablets etc.: no rank data -> no tag
        tag = f'{letter}{rank}' if letter and rank else (letter or ('·' if known else ''))
        style = {'desecrated': 'warn', 'fractured': 'gold', 'crafted': 'gold'}.get(m.kind, 'body')
        out.append((tag, side or 'dim', ko, style, m.text))
    return out


def value_lists(it, value) -> tuple:
    """(raises, lowers, missing): money mods present (green, 'P1' style rank text), other explicit mods (grey),
    and the money mods this slot sells for that the item lacks."""
    raises = []
    for r in sorted((r for r in value['rows'] if r['have']), key=lambda r: r['tier'] or 99):
        if not r.get('sure', True):
            raises.append((r['text'], '미확인', 'warn'))
        else:
            mark = f'상위 {r["tier"]}/{r["tiers"]}' if r['tier'] and r['tiers'] else ''
            raises.append((r['text'], mark, 'good' if r['tier'] and r['tier'] <= 2 else 'body'))
    money = {r['text'] for r in value['rows'] if r['have']}
    lowers = []
    for m in it.mods:
        if m.kind in ('implicit', 'rune', 'enchant'):
            continue
        ko = moddb.ko_line(m.text)
        if ko not in money:
            lowers.append((ko, '', 'dim'))
    missing = ', '.join(r['label'] for r in value['rows'] if not r['have'])
    return raises, lowers, missing


def reliability(count) -> str:
    if not count:
        return ''
    return 'high' if count >= 20 else ('mid' if count >= 5 else 'low')


REL_KO = {'high': '신뢰도 높음', 'mid': '신뢰도 보통', 'low': '신뢰도 낮음 (매물 적음)'}


def small_units(r: dict) -> dict:
    """Under 1 divine the card says the price in exalted (or chaos), user 2026-12-24. Needs the answer's rates."""
    from .prices import to_small
    val, rates = r.get('value'), r.get('rates') or {}
    if r.get('unit') != 'divine' or val is None or val >= 1:
        return r
    small = to_small(val, 'divine', rates)
    if not small:
        return r
    k = small[0] / val if val else 0
    out = dict(r, unit=small[1], value=small[0])
    for key in ('one', 'low', 'high'):
        if out.get(key) is not None:
            out[key] = out[key] * k
    return out


def with_price(view: dict, r: dict, item=None) -> dict:
    """The value box from a price answer (prices.loot_price / the rare trade search). Returns a new view."""
    v = dict(view)
    r = small_units(r)
    val = r.get('value')
    unit = r.get('unit') or ''
    if val is None:
        if r.get('line'):                                  # rare: trade search said too little
            v['value'] = {'kind': 'verdict', 'text': r['line'], 'style': 'dim'}
        elif view.get('verdict'):
            v['value'] = {'kind': 'verdict', 'text': view['verdict'][0], 'style': view['verdict'][1]}
        else:
            v['value'] = {'kind': 'verdict', 'text': r.get('note') or '공개 시세 없음', 'style': 'dim'}
        if r.get('note') and r.get('line'):
            v['notes'] = list(view.get('notes', [])) + [(r['note'], 'dim')]
        return v
    box = {'kind': 'price', 'unit': unit, 'unit_name': UNIT_NAME.get(unit, ''), 'unit_ko': UNIT_KO.get(unit, unit),
           'change': r.get('change'), 'spark': r.get('spark') or [], 'source': r.get('source') or ''}
    if view.get('currency') and r.get('one') is not None:
        stack = view.get('stack') or 1
        box['big'] = f'{stack} ⇄ {num(val)}'
        box['sub'] = f'{stack} × {num(r["one"])} {box["unit_ko"]}'
    else:
        box['big'] = f'≈ {num(val)}'
        parts = []
        if r.get('low') is not None and r.get('high') is not None:
            parts.append(f'범위 {num(r["low"])}~{num(r["high"])} {box["unit_ko"]}')
        rel = reliability(r.get('listings'))
        if r.get('listings'):
            parts.append(f'매물 {r["listings"]}개')
        if rel:
            parts.append(REL_KO[rel])
            box['rel'] = rel
        box['sub'] = ' · '.join(parts) or box['unit_ko']
    from .board import trend
    tr = trend(r.get('change'), r.get('spark'))
    if tr:
        box['trend'] = tr['text']
    v['value'] = box
    if item is not None and r.get('mods'):
        rolls = roll_pcts(item, r['mods'])
        v['mods'] = [(f'{rolls[en]}%' if en in rolls else tag, 'roll' if en in rolls else ts, text, st, en)
                     for tag, ts, text, st, en in view.get('mods', [])]
    if r.get('league') and view.get('bar') and r['league'] not in view['bar']:
        v['notes'] = list(view.get('notes', [])) + [(f'{r["league"]} 리그 값 (설정한 리그와 다름: 참고값)', 'warn')]
    return v


def _template(text: str) -> str:
    t = RANGE.sub('#', text or '')
    return NUM.sub('#', t).replace('+#', '#').casefold().strip()


def roll_pcts(item, mods) -> dict:
    """{english mod line: roll %} for a unique, from poe.ninja's mod texts with ranges ('(30-50)% increased …').
    0% = lowest roll, 100% = highest; lines without a range are left out."""
    ranged = []
    for t in mods:
        t = re.sub(r'\[[^\]|]*\|([^\]]*)\]', r'\1', t or '')        # [Ward|Runic Ward] -> Runic Ward
        t = re.sub(r'\[([^\]]*)\]', r'\1', t)
        rs = [(float(a), float(b)) for a, b in RANGE.findall(t)]
        if rs:
            ranged.append((_template(t), rs))
    out = {}
    for m in item.mods:
        if m.kind in ('implicit', 'rune', 'enchant'):
            continue
        tm = _template(m.text)
        hit = next((rs for tt, rs in ranged if tt == tm), None)
        if not hit:
            continue
        vals = [float(x) for x in NUM.findall(m.text)]
        if len(vals) < len(hit):
            continue
        pcts = []
        for (lo, hi), x in zip(hit, vals):
            if hi != lo:
                pcts.append(max(0.0, min(1.0, (abs(x) - min(abs(lo), abs(hi))) / abs(hi - lo))))
        if pcts:
            out[m.text] = round(100 * sum(pcts) / len(pcts))
    return out
