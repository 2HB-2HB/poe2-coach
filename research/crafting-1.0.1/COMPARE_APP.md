# 기존 코치 제작법과 비교

앱 2.5.6 (a047f03)의 `recipes.json` 43개와 비교했어요. 앱 파일은 바꾸지 않았고, 아래는 검토할 목록이에요.

## 겹치는 것

기존 43개 중 40개는 이 조사와 같은 부위를 다뤄요. 나머지 3개는 부위 상관없는 방식(초보 4옵, 액트 등급 상승 재련, 재련 마무리)이에요.
겹치는 부위도 목적은 다르게 나뉘어요. 기존은 부위마다 1~4개, 이 조사는 목적과 자본 단계마다 따로 있어요.

| 기존 제작법 | 이 조사의 부위 | 이 조사의 목적 수 |
|---|---|---|
| `beginner_simple_4mod` | (방식) | - |
| `campaign_crimson_upgrade` | (방식) | - |
| `bow_cold_noncrit` | bow | 7 |
| `bow_crit` | bow | 7 |
| `quiver_bow` | quiver | 6 |
| `body_evasion_life` | body_armour | 4 |
| `helmet_evasion_or_es` | helmet | 6 |
| `gloves_attack` | gloves | 10 |
| `boots_ms` | boots | 4 |
| `ring_attack` | ring | 12 |
| `amulet_projectile` | amulet | 10 |
| `belt_life_res` | belt | 5 |
| `body_es` | body_armour | 4 |
| `body_armour_str` | body_armour | 4 |
| `jewel_generic` | jewel | 9 |
| `martial_weapon_generic` | dagger, spear, one_hand_sword, two_hand_sword, one_hand_mace, two_hand_mace, quarterstaff, crossbow | 56 |
| `caster_weapon` | wand, staff, focus | 18 |
| `sceptre_minion` | sceptre | 3 |
| `shield_defence` | shield | 3 |
| `eg_bow_iceshot` | bow | 7 |
| `eg_quiver_bow` | quiver | 6 |
| `eg_boots_ms35` | boots | 4 |
| `eg_amulet_proj3` | amulet | 10 |
| `eg_gloves_attack` | gloves | 10 |
| `eg_ring_attack` | ring | 12 |
| `eg_body_evasion_highend` | body_armour | 4 |
| `eg_2h_sword_phys` | two_hand_sword | 7 |
| `eg_sceptre_minion_sanctify` | sceptre | 3 |
| `eg_reforge_finish` | (방식) | - |
| `real_bow_phys` | bow | 7 |
| `real_quiver_bow` | quiver | 6 |
| `real_gloves_attack` | gloves | 10 |
| `real_boots_ms` | boots | 4 |
| `real_helmet` | helmet | 6 |
| `real_body` | body_armour | 4 |
| `real_amulet` | amulet | 10 |
| `real_ring` | ring | 12 |
| `real_belt` | belt | 5 |
| `real_martial_weapon` | dagger, spear, one_hand_sword, two_hand_sword, one_hand_mace, two_hand_mace, quarterstaff, crossbow | 56 |
| `real_caster_weapon` | wand, staff | 14 |
| `real_jewel` | jewel | 9 |
| `real_flask` | flask | 3 |
| `real_charm` | charm | 3 |

## 기존에 없던 것

- **따로 된 제작법이 없는 부위:** 덫, 부적(변신 무기).
- **"근접 무기" 하나로 묶여 있던 부위:** 단검, 창, 한손검, 한손·양손 철퇴, 육척봉, 석궁. 이 조사에는 부위별로 있어요.
- **속성 구분:** 공격 피해 추가와 피해 증가(%)를 화염·냉기·번개·물리·카오스별로 나눴어요.
- **합금 전체, 균열의 에센스, 훼손 반복, 두 번째 제작 옵션(아스트리드), 히네코라의 자물쇠** 방식.
- **실패 복구 표**와 단계마다 지워질 수 있는 옵션.

## 기존에만 있는 것

- 액트 1~2 등급 상승 재련(`campaign_crimson_upgrade`). 이 조사는 1.0 후반 장비 중심이라 따로 템플릿을 안 만들었어요. 지우지 말고 두는 게 맞아요.
- 소켓에 넣을 룬 추천과 특상품(3소켓) 베이스 안내. 이 조사에는 룬으로 열리는 옵션 묶음만 있어요.

## 규칙과 안 맞는 단계

| 제작법 | 길 | 단계 | 문제 | 이유 |
|---|---|---|---|---|
| `bow_cold_noncrit` | mid | 5 | 제작 옵션 2개 | 2단계의 상위 에센스가 이미 제작 옵션 칸을 써요. 아스트리드의 창의성 룬이 없으면 거절될 가능성이 커요(플레이어 보고, 공식 문장은 없음). |
| `bow_cold_noncrit` | high | 4 | 분열 뒤 징표 (선택 단계) | 1단계에서 분열시킨 아이템에는 징표를 찍을 수 없어요. |
| `martial_weapon_generic` | mid | 4 | 제작 옵션 2개 | 1단계의 상위 에센스가 이미 제작 옵션 칸을 써요. 아스트리드의 창의성 룬이 없으면 거절될 가능성이 커요(플레이어 보고, 공식 문장은 없음). |
| `caster_weapon` | mid | 4 | 제작 옵션 2개 | 2단계의 상위 에센스가 이미 제작 옵션 칸을 써요. 아스트리드의 창의성 룬이 없으면 거절될 가능성이 커요(플레이어 보고, 공식 문장은 없음). |
| `real_bow_phys` | - | - | 최소 옵션 레벨 예외 | 상위 엑잘의 최소 옵션 레벨은 35라 레벨 37 옵션은 원래 붙고, 완벽한 엑잘(50)도 그 종류가 통째로 막히면 예외로 붙어요. |
| `real_gloves_attack` | abyssal | 2 | 방어구에 군주 징조 (선택 단계) | 군주 징조는 무기·장신구 훼손에만 먹어요. |
| `real_boots_ms` | abyssal | 2 | 방어구에 군주 징조 (선택 단계) | 군주 징조는 무기·장신구 훼손에만 먹어요. |
| `real_helmet` | abyssal | 2 | 방어구에 군주 징조 (선택 단계) | 군주 징조는 무기·장신구 훼손에만 먹어요. |
| `real_body` | abyssal | 2 | 방어구에 군주 징조 (선택 단계) | 군주 징조는 무기·장신구 훼손에만 먹어요. |
| `real_belt` | budget | 3 | 글과 재화가 다름 | 글은 완벽한 에센스인데 연결된 재화는 상위 에센스예요. |

`bow_cold_noncrit` 고자본은 4단계에 "분열 없는 아이템만"이라고 적혀 있지만 같은 길의 1단계가 분열이라, 이어서 따라 하면 막혀요. 갈림길로 나누는 게 좋아요.
`body_evasion_life` 고자본과 `boots_ms` 중자본의 완벽한/발작의 에센스는, 재료가 된 아이템이 상위 에센스로 만들어졌으면 같은 문제가 생겨요.
