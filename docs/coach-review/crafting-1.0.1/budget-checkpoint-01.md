# 2026-12-28 09:20 KST 제작 심층 검토 1 — 동일 무기 자본별 경로, 주얼 안전 가드

## 검토 상태 (초안과 검증 구분)
- 09:06 카탈로그 91개 역할별 경로: entry 17, endgame 56, high 4, mirror 후보 9, 특수/고위험/미확인 5. 사례 기반 30은 제작자 요약 29 + 사용자 아이템 스크린샷 1, 직접 재현 30건이 아니다. 첫 파일은 역할별 분류에 주력했으므로 아래에서 동일 베이스의 자본별 선택지를 별도로 분리한다.
- 아래 **3개 무기/역할 × 4단계 = 12 후보**, 실제 게임 및 시뮬레이터 전 과정 재현 0/12, 동일 완제품 실시간 비교 확보 0/12. DB로 일부 접사·에센스 조건을 교차 확인. 현재 사용하지 않는 아이템 또는 명백한 위험 방지는 별도.
- 별도 소환수 권장(셉터)이 최초 분류에서 빠졌으므로 추가한다. 실제 제작가를 모르면 미확인으로 유지.

## A. 카오스 주문 마법봉 — 동일 ilvl80+ Primordial Wand 후보
필수: +4 카오스 주문 스킬(P, ilvl75+ 가능). 실제 빌드 PoB 계산에 해당 스킬 태그가 적용되는지 확인. 동일 베이스·레벨·스킬·설정에서 비교해야 함. 주문 피해 증가(increased)와 증폭(more)을 다른 계산으로 취급.

| 단계 | 목표 접사 및 순서 | 멈출 지점 / 위험 |
|---|---|---|
| 저자본 | 마법 +4 및 좋은 S(선택 cast). 일반/상위 Sorcery로 P의 주문 피해 증폭 확보. 일반 32~36%, 상위 42~46%. | 2P1S 3유효면 사용; 현재 장비/완제품 비교. 빈자리만 일반 엑잘 추가, 목표가 훼손일 때는 P3 예약. |
| 중자본 | 똑같은 +4/상위 Sorcery P2와 cast를 보존, 부족한 S 1~2줄은 방향 엑잘. 4~5유효. | 마지막 P의 추가 후보(마나/적합 훼손)와 완제품 가격 비교. 이미 좋은 S를 굳이 삭제하지 않음. |
| 고자본 | 시작부터 ilvl80+ +4 비분열 P1, 두 빈 P, 희생 S가 있는 희귀 매물을 비교. Celestial Alloy의 +1 전체 주문/마나 혼합 P, 마지막 P에서 증폭 훼손 후보. | 기존 Sorcery crafted가 있으면 합금 가능 여부와 crafted 제한 확인. 희생 S 하나이면 대상 확실, 복수면 손실 위험. Echoes/Light로 훼손 실패만 복구. |
| 미러 후보 | 같은 베이스, +4 비분열 및 +1 전체 주문, 최고 주문 증폭, cast/위축/유효 접미 최상급을 목표. | +4 축성 +5는 가능성일 뿐, 수치 변화/비분열 조건. 가격·PoB·완제품 거래·미러 가능 상태 확인 후 판단. |

일반과 상위 에센스를 가격만으로 구분하면 안 된다. DB 공개 페이지의 24h 교환 표(09:18 KST 열람)는 일반 4.29 Ex/1(192건 표시), 상위 1 Ex/1.28(6195건 표시, 약 0.78 Ex/개)였다. **리그 범위/집계 종료시각 및 거래소 현재 호가 미확인**이므로 관찰된 참고값일 뿐이다. 해당 시점에는 상위가 오히려 저렴하게 표시된 반례이며, 실제 코치에서는 현재 올바른 리그의 교환 견적과 마법 베이스·완성품을 같이 비교해야 한다. 베이스 구매가와 완제품 가격은 미확인.

근거: [GGG 1.0 패치](https://pathofexile2.com/community/post/683/comment/1831), [마법봉 DB](https://poe2db.tw/Wands), [일반 Sorcery](https://poe2db.tw/Essence_of_Sorcery), [상위 Sorcery](https://poe2db.tw/us/Greater_Essence_of_Sorcery), [카오스 마법봉 연습](https://sekhemasandbox.com/guides/chaos-spell-wand/).

## B. Ice Shot 활 — 동일 ilvl81+ 고레벨 활 베이스 후보
필수: 빌드가 실제 이용하는 냉기/물리 피해, 공격 속도. 높은 flat 냉기 또는 물리 P가 자연으로 붙은 마법 1P1S에서 시작하며 번개 flat과 같은 옵션군 충돌 없는지 검증. Ice Shot 화살은 물리→냉기 전환 80%, 파편은 100% 전환이므로 번개 추가는 냉기 동결과 1:1 가치가 아니다. 동일 무기 공격속도·기본 피해·PoB 설정으로 비교.

| 단계 | 목표 접사 및 순서 | 멈출 지점 / 위험 |
|---|---|---|
| 저자본 | 마법 냉기 또는 물리 flat+AS. Electricity 일반 접두(1~3 to 55~60) 또는 상위(1~6 to 85~107); 번개 대신 실제 Ice Shot DPS/동결이 좋은 옵션 선택 가능. | 3유효에서 중단. 번개 과투자로 freeze 저하 시 냉기/물리 대안 또는 이미 완성된 활 구매. |
| 중자본 | 동일 베이스 시작 2P1S; P3 냉기/물리/스킬 중 실제 PoB 및 mod group에 맞는 것 하나, S2 유효 치명/속도 등. 방향 및 빈자리 유지. | 4~5유효면 사용, 생존과 가격을 함께 계산. |
| 고자본 | 같은 고레벨 활에서 T1 flat 냉기/물리 또는 핵심 P 분열 매물과 자연 고티어 반제품 비교; 분열은 4+ 분열 가능한 접사. 카오스 반복과 방향 보강. | 희생 S와 정지 기준 명시. 목표 훼손이면 빈자리 예약. 5~6유효 목표지만 비용·실패 비교 필수. |
| 미러 후보 | 동일 베이스에 최고 유효 flat/혼합/%물리(전환 빌드일 때), AS/치명/스킬 등 유효 6개와 품질·소켓·특수 효과. | 순수 물리 전환, 냉기 flat, 삼원소 활을 동일 목표로 간주 금지. 완제품 PoB 수치·미러 가능 여부까지 대조 후에만 등급 표시. |

09:18 KST DB의 24h 교환 표: 일반 Electricity 2.08 Ex/개(363건 표시), 상위 1 Ex/1.89(2965건 표시, 약 0.53 Ex/개). 리그 및 집계 종료시각·현재 호가 미확인. 베이스/완제품 가격과 실전 비교는 미확인. 상위 에센스가 일반보다 실제 저렴할 가능성은 보여주되, 지금 거래 집행 권장하지 않음.

근거: [일반 Electricity](https://poe2db.tw/us/Essence_of_Electricity), [상위 Electricity](https://poe2db.tw/us/Greater_Essence_of_Electricity), [Ice Shot 스킬](https://poe2db.tw/us/Ice_Shot), [활 제작 사례](https://exilesbase.com/blog/poe2-weapon-crafting-1-0).

## C. 셉터 — 소환수 / Rattling Sceptre
스킬을 사용하는 실제 베이스가 같은지 확인(스켈레탈 워리어 부여 등). +4 소환수는 ilvl78+, 순수 정신력 T1 61~65%는 ilvl82+의 후보. 저자본은 +3 또는 기존 정신력 충분할 때 +4 저렴한 매물을 찾는 별도 분기. 모든 자본 단계에서 현재 정신력으로 소환수 한 마리 추가되는 정수 임계값이 더 중요한지 먼저 확인.

| 단계 | 목표 | 방법과 중단 |
|---|---|---|
| 저자본 | +2~3 또는 합리적 +4와 충분 정신력/아군 피해 | 마법 +스킬이나 Spirit P → 일반/상위 Command로 아군 피해 증가 55~64 또는 75~89% P 확보 → 유효 S. 3줄이 충분하면 중단. |
| 중자본 | +4/아군 피해/정신력 세 P 목표 | ilvl82+ +4 mag → Greater Command → 접미만 2~3개 보강 → 마지막 P만 Jawbone 훼손(정신력/하이브리드 후보); 수치 목표 불발이면 대체품 비교. |
| 고자본 | +4/Spirit 보호, 필요한 경우 Puppet Master 특화 | 별도 2P2S 희귀에서 S 둘 모두 희생 가능할 때만 Dextral Crystallisation + Adaptive Alloy(P), 여유 소켓으로 Astrid's Creativity 조건을 충족할 때 Runebinder Alloy(S)로 추가. command를 자주 쓰지 않으면 일반 아군 피해가 더 유리할 수 있음. 정신력/아군 피해/Adaptive는 +4와 함께 4P 불가. |
| 미러 후보 | 분열된 +4 또는 비분열 축성 후보를 별도로 비교, 고티어 정신력·아군 피해·속도 등 | +4 분열 매물과 직접 4+ 분열 가능 무작위 경로 비용. 3최고 P 또는 특수 스택 경로의 비용, PoB 소환 개수와 명령 스킬 가동률 확인. 완제품 비교 없이 돈 무제한으로 반복하지 않음. |

12/22 [POE2FUN 거래 샘플](https://poe2fun.com/guides/poe2-minion-sceptre-crafting-guide)은 희귀 Rattling 5D 비분열과 30D +4 분열 예, 조건부 평균 29.08D 계산을 제공한다. 120개 +4 Rattling 매물(분열 8개) 하위/중앙/상위 사분위 50/95/151.25D이며 미완성과 완성이 혼합되어 있어 그대로 완제품 비교값으로 사용 불가. 12/25 [플레이어 사례](https://www.reddit.com/r/Poe2BudgetCraftGuide/comments/1ysjl33/crafting_minion4_75_damage_rattling_sceptre_with/)는 4개 베이스 40~56D와 Ancient Jawbone 개당 5~7D 등을 보고했지만 실제 성공 비율·현재 가격으로 일반화하지 않음. 두 자료의 베이스 원가 불일치 자체가 현 시세를 재확인해야 하는 이유다. [12/13 Nut Nut 제작 영상 요약](https://poexile.com/news/2026-12-13-nutnut-summon-sceptre-craft/)의 ilvl35 이하 저레벨 재련 사례는 별도 캠페인 경로이며 고레벨 무기에서 동일 상승을 보장하지 않음. [DB](https://poe2db.tw/us/Sceptres), [일반 Command](https://poe2db.tw/us/Essence_of_Command), [상위 Command](https://poe2db.tw/us/Greater_Essence_of_Command).

## D. 코치 v2.5.4 주얼 회귀 테스트: 2P2S 한도 및 훼손 위험
1. 카탈로그 M14를 수정했다. 일반 주얼은 2P2S, 훼손 필수이면 정확한 면 마지막 슬롯을 예약한다. 무작위 4번째 줄까지 엑잘한 뒤 훼손하면 안전 추가가 아니다.
2. [DB 훼손 규칙](https://poe2db.tw/us/Desecrated_Modifiers): 기존 접사가 가득 차면 무작위 제거가 동반되며 방향 징조로 찬 면을 강제하면 그 면의 기존 옵션이 위험하다. [Basic Jewel](https://poe2db.tw/us/Basic_Jewel) 특수 예외는 별도.
3. v2.5.4 [coach.py L83~96](https://github.com/2HB-2HB/poe2-coach/blob/fe03b4fd1b5cfcfc784c2067a6e754a8dcdb7e75/app/poe2coach/craft/coach.py#L83-L96) 및 [craft_rules.json](https://github.com/2HB-2HB/poe2-coach/blob/fe03b4fd1b5cfcfc784c2067a6e754a8dcdb7e75/app/poe2coach/data/craft_rules.json) 일반 희귀 3P3S 한도만 사용한다. [sim.py](https://github.com/2HB-2HB/poe2-coach/blob/fe03b4fd1b5cfcfc784c2067a6e754a8dcdb7e75/app/poe2coach/craft/sim.py#L88-L133)는 LIMIT Rare=3이며 일반 시뮬레이터 목록에 Jewel이 없어 미지원으로 보인다. 따라서 **제작 데이터 편입 전에** 일반 주얼이 들어오는 경로와 별도 cap 구현을 검증할 것. 실제 UI에서 5번째 줄이 생성된 것을 확인한 것은 아님.
4. 현재 _desecrate는 강제 면 빈자리를 계산한다. generic cap=3이 잘못 적용된 주얼 경로라면 삭제 없이 더 추가할 수 있다고 잘못 판단할 여지가 있다. 금지 옵션 미선택·보존선과 optional 분리까지 확인 필요.

| 입력 (ordinary rare) | 목표 | 기대 안전 동작 |
|---|---|---|
| 2P1S, S 훼손 | S2 빈자리 | Cranium 안전 추가; P 보존 |
| 1P2S, S 훼손 | S 꽉 참 | P에 빈자리 있어도 Dextral 강제 시 기존 S 삭제 위험, 모두 필수면 제안 금지 |
| 2P2S, S 훼손 | full | 기존 affix 제거가 필요한 위험 경로, 필수 보호면 중단. 여분에서만 별도 승인된 리스크 시도 |
| 2P1S (주문12%·카오스12%·시전4%), 기존 모두 보호 | 빈 S에 실제 유효 훼손 후보 확인 | 정확히 후보와 비용 확인 전 현 상태 사용. 실제 주얼은 변경하지 않음. |
| 특수 cap, 고유, 희귀 아닌 주얼 | 예외 | 일반 cap 적용하지 말고 별도 규칙; 확인 불가 시 안내 중지 |

**실제 시뮬/게임 실행 없음.** 표는 테스트 명세이며 예상 결과. 프로덕션 코드 수정 없음. 다음 작업: 같은 베이스/역할의 실제 완제품 가격과 개별 제작 경로 replay 여부, 특히 두 에센스의 정확한 mod ID 충돌, 접사별 원본 증거/공식 패치, 셉터 등 노락 분류 전체 자료화.
