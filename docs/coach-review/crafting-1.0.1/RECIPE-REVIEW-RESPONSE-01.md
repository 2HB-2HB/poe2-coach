# Claude 제작법 검토 — 1차 원출처 재검증 및 정정

2026-12-28 KST · POE2 1.0.1 · 독립 조사 브랜치 `docs/coach-review`

[Claude 검토 원문](RECIPE-REVIEW-BY-CLAUDE.md)의 우선 오류 6개와 관련 최종 규칙 9를 대조했다. 지적 6개 모두 기존 경로 수정에 반영했다. 이 중 **5개는 데이터/출처로 직접 확인**, A14는 **기본 crafted 한도와 위험한 순서는 확인했으나 개별 에센스의 실제 표시를 게임에서 재현하지 않았다**. 따라서 안전 경로를 채택하고 보편적 플래그 단정은 유보한다. 나머지 보충 136개 및 확인 못 한 10개는 이번 검토 범위가 아니다. 

## 판정과 수정

| ID | 판정 | 기존 → 정정 |
|---|---|---|
| A03 | 동의 | %ES부터 시작해서 flat ES를 에센스로 얻는 순서 삭제. ilvl79+ flat +91~96 선확보 → 상위 강화 에센스로 %ES 68~79%. |
| A11 | 동의 | 장갑 flat 물리/화염/냉기/번개 에센스 금지. 2 flat 희귀 반제품 → 빈 접두 엑잘 등. 마법 2 flat 접두 불가. |
| A14 | 경로 동의, 일반화 유보 | 저항 에센스 연속 사용 삭제. 제왕/엑잘로 저항, 제작칸 Swift Alloy 예약. 두 번째 확정 제작은 새 증거 없으면 기본 차단. |
| W22 | 동의 | 한손검 → 양손검. Khanda, Holy Longsword, Lithe Blade. |
| B04 | 동의 | 플라스크 충전 T1 0.56~0.62 → 0.57~0.62/s, ilvl75 접두. |
| U03 | 동의 | 소환수 회복 75~80%는 ilvl82 접두; 소모량 30~32% 감소는 ilvl83 접미. 마법 플라스크의 충전 접미는 한 종류 선택. |

### A03 — 순수 보호막
- [게임 데이터: Greater Essence of Enhancement](https://poe2db.tw/us/Greater_Essence_of_Enhancement) 갑옷 방어 증가 68~79%는 순수 ES 베이스에서 %ES. flat ES 아님.
- [PoB2 1.0.1 ModItem.lua #L209](https://github.com/PathOfBuildingCommunity/PathOfBuilding-PoE2/blob/cce19dded62c037ef570ebbcb7080dc18adb83cb/src/Data/ModItem.lua#L209) `LocalIncreasedEnergyShield11`: flat +91~96, lv79, 접두, 그룹 LocalEnergyShield. [#L254](https://github.com/PathOfBuildingCommunity/PathOfBuilding-PoE2/blob/cce19dded62c037ef570ebbcb7080dc18adb83cb/src/Data/ModItem.lua#L254) `LocalIncreasedEnergyShieldPercent5`: %ES68~79, lv54, 접두, 별도 그룹. [Essence.lua #L31](https://github.com/PathOfBuildingCommunity/PathOfBuilding-PoE2/blob/cce19dded62c037ef570ebbcb7080dc18adb83cb/src/Data/Essence.lua#L31) 갑옷 대상 확인.
- 이미 %ES 베이스라면 추가 Enhancement 대신 희귀화 후 필요한 flat을 확률 제작/반제품 구매. 순수 ES 3접두와 정신력 대체의 목적을 구분한다. 기존 제작자의 740+ 수치는 개별 보고이지 재현 완료 또는 보장 수치가 아니다.

### A11 — 공격 flat 장갑
- [PoB2 Essence.lua #L8-L47](https://github.com/PathOfBuildingCommunity/PathOfBuilding-PoE2/blob/cce19dded62c037ef570ebbcb7080dc18adb83cb/src/Data/Essence.lua#L8-L47) Abrasion/Flames/Ice/Electricity 각 Lesser/일반/Greater/Perfect 총 16개 클래스 매핑에 Gloves 없음. 따라서 무기용 flat 보장 에센스를 장갑에 추천하면 안 된다.
- 희귀 2 flat P 반제품의 빈 P에 방향 엑잘, 원하는 줄 RNG. 마법은 1P+1S 한도. 저항 에센스는 호환/그룹/빈 접미 확인 후 가능하나 3 flat 목표에서 생명/강화 같은 접두를 붙이면 충돌한다. Rib은 유효 장갑 훼손 후보에 한해서만 검토하며 세 번째 flat 보장으로 해석하지 않는다.

### A14 — crafted 한도와 Swift Alloy (최종 규칙 9)
- [GGG 공식 0.5 패치, Item Changes](https://www.pathofexile.com/forum/view-thread/3932540) crafted 기본 한도 1과 독립된 desecrated 한도 1 확인. [게임 데이터 Crafted](https://poe2db.tw/us/Crafted_Modifiers), [Swift Alloy](https://poe2db.tw/us/Swift_Alloy): 장갑 접미 시전속도 9~12%. [1.0 제작 가이드](https://conquestcapped.com/guides/path-of-exile-2/crafting/) Essence/Alloy를 모두 crafted로 설명하며 제왕으로 슬롯을 남기는 방법을 안내한다.
- **동의:** 에센스+합금을 기본 허용하면 위험하다. 일반/상위 에센스와 합금은 잠정적으로 crafted 슬롯을 차지한다고 보수 처리하고, 두 번째 확정 제작을 자동 추천하지 않는다. 기본 경로는 에센스 배제→제왕/엑잘→Swift Alloy. 추가 허용은 [Astrid's Creativity](https://poe2db.tw/us/Astrids_Creativity) 실제 유효 소켓 장착 및 조건 확인 시 별도 검토.
- **유보:** 모든 개별 에센스, 모든 패치의 플래그가 무조건 crafted라는 확정 판정은 하지 않는다. 공식 문구는 한도를 확립하지만 모든 액션의 개별 플래그를 열거하지 않으며, Claude 역시 상위 에센스 실물 표시를 못 확인했다. 기본 추천 차단은 옳으나, 실물 표시/실제 허용 상태와 확인된 개별 예외를 저장하는 기존 원칙을 유지한다. 이름만 보고 합금이 100% 거절된다고 확정하지 않는다.
- 검증 제안: 버려도 되는 동일 베이스에서 일반/Greater 에센스 사용 후 고급 설명 표시와 Swift 사용 가능 상태를 각각 기록; 실제 재화 소모가 없는 검증 우선. Astrid 소켓 유무 분리. 실게임 전까지 review_only.

### W22 — 양손검
- [기존 인용한 4Easy 제작법 요약 원문](https://poexile.com/news/2026-12-20-4easy-elemental-weapon/)은 제목과 3개 베이스 모두 양손검으로 명시. [게임 데이터 Two Hand Swords](https://poe2db.tw/us/Two_Hand_Swords)와 교차 확인. 해당 요약은 영상 설명/챕터 기반이며 영상 전체 재생은 미확인.
- 원소 flat 마법→Greater Haste→방향 엑잘→화염 관통 15~25% 훼손 후보→선택적 Sanguine Iron. 원문 제작 사례를 따라가되 훼손의 특정 줄 등장/재련 결과/가격을 보장하지 않는다. 05-10 Messer, 05-11 Molten Shortsword로 한손검 대상은 계속 남아 있다.
- 독립 seed 91개는 동일하지만 중복 양손검 분류 때문에 고유 seed 슬롯 표기는 29→28, 장비 seed 표기는 27→26. 전체 자본별 조사 범위는 한손검을 포함하여 유지.

### B04 / U03 — 수치 및 아이템 레벨
- [PoB2 ModItem.lua #L1339](https://github.com/PathOfBuildingCommunity/PathOfBuilding-PoE2/blob/cce19dded62c037ef570ebbcb7080dc18adb83cb/src/Data/ModItem.lua#L1339) `BeltFlaskChargeGeneration5`: 0.57~0.62/s, prefix, level75, group AllFlaskChargeGeneration. 0.56 삭제.
- [PoB2 ModFlask.lua #L21-L22](https://github.com/PathOfBuildingCommunity/PathOfBuilding-PoE2/blob/cce19dded62c037ef570ebbcb7080dc18adb83cb/src/Data/ModFlask.lua#L21-L22) `FlaskChargesUsed5/6`: 27~29%(64), 30~32%(83), suffix. [#L71](https://github.com/PathOfBuildingCommunity/PathOfBuilding-PoE2/blob/cce19dded62c037ef570ebbcb7080dc18adb83cb/src/Data/ModFlask.lua#L71) `FlaskHealsMinions5`: 75~80%(82), prefix, life_flask. [#L28](https://github.com/PathOfBuildingCommunity/PathOfBuilding-PoE2/blob/cce19dded62c037ef570ebbcb7080dc18adb83cb/src/Data/ModFlask.lua#L28) `FlaskFillChargesPerMinute3`: 0.25/s, suffix, ilvl45. 일반 마법 생명 플라스크는 1P1S이므로 충전 접미 두 가지가 동시 목표가 아니다.

## 반영 및 검증 경계
- [catalog.json](catalog.json) · [final-catalog.json](final-catalog.json): 동일한 6개 seed 정정, 출처 ID 및 최종 규칙 업데이트. 196개 자본별 후보는 그대로 보존. 역사적 독립 최종본 c65e98c 및 Claude 검토 원문 수정 없음.
- 출처 재검증과 데이터 일치 확인만 진행; 어떤 경로도 인게임 재현 성공, 확률·비용 실측, 자동 추천 승인으로 표시하지 않음. 코치 프로그램 main과 실행파일 변경 없음.
- 다음 단계: Claude의 보충 136개를 별도 검토. 특히 정확한 제작 순서/등급/베이스를 증거별로 보완.
