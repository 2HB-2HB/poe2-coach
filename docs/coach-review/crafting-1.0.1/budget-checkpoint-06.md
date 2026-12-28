# 6차 · 특수 제작 출처 분리, 재화 사용 조건 및 실제 사례 검증 (2026-12-28 KST)

독립 조사 중간본. 5차 이후 추가 조사. 다른 연구 브랜치의 확정본은 읽거나 합치지 않았다. 이전에 공유된 요약과 개요를 본 이력은 1차 README에 기록되어 있으며 이후 독립 검증을 유지한다.

## 데이터와 검증 범위

- [특수 접사 인덱스](special-mod-index-06.json): PoB2 고정 [소스 cce19dd](https://github.com/PathOfBuildingCommunity/PathOfBuilding-PoE2/tree/cce19dded62c037ef570ebbcb7080dc18adb83cb/src/Data)에서 ModVeiled 443, ModBloodmarked 73, ModCorrupted 127, ModAssassinCoin 329, 합계 972개 테이블+ID를 분리. 3~5차와 중복 제거해 기존 1,536 + 신설 특수 972 = 2,508개 ID. **옵션 ID 개수이지 성공 제작법 수가 아니다**. ModVeiled의 전용·고유/레거시 문맥도 포함되므로 모두 일반 또는 현 시즌 등장 가능하다는 뜻이 아님.
- [에센스·룬 매핑](essence-rune-index-06.json): 에센스 82개, 클래스별 769개 매핑, 129개 고유 대상 ID 중 일반/주얼 테이블 직접 참조 121, 표시용 후보 7, 미해결 1. 1.0.1 신규 뱀파이어 에센스 2종은 별도. 증강(룬/영혼핵/우상/심연눈 등) 319개 이름, 슬롯별 702행. 24행은 보통 효과 없이 bonded 데이터만 존재, chakra 플래그 346행. 이름 및 슬롯별 행 수를 제작법이나 접사 ID와 더하지 않는다.
- [베이스별 특수 후보 및 데이터 검사](special-base-candidates-06.json): 이전 49개 프로필 및 일반 클래스 4개(53 입력, 고유 아이템 부위 개수 아님)에서 출처/베이스 태그/군주/면별 후보를 별도 분류. JS 데이터 검사 13/13 통과. **실제 제작 재현 0, 완성품 동일 매물 확인 0, 실제 게임 확률 미확인.** DB 웹 목록의 혈흔 74개 대 PoB 73, 동전 331 대 329처럼 불일치가 있어 누락 후보를 자동으로 추가하지 않는다.
- [차율라·덫 무재화 검증 계획](validation-fixtures-06.md)도 6차에 포함. 기존 5차의 88개 후보 실기/완성품 시세 0/88 유지.

## 1. 에센스와 제작 재화: 확정되는 것과 사라지는 것

[현행 에센스 개별 설명](https://poe2db.tw/us/Essence)은 Lesser/일반/Greater 각각 magic → rare + 정해진 옵션, Perfect/타락 계열은 rare에서 랜덤 삭제 후 지정 옵션 추가. 같은 페이지 하단 위키의 과거 normal→magic 요약은 현행 아이템 문구와 충돌하므로 현재 재화 문구를 우선한다. 실제 장비에 적용 전 아이템 종류, 희귀도, 접두·접미 공간, 기존 그룹 및 삭제 가능한 후보를 확인. 일반 에센스를 흰 장비에 직행 또는 희귀 장비에 반복 추천하지 않는다. Perfect나 타락 계열의 같은 그룹 교체 허용 여부는 직접 게임 규칙 검증 전에는 확정하지 않는다.

- [Greater Opulence](https://poe2db.tw/us/Greater_Essence_of_Opulence) Ring/Amulet/Helmet/Boots/Gloves 대상은 **접미** 15~18% 희귀도. PoB ID ItemFoundRarityIncrease3, mod level 40; 웹 DB Required Level 32. 진주 반지에서 접미 3개 가득 찬 사례는 이 에센스 대상이 아니다. 별도 일반 접두 ItemFoundRarityIncreasePrefix3 (16~19%, mod level47)의 엑잘 확률은 별도로 계산. 접미 전용 에센스를 접두 희귀도 확정 방법으로 오인 금지.
- [Perfect Sorcery](https://poe2db.tw/us/Perfect_Essence_of_Sorcery) +2 all spell Wand/+3 Staff P, 웹 Required Level57 vs PoB mod level72. PoB 그룹 EssenceSpellSkillLevel은 일반 all-spell 그룹/특정 속성 주문 그룹과 별도. 예를 들어 일단 소스상 wand P에 +3 all(60), +4 chaos(75), +2 essence(72)의 3그룹, staff P에 +4 all(78), +5 chaos(78), +3 essence(72)의 3그룹이 구조상 존재. **+9/+12 젬 레벨은 데이터 후보 합산이지 게임 공존/미러급 확정이 아님.** 3개 P를 레벨에 쓰면 more spell P가 사라지므로 실제 해당 스킬 젬 레벨별 피해와 비교. 저자본에서는 높은 자연 skill level+more spell 및 싼 완제품이 우선. 고자본에서 두 필수 P를 보존하고 세 번째 교체 가능 P가 있을 때만 확률·기대비용 계산. Perfect 사용은 임의 P를 삭제할 수 있고 정확한 보호/삭제 후보 수를 알기 전 100%라 표시 금지. 동일 그룹 또는 3P+3S 자리가 실제로 차있는지 확인.
- [Perfect Battle](https://poe2db.tw/us/Perfect_Essence_of_Battle)은 2H/Trap +3 all attack skills S(일부 스킬 판정 필수), 일반 +5 trap/melee S와 그룹 후보를 따로 표시. 스킬 레벨이 실제 적용되는 스킬인지 검증. 슬롯 희생으로 AS/crit/cooldown/limit의 가치와 비교.
- EssenceDisplayDefences1~3, EssenceDisplayAttributes1~3/5는 ModItemExclusive의 표시용 데이터(그 자체가 일반 롤 ID가 아님). 장비 베이스에 따라 방어/능력치 실제 후보로 해석하기 전 확률 계산 금지. EssenceGrantedPassive는 고정 소스에서 해당 ID를 찾지 못해 보류.
- 5차 보완: 신규 [Sanguar](https://poe2db.tw/us/Essence_of_the_Sanguar)와 [Bloodbound](https://poe2db.tw/us/Bloodbound_Essence)의 웹 DB 표 50은 **Required Level** 열이고 PoB ModItem의 접사 level은 둘 다 63이다. 5차 50 표기를 실제 ilvl이나 재화 최저 사용 레벨로 해석하지 말 것. 둘 다 일반 pool default 0; 직접 희귀화/삭제 동작은 현행 재화 실제 문구와 테스트 확인 필요. Bloodbound의 Axe/Flail 양성 데이터는 해당 베이스 현 시즌 실물 검증 전 활성화 금지.

## 2. 훼손/군주

[훼손 설명](https://poe2db.tw/us/Desecrated_Modifiers): 빈 슬롯이면 추가, 가득 차면 랜덤 제거가 발생, 공개 전 Echoes 1회 후보 재추첨, 공개 후 Light+Annul은 훼손만 대상. 훼손된 아이템은 원칙상 다시 훼손 불가. 예외 Mark of the Abyssal Lord/특수 drop/Unstable Jewel/Putrefaction 모두 별도 상태; Putrefaction는 기존 옵션 전체를 대체하고 타락시키므로 보호 목표가 있으면 추천 금지. 1.0.1 Atlas Armaments 재설계로 드롭 당시 2훼손 가능성도 별도 fixture. 기존 2훼손을 Light 한 번으로 원하는 줄만 확정 삭제 가능하다고 가정하지 않는다.

- 군주 징조 Sovereign=Ulaman, Liege=Amanamu, Blackblooded=Kurgal. 출처의 명시 범위는 **Weapon or Jewellery**, 방어구·주얼에 동일 군주 강제 보장을 추가하지 않는다. 5차 Focus는 PoB base tags armour/focus; 실제 게임 재화 호환 불명인 경우 자동 추천 보류.
- PoB 소스 Ring/level65+의 일반 접두 후보를 확인: Kurgal 2, Amanamu 3, Ulaman 2; 접미 Kurgal 6, Amanamu 5, Ulaman 4. Kurgal 접두 두 후보는 AbyssModRingAmuletKurgalPrefixSpellDamageWhileEnergyShieldFull (15~25% full ES 주문 피해)와 AbyssModRingKurgalPrefixFreezeBuildupIfConsumedPowerCharge. **원하는 Kurgal 옵션 확정이 아니라 군주 한 후보 보장**. 데이터 2건을 50%로 간주하지 않음. 접미가 가득 차고 접두만 남은 반지, 기존 그룹·아이템 레벨 및 징조 조합에 따라 후보 달라질 수 있음. 실제 Reveal/비용이 미측정이면 기대비용 null.
- [1.0.1](https://poe2db.tw/us/Version_1.0.1)부터 검·덫·단검에서 군주 징조 미작동 수정, 구버전의 실패 사례를 현행 규칙으로 가져오지 않는다.
- [코치 현재 2.5.8](https://github.com/2HB-2HB/poe2-coach/tree/e1d7523a6f092ea4c97e58710795582c9d1ec269)의 desecrated_pools.json에는 283행 중 군주 표기와 raw tag 다른 17행. 예로 첫 1H mace damage vs fully armour broken은 표시 Amanamu, tag ulaman_mod; PoB의 정확한 ID AbyssMod1HMaceAmanamuPrefixDamageAgainstFullyArmourBrokenEnemies는 affix와 modTags 모두 Amanamu. 코치는 표시 군주를 사용하므로 이것만으로 런타임 오류 확정하지 않고 데이터 버전/정의 불일치로 검토. 정확 ID, class, side, level 및 lord를 1.0.1에서 재대조한 뒤 갱신.

## 3. 일반 제련/업그레이드/혈흔/축성

[제련](https://poe2db.tw/us/Forgemarks): 기본 Crimson Iron/Scarlet Hide/Vermilion Gold는 ilvl64 이하, Greater min modifier35, Perfect min50. 기본 Jewel Raw Bloodstone는 별도 제한 확인. 일반 표식은 선택 행 대체 후 재련 시 원래 풀의 무작위 분열, 기존 분열 있는 아이템 불가. 모든 원하는 삭제 행을 표시하고 재련한 뒤 결과는 고정. 일반표식에서 특정 접사 확정을 제시하지 않고 동일 면 변환은 실제 게임 확인. Level35 이하 [Upgrading Forgemarks](https://poe2db.tw/us/Upgrading_Forgemarks)의 Sanguar Resin/Thread/Oil은 선택 tier +1; 일반 표식과 구분. 표시 상태에서도 같은 그룹을 다시 롤할 수 있는지, 최고 tier와 ilvl 경계는 미확인. 중복 레벨 버그 재현을 목표 제작으로 추천 금지.

[Bloodmarks](https://poe2db.tw/us/Bloodmarks): suffix 선택 한 개, Komaki Weapon, Eldra Armour, Rithva Amulet/Ring, Sevira Amulet/Belt, 최소 modifier level65. 일반 제련과 같은 소스 모델이어도 풀·유일 표식 규칙이 다름. PoB2 혈흔 73행 중 두 행 all-zero(ConquerorsGrantsTriggerBoneShrapnelOnPin1, ConquerorsGrantsSpendFrenzyChargeToTriggerBuriedBladeOnHit1): 데이터 존재만으로 일반/특수 추천에 넣지 않음. 예시 Eldra Withering Presence/Heart of Ice S[body], Sevira ring effect 15~20% S[belt], Rithva wind level S[ring]. 생존/저항 1줄을 포기하는 실효 확인. **1.0.1** Sceptre Komaki 재련 실패 수정, Runeforge 시 부여 스킬 사라짐 수정, Hotfix3 unique 스킬 중복 수정. 오래된 버그 사례는 후속 패치와 연결.
[축성](https://poe2db.tw/us/Sanctified_Items): 희귀 + Omen of Sanctification + Divine, 각 스케일 가능 수치에 0.78~1.22로 변동. 적용 후 대부분 제작 제한. 비스케일 stat·정수 반올림·룬/소켓·아직 변경할 예정인 상태는 분리. 예시 40→31.2~48.8은 단순 산술이라 실제 정수 표시/가중치 및 확률 아님. 현 아이템 보호 목적이라면 마지막에만 위험 판단. 축성·타락 상태의 룬 장착 허용과 새로운 소켓 생성은 별도 검증.
[Prospero 동전](https://poe2db.tw/us/Prosperos_Coin): Assassin Prospero's Blade 노드로만 획득/장착, magic rarity 기반 별도 클래스; 일반 주얼과 접사 풀 혼용 금지. PoB 329행/DB 331행 불일치 명시, actual mutate/reroll/corrupt 제한 검증 전 예산 제작법 자동 추천 보류. 1.0.1 Pyromantic Pact 동전 수정도 문서 연결. 단순 공격/카오스/회피/전용 노드 기능의 후보와 실제 얻는 경로를 구분.

## 4. 현행 코치 소스에서 찾은 구체적인 차이 (읽기 전용)
모두 2.5.8 e1d7523 소스 대조이며 앱 실행 시험은 아직 아니다.

1. [sim.py:387~395](https://github.com/2HB-2HB/poe2-coach/blob/e1d7523a6f092ea4c97e58710795582c9d1ec269/app/poe2coach/craft/sim.py#L387-L395) 일반 에센스는 Normal도 받아 즉시 Rare로 변경하는데 현재 개별 재화는 magic→rare 표기. F1 normal+Greater Abrasion은 reject, F2 동일 Magic은 Rare+지정 P 하나, F3 Rare는 reject. [sim.py:81](https://github.com/2HB-2HB/poe2-coach/blob/e1d7523a6f092ea4c97e58710795582c9d1ec269/app/poe2coach/craft/sim.py#L81-L84) is_perfect는 이름 Perfect/alloy만 분류하므로 데이터에 있는 Essence of Horror/Insanity 등 별도 rare-replace 동작을 확인하고 유형 분기. 미지원 재화는 차단, 현행 문구와 동작 대조.
2. [craft_rules.json](https://github.com/2HB-2HB/poe2-coach/blob/e1d7523a6f092ea4c97e58710795582c9d1ec269/app/poe2coach/data/craft_rules.json) 기본 forgemark grade의 max_ilvl 없음. [coach.py:1271~1285](https://github.com/2HB-2HB/poe2-coach/blob/e1d7523a6f092ea4c97e58710795582c9d1ec269/app/poe2coach/craft/coach.py#L1271-L1285) max 제한 체크를 하지만 설정 값이 없어 ilvl65+ basic 차단 못함. [sim.py:400~416](https://github.com/2HB-2HB/poe2-coach/blob/e1d7523a6f092ea4c97e58710795582c9d1ec269/app/poe2coach/craft/sim.py#L400-L416) min/max/부위 재화 검증 없음. F4 기본 철 ilvl64 허용/65 차단; F5 Greater 34 차단/35 허용; F6 Perfect 49 차단/50 허용; F7 Raw Bloodstone 별도 조건; F8 기존 분열 거부; 실패 시 아이템·재화 변경 0.
3. [sim.py:197~225](https://github.com/2HB-2HB/poe2-coach/blob/e1d7523a6f092ea4c97e58710795582c9d1ec269/app/poe2coach/craft/sim.py#L197-L225) Gnawed 64 상한 및 Ancient 40 최저 사용 레벨을 명시 검증하지 않음. [coach.py:1185~1195](https://github.com/2HB-2HB/poe2-coach/blob/e1d7523a6f092ea4c97e58710795582c9d1ec269/app/poe2coach/craft/coach.py#L1185-L1195) coach는 Gnawed max 제한 있으나 Ancient min일 때 동작/API 결과 점검. F9 64/65 Gnawed, F10 39/40 Ancient.
4. [coach.py:1222~1252](https://github.com/2HB-2HB/poe2-coach/blob/e1d7523a6f092ea4c97e58710795582c9d1ec269/app/poe2coach/craft/coach.py#L1222-L1252) 군주 후보가 있으면 해당 종류의 징조 옵션을 생성하며 weapon/jewellery class 제한을 명시하지 않음. body armour raw lord candidates가 존재하므로 잘못된 권유 가능; [sim.py:206~209](https://github.com/2HB-2HB/poe2-coach/blob/e1d7523a6f092ea4c97e58710795582c9d1ec269/app/poe2coach/craft/sim.py#L206-L209)도 후보만 검사. F11 Armour/Jewel 강제 군주 거부, F12 wand/ring 허용(다른 조건 만족 시), F13 focus/shield class의 실제 게임 문구/사용 가능 여부 확인 후 적용. 부위·재화·희귀도·ilvl 검증 공통 함수로 통일하고 실행 테스트로 재확인 필요.
5. 주얼의 2P2S는 coach State.limits에 이미 반영, sim.from_copy/bases_for_sim은 현재 주얼을 미지원으로 차단하므로 단순 3P3S LIMIT만 보고 지원한다고 해석하지 않는다. 지원 추가할 때 별도 2P2S와 출처 전용 풀, 훼손·특수 주얼 조건을 검증.

## 5. 제작자 사례: 본문/댓글 접근과 영상 설명만 확인을 분리

| 출처 (1.0 날짜) | 사실/신뢰도 | 코치 반영 |
|---|---|---|
| [12/18 저가 표식 장비](https://www.reddit.com/r/PathOfExile2/comments/1ynx6c9/me_using_cheap_forgemarks_on_cheap_trade_items/) | 원문 및 댓글: 낮은 ilvl +1 주문 목걸이를 제왕/엑잘 후 승급해서 +2 주장, 다른 댓글 +2 근접 장갑의 원치 않는 접두 재련. 실물값/비용 미검증 | 저자본 레벨링/완성품 구매 대안, 실제 ilvl35 경계; 동일 그룹 중복 금지 |
| [12/16 낮은 ilvl 완드](https://www.reddit.com/r/PathOfExile2/comments/1ylygqj/well_guys_this_league_mechanic_its_pretty_insane/) | 본문/댓글에서 사용 조건과 변경 단계, author report <1 Divine/T15 Spark; 도구명 표기가 현재 DB와 다름 | 낮은 ilvl 승급 +1 원리는 DB 확인, 이름 공식 Sanguar 계열로 재검증. 본인 주장 DPS/비용 그대로 기대값에 사용 금지 |
| [12/13 +4 Act1](https://www.reddit.com/r/PathOfExile2/comments/1yjylon/you_can_have_4_wand_as_early_as_act_1/) | 같은 주문 그룹 중복을 가진 제작자 주장과 버그 의심 댓글 | 버그 가능, 현행 정상 제작법에서 제외 |
| [12/25 고가 완성 기록](https://www.reddit.com/r/PathOfExile2/comments/1yt2vdp/well_the_craft_is_done/) | 제작자가 +5 분열, 6,000회 이상 chaos, 약 20 whittle, 2 Light를 보고. 스크린샷의 정확 베이스/가격 미확인 | 장기 재시도 위험·중단 한도 사례. 실제 평균, 성공률, 미러 판매가로 사용할 수 없음 |
| [12/26 ES 투구 재판매](https://www.reddit.com/r/PathOfExile2/comments/1yucros/insane_day_of_sales_1st_league_crafting/) | 거래자 댓글: 상위 흰 베이스 2D 예시, 마법/희귀 반제품 2~5Ex 사례, prefix alloy/exalt로 마진 주장 | 가격 예시는 본인 주장, 현재 매물 미확인. 저자본에서 반제품 비교 후 제작 비용을 제한 |
| [12/18 50D 물리 검](https://www.reddit.com/r/pathofexile2crafting/comments/1yo0421/got_this_amazing_base_and_dont_know_how_to/) | Greater Abrasion/훼손 물리 hybrid/Perfect Exalt/표식이라는 질문 및 댓글; 성공 결과 없음 | T3+ 타협, Light 반복 비용과 기존 필수 보존; 성공 사례로 등록하지 않음 |
| [12/20 Runeforge 부여 스킬 손실](https://www.reddit.com/r/PathOfExile2/comments/1yp2icu/psa_do_not_runeforge_items_that_grant_skills_from/) | 플레이어 버그 보고, GGG 포럼 링크. 1.0.1 패치 DB에 수정 명시 | 현행에서도 일률적 금지하지 말고 전후 스킬·준비 레벨 검증 |
| [12/25 이미 분열된 혈흔](https://www.reddit.com/r/PathOfExile2/comments/1yszok8/bloodmark_can_not_be_reforged_bug_or_intended/) | 재련 못 한다는 보고와 댓글의 분열 표식 추측. 확정된 원인 아님 | 기존 분열 구매 전 typed data 확인, 손실 없는 경고 |
| [12/14 Belton 영상](https://www.youtube.com/watch?v=IA2DFEFVfP4) | 영상 설명 및 공개 챕터만 확인: 표식(0:00), 혈흔(13:04), 무기 전용(25:28), 실기(47:42). 전체 영상·자막 검증 아님 | 원본 확인 대상으로만 저장 |
| [12/22 GPD/Saru 영상](https://www.youtube.com/watch?v=wRgjUOJDuSk) | 공개 설명+챕터에서 표식 15:20, 혈흔 18:49, DB 확인 19:36, 실습 20:42. 원문 자막/실제 작업 결과 미확인 | 링크·챕터 보존, 보장 레시피 등록 금지 |
| [Fubgun mirror craft 방송](https://www.youtube.com/watch?v=l7jhf9Y5Xjg) | 제목/일반 방송 설명만, 업로드 실제 날짜·완성/가격/제작법 없음 | 사례 수에 포함하지 않음 |
| [10/3 고가 완드](https://www.reddit.com/r/PathOfExile2/comments/1wwmwcs/gg_wand_craft_final_item_for_my_build_useful/) | 패치 이전 상세 자기보고 270D 분열과 <600D 제작 주장. 당시 +4 all spells 및 mod weights는 현재 1.0.1 data와 다름 | 과거 실패 제어 방법론만 참고, 현행 제작법/시세에서 제외 |

## 6. 부분 가격 스냅샷
US Realm Economy 24h, 확인일 12/28, 리그 및 종료 시각 불명. 동일 품목이라도 통화별 다른 표본. Opulence 1.92C/개(46,390), Sanguar 3.25C/개(67), Bloodbound 7.12C/개(200), Perfect Sorcery 1C=4.25개 ≈0.2353C(2,590), 각각 해당 DB 링크에 근거. 실제 구매가/완성품 견적은 아님. 반복 실패를 확률적으로 계산 전 단계 성공확률 P와 독립/재시도 가능한 상태를 검증; 보호 옵션 상실 또는 분열·축성은 성공 때까지 반복하는 기하급수 모델을 무조건 적용하지 않음.

## 남은 것
실제 라이브 제작·PoB2 동일 빌드 재현, 정확한 trade 비교품, 영상 본문·자막·사용 재화 실제 증거, 클래스 미확정 및 ID 불일치 해결. 7차 최종본은 현 단계 근거 수준과 실패/보류 케이스를 보존하고 통합 검증한다. 기존 앱 코드/기본 브랜치/Claude 연구 파일은 변경 없음.
