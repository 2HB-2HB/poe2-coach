"""Drop evaluator: one copied item -> what it is, where it fits, PoB2 compare, craft value, price links.

Everything that cannot be confirmed is marked '미확인' instead of guessed.
"""
from __future__ import annotations

import re
from dataclasses import dataclass, field

from . import datastore
from .build import pob_code
from .craft import coach, moddb
from .items import reader
from .items.model import Item
from .market import prices

SLOTS_BY_TYPE = {
    'Helmet': ['Helmet'], 'Body Armour': ['Body Armour'], 'Gloves': ['Gloves'], 'Boots': ['Boots'],
    'Amulet': ['Amulet'], 'Ring': ['Ring 1', 'Ring 2'], 'Belt': ['Belt'],
    'Quiver': ['Weapon 2'], 'Shield': ['Weapon 2'], 'Focus': ['Weapon 2'],
    'Flask': ['Flask 1', 'Flask 2'], 'Charm': ['Charm 1', 'Charm 2', 'Charm 3'],
}
TWO_HAND = {'Bow', 'Crossbow', 'Staff', 'Two Hand Mace', 'Two Hand Sword', 'Two Hand Axe', 'Spear', 'Talisman'}
STAT_KO = {
    'CombinedDPS': '주력 스킬 DPS', 'TotalEHP': '실질 생존력(EHP)', 'Life': '생명력', 'EnergyShield': '에너지 보호막',
    'Mana': '마나', 'Spirit': '정신력', 'FireResist': '화염 저항', 'ColdResist': '냉기 저항',
    'LightningResist': '번개 저항', 'ChaosResist': '카오스 저항', 'Armour': '방어도', 'Evasion': '회피',
    'Str': '힘', 'Dex': '민첩', 'Int': '지능', 'MovementSpeedMod': '이동 속도',
}


@dataclass
class Evaluation:
    item: Item
    lines: list = field(default_factory=list)        # (label, korean text, english, note)
    unknown: list = field(default_factory=list)
    slots: list = field(default_factory=list)
    base_note: str = ''
    craft_note: str = ''
    compare: dict | None = None
    compare_error: str = ''
    verdict: str = ''
    jewel: bool = False                               # a jewel: registered into a passive-tree socket (2.7.3)
    value: dict | None = None                         # market.value_mods.check: money mods for this slot


def slots_for(item: Item) -> list:
    b = moddb.base(item.base) if item.base else None
    if not b:
        return []
    if b.type in SLOTS_BY_TYPE:
        return SLOTS_BY_TYPE[b.type]
    if b.type == 'Jewel':
        return []                            # a passive-tree socket instead: ev.jewel (picked when registering)
    return ['Weapon 1'] if b.type in TWO_HAND else ['Weapon 1', 'Weapon 2']


def read(text: str) -> Evaluation:
    item = reader.read(text)
    ev = Evaluation(item)
    tr = getattr(item, 'translation', None)
    for m in item.mods:
        ev.lines.append((m.label, moddb.ko_line(m.text), m.text,
                         f'게임 티어 {m.tier}' if m.tier else ''))
    ev.unknown = list(getattr(item, 'unknown_lines', []) or (tr.unknown_lines if tr else []))
    ev.slots = slots_for(item)
    jb = moddb.base(item.base) if item.base else None
    ev.jewel = bool(jb and jb.type == 'Jewel')
    b = moddb.base(item.base) if item.base else None
    if not b:
        ev.base_note = '베이스를 알아보지 못했어요 (미확인). 게임에서 Ctrl+Alt+C로 다시 복사해 보세요.'
    else:
        ev.base_note = f'{datastore.ko_name(b.name)} ({b.name}) · 종류 {b.type}' + (
            f' · 아이템 레벨 {item.item_level}' if item.item_level else ' · 아이템 레벨 미확인')
        ev.craft_note = craft_value(item)
        if item.rarity in ('Rare', 'Magic'):
            from .market import value_mods
            try:
                ev.value = value_mods.check(item)
            except Exception:
                ev.value = None
    ev.verdict = quick_verdict(ev)
    return ev


def craft_value(item: Item) -> str:
    """Short note: is this a good crafting base (open slots, ilvl for top tiers)."""
    if item.rarity not in ('Normal', 'Magic', 'Rare'):
        return ''
    if 'Corrupted' in item.flags:
        return '타락한 아이템이라 더 제작할 수 없어요.'
    state = coach.analyze(item, [])
    free = state.free('prefix') + state.free('suffix') if item.rarity == 'Rare' else None
    top = []
    for t in coach.possible_targets(item.base, item.item_level)[:40]:
        if t.get('best_tier') == 1:
            top.append(t['text'])
    parts = []
    if item.rarity == 'Normal':
        parts.append('흰 베이스예요. 제작 코치에서 목표를 고르면 시작 방법을 알려 줘요.')
    elif free is not None:
        parts.append(f'빈 칸: 접두 {state.free("prefix")}개, 접미 {state.free("suffix")}개.')
    if item.item_level:
        if top:
            parts.append(f'아이템 레벨 {item.item_level}: 최고 등급까지 붙을 수 있는 옵션 {len(top)}종.')
        else:
            parts.append(f'아이템 레벨 {item.item_level}: 최고 등급 옵션은 더 높은 레벨 베이스가 필요해요.')
    return ' '.join(parts)


def quick_verdict(ev: Evaluation) -> str:
    it = ev.item
    if not it.base:
        return '아이템을 읽지 못했어요.'
    if it.rarity == 'Unique':
        return '고유 아이템: 시세 버튼으로 가격을 먼저 보세요.'
    if it.rarity == 'Rare':
        # rank from the top of our mod data (1 = best roll). The game's "Tier: N" counts the other way in POE2.
        from .market import value_mods
        ranks = [value_mods.top_rank(it, m)[0] for m in it.mods if m.kind not in ('implicit', 'rune', 'enchant')]
        known = [r for r in ranks if r]
        if known:
            good = sum(1 for r in known if r <= 2)
            return f'희귀: 최고·두 번째 단계 옵션 {good}개 / 알아본 옵션 {len(known)}개. 빌드에 끼워 비교해 보세요.'
        return '희귀: 옵션 단계를 알아보지 못했어요. 앱에서 내 빌드와 비교해 보세요.'
    if it.rarity in ('Normal', 'Magic'):
        return '제작 재료 후보예요. 제작 코치로 보내 보세요.'
    return ''


def three_uses(ev: Evaluation, swap: dict | None = None, has_build: bool = False, slot_ok: bool = True) -> list:
    """The item's three possible uses, each on its own line (issue #1 "다음 개선": 장착 / 제작 / 판매 가치를 따로):
    [(label, text, style)]. swap = swap_verdict(...) after the PoB2 compare; no guess is made before it."""
    it = ev.item
    out = []
    # 장착: only the PoB2 compare can say
    if not slot_ok:
        out.append(('장착', '장비 칸에 끼는 아이템이 아니에요', 'dim'))
    elif swap:
        out.append(('장착', swap.get('short') or swap.get('text', ''), swap.get('style', 'gold')))
    elif not has_build:
        out.append(('장착', '빌드가 없어서 판단 못 해요 (빌드 탭에서 불러오기)', 'dim'))
    else:
        out.append(('장착', '아직 계산 전: 아래 "장착 비교 (PoB2)"를 누르세요', 'dim'))
    # 제작: open slots / corruption / rarity
    if 'Corrupted' in it.flags:
        out.append(('제작', '타락해서 더 못 바꿔요', 'bad'))
    elif it.flags & {'Mirrored', 'Unmodifiable'}:
        out.append(('제작', '복제됐거나 수정할 수 없어서 못 바꿔요', 'bad'))
    elif 'Unidentified' in it.flags:
        out.append(('제작', '미확인 아이템: 먼저 감정하세요', 'warn'))
    elif it.rarity == 'Unique':
        out.append(('제작', '고유 아이템은 제작 대상이 아니에요', 'dim'))
    elif it.rarity in ('Normal', 'Magic'):
        out.append(('제작', '제작 시작 재료 후보 (제작 코치로 보내기)', 'gold'))
    elif it.rarity == 'Rare' and it.base:
        # open slots only when the craft reader is sure of every line (review 10d9919): an unknown base, a line with
        # no prefix/suffix or an untranslated line means the count could be wrong, so say why instead.
        try:
            state = coach.analyze(it, [])
            doubt = [p for p in state.problems if '아이템 레벨' not in p]
            free = None if doubt else state.free('prefix') + state.free('suffix')
        except Exception:                                   # noqa: BLE001 - unknown base
            doubt, free = [], None
        if doubt:
            out.append(('제작', '빈 칸 확인 불가: ' + doubt[0], 'dim'))
        elif free is None:
            out.append(('제작', '빈 칸을 알아보지 못했어요', 'dim'))
        elif free:
            out.append(('제작', f'빈 칸 {free}개: 더 붙일 수 있어요 (제작 코치에서 확률 보기)', 'good'))
        else:
            out.append(('제작', '빈 칸 없음: 바꾸려면 지우기부터 (비싸요)', 'warn'))
    else:
        out.append(('제작', '판단 못 해요', 'dim'))
    # 판매: money mods for this slot (not a price)
    if it.rarity == 'Unique':
        out.append(('판매', '시세 버튼으로 가격 확인', 'gold'))
    elif ev.value:
        out.append(('판매', ev.value['verdict'], ev.value['style']))
    elif it.rarity in ('Normal', 'Magic'):
        out.append(('판매', '베이스·아이템 레벨이 좋을 때만 값이 나가요', 'dim'))
    else:
        out.append(('판매', '이 부위 값나가는 옵션 정보가 없어요', 'dim'))
    return out


def craft_unknown(text: str) -> bool:
    """The craft line says the coach could not read the item (not 'no room', not 'can't change')."""
    return any(k in (text or '') for k in ('확인 불가', '알아보지 못했어요', '판단 못 해요', '미확인'))


DECIDE_ICON = {'equip': '🛡', 'sell': '💰', 'drop': '🗑', 'hold': '⏸', 'pending': '⏳', 'craft': '🔨'}


def decide(uses: list, swap: dict | None = None, has_build: bool = False, slot_ok: bool = True) -> dict:
    """낄지 · 팔지 · 버릴지: one answer from the three-uses lines (no second analysis): wear beats sell beats craft
    beats drop, and anything unsure is "보류", never a confident drop. Returns {pick, label, text, style}.
    pick = equip / sell / craft / drop / hold / pending (PoB2 compare still running)."""
    u = {label: (text, style) for label, text, style in uses}
    wear_t, wear_s = u.get('장착', ('', 'dim'))
    craft_t, craft_s = u.get('제작', ('', 'dim'))
    sell_t, sell_s = u.get('판매', ('', 'dim'))

    def out(pick, label, text, style):
        return {'pick': pick, 'label': label, 'text': text, 'style': style, 'icon': DECIDE_ICON[pick]}
    guide_only = bool(swap) and swap.get('mine') is False      # compared with the reference build's item only
    if slot_ok and swap and swap.get('style') == 'good':
        if guide_only:      # review b3e5c92: better than the guide's item is not "wear it" for MY gear
            return out('hold', '참고 빌드 대비 후보', (swap.get('short') or wear_t)
                       + ' · 내 장비를 등록하면 낄지 알려줘요', 'gold')
        return out('equip', '낄 것', swap.get('short') or wear_t, 'good')
    if slot_ok and has_build and swap is None:
        if sell_s == 'good':
            return out('pending', '장착 비교 전', '팔 만한 옵션은 있어요. 장착 비교(PoB2) 결과가 나오면 낄지 알려줘요.', 'dim')
        return out('pending', '장착 비교 전', '장착 비교(PoB2) 결과가 나오면 낄지·팔지·버릴지 알려줘요.', 'dim')
    if sell_s == 'good':
        return out('sell', '팔 것', sell_t, 'good')
    if sell_t.startswith('시세 버튼'):            # a unique: its price decides (not known here)
        return out('hold', '시세 확인', '고유 아이템은 시세를 보고 팔지 정해요 (시세 버튼)', 'gold')
    wear_unsure = slot_ok and swap is not None and swap.get('style') == 'warn'
    if sell_s == 'warn' or wear_unsure:
        why = sell_t if sell_s == 'warn' else (swap.get('short') or wear_t)
        return out('hold', '보류', why, 'warn')
    if sell_s == 'gold' and slot_ok and guide_only:
        return out('hold', '보류', '쓸 만한 옵션은 있어요 (싸게 팔 만해요). 낄지는 내 장비를 등록하면 알려줘요', 'gold')
    if sell_s == 'gold':
        return out('sell', '팔 것', '쓸 만한 옵션은 있어요. 비싸진 않으니 싸게 팔기 (비교한 장비보다 약해요)'
                   if slot_ok and swap else sell_t, 'gold')
    if craft_s in ('good', 'gold'):
        return out('craft', '제작 재료', craft_t, 'gold')
    if slot_ok and guide_only:          # weaker than the guide's item says nothing sure about MY gear
        return out('hold', '보류', '참고 빌드 장비보다 약해요. 내 장비를 등록하면 낄지·버릴지 알려줘요', 'dim')
    if not slot_ok and sell_s == 'dim' and '정보가 없어요' in sell_t:
        return out('hold', '보류', '이 종류는 코치가 값을 판단하지 못해요 (시세 탭에서 확인)', 'dim')
    if slot_ok and not has_build:
        return out('hold', '보류', '빌드가 없어서 낄지는 몰라요. 팔 만한 옵션은 없어요.', 'dim')
    if craft_unknown(craft_t):          # unidentified / unread lines / unknown base: not a sure "nothing here"
        return out('hold', '보류', craft_t or '제작 쪽을 판단하지 못했어요', 'dim')
    if sell_s == 'dim' and '정보가 없어요' in sell_t:  # review 9fc1ae9: no price data is not "worthless"
        return out('hold', '보류', '이 부위 값은 코치가 판단하지 못해요 (시세 탭·거래소에서 확인)', 'dim')
    return out('drop', '버릴 것', '내 빌드에 안 맞고 값나가는 옵션도 없어요 (상점·재료)', 'dim')


def trade_link(item: Item, league: str, korean=False) -> str:
    return prices.trade_url(item, league, korean=korean)


def compare(engine, xml: bytes, item: Item, slot: str) -> dict:
    """Run PoB2: current build vs. build with this item in `slot`. Returns rows for display."""
    result = engine.compare_item(xml, reader.english_for_pob(item), slot)
    rows = []
    before, after, delta = result.get('before') or {}, result.get('after') or {}, result.get('delta') or {}
    for key, ko in STAT_KO.items():
        if key in before and key in after:
            d = delta.get(key) or {}
            rows.append({'key': key, 'name': ko, 'before': before[key], 'after': after[key],
                         'diff': d.get('diff'), 'pct': d.get('pct')})
    result['rows'] = rows
    result['current_name'] = _first_line(result.get('current_item') or '')
    result['slot_ko'] = pob_code.SLOT_KO.get(slot, slot)
    return result


def _first_line(text):
    for line in text.splitlines():
        line = line.strip()
        if line and not line.startswith(('Rarity', 'Item Class')):
            return datastore.ko_name(line)
    return '빈 칸'


RES_CAP = 75


def _mod_lines(text) -> set:
    """The lines that tell two same-named items apart (numbers, corrupted, runes): '{tags}' dropped, spaces folded."""
    out = set()
    for line in (text or '').splitlines():
        line = ' '.join(re.sub(r'\{[^}]*\}', '', line).split()).lower()
        if line and (any(c.isdigit() for c in line) or line in ('corrupted', 'mirrored')) \
                and not line.startswith(('unique id', 'item level', 'levelreq', 'implicits', 'quality')):
            out.add(line)
    return out


def holds_registered(res: dict, registered) -> bool:
    """The compared slot holds the player's registered item (not just "something is registered": review 551a463).
    `registered` = the gear_store entry {'name', 'text'} (or a bare name). Uniques share a name with other rolls
    (review 2449c58): with the text, the build's item must also carry every numbered line of the registered one;
    when the build's item text is unknown it is not called mine."""
    if isinstance(registered, dict):
        name, text = registered.get('name') or None, registered.get('text') or ''
    else:
        name, text = registered, ''
    if not name or not isinstance(res, dict):
        return False
    if res.get('current_name') != (datastore.ko_name(name) or name):
        return False
    if not text:
        return True
    cur = res.get('current_item')
    if not cur:
        return False
    try:
        from .items import reader
        want = _mod_lines(reader.english_for_pob(reader.read(text)))
    except Exception:
        return False
    return bool(want) and want <= _mod_lines(cur)


def swap_verdict(res: dict, unread: int = 0) -> dict:
    # res['mine'] False = the slot holds the reference build's item, not one the player registered
    """One answer for "should I wear it" (item tab card and in-game card; review 2026-12-19):
    unread lines, a line PoB2 skips on the item worn in that slot (slot_warnings) or an uncalculated DPS / EHP ->
    hold; a capped elemental resistance dropping under the cap ->
    shown first, never a green "swap"; otherwise the DPS / EHP rule. Returns {text, short, style, dps, ehp, res_drop}."""
    rows = res.get('rows', []) or []
    dps = next((r for r in rows if r['key'] == 'CombinedDPS'), None)
    ehp = next((r for r in rows if r['key'] == 'TotalEHP'), None)
    a = dps.get('pct') if dps else None
    b = ehp.get('pct') if ehp else None
    drop = []
    for r in rows:
        if r['key'] in ('FireResist', 'ColdResist', 'LightningResist'):
            try:
                if float(r['before']) >= RES_CAP > float(r['after']):
                    drop.append(f'{r["name"]} {float(r["before"]):.0f}% → {float(r["after"]):.0f}%')
            except (TypeError, ValueError):
                pass
    mine = res.get('mine', True)
    out = {'dps': a, 'ehp': b, 'res_drop': drop, 'mine': mine}
    other = '빌드에 들어 있는 장비' if res.get('registered') else '참고 빌드 장비'
    if unread:
        out.update(text=f'못 읽은 줄 {unread}개가 있어서 교체 추천은 보류해요. Ctrl+Alt+C로 다시 복사해 보세요.',
                   short=f'판단 보류: 못 읽은 줄 {unread}개', style='warn')
    elif res.get('slot_warnings'):
        # the item worn now in this slot has a line PoB2 skips, so its side of the compare is off (review 9bed4c8);
        # lines on other slots only make a green / red verdict a reference one (below)
        n = len(res['slot_warnings'])
        out.update(text=f'지금 장비에 계산 엔진이 모르는 옵션 {n}줄이 있어서 교체 판단은 보류해요. 아래 %는 참고값이에요.',
                   short=f'판단 보류: 엔진 미지원 {n}줄', style='warn')
    elif a is None or b is None:
        out.update(text='DPS나 생존력을 계산하지 못해서 교체 추천은 보류해요.', short='판단 보류: 핵심 수치 미계산',
                   style='warn')
    elif drop:
        out.update(text='저항이 상한 아래로 떨어져요: ' + ', '.join(drop) + '. 교체 전에 저항부터 맞추세요.',
                   short='장착 전 저항 확인', style='warn')
    elif a > 1 and b > -3:
        if mine:
            out.update(text='교체 추천: 화력이 오르고 생존력은 거의 그대로예요.', short='교체 추천', style='good')
        else:
            note = ('(내가 등록한 장비가 아직 빌드에 안 들어가서, 내 장비 기준이 아니에요)' if res.get('registered')
                    else '(내 장비는 등록 안 됨)')
            out.update(text=f'{other}보다 좋아요: 화력이 오르고 생존력은 거의 그대로예요. {note}',
                       short=f'{other}보다 좋아요', style='good')
    elif a < -1 and b < 1:
        if mine:
            out.update(text='지금 장비가 더 좋아요.', short='지금 장비가 더 좋아요', style='bad')
        else:
            # home 1.7.3: "지금 장비가 더 좋아요" for the quiver the player wears; the other side was the guide's item
            tip = ('내가 등록한 장비가 빌드에 안 들어가 있어요. 빌드를 다시 불러오면 내 장비 기준으로 비교해요.'
                   if res.get('registered') else '내 장비와 비교하려면 아이템 평가 탭에서 내 장비를 등록하세요.')
            out.update(text=f'{other}보다 약해요. {tip}', short=f'{other}보다 약해요', style='bad')
    else:
        out.update(text='장단점이 있어요. 저항·생존력을 같이 보고 고르세요.', short='장단점 있음', style='warn')
    other_lines = len(res.get('baseline_warnings') or [])
    if other_lines and out.get('style') in ('good', 'bad'):
        # a line PoB2 skips on another slot is in both sides, but can still flip the result (a fixed +0.1 s cast
        # time against a faster candidate: review 0559fc0): the numbers stay, the verdict is a reference only
        out.update(text=out['text'] + f' (다른 칸 장비에 계산 엔진이 모르는 옵션 {other_lines}줄이 있어서 참고 판단이에요)',
                   short=out['short'] if out['short'].startswith('참고') else '참고 · ' + out['short'], style='warn')
    return out
