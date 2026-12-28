"""Generic crafting templates (범용 제작 템플릿). Recipes refer to these by id and only add slot, targets and numbers.

can_lose: which mods the step can delete. needs / leaves: machine-readable conditions.
status: official | game_text | player_reported | guide | unconfirmed = how sure the RULE behind the template is.
"""


def step(do, uses=(), omens=(), ok='다음 단계로', fail=(), can_lose='없음'):
    return {'do': do, 'uses': list(uses), 'omens': list(omens), 'on_success': ok,
            'on_fail': [{'if': a, 'then': b} for a, b in fail], 'can_lose': can_lose}


T = {}


def tpl(tid, name, use_when, needs, steps, *, leaves=None, crafted=0, desecrated=0, fractured=None, never_after=(),
        stop='', status='game_text', cases=(), unconfirmed=()):
    T[tid] = {'id': tid, 'name_ko': name, 'use_when': use_when, 'needs': needs, 'steps': [
        dict(n=i, **s) for i, s in enumerate(steps, 1)], 'leaves': leaves or {}, 'uses_crafted_slot': crafted,
        'uses_desecrated_slot': desecrated, 'makes_fractured': fractured, 'blocks_after': list(never_after), 'stop_rule': stop,
        'rule_status': status, 'evidence_cases': list(cases), 'unconfirmed': list(unconfirmed)}


tpl('T01_magic_two_mods', '흰 베이스에서 마법 1+1 만들기',
    '싸게 시작할 때. 목표 옵션이 하나라도 붙은 마법 아이템을 직접 뽑을 때.',
    {'rarity': ['Normal'], 'item_level_min': '목표 옵션 레벨과 오브 최소 레벨(상위 44, 완벽한 70) 중 큰 값'},
    [step('흰 아이템에 진화의 오브를 써서 옵션 1개를 붙여요.', ['{transmute}'],
          ok='목표 옵션 그룹이면 2단계', fail=[('목표가 아님', '저자본: 버리고 다음 흰 베이스. 비싼 베이스: 소멸 1개로 비우고 확장으로 다시')]),
     step('반대쪽 칸에 확장의 오브로 1개 더 붙여요. 확장은 비어 있는 쪽에만 붙어요(접두 1 + 접미 1).', ['{augment}'],
          ok='둘 다 쓸 만하면 희귀로 올리기(T02 또는 T03)',
          fail=[('첫 옵션만 좋음', '두 번째 옵션은 나중에 지울 재료로 두고 진행. 비싼 베이스면 3단계'), ('첫 옵션도 등급이 낮음', '이 베이스는 여기서 멈춤')]),
     step('(비싼 베이스일 때) 소멸의 오브로 한 줄 지우고 확장의 오브로 다시 붙이기를 반복해요. 완벽한 확장은 최소 옵션 레벨이 70이라, 50인 완벽한 엑잘보다 높은 등급을 이 단계에서 잡기 쉬워요.',
          ['Orb of Annulment', '{augment}'], ok='둘 다 목표면 희귀로', fail=[('소멸이 좋은 줄을 지움', '확장으로 그 자리부터 다시'), ('둘 다 지워야 함', '남은 한 줄도 소멸로 지우고 진화부터')], can_lose='두 줄 중 하나 무작위')],
    leaves={'rarity': 'Magic', 'mods': 2}, stop='베이스 10개 안에 목표 옵션이 안 나오면, 그 옵션이 붙은 마법 베이스를 사는 값과 비교해요.',
    cases=['w2-body-warlord-arkk-01', 'boot-es-horror-roguemonk-01', 'amulet-melee4-spirit-life-real-01'])

tpl('T02_essence_to_rare', '에센스로 희귀 만들기(확정 옵션 1개)',
    '목표 옵션 중 하나가 하급/일반/상위 에센스로 확정될 때. 저자본의 기본 출발.',
    {'rarity': ['Magic'], 'crafted_mods_max': 0, 'open_side': '에센스 옵션 쪽', 'same_group_absent': True},
    [step('마법 아이템에 {essence}를 써요. 희귀가 되면서 에센스 옵션이 확정으로 붙어요.', ['{essence}'],
          ok='수치가 낮아도 진행하고 마지막에 신성한 오브로 다듬기',
          fail=[('같은 종류 옵션이 이미 있음', '이 에센스는 쓰지 말고 T03(제왕)으로')])],
    leaves={'rarity': 'Rare', 'crafted_mods': 1}, crafted=1, never_after=['합금', '완벽한 에센스', '심연·공포 등 특수 에센스(아스트리드 룬이 없으면)'],
    status='player_reported', cases=['bow-phys-fubgun-budget-01', 'sword2h-ronarray-mid-01', 'dagger-phys-lolcohol-01', 'helm-es-fredrik-01', 'belt-batch-low-01'],
    unconfirmed=['상위 에센스 옵션이 제작 옵션 1칸을 쓰는지는 플레이어 보고와 가이드뿐이고 공식 문장은 못 찾음. 게임에서 확인 필요'])

tpl('T03_regal_to_rare', '제왕의 오브로 희귀 만들기(제작 칸 아끼기)',
    '제작 옵션 칸을 나중에 합금·완벽한 에센스·공포 에센스에 쓸 계획일 때.',
    {'rarity': ['Magic'], 'item_level_min': '상위 35 / 완벽한 50'},
    [step('마법 아이템에 {regal}을 써서 무작위 옵션 1개를 더해요.', ['{regal}'],
          ok='목표 옵션이면 T04', fail=[('쓸모없는 옵션', '한 줄은 나중에 지울 재료로 두고 T04. 이미 있던 핵심 옵션까지 약하면 새 베이스')])],
    leaves={'rarity': 'Rare', 'crafted_mods': 0}, cases=['boot-es-horror-roguemonk-01', 'amulet-melee4-spirit-life-real-01'])

tpl('T04_exalt_fill_reserve', '빈칸 채우기 + 마지막 칸 예약',
    '희귀 아이템에 빈칸이 있을 때. 훼손·합금에 쓸 칸을 먼저 정하고 나머지만 채워요.',
    {'rarity': ['Rare'], 'open_slots_min': 1, 'item_level_min': '상위 35 / 완벽한 50'},
    [step('마지막에 쓸 칸(훼손 옵션이 붙을 쪽)을 먼저 정하고 그 쪽 1칸을 비워 둬요. 그 쪽이 이미 꽉 찼으면 반대쪽 1칸을 비워요. 다음이 분열의 오브(T09)면 옵션 4개에서 멈춰요.', ok='예약 칸 말고 빈칸이 있으면 2단계',
          fail=[('예약 칸만 남음', '엑잘을 쓰지 말고 바로 훼손(T05)')]),
     step('채울 쪽을 징조로 고정하고 {exalt}를 써요. 두 칸을 채울 땐 상위 찬미의 징조로 한 번에.', ['{exalt}'],
          ['Omen of Sinistral Exaltation 또는 Omen of Dextral Exaltation', 'Omen of Greater Exaltation (2칸일 때)'],
          ok='목표 옵션이면 반복', fail=[('쓸모없는 옵션', 'T08로 그 쪽만 다시. 아직 분열 옵션이 없고 분열의 오브를 쓸 계획도 없으면 T10으로 징표 표시. 예약 칸은 그대로')])],
    leaves={'open_slots': 1}, stop='예약 칸만 남으면 멈춰요.', cases=['bow-phys-fubgun-budget-01', 'body-es-spirit-heart-of-ice-01', 'user-pearl-ring-01'],
    status='game_text')

tpl('T05_desecrate_finish', '훼손으로 마지막 칸 채우기',
    '목표가 군주 전용 옵션이거나, 후보 3개 중 고르는 방식이 엑잘보다 나을 때.',
    {'rarity': ['Rare'], 'desecrated_mods_max': 0},
    [step('붙일 쪽을 강령술 징조로 고정해요. 무기·장신구면 원하는 군주의 징조도 같이 켜요. 방어구에는 군주 징조가 안 들어요.', (),
          ['Omen of Sinistral Necromancy 또는 Omen of Dextral Necromancy', '{lord_omen}'], ok='그 쪽에 빈칸이 있으면 2단계',
          fail=[('그 쪽이 꽉 찼고 반대쪽에 빈칸이 있음(제작 옵션을 넣으며 지워진 쪽 등)', '반대쪽에 훼손하기. 단, 훼손 목표가 그 쪽 전용이면 아래 줄로'), ('꽉 찼고 버릴 줄이 있음', '좌/우측 소멸로 그 줄을 먼저 지우기(같은 쪽 좋은 줄도 후보라 위험을 비교)'), ('꽉 찼고 전부 좋은 줄', '훼손하지 말고 여기서 완성')]),
     step('{bone}을 써요. 그 쪽이 비어 있으면 아무것도 안 지워지고, 꽉 찼으면 그 쪽 옵션 1개가 무작위로 지워져요.', ['{bone}'],
          ok='미공개 훼손 옵션 1개', fail=[('꽉 찬 쪽에서 목표 옵션이 지워짐', '그 옵션을 다시 붙일 수 있는지 먼저 보고(에센스·합금이면 다시 가능), 아니면 여기서 멈춤')],
          can_lose='그 쪽이 꽉 찼을 때만 그 쪽 옵션 1개 무작위(분열 옵션은 제외)'),
     step('영혼의 우물에서 후보 3개 중 고르기. 비싼 아이템이면 공개 전에 심연의 메아리의 징조를 켜서 한 번 다시 볼 수 있게 해요.', (),
          ['Omen of Abyssal Echoes (선택)'], ok='목표면 끝',
          fail=[('3개 다 별로', '메아리로 한 번 더'), ('메아리도 실패', '빛의 징조 + 소멸의 오브로 훼손 옵션만 지우고 1단계부터(T05R)'),
                ('빛의 징조 값이 완성품 차액보다 큼', '그대로 판매하거나 사용')])],
    leaves={'desecrated_mods': 1}, desecrated=1, stop='빛의 징조까지 두 번 실패하면 그때까지 쓴 값과 완제품 값을 비교해요.',
    cases=['bow-phys-fubgun-budget-01', 'helm-es-fredrik-01', 'staff-allspell-mirror-01', 'user-pearl-ring-01', 'dagger-phys-lolcohol-01'],
    unconfirmed=['미공개 훼손 옵션으로 한쪽 칸을 먼저 막고 상위 찬미로 반대쪽 두 줄을 노리는 순서는 글 1곳(poe2tools)에만 있음', '군주 전용 옵션과 일반 옵션이 섞여 나오는 비율', '군주 징조를 화살통에 쓸 수 있는지(설명은 무기 또는 장신구)', '집중구·방패에 갈비뼈가 되는지는 분류로 추정'])

tpl('T05R_abyss_retry', '훼손 실패 복구(4가지 길)',
    '훼손 옵션이 별로일 때 무엇을 지우고 다시 할지 고르는 표.',
    {'rarity': ['Rare'], 'desecrated_mods_min': 1},
    [step('A. 빛의 징조 + 소멸의 오브: 훼손 옵션만 정확히 지워요. 가장 안전하고 비싸요.', ['Orb of Annulment'], ['Omen of Light'], ok='T05를 다시',
          can_lose='훼손 옵션만'),
     step('B. 그 쪽에서 지워질 수 있는 옵션이 훼손 옵션뿐이면(나머지가 분열, 다른 쪽은 결정화 징조로 보호) 싼 합금·완벽한 에센스로 바꿔 끼우고 다시 훼손해요.',
          ['Runic Alloy 또는 그 부위의 싼 제작 옵션'], ['Omen of Sinistral Crystallisation 또는 Omen of Dextral Crystallisation'], ok='제작 옵션이 붙으면 같은 쪽으로 T05 다시',
          fail=[('제작 옵션이 이미 있음', '이 길은 못 써요. A로')], can_lose='그 쪽의 분열되지 않은 옵션 1개'),
     step('C. 분열 옵션이 없는 아이템이면 훼손 옵션에 제련의 징표를 찍어요. 훼손 칸이 비어서 다시 훼손할 수 있어요.', ['{mark}'], ok='T05 다시. 여러 번 실패해도 표시만 늘리고, 재련은 맨 끝에 한 번만(T10)',
          fail=[('다음 뼈가 찍어 둔 징표를 지움', '징표를 다시 찍기. 그래서 마지막 빈칸은 엑잘로 채우지 말고 두 번째 뼈까지 비워 두기'), ('실패한 줄이 접미이고 전용 접미도 괜찮음', '첫 표시만 피 약병으로(아이템당 1개), 다음부터는 제련의 징표')], can_lose='없음(표시한 줄만 바뀜). 꽉 찬 쪽에 뼈를 쓰면 찍어 둔 징표도 지워질 수 있음'),
     step('D. 소멸의 오브 + 좌/우측 소멸 징조: 싸지만 같은 쪽 좋은 옵션이 지워질 수 있어요.', ['Orb of Annulment'],
          ['Omen of Sinistral Annulment 또는 Omen of Dextral Annulment'], ok='훼손 옵션이 지워졌으면 T05 다시', fail=[('좋은 줄이 지워지고 훼손 옵션이 남음', '훼손 옵션이 남아 있으면 다시 훼손할 수 없어요. A로 지우거나, 그 값이 아까우면 여기서 멈춤')], can_lose='그 쪽 옵션 1개 무작위')],
    status='player_reported', cases=['ko-amulet-spirit-loop-01', 'dagger-phys-lolcohol-01', 'staff-allspell-mirror-01'],
    unconfirmed=['공개된 훼손 옵션을 절사가 몇 레벨로 보는지(보고가 서로 다름). 절사로 훼손 옵션만 노리지 않기'])

tpl('T06_crafted_finish', '합금·완벽한 에센스로 확정 옵션 넣기',
    '목표가 합금이나 완벽한/특수 에센스로만 붙거나 확정이 필요할 때.',
    {'rarity': ['Rare'], 'crafted_mods_max': 0, 'mods_min': 1},
    [step('제작 옵션이 이미 있는지 봐요(상위 에센스로 시작했다면 있는 것으로 봐요).', ok='없으면 2단계',
          fail=[('고른 쪽에 좋은 줄 하나뿐임', '먼저 그 쪽에 엑잘로 버릴 줄을 하나 채워서 지워질 후보를 만들기. 좋은 줄이 분열돼 있으면 버릴 줄만 확정으로 지워짐'), ('이미 있음', '아스트리드의 창의성 룬(제작 옵션 +1)을 끼우거나, 기존 제작 옵션을 먼저 지우기')]),
     step('버릴 옵션이 있는 쪽을 결정화 징조로 고정하고 {crafted}을 써요. 무작위 옵션 1개가 지워지고 확정 옵션이 붙어요.', ['{crafted}'],
          ['Omen of Sinistral Crystallisation 또는 Omen of Dextral Crystallisation'],
          ok='확정 옵션 완료', fail=[('그 쪽 좋은 옵션이 지워짐', '지워진 옵션만 T04/T08로 다시. 제작 옵션은 남아 있어요')],
          can_lose='고른 쪽 옵션 1개 무작위(분열 옵션 제외)')],
    leaves={'crafted_mods': 1}, crafted=1, status='official',
    stop='고른 쪽에 버릴 옵션이 없으면 하지 않아요.', cases=['boot-es-horror-roguemonk-01', 'staff-allspell-mirror-01', 'sceptre-puppet-master-alloy-06'],
    unconfirmed=['1.0.1에 새로 생긴 에센스 2종(Bloodbound, Sanguar)도 같은 순서일 것으로 보이지만 제작 기록은 못 찾음', '붙을 쪽이 꽉 찼고 징조 없이 쓸 때 어느 쪽이 지워지는지: 실제 사례에서는 붙을 쪽에서만 지워졌음'])

tpl('T07_chaos_loop', '카오스로 한 줄만 계속 굴리기',
    '분열로 핵심 1줄을 잠갔고 나머지에서 특정 옵션 1개를 노릴 때.',
    {'rarity': ['Rare'], 'fractured_mods_min': 1},
    [step('분열 옵션 + 옵션 1개만 남을 때까지 소멸의 오브로 비워요.', ['Orb of Annulment'], ok='지워질 줄이 1개뿐이면 2단계', can_lose='분열 옵션 말고 전부'),
     step('카오스 오브를 반복해요. 지워질 줄이 하나라서 매번 그 줄만 바뀌어요.', ['{chaos}'], ok='목표 옵션이 나오면 즉시 멈춤. 그 뒤로는 보호 없는 카오스·소멸 금지',
          fail=[('목표가 안 나옴', '정한 예산까지 반복'), ('예산 초과', '그 옵션이 분열된 베이스 값과 비교해서 사기')], can_lose='그 한 줄')],
    stop='시작 전에 카오스 개수 한도를 정해요. 확률은 공개값이 없어서 기대 횟수는 미확인이에요.',
    cases=['staff-allspell-mirror-01', 'amulet-melee4-spirit-life-real-01', 'amulet-spell4-spirit-01'], status='official')

tpl('T08_side_repair', '한쪽만 고치기(말소·절사·소멸)',
    '옵션 한 줄이 쓸모없고 나머지는 지키고 싶을 때.',
    {'rarity': ['Rare'], 'unwanted_mods_min': 1},
    [step('지울 줄의 쪽과 옵션 레벨을 적어요. 지울 줄이 전체에서 레벨이 가장 낮은 단 하나면 절사가 안전해요.', ok='훼손용으로 비워 둔 칸이 있으면 2C, 없으면 절사 가능할 때 2A, 그 쪽에 버릴 줄만 있을 때 2B',
          fail=[('같은 최저 레벨이 여러 줄', '절사 금지: 그중 무작위로 지워져요')]),
     step('2A. 절사의 징조 + {chaos}: 레벨이 가장 낮은 줄을 지우고 새 줄을 붙여요.', ['{chaos}'], ['Omen of Whittling'], ok='목표면 끝',
          fail=[('또 꽝', '새로 붙은 줄이 다시 최저 레벨인지 확인하고 반복')], can_lose='옵션 레벨이 가장 낮은 줄(같은 레벨이면 그중 무작위)'),
     step('2B. 좌/우측 말소의 징조 + {chaos}: 고른 쪽에서만 지워요. 새 줄은 빈칸이 있으면 반대쪽에도 붙을 수 있으니 양쪽이 꽉 찼을 때 써요.', ['{chaos}'], ['Omen of Sinistral Erasure 또는 Omen of Dextral Erasure'], ok='목표면 끝',
          fail=[('좋은 줄이 지워짐', '그 쪽 목표 수를 다시 세고 예산 확인')], can_lose='고른 쪽 옵션 1개 무작위'),
     step('2C. 좌/우측 소멸 징조 + 소멸의 오브로 지운 뒤 T04로 다시 붙여요. 새 옵션 등급을 완벽한 엑잘로 고를 수 있어요.', ['Orb of Annulment', '{exalt}'],
          ['Omen of Sinistral Annulment 또는 Omen of Dextral Annulment'], ok='T04로', fail=[('좋은 줄이 지워짐', '그 줄은 T04로 다시. 같은 쪽에 좋은 줄이 둘 이상 남아 있으면 더 지우지 말고 값을 비교')], can_lose='고른 쪽 옵션 1개 무작위')],
    status='official', cases=['staff-allspell-mirror-01', 'amulet-melee4-spirit-life-real-01'],
    unconfirmed=['공개된 훼손 옵션이 절사 대상 계산에 어떻게 들어가는지'])

tpl('T09_fracture_lock', '분열의 오브로 핵심 옵션 잠그기',
    '비싼 핵심 옵션 1개를 확보했고 나머지를 반복해서 굴릴 때(고자본 이상).',
    {'rarity': ['Rare'], 'fracturable_mods_min': 4, 'fractured_mods_max': 0, 'desecrated_counts': False},
    [step('핵심 옵션 수치를 먼저 신성한 오브로 올려요. 분열된 뒤에는 바꿀 수 없어요.', ['Divine Orb'], ok='2단계', fail=[('핵심 수치가 떨어짐', '되돌릴 수 없어요. 2~3개까지만 다시, 그래도 낮으면 그 수치로 분열할지 새로 할지 결정')]),
     step('분열 가능한 옵션이 정확히 4개인지 세요. 훼손 옵션은 안 세요. 5~6개면 확률이 1/5, 1/6로 떨어져요.', ok='정확히 4개면 3단계',
          fail=[('3개 이하', 'T04로 4개까지만 채우기'), ('5개 이상', '필요 없는 줄을 T08로 지우기(지키는 줄이 위험하면 그대로 1/5로)')]),
     step('분열의 오브를 써요. 분열 가능한 옵션 중 하나가 무작위로 잠겨요. 비싼 아이템이면 바로 앞에 T19로 미리 봐요.', ['Fracturing Orb'], ok='핵심이 잠기면 T07',
          fail=[('다른 줄이 잠김', '잠긴 줄도 쓸 만하면 다른 목표로 완성, 아니면 판매. 되돌릴 수 없어요')])],
    leaves={'fractured_mods': 1}, fractured='무작위 1개', never_after=['제련의 징표', '피의 징표'],
    stop='핵심이 이미 분열된 베이스 값이 (베이스 + 오브) × 4보다 싸면 사요.', cases=['staff-allspell-mirror-01', 'amulet-melee4-spirit-life-real-01', 'sceptre-fractured-plus4-spirit-07'],
    unconfirmed=['4개 중 균등하게(1/4) 고르는지는 가이드 설명이고 공식 확률은 없음', '이미 분열된 아이템에 다시 쓸 수 없다는 건 가이드 설명뿐'])

tpl('T10_forgemark_repair', '제련의 징표로 꽝 옵션 한꺼번에 바꾸기',
    '좋은 줄은 그대로 두고 꽝 1~3줄만 바꾸고 싶을 때. 아이템당 재련은 한 번뿐이에요.',
    {'rarity': ['Rare'], 'fractured_mods_max': 0, 'item_level': '기본 징표는 아이템 레벨 64 이하만, 상위 35 이상, 완벽한 50 이상'},
    [step('남길 줄과 바꿀 줄을 정해요. 분열 가능한 아이템이면 T09 계획과 겹치지 않는지 먼저 확인해요(둘 중 하나만 가능).', ok='2단계',
          fail=[('미공개 훼손 옵션이 있음', '재련 전에 먼저 공개하기. 꽝이면 그 줄도 같이 표시(재련 뒤에 꽝이 나오면 못 고침)'), ('흔한 꽝(생명력·마나 등)이 이미 붙어 있음', '그 줄은 표시하지 말고 남기기. 같은 그룹은 재련 결과로 다시 안 나와서 후보가 줄어요'), ('이미 분열 옵션 있음', '징표 불가. T08로'), ('나중에 분열의 오브를 쓸 계획', '징표를 찍지 않기')]),
     step('바꿀 줄마다 {mark}를 찍어요. 철은 무기·화살통, 가죽은 방어구·허리띠, 금은 목걸이·반지용이에요. 몇 개든 표시할 수 있고, 표시만으로는 아직 안 바뀌어요.', ['{mark}'], ok='모두 표시한 뒤 바로 3단계(재련 전에 카오스·소멸·뼈를 쓰면 징표가 지워질 수 있음)', can_lose='표시한 줄'),
     step('제련 작업대에서 한 번에 재련해요. 표시한 줄이 전부 분열 옵션으로 바뀌고 다시 못 바꿔요.', ok='남은 빈칸은 T04/T05로',
          fail=[('바뀐 줄도 꽝', '그 줄은 영구예요. 남은 칸으로 완성하거나 판매')])],
    fractured='표시한 줄 전부', never_after=['다른 징표', '분열의 오브(가이드 설명)', '균열의 에센스(확인 안 됨)'],
    status='player_reported', stop='꽝이 1줄이고 그 줄이 최저 레벨이면 T08의 절사가 더 쌀 수 있어요.',
    cases=['ko-amulet-spirit-loop-01', 'boot-doublefrac-es-01', 'dagger-phys-lolcohol-01', 'w2-body-warlord-arkk-01'],
    unconfirmed=['새 옵션이 표시한 줄과 같은 쪽(접두/접미)에 붙는다는 건 사례와 가이드로만 확인', '마법 아이템에 찍을 수 있는지 자료가 갈림'])

tpl('T11_bloodmark_finish', '피의 징표로 전용 접미 넣기',
    '피 약병 전용 접미(출혈, 피부패, 군림기 부여 등)가 목표일 때.',
    {'rarity': ['Rare'], 'fractured_mods_max': 0, 'item_level_min': 65, 'bloodmarks_max': 0},
    [step('바꿀 접미 1줄에 {bloodvial}을 찍어요. 접미만 되고 아이템당 1개예요.', ['{bloodvial}'], ok='꽝 접두·접미에 제련의 징표도 같이 찍고 한 번에 재련',
          fail=[('분열 옵션이 이미 있음', '사용 불가')], can_lose='표시한 접미'),
     step('재련해요. 그 약병의 전용 옵션 중 하나가 분열 옵션으로 붙어요.', ok='남은 칸 완성', fail=[('원하지 않는 전용 옵션', '영구라서 새 베이스로. 시작 전에 베이스 값 × 여러 번을 예산에 넣기')])],
    fractured='표시한 접미', never_after=['다른 징표', '분열의 오브'], cases=['body-es-spirit-heart-of-ice-01', 'dagger-phys-lolcohol-01'],
    stop='약병 전용 옵션이 몇 개인지 세서, 그 개수만큼 베이스를 준비할 수 없으면 완성품을 사요.', unconfirmed=['전용 옵션끼리의 확률'])

tpl('T12_upgrade_mark_campaign', '업그레이드 징표(+1 등급, 아이템 레벨 35 이하)',
    '1~2막 장비를 올릴 때. 스킬 레벨처럼 낮은 아이템 레벨에서도 붙는 옵션이 핵심이면, 엔드게임용으로 일부러 35 이하 장갑을 골라 쓰기도 해요.',
    {'rarity': ['Magic', 'Rare'], 'item_level_max': 35, 'fractured_mods_max': 0},
    [step('올릴 옵션에 {upgrade_mark}를 찍고 재련해요. 그 옵션이 한 등급 올라가요.', ['{upgrade_mark}'], ok='끝', fail=[('이미 최고 등급', '쓰지 않기')])],
    fractured='표시한 줄', cases=['sceptre-campaign-resin-05', 'ko-gloves-upgrade-mark-01'],
    unconfirmed=['마법 아이템에 되는지 자료가 갈림'])

tpl('T13_abyssal_mark', '심연의 에센스 표식으로 높은 등급 훼손 노리기',
    '훼손이 지울 줄을 확정하고, 더 높은 등급 훼손 옵션을 노릴 때.',
    {'rarity': ['Rare'], 'crafted_mods_max': 0, 'desecrated_mods_max': 0},
    [step('결정화 징조로 버릴 쪽을 고정하고 심연의 에센스를 써서 "심연 군주의 표식" 줄을 만들어요.', ['Essence of the Abyss'],
          ['Omen of Sinistral Crystallisation 또는 Omen of Dextral Crystallisation'], can_lose='고른 쪽 옵션 1개 무작위',
          fail=[('제작 옵션이 이미 있음', '사용 불가. 상위 에센스로 시작한 아이템은 이 길을 못 써요(아스트리드 룬 제외)')]),
     step('뼈를 써요. 꽉 차 있어도 표식이 항상 대신 지워지고, 같은 자리에 더 높은 등급의 미공개 훼손 옵션이 붙어요.', ['{bone}'], ok='영혼의 우물에서 공개',
          fail=[('3개 다 별로', 'T05R의 A')], can_lose='표식 줄만')],
    crafted=0, desecrated=1, cases=['m-abyss-mark-01', 'mace2h-abyss-aftershock-rb'],
    unconfirmed=['"더 높은 등급"이 얼마나 높은지 수치 없음', '덫은 심연의 에센스 대상 목록에 없음'])

tpl('T14_breach_quality', '균열의 에센스 + 기폭제로 핵심 수치 키우기(반지·목걸이)',
    '반지·목걸이에서 품질로 핵심 옵션 수치를 키우거나, 촉진 찬미로 원하는 종류를 당길 때.',
    {'slots': ['ring', 'amulet'], 'rarity': ['Rare'], 'crafted_mods_max': 0},
    [step('버릴 접두가 있는 쪽을 결정화 징조로 고정하고 균열의 에센스를 써요. 분열로 핵심을 잠갔다면 카오스 반복(T07) 전에 해요: 이때는 다른 접두가 아직 꽝이에요. 최대 품질 +20%가 제작이면서 분열된 접두로 붙어요.', ['Essence of the Breach'],
          ['Omen of Sinistral Crystallisation'], can_lose='고른 쪽 옵션 1개 무작위(분열 제외)',
          fail=[('분열 옵션이 접두 핵심이고 버릴 접두가 없음', '먼저 접두를 하나 채워 지울 재료 만들기')]),
     step('붙이고 싶은 종류의 기폭제로 품질을 올리고, 촉진하는 찬미의 징조 + {exalt}. 품질이 전부 소모되면서 그 종류가 더 잘 나와요.', ['{catalyst}', '{exalt}'],
          ['Omen of Catalysing Exaltation', 'Omen of Sinistral Exaltation 또는 Omen of Dextral Exaltation'], ok='목표면 다음 칸',
          fail=[('다른 옵션', 'T08로 그 쪽만 고치고 기폭제부터 다시')]),
     step('촉진 찬미를 다 끝낸 뒤에, 마지막으로 핵심 옵션 종류의 기폭제로 품질을 다시 채워요. 먼저 채우면 촉진 찬미가 전부 써 버려요.', ['{catalyst}'], ok='끝')],
    crafted=1, fractured='최대 품질 줄', never_after=['제련의 징표', '피의 징표', '다른 제작 옵션'],
    cases=['amulet-melee4-spirit-life-real-01', 'amulet-spell4-spirit-01', 'ring-breach-triple-ele-01'],
    unconfirmed=['촉진하는 찬미가 확률을 얼마나 올리는지 공개값 없음'])

tpl('T15_alloy_desecrate_loop', '합금 ↔ 훼손 반복(빛의 징조 없이)',
    '한쪽이 분열 2줄 + 자유 1줄일 때, 그 자유 1줄만 계속 훼손으로 바꾸고 싶을 때.',
    {'rarity': ['Rare'], 'side_state': '노리는 쪽: 분열 2줄 + 훼손 1줄(꽉 참)', 'crafted_mods_max': 0},
    [step('그 쪽에 붙는 싼 합금(목걸이·반지·허리띠 접두: 룬 합금)을 써요. 지울 수 있는 줄이 훼손 옵션뿐이라 그 줄만 바뀌어요.', ['Runic Alloy'],
          ok='2단계', can_lose='그 쪽 자유 1줄(훼손 옵션)', fail=[('그 쪽이 꽉 차지 않음', '반대쪽이 지워질 수 있으니 결정화 징조를 켜기')]),
     step('좌/우측 강령술 징조 + 뼈. 이번엔 합금 줄이 지워지고 새 훼손 옵션이 붙어요.', ['{bone}'],
          ['Omen of Sinistral Necromancy 또는 Omen of Dextral Necromancy'], ok='목표면 끝', fail=[('꽝', '1단계로 반복')], can_lose='합금 줄')],
    desecrated=1, status='player_reported', cases=['ko-amulet-spirit-loop-01', 'amulet-proj3-reforge-loop-real-01'],
    stop='1회 비용 × 정한 횟수. 작성자는 20~25회를 예상했지만 확인된 확률은 아니에요.')

tpl('T16_putrefaction', '부패의 징조로 한 번에 도박', '버릴 희귀 베이스가 있고 결과를 도박해도 될 때. 싼 최상위 베이스 여러 개로 하는 방식이 많아요.', {'rarity': ['Rare']},
    [step('품질 20%와 소켓을 먼저 끝내요. 이 방법은 끝나면 타락이라 뒤에는 못 해요.', ['{quality_currency}', "Artificer's Orb"], ok='2단계'),
     step('부패의 징조를 켜고 뼈를 써요. 모든 옵션이 최대 6개의 미공개 훼손 옵션으로 바뀌고 아이템이 타락해요.', ['{bone}'], ['Omen of Putrefaction'],
          ok='하나씩 공개하고 끝', fail=[('꽝', '타락이라 더 못 고쳐요. 판매 또는 버리기')], can_lose='옵션 전부')],
    desecrated=1, cases=['boot-putrefaction-01'], stop='완성 중인 아이템에는 절대 쓰지 않아요.', never_after=['모든 제작(타락)'])

tpl('T17_quality_sockets', '품질·소켓·룬 마무리', '옵션이 끝났을 때(품질은 베이스 단계에서 먼저 해도 돼요).', {'corrupted': False},
    [step('품질 20%까지. 최대 품질이 높은 특출난(Exceptional) 베이스면 그 한도까지.', ['{quality_currency}'], ok='소켓'),
     step('소켓을 한도까지 뚫어요. 몸통·양손 무기 2개, 그 밖의 방어구·한손 무기·마법봉 1개.', ["Artificer's Orb"], ok='룬'),
     step('목표 피해·저항에 맞는 룬을 끼워요. 팔 아이템이면 비워 두는 게 나을 수 있어요.', ['{rune}'], ok='완벽한 룬이 목표면 4단계, 아니면 끝'),
     step('(선택) 상위 룬을 끼운 뒤 일품 룬으로 완벽한 룬으로 올려요. 완벽한 룬을 바로 사는 값과 비교해서 싼 쪽으로.', ['Masterwork Rune'], ok='끝'),
     step('(고자본, 선택) 모든 제작이 끝난 뒤 바알 주입기로 품질 한도를 넘겨요(최대 +10%).', ["Vaal Blacksmith's Infuser 등 부위별 바알 주입기"], ok='원하는 품질에서 멈춤',
          fail=[('타락함', '옵션은 남지만 더 제작할 수 없음')], can_lose='옵션은 안 지워지고, 타락하면 제작이 끝남')],
    status='guide', cases=['boot-es-horror-roguemonk-01', 'm-quality-socket-01', 'dagger-eclipse-lazyexile-01'], unconfirmed=['바알 주입기의 타락 확률: 21~29%에서 5~45%라는 표는 플레이어 추정', '셉터에 장인의 오브가 되는지(설명문에 셉터가 없음)'])

tpl('T18_divine_sanctify', '신성한 오브·축성 마무리', '옵션 종류와 등급이 전부 끝났을 때.', {'rarity': ['Rare'], 'corrupted': False},
    [step('신성한 오브로 수치를 올려요. 분열된 줄은 안 바뀌어요.', ['Divine Orb'], ok='충분하면 멈춤', fail=[('핵심 수치가 떨어짐', '되돌릴 수 없어요. 2~3개를 한도로')]),
     step('(고자본 이상, 선택) 축성의 징조 + 신성한 오브: 각 옵션 값에 0.78~1.22를 곱해요. 이후 아무 제작도 못 해요.', ['Divine Orb'], ['Omen of Sanctification'],
          ok='끝', fail=[('핵심 스킬 레벨이 내려감', '되돌릴 수 없음')], can_lose='옵션은 안 지워지지만 값이 내려갈 수 있음')],
    status='official', cases=['ko-weapon-sanctify-levels-01'], never_after=['모든 제작(축성)'], stop='복제(칼란드라의 거울)할 아이템은 축성 전에 멈춰요.',
    unconfirmed=['스킬 레벨 +4가 +5가 되는 비율(플레이어 느낌 약 1/10, 표본 없음)'])

tpl('T19_hinekora_preview', '히네코라의 머리카락으로 미리 보기', '한 번 실패하면 손해가 큰 비싼 아이템(미러급).', {'rarity': ['Magic', 'Rare'], 'corrupted': False},
    [step('쓸 징조를 먼저 켜고 히네코라의 머리카락을 써요. 다음에 쓸 화폐의 결과를 올려 보면 미리 볼 수 있어요.', ["Hinekora's Lock"], ok='좋은 결과가 보이는 화폐를 바로 사용',
          fail=[('어느 화폐도 별로', '제일 싼 화폐로 소모하고 멈춤'), ('자물쇠를 건 뒤 품질·소켓·룬을 만짐', '미리보기가 사라져요. 그런 작업은 먼저 끝내기')])],
    status='official', cases=['m-hinekora-01'], unconfirmed=['훼손과 축성 결과도 미리 보이는지'])

tpl('T20_vaal', '바알 오브 타락 마무리', '이미 다 쓴 아이템이고 더 제작하지 않을 때. 그 전에 품질·소켓·향유(T31)·룬벼림(T32)·유동체(T27)를 끝내요.', {'corrupted': False},
    [step('바알 오브를 써요. 결과 목록은 가이드 자료뿐이에요: 변화 없음, 옵션 일부 변경, 타락 부여 옵션, 소켓/품질 초과.', ['Vaal Orb'], ok='끝',
          fail=[('좋은 줄이 바뀜', '되돌릴 수 없음'), ('부여 옵션만 아쉬움', 'T33으로 한 번 더(파괴될 수 있음)')], can_lose='옵션 일부(결과에 따라)')],
    status='guide', cases=['m-corrupt-01', 'charm-flask-vaal-01'], never_after=['모든 제작(타락)'], stop='같은 완성품이 하나 더 있을 때만 해요.',
    unconfirmed=['결과별 확률(공개값 없음)'])

tpl('T21_jewel', '주얼 만들기(접두 2 + 접미 2)', '일반 희귀 주얼. 필수 옵션 하나가 붙은 싼 희귀 주얼을 여러 개(5개쯤) 사서 4단계부터 하는 방법도 있어요.', {'rarity': ['Normal', 'Magic', 'Rare'], 'limits': [2, 2]},
    [step('진화 → 확장으로 접두 1 + 접미 1. 둘 다 필요한 줄이 아니면 다음 주얼.', ['{transmute}', '{augment}'], ok='2단계', fail=[('한쪽만 좋음', '소멸 1개로 비우고 확장 다시, 또는 새 주얼')]),
     step('제왕의 오브로 희귀.', ['Regal Orb'], ok='목표면 4단계, 아니면 3단계', fail=[('꽝이 붙음', '3단계에서 그 줄만 바꾸기')]),
     step('좌/우측 찬미로 빈 쪽을 채우거나, 말소·절사로 꽝 한 줄만 바꿔요.', ['Exalted Orb', 'Chaos Orb'],
          ['Omen of Sinistral Exaltation 또는 Omen of Dextral Exaltation', 'Omen of Whittling'], can_lose='카오스를 쓸 때만 1줄', fail=[('꽝이 두 줄 이상', '더 넣지 말고 새 주얼로. 실패한 주얼이 3개 모이면 T30')]),
     step('마지막 한 줄은 액화 감정(제작 옵션 확정) 또는 보존된 두개골 훼손(후보 3개) 중 하나로.', ['{liquid_emotion}', 'Preserved Cranium'], ok='기폭제로 품질',
          fail=[('제작 옵션이 이미 있음', '두개골로')], can_lose='액화 감정은 무작위 1줄')],
    status='game_text', cases=['jewel-emotion-mid-01', 'jewel-emerald-low-01', 'jewel-bloodstone-low-01'], stop='필요한 두 줄 주얼은 싸게 거래돼서, 3줄부터만 만들 가치가 있는지 봐요.',
    unconfirmed=['강력한 액화 경멸(칸 +1)을 이미 분열 옵션이 있는 주얼에 쓸 수 있는지'])

tpl('T22_flask_charm', '플라스크·호신부(마법 1+1)', '생명력·마나 플라스크와 호신부.', {'rarity': ['Normal', 'Magic']},
    [step('흰 상태에서 유리 직공의 방울로 품질 20%.', ["Glassblower's Bauble"], ok='2단계'),
     step('진화 → 확장.', ['{transmute}', '{augment}'], ok='둘 다 목표면 끝', fail=[('하나만 좋음', '소멸 1개 → 확장. 소멸이 좋은 줄을 지울 확률이 있으니 싼 플라스크면 새로')],
          can_lose='소멸을 쓸 때 두 줄 중 하나'),
     step('(선택) 바알 오브로 최대 23% 품질 도박.', ['Vaal Orb'], ok='끝', fail=[('변화가 나쁨', '새로 제작')], can_lose='결과에 따라')],
    status='guide', cases=['flask-life-low-01', 'charm-flask-vaal-01'], stop='희귀 등급이 없어서 두 줄이면 완성이에요. 고자본·미러급 제작 단계가 따로 없어요.')

tpl('T23_astrid_double_crafted', '아스트리드의 창의성으로 제작 옵션 2개', '상위 에센스 옵션을 유지하면서 완벽한 에센스나 합금을 또 쓰고 싶을 때.',
    {'rarity': ['Rare'], 'free_socket_min': 1},
    [step('소켓을 뚫고 아스트리드의 창의성 룬을 끼워요. 제작 옵션 한도가 1 늘어요.', ["Artificer's Orb", "Astrid's Creativity"], ok='2단계',
          fail=[('다른 장비에 이미 끼움', '캐릭터당 1개라서 이 길은 못 써요')]),
     step('결정화 징조로 버릴 쪽을 고정하고 {crafted}을 써요.', ['{crafted}'], ['Omen of Sinistral Crystallisation 또는 Omen of Dextral Crystallisation'], ok='끝',
          fail=[('좋은 줄이 지워짐', '그 줄만 T04로, 확정 에센스였다면 같은 에센스를 다시')], can_lose='고른 쪽 옵션 1개 무작위')],
    crafted=2, status='player_reported', cases=['bow-phys-fubgun-budget-01', 'sword2h-ronarray-mid-01', 'sceptre-puppet-master-alloy-06'],
    unconfirmed=['룬을 나중에 바꾸거나 덮으면 두 번째 제작 옵션이 어떻게 되는지'])

tpl('T24_buy_semi_finished', '반제품 사서 시작(반대로 중간 단계에서 팔기)', '핵심 2~3줄이 이미 붙은 마법/희귀 아이템이 재료비보다 쌀 때(대부분의 중자본 이상).',
    {'rarity': ['Magic', 'Rare'], 'corrupted': False},
    [step('핵심 옵션 + 빈칸이 있는 아이템을 찾아요. 확인할 것: 아이템 레벨, 제작 옵션 유무, 분열 옵션 유무, 훼손 옵션 유무, 빈 쪽.', ok='남은 단계만 계산해서 진행',
          fail=[('타락/축성됨', '제작 불가라 완제품으로만 판단'), ('제작 옵션이 이미 있음', '합금·완벽한 에센스 계획을 빼거나 아스트리드 룬 계산'),
                ('원치 않는 분열 옵션', '징표를 못 쓰고 그 줄은 영구')]),
     step('파는 쪽이면 단계마다(마법 두 줄, 핵심 한 줄 분열, 세 줄 완성) 지금 팔 때의 값과 다음 단계의 재료비를 비교해요.', ok='파는 값이 더 크면 여기서 판매')],
    status='guide', cases=['sword2h-ronarray-mid-01', 'bow-phys-fubgun-budget-01', 'user-pearl-ring-01'])

tpl('T25_rune_first', '룬으로 옵션 풀 먼저 열기',
    '목표가 특정 룬을 끼워야만 붙는 옵션일 때(장갑 투사체 스킬 레벨 등). 접미 한도를 1 늘리는 세를의 승리도 접미를 채우기 전에 끼워요.', {'rarity': ['Normal', 'Magic', 'Rare'], 'corrupted': False},
    [step('소켓이 없으면 장인의 오브로 뚫고, 옵션을 굴리기 전에 {rune}을 먼저 끼워요. 그때부터 그 룬의 옵션이 후보에 들어와요.', ["Artificer's Orb", '{rune}'], ok='다음 템플릿으로',
          fail=[('빈 소켓이 없음', '이 룬들은 한번 끼우면 빼거나 바꿀 수 없어요. 소켓이 빈 베이스로 새로 시작'), ('타락/축성됨', '이 룬은 못 끼워요. 새 베이스')],
          can_lose='없음(소켓 1칸을 영구히 써요)')],
    status='data_and_guides', cases=['glove-proj2-spark-ap-01', 'glove-proj2-bow-ap-01', 'w2-gloves-proj2-kolr-01', 'glove-proj2-gf-01'],
    unconfirmed=['룬으로 열린 옵션이 축성 대상이 되는지', '분열은 된다는 플레이어 가이드만 있음(공식 문장 없음)'])

# ---- added by the method review (2026-12-28): ways that go around in 1.0.x and had no template
FLUX = 'Blazing Flux(화염) / Chilling Flux(냉기) / Crackling Flux(번개) / Void Flux(카오스)'

tpl('T26_bulk_double_fracture', '싼 베이스 여러 개로 이중 분열부터(장의사 방식)',
    '베이스가 싸고 흔하며, 핵심 두 줄이 어느 쪽에 붙는지 정해졌을 때. 분열의 오브 없이 두 줄을 한꺼번에 잠그는 게 목적이에요. 비싼 베이스에는 쓰지 않아요.',
    {'rarity': ['Rare'], 'fractured_mods_max': 0, 'corrupted': False, 'item_level': '상위 징표 35 이상, 완벽한 징표 50 이상. 원하는 최고 등급이 붙는 레벨(보통 82)'},
    [step('같은 베이스를 여러 개 준비해요(공개된 장화 기록은 8개). 희귀로 올릴 때 비싼 재료는 쓰지 않아요.', ['Orb of Alchemy 또는 싼 희귀 베이스'], ok='2단계',
          fail=[('원치 않는 분열·타락이 있음', '그 베이스는 빼기')]),
     step('표시하지 않을 자리에 흔한 꽝(생명력·마나·재생 등)을 남기거나 채워요. 같은 그룹은 재련으로 다시 안 나와서 후보가 줄어요. 훼손 옵션이 있으면 먼저 공개해요.', ['Exalted Orb', '{bone}'], ok='3단계'),
     step('목표에 맞춰 두 줄을 표시해요: 접두 1 + 접미 1(장화), 또는 접두 2(무기·목걸이). 둘 다 표시한 뒤에 재련해야 해요.', ['{mark}', '{mark}'], ok='4단계', can_lose='표시한 두 줄'),
     step('재련해요. 아이템당 한 번이고, 두 줄이 새 분열 옵션으로 바뀌어요.', ok='둘 다 목표면 5단계',
          fail=[('둘 다 꽝', '고치지 말고 다음 베이스로'), ('하나만 목표', '한 줄 분열 베이스로 팔거나 계속할지 값 비교. 꽝 줄이 훼손 목표와 같은 쪽에 잠기면 그 쪽 칸이 모자랄 수 있으니 목표 수부터 다시 세기')]),
     step('소멸의 오브로 분열 두 줄 + 자유 한 줄만 남기고, 노릴 일반 옵션이 더 있으면 카오스로 그 한 줄을 굴려요(T07).', ['Orb of Annulment', '{chaos}'], ok='목표가 나오면 카오스 중단', fail=[('목표가 안 나옴', '정한 개수까지만 반복')], can_lose='자유 한 줄'),
     step('훼손할 쪽 1칸만 비우고 남은 칸을 채운 뒤, 제작 옵션 하나(T06)와 훼손(T05)으로 마무리해요. 한쪽이 분열 2줄 + 훼손 1줄이면 T15 반복을 쓸 수 있어요.', ok='끝')],
    fractured='표시한 두 줄', never_after=['다른 징표', '분열의 오브(가이드 설명)'], status='player_reported',
    stop='베이스와 징표 값 × 준비한 개수를 처음부터 총예산으로 잡고, 다 쓰면 두 줄 분열 베이스를 사는 값과 비교해요.',
    cases=['boot-doublefrac-es-01', 'boot-doublefrac-ms35-01', 'ko-boots-reforge-02', 'ko-any-undertaker-loop-01', 'ko-amulet-spirit-loop-01', 'm-reforge-block-01'],
    unconfirmed=['두 줄이 같이 맞을 확률(글마다 있는 숫자는 작성자 계산)', '꽝으로 그룹을 막았을 때 확률이 얼마나 오르는지'])

tpl('T27_flux_resistance', '유동체로 저항 종류 바꾸기',
    '저항 등급은 좋은데 종류가 틀렸을 때. "아무 원소 저항이나 높은 등급"으로 사거나 만든 뒤 필요한 종류로 바꾸는 순서로도 써요.',
    {'rarity': ['Magic', 'Rare'], 'corrupted': False, 'has': '바꿀 원소 저항 옵션 1줄(모든 원소 저항은 대상 아님)'},
    [step('그 유동체가 바꿀 수 있는 저항이 몇 줄인지 세요. 1.0부터는 그중 한 줄만 무작위로 바뀌어요.', ok='한 줄뿐이면 2단계', fail=[('두 줄 이상', '두 번째 저항을 붙이기 전에 먼저 쓰거나, 엉뚱한 줄이 바뀌어도 되는지 확인')]),
     step('필요한 종류의 유동체를 써요: 맹렬한 = 화염, 오싹한 = 냉기, 치직대는 = 번개, 공허 = 카오스.', [FLUX], ok='다음 저항 붙이기 또는 끝',
          fail=[('수치가 낮음', '다른 원소로 바꿨다가 되돌려서 다시 굴리기(같은 유동체를 두 번 쓰면 변화 없음)')], can_lose='원래 저항 종류. 카오스로 바꾸면 유동체로는 되돌릴 수 없음')],
    status='official', cases=['boot-es-horror-roguemonk-01', 'ring-rarity-res-cheap-01', 'amulet-res-life-spirit-low-01'],
    stop='유동체는 싸지만(12-28 기준 원소 약 1.6카오스, 공허 2.5카오스) 저항이 두 줄 이상이면 멈추고 다시 세요.',
    unconfirmed=['바뀐 뒤 등급이 그대로인지: 설명문은 "동등한 옵션"이라고만 하고, 카오스로 바꿀 때 낮은 등급이 올라간다는 글은 옛 패치 기록', '이미 분열되거나 훼손으로 붙은 저항에도 되는지. 분열 전에 먼저 쓰는 게 안전'])

tpl('T28_junk_blocker', '일부러 꽝을 붙여 나쁜 그룹 막고 엑잘',
    '비싼 베이스에 좋은 줄이 이미 있고, 남은 빈칸을 엑잘로 채워야 할 때(고자본).',
    {'rarity': ['Rare'], 'desecrated_mods_max': 0, 'open_slots_min': 2},
    [step('훼손을 먼저 하고, 공개할 때 일부러 가장 자주 나올 꽝(정확도, 필요 없는 피해 종류 등)을 골라요. 같은 그룹은 아이템에 하나만 붙으니 엑잘 후보에서 빠져요.', ['{bone}'], ['Omen of Sinistral Necromancy 또는 Omen of Dextral Necromancy'], ok='2단계',
          fail=[('막을 만한 꽝이 후보에 없음', '이 방법은 접고 고른 옵션 그대로 T04')]),
     step('상위 찬미의 징조와 높은 등급 엑잘로 빈칸을 채워요.', ['{exalt}'], ['Omen of Greater Exaltation'], ok='목표가 다 나오면 3단계', fail=[('꽝이 여러 줄', '여기서 멈추고 판매 값 확인')]),
     step('빛의 징조 + 소멸의 오브로 막아 둔 훼손 옵션만 지우고, 그 자리에 진짜 목표를 훼손으로 붙여요(T05).', ['Orb of Annulment', '{bone}'], ['Omen of Light'], ok='끝', can_lose='막아 둔 훼손 옵션만')],
    desecrated=1, status='guide', cases=['m-reforge-block-01'],
    stop='빛의 징조 값(12월 글들에서 13~17디바인)이 이득보다 크면 하지 않아요. 재련으로 만들 거면 T26의 2단계처럼 일반 옵션으로 막는 쪽이 싸요.',
    unconfirmed=['단계까지 적힌 글은 옛 패치(0.5) 기준이고, 1.0 글은 방법만 짧게 언급', '실제로 얼마나 유리해지는지 수치 없음'])

tpl('T29_genesis_start', '창세수(기원의 나무)에서 뽑아서 시작(반지·목걸이·허리띠)',
    '시전자·소환수 전용 옵션이나 균열 반지·부재 목걸이처럼 일반 제작으로 안 나오는 베이스나 옵션이 목표일 때.',
    {'slots': ['ring', 'amulet', 'belt'], 'materials': '생명의 결실 + Hiveblood(균열에서 모으는 자원)'},
    [step('싼 저레벨 생명의 결실로 창세수의 노드를 먼저 열어요. 노드 여는 데는 결실 레벨이 상관없고, 다시 찍는 건 무료예요.', ['Signet Wombgift(반지) / Ornate Wombgift(목걸이) / Banded Wombgift(허리띠)'], ok='2단계'),
     step('목표에 맞는 갈래(시전자, 소환수, 균열 반지, 특수 목걸이)를 골라요.', ok='3단계'),
     step('높은 레벨 결실로 뽑아요. 결실이 나온 지도 레벨이 아이템 레벨이 돼요(최고 등급은 77~82 이상 필요).', ok='핵심 줄이 있으면 4단계', fail=[('핵심 줄 없음', '팔거나 버리고 다음 결실')]),
     step('그 뒤는 일반 희귀와 같아요: 빈칸 훼손(T05), 기폭제·촉진 찬미(T14), 꽝은 재련 한 번(T10).', ok='끝')],
    status='guide', cases=['belt-minion-genesis-01', 'ring-genesis-caster-01', 'amulet-genesis-absent-01', 'ring-genesis-minion-01'],
    stop='모아 둔 Hiveblood를 다 쓰면, 원하는 줄이 이미 붙은 반제품을 사는 값과 비교해요.',
    unconfirmed=['노드별로 원하는 옵션이 얼마나 잘 나오는지', '창세수 전용 옵션이 재련·엑잘로 다시 붙는지는 못 확인. 일반 후보에는 없는 것으로 봄'])

tpl('T30_three_to_one', '세 개를 합쳐 하나로(실패작 재활용, 특수 베이스)',
    '실패한 같은 베이스가 3개 이상 쌓였을 때, 또는 다이아몬드 주얼·진줏빛 목걸이 베이스가 필요할 때.',
    {'corrupted': False, 'count': 3, 'same_rarity': True},
    [step('같은 베이스·같은 등급 3개를 모아요. 결과 아이템 레벨은 셋 중 가장 낮은 것을 따라가니 낮은 걸 섞지 않아요.', ok='2단계'),
     step('3막의 제련 장인의 작업대에서 3개를 합쳐요. 새 미확인 아이템 1개가 나와요. 징표를 재련하는 1막 작업대와는 다른 곳이에요(1.0 전 글의 "재련 작업대"는 대부분 이쪽).', ok='확인하고 T24처럼 남은 단계만 계산', fail=[('꽝', '다시 모아서 합치기')], can_lose='넣은 3개 전부(옵션은 안 이어짐)'),
     step('특수 조합: 루비 + 에메랄드 + 사파이어 = 다이아몬드(세 색 옵션이 다 붙음, 이후 T21). 나온 아이템이 흰색이면 T21의 1단계, 마법이면 2단계, 희귀면 3단계부터예요. 청금석 + 호박 + 비취 목걸이 = 진줏빛 목걸이. 오래된 주얼도 같은 방식이에요.', ok='T21 또는 목걸이 제작으로')],
    status='guide', cases=[], stop='넣을 3개를 파는 값이 새 베이스 값보다 크면 합치지 않아요.',
    unconfirmed=['진줏빛 목걸이는 글마다 필요한 등급 설명이 다름. 작업대 조합표로 확인'])

tpl('T31_anoint', '목걸이 향유로 패시브 붙이기',
    '목걸이(또는 큰까마귀의 손길이 닿은 아이템)를 다 만들었고 타락 전일 때.', {'slots': ['amulet'], 'corrupted': False},
    [step('원하는 주요 패시브의 액화 감정 3개와 순서를 확인해요. 같은 3개라도 순서가 다르면 다른 패시브가 붙어요.', ['액화 감정 3개'], ok='2단계'),
     step('Withered Willow에서 향유해요. 옵션 칸은 쓰지 않아요.', ok='끝 또는 T20', fail=[('순서를 틀림', '다른 패시브가 붙음. 감정 3개로 다시')])],
    status='official', cases=['amulet-spell4-spirit-01', 'amulet-proj-gold-01'], stop='타락시키면 향유할 수 없어서 T20보다 먼저 해요.')

tpl('T32_runeforge_ward', '룬벼림으로 룬 보호막 붙이기',
    '방어구·방패·집중구에 룬 보호막이 필요할 때. 옵션은 그대로 두고 베이스만 바뀌어요.',
    {'slots': ['body_armour', 'helmet', 'gloves', 'boots', 'shield', 'focus'], 'corrupted': False, 'sanctified': False, 'mirrored': False},
    [step('베리시움 모루(Verisium Anvil)에서 바뀐 베이스의 방어 수치를 먼저 봐요. 베이스 레벨 55 이하는 방어를 안 잃고, 그 위는 방어 일부를 보호막과 바꿔요.', ok='이득이면 2단계', fail=[('방어 손실이 더 큼', '하지 않기')]),
     step('베리시움을 내고 벼려요.', ['Verisium'], ok='품질·소켓 확인 후 타락/축성은 그 다음', can_lose='옵션은 안 지워짐. 방어 수치 일부(베이스에 따라)')],
    status='guide', cases=['helm-runicward-lolcohol-01', 'boot-runicward-lolcohol-01', 'body-runic-ward-runeforge-01'],
    stop='되돌리는 방법은 못 찾았어요. 미리보기 수치를 적어 두고 결정해요.', unconfirmed=['분열·제작 옵션이 있는 아이템도 되는지 따로 적은 글은 없음'])

tpl('T33_second_corruption', '타락한 뒤 한 번 더(건축가·희생의 오브, 광기의 에센스)',
    '이미 타락한 아이템의 부여 옵션을 하나 더 노리거나 키울 때. 부서져도 되는 아이템만.',
    {'corrupted': True},
    [step('A. 건축가의 오브: 부여 옵션이 하나 더 붙거나 아이템이 사라져요.', ["Architect's Orb"], ok='끝', fail=[('실패', '아이템이 파괴됨')], can_lose='아이템 전체'),
     step('B. 부위에 맞는 희생의 오브: 희귀 아이템의 타락 부여 옵션을 키우고 옵션 하나를 무작위로 지워요. 지켜야 할 핵심은 타락 전에 분열해 두는 쪽이 유리해요.',
          ["Yaomac's Orb of Sacrifice(무기·화살통) / Kopec's Orb of Sacrifice(방어구) / Kamasa's Orb of Sacrifice(장신구) / Yugul's Orb of Sacrifice(주얼)"], ok='끝', fail=[('핵심이 지워짐', '타락이라 못 고침')], can_lose='옵션 1개 무작위'),
     step('C. 허리띠는 타락 전에 광기의 에센스를 써요(제작 옵션, 무작위 1줄 교체). 이후 타락하면 부여 옵션이 2개 붙어요.', ['Essence of Insanity', 'Vaal Orb'],
          ['Omen of Sinistral Crystallisation 또는 Omen of Dextral Crystallisation'], ok='끝', fail=[('제작 옵션이 이미 있음', '사용 불가')], can_lose='고른 쪽 옵션 1개, 타락 결과에 따라 옵션 일부')],
    status='game_text', cases=['belt-vaal-finish-01', 'jewel-corrupt-finish-01', 'm-corrupt-01'], stop='같은 완성품이 하나 더 있을 때만 해요.',
    unconfirmed=['건축가의 오브가 반반이라는 건 가이드 설명', '분열된 옵션이 희생의 오브에서도 안 지워지는지: 설명문상 맞아 보이지만 직접 확인한 글 없음', '광기의 에센스를 1.0에서 써 본 제작 기록은 못 찾음'])

tpl('T34_perfect_flux_skill', '완벽한 유동체로 아이템 스킬 20레벨',
    '무기·홀처럼 스킬이 달린 아이템의 스킬 레벨을 올릴 때(고자본, 12-28 기준 28디바인).', {'corrupted': False, 'has': '아이템이 주는 스킬'},
    [step('다른 제작이 끝난 뒤 완벽한 유동체를 써요. 아이템에 달린 스킬이 20레벨이 돼요.', ['Perfect Flux'], ok='2단계'),
     step('보조 소켓이 모자라면 쥬얼러 오브로 열어요. 유동체는 소켓을 늘려 주지 않는다는 답변이 있어요.', ["Perfect Jeweller's Orb"], ok='끝')],
    status='official', cases=['sceptre-squire-purity-09'], unconfirmed=['소켓 이야기는 2026-06 포럼 답변이라 1.0에서 바뀌었을 수 있음', '타락한 아이템에는 안 된다는 건 플레이어 말'])

tpl('T35_timelost_mark_contempt', '오래된 주얼: 표시 먼저 → 고대 경멸 → 조건부 재련(확인 필요)',
    '접두 1 + 접미 3 같은 네 줄 이상의 오래된 주얼을 노릴 때. 실제 완성 사진까지 확인한 기록은 없어요.',
    {'rarity': ['Rare'], 'fractured_mods_max': 0, 'crafted_mods_max': 0, 'base': 'Time-Lost 주얼'},
    [step('좋은 접두 1 + 좋은 접미 1이 붙은 주얼을 여러 개 사요(글쓴이는 20개쯤).', ok='2단계'),
     step('꽝 접미에 주얼용 제련의 징표를 먼저 찍어요. 고대 경멸이 붙은 뒤에는 분열 옵션이 있어서 징표를 못 찍어요.', ['{mark}'], ok='3단계', can_lose='표시한 줄'),
     step('고대 위력적인 액체 경멸을 써요. 접두 한도 +1 또는 접미 한도 +1이 붙고 옵션 한 줄이 무작위로 지워져요.', ['Ancient Potent Liquid Contempt'], ok='접미 +1이면 4단계', fail=[('접두 +1', '재련하지 말고 그대로 판매'), ('좋은 줄이나 표시한 줄이 지워짐', '재료비보다 비싸게 팔리는지 보고 정리')], can_lose='옵션 1개 무작위'),
     step('이때만 재련해서 표시한 접미를 바꾸고, 남은 접미는 훼손으로 채워요.', ['Preserved Cranium'], ['Omen of Dextral Necromancy'], ok='끝', fail=[('재련이 꽝', '영구라서 정리')])],
    crafted=1, desecrated=1, fractured='한도 +1 줄과 표시한 줄', status='unconfirmed', cases=['timelost-contempt-high-02'],
    stop='완성품 값과 20개 재료비를 먼저 비교해요. 글쓴이도 자본이 적으면 권하지 않아요.',
    unconfirmed=['출처가 글 1개뿐', '접두/접미가 반반이라는 비율', '경멸이 붙은 뒤에도 먼저 찍어 둔 징표를 재련할 수 있는지 공식 설명 없음'])

tpl('T36_bloodmark_then_fracture', '피의 징표 먼저 → 분열 → 재련은 나중(확인 필요)',
    '핵심 접두를 분열로 잠그면서 피 약병 전용 접미도 갖고 싶을 때. 싼 아이템으로 먼저 시험해야 하는 순서예요.',
    {'rarity': ['Rare'], 'fractured_mods_max': 0, 'bloodmarks_max': 0, 'item_level_min': 65},
    [step('핵심 접두 수치를 신성한 오브로 올리고, 가장 약한 접미에 피 약병을 찍어요. 아직 재련하지 않아요. 분열된 뒤에는 못 찍어요.', ['Divine Orb', '{bloodvial}'], ok='2단계', can_lose='표시한 접미'),
     step('분열의 오브를 써요. 표시한 줄도 분열 대상에 들어간다고 해요.', ['Fracturing Orb'], ok='핵심 접두가 잠기면 3단계', fail=[('다른 줄이나 표시한 줄이 잠김', '여기서 멈추고 판매')]),
     step('재련해서 피의 징표를 전용 접미로 바꿔요. 분열 옵션이 두 줄이 돼요.', ok='T07부터 계속', fail=[('필요 없는 전용 옵션', '새 베이스로')])],
    fractured='핵심 1줄 + 전용 접미', status='unconfirmed', cases=[], stop='게임에서 싼 아이템으로 순서가 되는지 보기 전에는 비싼 베이스에 쓰지 않아요.',
    unconfirmed=['출처가 글 1개(games.gg, 12-23)뿐이고 완성품 증거 없음', '게임 설명은 "분열된 아이템에는 징표를 못 찍는다"까지만 있고 반대 순서는 언급 없음', '표시한 줄이 분열 가능한 4줄에 들어가는지'])

tpl('T37_legacy_rune', '알두르의 유산으로 고유 옵션을 룬으로 옮기기',
    '고유 아이템의 옵션 하나를 희귀 장비에 넣고 싶을 때(고자본 이상, 12-28 기준 192디바인).', {'corrupted': False, 'free_socket_min': 1},
    [step('에조미어·칼구르 계열 고유 아이템의 빈 소켓에 알두르의 유산을 끼워요. 그 고유 아이템은 사라지고 옵션 하나가 룬으로 남아요.', ["Aldur's Legacy"], ok='원하는 옵션이면 2단계', fail=[('다른 옵션이 뽑힘', '그 룬을 파는 값 확인')], can_lose='고유 아이템 전체'),
     step('같은 부위의 최종 희귀 아이템에 끼워요. 한번 끼우면 뺄 수 없어요.', ok='끝')],
    status='guide', cases=[], stop='옵션이 여러 줄인 고유는 원하는 줄이 뽑힌다는 보장이 없어서, 필요한 룬을 바로 사는 값과 비교해요.',
    unconfirmed=['뽑힌 수치가 원래보다 낮아질 수 있다는 건 가이드 설명', '1.0 제작 기록 없음'])

tpl('T38_magic_double_fracture', '마법 단계에서 두 줄 재련하고 희귀로 올리기',
    '흰/마법 베이스가 싸고, 접두 하나 + 접미 하나를 먼저 잠근 뒤 나머지 한 줄을 카오스로 노릴 때. 희귀에서 하는 T26보다 재료가 적게 들어요.',
    {'rarity': ['Magic'], 'fractured_mods_max': 0, 'mods': 2, 'corrupted': False},
    [step('진화 → 확장으로 접두 1 + 접미 1을 붙여요. 어차피 둘 다 바꿀 거라 등급은 상관없어요.', ['Orb of Transmutation', 'Orb of Augmentation'], ok='2단계'),
     step('두 줄에 징표를 하나씩 찍고, 다 찍은 뒤 한 번에 재련해요.', ['{mark}', '{mark}'], ok='쓸 만한 두 줄이면 3단계', fail=[('꽝', '다음 싼 베이스로'), ('마법 아이템에 징표가 안 찍힘', '희귀로 올려서 T26으로')], can_lose='두 줄 모두'),
     step('전용 룬이 필요한 옵션이면 룬을 먼저 끼우고, 제왕의 오브로 희귀로 올려요.', ['Regal Orb'], ok='지워질 수 있는 줄이 한 줄뿐', fail=[('쓸모없는 옵션', '괜찮아요. 4단계에서 그 줄만 바꿔요')]),
     step('노릴 일반 옵션이 더 있으면 카오스로 그 한 줄만 목표가 나올 때까지 굴려요(T07). 더 없으면 건너뛰고 T04/T05로.', ['{chaos}'], ok='목표가 나오면 멈추고 T04/T05로 나머지', fail=[('목표가 안 나옴', '정한 개수까지만')], can_lose='자유 한 줄')],
    fractured='두 줄 모두', never_after=['다른 징표', '분열의 오브(가이드 설명)'], status='player_reported',
    stop='베이스와 징표 값이 두 줄 분열 베이스를 사는 값을 넘으면 멈춰요.', cases=['ko-helmet-rage-01', 'm-reforge-magic-01'],
    unconfirmed=['마법 아이템에 징표가 되는지 자료가 갈림: 된다는 글 3곳(디시 12-20, poe2tools 12-25, poexile의 플레이어 보고), 희귀만 된다는 가이드 2곳(conquestcapped, poe2crafting). 싼 아이템으로 먼저 확인'])

RECOVERY = [   # state -> next action (used by every recipe)
    ('꽝 1줄, 그 줄만 옵션 레벨이 가장 낮음, 분열 아님', 'T08 2A 절사', '그 줄만'),
    ('꽝 1줄, 그 쪽에 지킬 줄이 없음', 'T08 2B 말소 또는 2C 소멸', '그 쪽 줄만'),
    ('꽝 1줄, 같은 쪽에 지킬 줄이 있음, 분열 옵션 없음', 'T10 제련의 징표(되돌릴 수 없고 이후 분열의 오브 불가)', '표시한 줄만'),
    ('꽝 2줄 이상, 분열 옵션 없음', 'T10으로 한 번에 재련', '표시한 줄만'),
    ('훼손 옵션이 꽝', 'T05R 표(빛의 징조가 가장 안전)', '길마다 다름'),
    ('꽉 찬 쪽에 훼손해서 핵심이 지워짐', '확정 재료(에센스·합금)로 다시 붙일 수 있으면 복구, 아니면 중단하고 판매 가격 확인', '이미 잃음'),
    ('다른 옵션이 분열됨', '분열된 줄을 살리는 다른 목표로 바꾸거나 판매', '없음'),
    ('징표 결과가 꽝', '영구. 남은 칸으로 완성 가능한지 보고 아니면 판매', '없음'),
    ('절사 최저 레벨이 동률', '절사 금지. T08 2B/2C 또는 T10', '-'),
    ('저항 등급은 좋은데 종류가 틀림', 'T27 유동체(바꿀 수 있는 저항이 한 줄일 때)', '그 저항의 종류만'),
    ('실패한 같은 베이스가 3개 이상', 'T30으로 합치기 또는 판매', '넣은 3개'),
    ('마지막 빈칸 1개, 훼손 목표가 남음', '엑잘 금지. 바로 T05', '없음'),
]

# What each step does, in one word a program can follow (tests/step_sim.py). 'decide' = nothing changes on the item, 'optional' = not needed for the result.
OPS = {
    'T01': 'transmute augment magic_loop', 'T02': 'magic_essence', 'T03': 'regal', 'T04': 'reserve exalt_fill', 'T05_': 'desecrate_side desecrate reveal',
    'T05R': 'light retry_crafted retry_mark retry_annul', 'T06': 'crafted_check crafted', 'T07': 'annul_down chaos_one', 'T08': 'repair_plan repair repair repair',
    'T09': 'divine fracture_count fracture', 'T10': 'mark_plan mark reforge', 'T11': 'bloodmark reforge', 'T12': 'upgrade_mark', 'T13': 'abyss abyss_bone',
    'T14': 'breach catalyst_exalt catalyst', 'T15': 'alloy_over_desecrated desecrate', 'T16': 'finish_quality putrefy', 'T17': 'quality socket socket_rune optional optional',
    'T18': 'divine sanctify', 'T19': 'lock', 'T20': 'vaal', 'T21': 'magic_pair regal exalt_fill jewel_last', 'T22': 'flask_quality magic_pair optional', 'T23': 'astrid crafted',
    'T24': 'buy decide', 'T25': 'rune', 'T26': 'fill_junk block mark reforge annul_chaos finish', 'T27': 'decide flux', 'T28': 'junk_bone exalt_two light', 'T29': 'decide decide decide decide',
    'T30': 'decide three_to_one optional', 'T31': 'decide anoint', 'T32': 'decide runeforge', 'T33': 'optional optional optional', 'T34': 'flux_skill optional',
    'T35': 'optional optional optional optional', 'T36': 'bloodmark_first fracture_marked reforge', 'T37': 'optional optional', 'T38': 'magic_pair mark_reforge regal chaos_one'}
for _tid, _t in T.items():
    _ops = next(v for k, v in OPS.items() if _tid.startswith(k)).split()
    assert len(_ops) == len(_t['steps']), _tid
    for _s, _o in zip(_t['steps'], _ops):
        _s['op'] = _o
