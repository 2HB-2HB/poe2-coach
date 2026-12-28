# 2026-12-28 11:04 KST — 제작 심층 검토 3: 네 부위 접사 ID 및 자본별 20분기

## 검증 범위
원래 91개 역할별 경로와 12개 무기 자본별 후보는 유지한다. 이번에는 **5역할×4자본대=20개 추가 단계별 후보**, 선택한 일반 접사 **201개 ID**(순수 ES 갑옷 46, 목걸이 49, 반지 71, 순수 ES 신발 35), Eldra 순수 ES 갑옷 피의 징표 **5개 후보**를 독립적으로 확인했다. 전체 제작 풀을 추출한 것은 아니다. 20개 후보 실제 시뮬/실기 재현 0/20, 일치하는 현재 완제품 견적 0/20. 기존 12개도 0/12. 이 문서는 가이드 재현 지시가 아닌 연구 초안이다.

정확한 ID/그룹/접두·접미/레벨/수치/태그 목록: [mod-slice-03.json](mod-slice-03.json). 소스는 [공개 PoB2 dev cce19dd](https://github.com/PathOfBuildingCommunity/PathOfBuilding-PoE2/commit/cce19dded62c037ef570ebbcb7080dc18adb83cb)의 [ModItem](https://github.com/PathOfBuildingCommunity/PathOfBuilding-PoE2/blob/cce19dded62c037ef570ebbcb7080dc18adb83cb/src/Data/ModItem.lua), [ModBloodmarked](https://github.com/PathOfBuildingCommunity/PathOfBuilding-PoE2/blob/cce19dded62c037ef570ebbcb7080dc18adb83cb/src/Data/ModBloodmarked.lua), Essence 및 각 베이스. 공개 릴리스 조회는 v0.28.0, dev에는 0.28.1 버전 변경 후 커밋이 존재. v0.28.1 릴리스 태그는 조회 실패했으므로 dev SHA로 고정. PoB의 0/1은 적합성이지 실제 등장 가중치가 아니다.

## A. 순수 ES 갑옷 / Vile Robe 기준
원본 기본 ES 171(PoB2). 주요 일반 접사: LocalIncreasedEnergyShield11(P, lv79, 91~96 flat), LocalIncreasedEnergyShieldPercent8(P, lv75, 101~110%), LocalIncreasedEnergyShieldAndBase6(P, lv78, flat26~30 및 39~42%), IncreasedSpirit8(P, lv78, 57~61). 접두 최대 세 칸이므로 flat/%/hybrid/Spirit 네 줄 동시 목표 금지. 순수 ES와 Spirit 조합을 별도 목표로 평가.

| 단계 | 후보 및 재료 | 중단·분기 |
|---|---|---|
| 저 | 같은 베이스 마법 flat ES 또는 Spirit + 저항. 그룹 충돌 없는 Greater Enhancement(ES 68~79%)로 P 추가. | 2P1S에서 사용 가능 여부/완제품과 비교. Spirit 불필요 빌드에서 Spirit을 유효줄로 자동 산정 금지. |
| 중 | 3P 목표를 먼저 결정: pure ES는 flat + % + hybrid, 정신력 필요면 flat + % + Spirit. 접미 저항을 보강하고 P 빈자리만 보존. | 원하는 마지막 P가 비어 있으면 Preserved Rib 시도, 일반 엑잘/완제품 구매와 비교. 값싼 재화에 비싼 삭제 위험을 만들지 않는다. |
| 고 | Spirit+% ES를 유지한 2P1S, 상위 찬미+우측 찬미로 S 2개 추가 → Eldra로 버릴 S 선택 → 한 번 재련 → 희망 피의 스킬일 때만 마지막 P에 Rib. | 다른 피의 접미가 나오면 완료품 또는 판매; 자동 반복 재련 금지. 비싼 Ancient/Echoes는 성공한 베이스에만. |
| 미러 후보 | 최고 ES P 2개와 빌드 필수 Spirit(또는 hybrid), 피의 접미/저항·방어 최상급. 원본과 호환되는 소켓 및 룬/특수 효과. | 미러 가능 상태, 실제 PoB 정신력과 ES 증가, 유사 완제품 거래 검증 후에만 평가. 무료 보장 아님. |

[animeprincess 12/22 원문](https://mobalytics.gg/poe-2/profile/animeprincess/guides/1-0-heart-of-ice-body-armour-crafting-guide)의 냉기 제작 경로를 현재 [순수 ES 클래스 데이터](https://poe2db.tw/us/Body_Armours_int)와 대조했다. Eldra(피의 접미)는 Withering Presence, Heart of Ice, Corrupted Blood 면역, 원소 피해를 생명력으로 회수 15~20%, 생명력→ES 5~10% 다섯 가지가 태그상 적합하다. [Bloodmarks](https://poe2db.tw/us/Bloodmarks). 다섯 가지가 반드시 동일 확률인 것은 미검증. 냉기 빌드 Heart of Ice, 카오스 빌드 Withering Presence, 생존은 면역/기타 적용을 별도 평가. CI에서는 생명력 의존 두 결과를 무조건 유효로 세지 않는다. 내부 group 명에 Mana가 들어간 원소 회수 모드도 실제 문구는 Life이므로 group 문자열만 보고 자원 판정 금지. Heart of Ice와 Withering Presence 한 장비 동시 획득 목표 금지.

### A의 실제 비용 비교용 스냅샷
PoE2DB US Realm Economy 24h 표시 11:03 KST 근처 열람, **리그·종료시각·실시간 거래소 호가 미확인**, 동일 통화 Chaos로 단순 환산한 참고 관찰값이며 확정 견적 아님.

| 재료 | 표시 Chaos/개 | 데이터 |
|---|---:|---|
| Greater Enhancement | 1/11.5 | [DB](https://poe2db.tw/us/Greater_Essence_of_Enhancement) |
| Omen Greater Exaltation | 1/2.89 | [DB](https://poe2db.tw/us/Omen_of_Greater_Exaltation) |
| Omen Dextral Exaltation | 1/1.42 | [DB](https://poe2db.tw/us/Omen_of_Dextral_Exaltation) |
| Greater Exalt | 1/2.58 | [DB](https://poe2db.tw/us/Greater_Exalted_Orb) |
| Eldra | 16.9 | [DB](https://poe2db.tw/us/Bloodvial_of_Eldra) |
| Preserved Rib | 1/2.81 | [DB](https://poe2db.tw/us/Preserved_Rib) |
| Ancient Rib | 43.2 | [DB](https://poe2db.tw/us/Ancient_Rib) |
| Echoes | 45.4 | [DB](https://poe2db.tw/us/Omen_of_Abyssal_Echoes) |
| Light / Annul | 394 / 8.6 | [Light](https://poe2db.tw/us/Omen_of_Light) · [Annul](https://poe2db.tw/us/Orb_of_Annulment) |

피의 스킬 시도 1회에서 위 다섯 재료 단순 합 약 18.42c, 베이스·확장·재련 비용 미포함. 5회는 약 92.1c+별도 비용의 **예산 시나리오**이며 성공 기대횟수가 아니다. 성공 이후 Ancient+Echoes를 모두 소비하면 88.6c; 실패해 Light+Annul+다음 Ancient+Echoes까지 소비하면 추가 491.2c. 따라서 이미 비싼 재료를 썼다는 이유로 무한 반복하면 안 된다. 실제 리그 거래소에서 각 재료를 먼저 재견적하고 희망 결과의 완제품 차액이 안전 복구 추가비보다 작다면 매수 쪽을 검토한다. 여섯 줄 완성품의 현재 호가는 아직 확보하지 못했다.

## B. 순수 ES 신발 / 동일 고레벨 Sekhema Sandals 기준
베이스 ES83, 장착 lv80 (원본 실제 ilvl 별도). MovementVelocity6(P, ilvl82) 35%; LocalIncreasedEnergyShield7(P, lv54) 48~60 flat; LocalIncreasedEnergyShieldPercent7_(P, lv65) 92~100%; LocalEnergyShieldAndStunThreshold6(P, lv74) 39~42% ES+95~136 기절 한계. 세 P에서 이동속도가 한 칸을 차지하므로 가능한 나머지 P는 두 개.

| 단계 | 후보 | 중단·분기 |
|---|---|---|
| 저 | 현재 베이스에서 30% MS+저항 마법 → Greater Enhancement 68~79%+ES. | 35% 최저 조건은 ilvl82; 장착 레벨 또는 30%→35% 차액 비교. 생명 빌드만 Body 에센스를 별도 우선. |
| 중 | 35% MS+유효 S 반제품 → ES%/flat 중 그룹 충돌 없는 하나 → 부족 저항 S. | 4~5유효로 사용, 마지막 훼손 여부는 비용 비교. |
| 고 | 35% MS나 최고 방어 접사 분열 매물/합법적 분열 조건 비교 → 다른 ES P 둘 및 고티어 저항을 보강. | 희생 시 같은 면의 보호선을 잃지 않음 확인. 35%를 주는 것으로 Hysteria 30%를 추천 금지. |
| 미러 후보 | 35% 이동+ES 최상 두 P, 고저항/필요 방어 S 및 소켓·품질. 특수 면역은 실제 빌드에서만 평가. | 현 세팅 실측 이동·생존, 희귀도/저항 기회비용 및 거래 비교. |

근거 [신발 ES 클래스 데이터](https://poe2db.tw/us/Boots_int), [12/27 신발 제작 예시](https://brandon-van-zyl.github.io/poe2-crafting-guide/recipes/boots/). 자연 35% 레벨 82는 upstream mod ID로 확인.

## C. 주문 목걸이 / Lunar Amulet 동일 베이스
일반 스킬 +3은 P가 아니라 **S**: GlobalSpellGemsLevel3, lv75; 정신력은 IncreasedSpirit5(P, lv54,47~50), ES flat lv80 80~89, ES% lv75 45~50, 주문 피해 SpellDamage6(P, lv75,42~48); cast speed CastSpeedJewellery6(S, lv66,21~24). 3스킬/Spirit/ES를 각각 같은 칸으로 잘못 합산하지 않는다.

| 단계 | 후보 | 중단·분기 |
|---|---|---|
| 저 | +2/+3 주문 S 및 적정 Spirit P가 있는 마법/희귀 반제품. 부족 저항 에센스 또는 단일 엑잘. | 요구 Spirit 임계값 충족 우선; 3유효로 충분하면 중단. |
| 중 | 동일 베이스 +3S·Spirit P·유효 속도/저항 2S. 마지막 P ES 또는 주문 피해, 또는 빈 P 훼손. | 필수 +3/Spirit을 무작위 제거하지 않고 구입가 비교. |
| 고 | +3 기술 분열 S 매물 또는 4분열 가능 접사에서 분열; Essence of Breach의 +20% 최대품질 분열 P → 두 고정 줄과 제거 가능한 한 줄만 두고 Spirit 노림. 나머지 S는 촉매 가중/방향/2개 추가 조합(비용·빈자리 확인). | 제작자 실제 가이드 약 200 Chaos는 과거 예산 참고일 뿐 성공 확률 아님. +품질 P는 제거 불가로 ES 등 P 기회비용. |
| 미러 후보 | +3 S를 34% 이상 Caster 품질로 +4 표시, Spirit, 나머지 좋은 S 두 줄, 마지막 P 고속/방어 대신 실제 P에 허용되는 ES/주문/기타 훼손, 완료 후 필요한 기술 주입. | 품질로 기술 레벨이 올라가는 가이드 입증은 있으나 실기 미재현. 분열된 +3에 축성으로 +5 보장 금지. 40% Caster 품질은 속도 촉매 작업 뒤 적용. |

근거 [12/18 실제 제작자 가이드](https://mobalytics.gg/poe-2/guides/4-spells-spirit-amulet-crafting-guide), [Essence of the Breach](https://poe2db.tw/us/Essence_of_the_Breach), [Fractured Modifiers](https://poe2db.tw/us/Fractured_Modifiers). 두 분열 조합 후 제련의 징표 금지. 촉매 가중은 목표군만 높이는 것이며 특정 옵션/레벨 보장은 아님.

## D. 일반 반지, 공격 피해형 — 네 피해의 유효 목표
동일 일반 반지에서 물리 AddedPhysicalDamage9(P lv75,12~19 to22~32), 화염 AddedFireDamage9(P lv75,25~29 to37~45), 냉기 AddedColdDamage9(P lv75,21~24 to32~37), 번개 AddedLightningDamage9(P lv75,1~4 to60~71). 일반 반지 S에는 자연 공격속도 후보가 없으므로 기존 카탈로그 R03/R06/R08/R10의 목표를 수정했다. 저항·능력치·물리 공격 기반 흡수·마나 재생 등을 선택하며 빌드별 적합성 확인. 고유/특수 출처는 별개.

| 단계 | 후보 | 중단·분기 |
|---|---|---|
| 저 | 필요한 단일 flat P+저항 S → 부족 저항 에센스(예: Greater Insulation/Thawing/Grounding) → 최소 유효줄 확보. | 해당 무기용 원소 추가 에센스를 반지에 사용하지 않는다. |
| 중 | 동일 베이스에 실제 주력 피해 flat P와 두 번째 유효 flat 또는 생명/마나 P, S 저항/능력치. 촉매는 원하는 태그 확인. | P3 마지막 훼손 또는 직접 완제품. 물리 공격 흡수는 물리 피해 없는 빌드에 가치 낮음. |
| 고 | 2~3개의 서로 다른 유효 flat P, 저항·유틸 S 3개, 필요시 안전한 고정/재련 경로 별도. | 3접두 안에서 생명/마나와 공격 딜을 동시에 최대로 요구하지 않음. 보호 줄 삭제 위험을 회피. |
| 미러 후보 | 3개 유효 고티어 P 또는 핵심 flat + 높은 피해 증가/생존, 최고 접미 및 사용 가능한 특별 품질/특수 옵션. | 동일 PoB에서 실제 공격 피해와 구매비 비교, 원소 전환을 반영하고 일반 반지 품질/특수 출처를 구분. |

## E. 일반 반지, 주문 피해형 — 냉기/화염/번개/카오스
FireDamagePercent6, ColdDamagePercent6, LightningDamagePercent6, ChaosDamagePercent6 모두 P lv75 35~40%; CastSpeedJewellery5(S lv60 19~20%); ItemFoundRarityIncreasePrefix3(P lv47 16~19%); ItemFoundRarityIncrease3(S lv40 15~18%). 피해 증가와 공격 추가 스탯을 혼동하지 않는다.

| 단계 | 후보 | 중단·분기 |
|---|---|---|
| 저 | 피해 증가 P + 유효 S(시전/저항)에서 마법 희귀화 및 부족 저항. | 3유효면 충분할 때 사용. |
| 중 | 카오스/해당 원소 증가 P, 시전 S+2저항, 빈 P에 생존/희귀도 등 유효 후보. | 이미 좋은 보호 P를 지울 확률이 있으면 현재 상태 유지. |
| 고 | 2P3S 반제품에서 마지막 P를 빌드에 맞는 훼손 또는 고티어 일반 목표에 사용; 손실·복구 비교. | 실제 사용자 사례의 4→5→6줄 흐름처럼 필요 훼손 자리 먼저 예약, 선택적 희귀도 실패시 보호선 유지. |
| 미러 후보 | 피해 증가 최상, 필요 보조 피해/생존 P 두 개, cast 및 필요한 S 두 줄의 고티어 조합. 특수 품질/Genesis 전용 옵션은 분리. | 일반 희귀에 없는 특수 접사 추천 금지. 시세/PoB 확인 전 미러 판정 금지. |

일반 링 원소 flat와 % 피해를 별도 목표로 분류한다. [PoB2 원본 ModItem](https://github.com/PathOfBuildingCommunity/PathOfBuilding-PoE2/blob/cce19dded62c037ef570ebbcb7080dc18adb83cb/src/Data/ModItem.lua), [12/14 공격 반지 제작자 실제 사례](https://unstoppablepoe.com/en/guides/craft-rings/). 제작자가 보고한 수익은 현재 기대수익이 아니며 시세 비교 미검증.

## 다음 및 검증 한계
- 201개 선택 접사 + 5개 특별 피의 후보는 데이터 검증. 실제 제작 성공, 확률, 총 자본 비용은 별도.
- 가격에서 비용은 성공 시 최소/실패 시 추가와 비교하고 현재 완제품 가격 없으면 우위 미확인.
- 신규 MCP는 지금 연구에 필수 아님. 공식 PoB2 파일과 게임 설명 직접 비교가 가능하며, 커뮤니티 도구는 1.0.1 버전/신뢰 검증 전 자동 설치 금지.
- 양쪽 독립 연구 확정 전 다른 AI의 데이터와 추가 비교하거나 병합하지 않는다.
