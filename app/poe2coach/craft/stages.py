"""The crafting A-to-Z: which stage the item is in, the whole route, where the player is on it, how to finish.

Source: research/poe2-crafting-1.0.md section 7 (several community guides agreeing + official 1.0 notes).
Kept separate from coach.py so the route text is easy to correct after in-game checks.
"""
from __future__ import annotations

WEAPON_TYPES = {'Bow', 'Crossbow', 'Quiver', 'Staff', 'Wand', 'Sceptre', 'Spear', 'Dagger', 'Claw', 'Flail', 'Talisman',
                'One Hand Mace', 'Two Hand Mace', 'One Hand Sword', 'Two Hand Sword', 'One Hand Axe', 'Two Hand Axe',
                'Trap', 'Transcendent Limb', 'Fishing Rod'}
ARMOUR_TYPES = {'Body Armour', 'Helmet', 'Gloves', 'Boots', 'Shield', 'Focus'}
JEWELLERY_TYPES = {'Ring', 'Amulet', 'Belt'}


def slot_kind(base_type: str) -> str:
    """'weapon' / 'armour' / 'jewellery' / 'jewel' / '' (for bones)."""
    if base_type in WEAPON_TYPES:
        return 'weapon'
    if base_type in ARMOUR_TYPES:
        return 'armour'
    if base_type in JEWELLERY_TYPES:
        return 'jewellery'
    if base_type == 'Jewel':
        return 'jewel'
    return ''


def forgemark_kind(base_type: str) -> str:
    """Forgemark materials group belts with armour (bones group them with jewellery)."""
    if base_type == 'Belt':
        return 'armour'
    return slot_kind(base_type)


STAGES = {
    'campaign': '캠페인·레벨링',
    'maps': '초반 맵 (저항 맞추기)',
    'endgame': '엔드게임',
}


def stage_of(ilvl: int) -> str:
    if ilvl and ilvl >= 81:
        return 'endgame'
    if ilvl and ilvl >= 65:
        return 'maps'
    return 'campaign'


ROUTES = {
    'campaign': [
        ('start', '흰 베이스(지금 레벨 근처)에 진화의 오브 → 확장의 오브로 마법 2옵'),
        ('magic', '원하는 게 1개라도 있으면 하위 에센스(확정 속성 + 희귀화) 또는 제왕의 오브. 저항이 부족하면 절연/해동/접지의 에센스'),
        ('rare', '엑잘티드 오브로 1~2칸만 채우고 멈추기. 캠페인 장비에 그 이상 쓰지 않기'),
        ('extra', '1~2막 무기: 진홍 구리(업그레이드 제련의 징표)로 좋은 속성 1등급 올리기 (바릭 퀘스트 먼저, 아이템 레벨 35 이하)'),
        ('finish', '망했으면: 마법 2옵이 다 쓸모없으면 연금술로 새로 굴리거나 같은 등급 3개를 제련 장인의 작업대에 넣기'),
    ],
    'maps': [
        ('start', '아이템 레벨 높은 베이스 → 진화·확장(또는 상위 진화·확장)으로 2옵. 원하는 게 하나도 없으면 다음 베이스'),
        ('magic', '상위 에센스로 희귀화 + 핵심 속성 확정 (저항/생명력/공속 등)'),
        ('rare', '엑잘티드 2~3번. 마지막 1칸은 비워 두기'),
        ('last', '마지막 칸은 훼손(보존된 뼈) → 영혼의 우물에서 3개 중 고르기'),
        ('finish', '마무리 (품질 → 소켓 → 신성). 맵 목표: 원소 저항 75% + 여유 20~30%'),
    ],
    'endgame': [
        ('start', '아이템 레벨 81~82 베이스 → (상위/완벽한) 진화·확장으로 마법 2옵'),
        ('magic', '상위 에센스로 희귀화 + 핵심 속성 1개 확정'),
        ('rare', '빈 쪽에 필요한 게 있으면 좌측/우측 찬미의 징조 + 완벽한 엑잘티드 (속성 레벨 50+, 낮은 등급 안 나옴). 쓰레기가 붙으면 복구표'),
        ('last', '5칸이 차면 마지막 칸은 훼손(보존된/고대 뼈) → 영혼의 우물에서 3개 중 고르기'),
        ('full', '이미 6칸인데 한 줄만 바꾸고 싶으면: 완벽한 에센스 + 결정화 징조, 또는 제련의 징표 재련(아이템당 1번)'),
        ('finish', '마무리: 품질 → 숙련공의 오브 소켓·룬 → 신성한 오브 → (선택) 바알 오브'),
    ],
}


def where(state, complete: bool) -> str:
    """Which route step the item is at now."""
    if complete:
        return 'finish'
    r = state.rarity
    if r == 'Normal':
        return 'start'
    if r == 'Magic':
        return 'magic'
    free = state.free('prefix') + state.free('suffix')
    has_des = any(getattr(s, 'desecrated', False) for s in state.slots)
    if free == 0:
        return 'full'
    if free == 1 and not has_des:
        return 'last'
    return 'rare'


def route(state, complete: bool):
    """[(text, mark)] for the item's stage; mark is 'done' / 'now' / 'todo'."""
    stage = stage_of(state.ilvl)
    steps = ROUTES[stage]
    now = where(state, complete)
    keys = [k for k, _ in steps]
    if now not in keys:                     # e.g. campaign has no 'last' step: closest earlier one
        order = ['start', 'magic', 'rare', 'last', 'full', 'finish']
        cand = [k for k in order[:order.index(now) + 1] if k in keys]
        now = cand[-1] if cand else keys[0]
    out, passed = [], True
    for k, text in steps:
        if k == now:
            out.append((text, 'now'))
            passed = False
        elif k == 'extra':
            out.append((text, 'todo'))
        else:
            out.append((text, 'done' if passed else 'todo'))
    return STAGES[stage], out


FINISH = [
    '품질부터 (1.0 최대 50%). 원칙은 맨 처음이지만, 아직이면 지금.',
    '숙련공의 오브로 보강 소켓 (갑옷·양손 무기 2개, 나머지 1개) → 룬/소울 코어. 알두르의 유산 룬은 한 번 끼우면 못 빼요.',
    '신성한 오브로 수치 다듬기 (등급은 그대로, 수치만 다시).',
    '바알 오브는 선택, 맨 마지막: 결과 4가지가 대략 25%씩 (변화 없음 / 속성 1~3개 재굴림(보통 망함) / 타락 인챈트 / '
    '소켓·품질 한계 초과). 반지·목걸이·벨트는 소켓 결과가 쓸모없어서 사실상 절반은 변화 없음. 백업 장비가 있을 때만.',
]

STOP = [
    '목표 속성이 다 붙으면 바로 마무리로. 6칸 다 채우려다 좋은 걸 잃지 마세요.',
    '캠페인 장비는 희귀화 + 엑잘 1~2번에서 끝.',
    '다음 한 수에 드는 돈이 거래소 완성품 값보다 크면 멈추고 사세요.',
    '핵심 1등급 속성이 날아갔거나 분열이 원하는 걸 안 골랐으면 그 아이템은 팔거나 재료로.',
    '타락(바알 오브)은 되돌릴 수 없어요.',
    '오브를 쓴 뒤에는 결과를 다시 복사해서(Ctrl+Alt+C) 붙여 넣으세요.',
]


def recovery(state):
    """Lines of the 'it went wrong' table that fit this item right now."""
    out = []
    if state.rarity == 'Magic' and state.slots and not state.met():
        out.append('마법 2옵이 다 쓸모없음 → 연금술의 오브로 새 4옵 희귀, 또는 같은 등급 3개를 제련 장인의 작업대에서 3→1 재련. '
                   '비싼 베이스가 아니면 그냥 다른 베이스.')
    if state.rarity == 'Rare':
        bad = [s for s in state.unwanted() if not s.fractured]
        for side, ko, omen in (('prefix', '접두', '좌측'), ('suffix', '접미', '우측')):
            bad_side = [s for s in bad if s.side == side and not getattr(s, 'desecrated', False)]
            if not bad_side:
                continue
            same_side = [s for s in state.slots if s.side == side and not s.fractured]
            if len(same_side) == len(bad_side) == 1:
                out.append(f'{ko} 쓰레기 1줄 → {omen} 소멸의 징조 + 소멸의 오브 = 그 줄만 확정으로 지워요.')
            else:
                out.append(f'{ko}에 쓰레기가 좋은 속성과 섞여 있음 → 소멸은 도박. 쓰레기가 가장 낮은 레벨이면 '
                           f'절사의 징조 + 카오스 오브가 확정.')
        if any(getattr(s, 'desecrated', False) and s in bad for s in state.slots):
            out.append('쓰레기가 훼손된 속성 → 빛의 징조 + 소멸의 오브로 그 줄만 지우고 다시 훼손.')
        out.append('수치만 낮음 → 신성한 오브. 고가 아이템이면 히네코라의 머리카락으로 다음 결과를 미리 보기.')
    return out
