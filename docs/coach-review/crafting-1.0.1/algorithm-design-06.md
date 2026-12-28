# 6차 보완 · 17시 제작 알고리즘 검증: 상태 전이, 확률의 출처와 손실 제어

2026-12-28 KST 독립 연구. [6차 조사](budget-checkpoint-06.md) 이후 코치의 최종 데이터·추천 엔진을 설계하기 위한 보완. [실행한 데이터/산술 검사 13개](algorithm-fixtures-06.json) 모두 통과(독립 JS 데이터 계산, 실제 코치/게임 실행 아님). [카오스 지팡이 사례·대안](final-evidence-caster.md)도 이번 보완에 포함. 6차 옵션 ID 수 2,508는 바꾸지 않으며 다른 연구 브랜치를 열지 않았다.

## 1. 실무적으로 가장 큰 오류: 가중치 100% 일치 여부와 정확한 확률은 다르다

PoE2DB [Weightings 원문](https://poe2db.tw/us/weightings)은 게임 파일에서 실제 스폰 가중치를 얻을 수 없으며, 커뮤니티 실험(재조합)과 일부 비재조합 부위의 거래 목록 분석으로 추정한다고 명시한다. 최신 해당 웹 [반지 페이지](https://poe2db.tw/us/Rings)도 이 안내를 포함한다. 따라서 DB의 1000/500 값은 단순 게임 공식 가중치라고 부르지 않는다. PoB2 raw 0/1은 가중치가 아니라 eligibility 신호. 둘을 섞어 정확한 확률을 단정하지 말 것.

현재 [코치 2.5.8의 mod_weights.json](https://github.com/2HB-2HB/poe2-coach/blob/e1d7523a6f092ea4c97e58710795582c9d1ec269/app/poe2coach/data/mod_weights.json) fetched **2026-12-16**. 12/28 현재 [1.0.1 패치](https://poe2db.tw/us/Version_1.0.1) 반지·목걸이 시전 속도 등장 빈도 및 반지 속성 증가 피해, 생명력 재생 빈도가 달라졌다. 속성 피해는 *roughly* 50% 증가 언급이라 과거 weight를 1.5배 해서 공식 현재 가중치라고 말할 수 없다. 현재 자료와 추정 방법까지 재검증이 필요하다. 확률 표시:
- 불가능: 부위/등급/슬롯/보호/재화 조건이 맞지 않으면 확률 대신 사용 불가.
- 후보 없음: 실제 풀과 조건 확인하고 0 후보인 경우에만 0%.
- 확정: 정상 장비 상태와 재화 전제 검증 후 결과가 유일할 때.
- 검증된 현재 확률: 모든 후보의 현재 patch·class·source 조건·상대 가중치 및 선택 정책과 삭제/다중 공개의 결합 분포가 검증될 때만.
- 추정: 날짜·실험 방법·상대 가중치 범위 명시. 일부 누락 또는 과거 patch 자료는 수치 대신 후보 수, 시나리오 범위, 단계의 장단점만.
- 미확인: 범위를 방어할 수 있는 데이터가 없으면 null; median으로 대체 후 검증된 % 표시 금지.

## 2. 진주 반지 사례의 데이터 재계산: 원본 보호와 1.0.1 사용 기준

기존 사용자 익명 스크린샷과 유사한 **ilvl75 가정 테스트** (실제 item level 미확인): ordinary Pearl Ring, P ChaosDamagePercent6의 group IncreasedChaosDamage 있음, S 세 칸 가득, 남은 P 2칸 중 접두 희귀도 ItemFoundRarityIncreasePrefix3 (16–19%, modifier level47) 목표. [PoB2 pinned ring base](https://github.com/PathOfBuildingCommunity/PathOfBuilding-PoE2/blob/cce19dded62c037ef570ebbcb7080dc18adb83cb/src/Data/Bases/ring.lua) raw tags default, ring, genesis_tree_caster, genesis_tree_minion. [ModItem](https://github.com/PathOfBuildingCommunity/PathOfBuilding-PoE2/blob/cce19dded62c037ef570ebbcb7080dc18adb83cb/src/Data/ModItem.lua)을 독립 파싱하여 일반 상태에는 default+ring만 허용, 먼저 이미 보유한 group과 실제 ilvl/면을 필터한 뒤 currency floor 예외 적용. DB [minimum modifier level](https://poe2db.tw/us/Minimum_Modifier_Level)은 whole modifier type이 제외되는 경우의 예외 및 화폐 사용 최소 ilvl을 설명한다.

| 화폐 수준 | raw genesis 포함 후보 | 일반 후보 | 일반에 섞이면 안 되는 추가 후보 | 접두 희귀도 lv47 후보 |
|---|---:|---:|---:|---|
| 기본 (0) | 125 | 94 | 31 | 남음 |
| 상위 (35) | 67 | 48 | 19 | 남음 |
| 완벽 (50) | 47 | 34 | 13 | 남음 |

즉 이전 coach 스크린샷/보고의 67→47은 raw context까지 포함한 일치값. 일반 상태에서 제거되는 13개에는 MinionDamage5~7, MinionLifeRing4~6, SpellDamageRing5~7, SpellCostEfficiency4~5, ArcaneSurgeEffect3, CurseEffectiveness3가 포함된다. **데이터에서 발견한 수치이며 게임 실측 아님.** 패치 소스에서 활성 main 2.6.0을 검토한 결과 변경 범위에 moddb/weight 데이터는 없으며, 실제 코치 현재 풀도 소스의 raw tag 처리 경계 확인이 필요하다. ilvl81/100에서도 따로 기록. 일반 반지에는 해당 문맥을 기본적으로 붙이지 말고 Genesis 등 구체적 출처에서만 태그를 결합. 일반과 special의 택일 금지, 획득된 special 옵션을 보유한다고 다음 일반 Exalt가 자동으로 special 옵션 풀에서 뽑히는 것으로 가정하지 않는다.

과거 weight 파일의 일반 94/48/34 모든 ID가 존재하여 coverage=100%인데도 **현재 확률은 미확인**이다. 계산 점검용 legacy sum 66,500/31,800/21,200, target 1,000 (과거 weight만 나눠 1.50%/3.14%/4.72%). 1.0.1 속성 그룹의 과거 값만 단순 1.5배한 가정에서는 1.41/2.94/4.41%; 이 숫자는 현재 게임 확률·가격 판단용이 아닌 오차 민감도 fixture이다. 현재 확률은 JSON null. 보유 실물은 건드리지 않는다. 반지 접미 가득 찼을 경우 Greater Opulence(접미)가 이 P를 추가하는 확정 재화가 아님도 6차에서 검증했다.

## 3. 코치 제작 추천 알고리즘(설계안)

목표 옵션을 696개 또는 91개 레시피에서 단순 매칭하는 대신, 레시피는 사전 조건과 행동 후보를 고르는 **검색 시작점**으로 활용한다. 사용자 입력은 장비 원문(템레벨, 현재 접사/값, 실물 플래그), 목표 역할/빌드, 보호해야 할 옵션, 비용 상한, 허용 손실. 기본 3P3S, 일반 주얼 2P2S, 매직 1P1S를 출발점으로 사용하되 실제 베이스/룬의 cap 변화(예: Dusk 4P2S, Gloam 2P4S, Penumbra 5P1S, Tenebrous 1P5S의 소스 implicit; 현 시즌 획득 별도 확인; Serle +1S)와 crafted cap(기본 1, Astrid +1)을 분리. 실제 아이템 클래스/상태에서 유효한 규칙 확인 전 자동 추천하지 않는다.

**상태 S** = {patch, base/class, 실제 ilvl, rarity, 출처 문맥, 각 접사 ID/group/side/roll/flags, 최대 P/S, 분열/훼손/미공개/축성/타락/수정불가, crafted count/cap, socket/augment/rune/품질, 보유 재화, 정확한 active omen, 현재 빌드/보호줄/목표, 남은 예산과 가격 시각}. 슬롯·문맥·보호줄을 포함하지 않는 동일 문자열 이름의 아이템은 동일 상태로 합치지 않는다.

**행동 A**: 현재 유지, 직접 구매, 에센스/엑잘/카오스/소멸/표식 공개/훼손 공개/재추첨/거래/별도 베이스 시작 등. preflight 공통 함수에서 부위, 희귀도, ilvl, 자리, 보호 대상, source 별 eligibility, group 및 삭제 후보, 분열/미러/축성, 중복 활성 징조를 검증. 확정 재화라도 삭제가 RNG이면 단계 전체 확정 아님. 일반 태그의 풀에 source-only ID를 넣지 않는다.
- 일반 추가는 P/S 선택 규칙 확인 → 유효 group만 → 가중치 또는 검증된 상대 확률 → 범위 roll 분포. 두 줄이면 첫 결과 따라 두 번째 풀 재계산. 단순 같은 확률 곱하거나 공개 후보를 독립으로 가정하지 않음.
- 삭제+추가의 경우 삭제별 분기마다 남는 group, slot, 새 후보를 다시 계산. 하나의 기존 보호 줄이 삭제 가능하면 보호 손실 분기가 존재; 사용자 정책에서 손실 0 요구하면 추천 불가. 일반 엑잘 실패는 슬롯을 채우므로 같은 상태 재시도 아님.
- 실패 결과는 (동일 상태로 재시도 / 회복 필요 / 목표 일부 충족하여 유지 / 원치 않는 분열·축성·좋은 줄 손실로 종료 / 폐기 혹은 재판매)로 별도 표현. 검증 불가한 결과는 데이터 보완/직접 확인으로 중단.
- 각 후보에서 성공률, 보호 손실률, 예산 초과/실패출구, 최소·최대 재료 벡터, 기대/상한 비용, 실제 PoB DPS/EHP/마나/버튼 지표, 완제품 비교가를 분리. 가격은 같은 league/time/ratio와 충분한 표본일 때만 통화 환산. 검증되지 않은 가중치/완제품 시세에서 정밀 기대비용을 지어내지 않음.

## 4. 확률/기대비용 계산의 재현 기준

정확히 한 번의 정해진 면 추가이고 후보마다 상대 가중치와 선택 규칙이 검증된 경우만 p = [목표 후보 weight 합]/[모든 적격 weight 합]. 삭제 후보와 추가가 조건부 연결되면 p = Σ Pr(삭제 i) × Pr(목표 추가 | 삭제 i). 미공개 후보 여러 개와 선택권은 결합 분포/중복 규칙에 따라 달라진다.

예산 한도와 보호줄을 가진 상태공간에서 유한 단계 DP/beam search 사용: 행동 성공·회복·재시작·중단을 각각 다음 상태로 두고 기대 비용 및 성공/보호 손실 확률을 누적. 완제품 구매와 현재 유지가 항상 후보. 가격/확률 미확인인 경로는 검증된 값보다 우위라고 정렬하지 않고 자료 요구. 예산이 낮으면 T15·저항·생존·편의 필수 목표 만족 시 조기에 멈춤. 높은 투자자는 더 비싼 목표를 선택해도 위험 한도는 따로 설정.

**가상의 산술 실험(게임 확률과 무관):** A: 각 시도 성공 0.2, 동일 상태 실패 0.7, 보호 손실 종료 0.1, 비용 10, 최대 3회 ⇒ 성공 43.8%, 보호 손실 21.9%, 미완성 34.3%, 기대 지출 21.9. B: 성공 0.1, 동일 상태 실패 0.9, 보호 손실 0, 비용 3, 최대 3회 ⇒ 성공 27.1%, 손실 0%, 미완성 72.9%, 기대 지출 8.13. 위험 0 정책에서는 A 제외. 확률이 미지이면 합성 예제를 표시할 뿐 현실 기댓값으로 사용 금지. 실패가 변형 상태인 경우 위 동일 상태 공식을 적용하지 않고 전이 상태별 재계산.

## 5. 코치 2.6.0 반영 전제 및 추가 검증
[2.5.9 →2.6.0](https://github.com/2HB-2HB/poe2-coach/compare/e1d7523a6f092ea4c97e58710795582c9d1ec269...514245717ee1e91e20648d1e4ed7178db41e0b97)에서 6차의 재화 preflight 의견 중 Gnawed/Ancient, 표식 ilvl, 군주 부위 제한, 일반 Essence magic-only, 특수 essence rare-replace 반영을 소스 확인. 원본 앱/실기 실행 확인은 하지 않았다.

- 우선 고쳐야 할 확률 문제: [moddb.py weighted_pool/weights_known](https://github.com/2HB-2HB/poe2-coach/blob/514245717ee1e91e20648d1e4ed7178db41e0b97/app/poe2coach/craft/moddb.py#L130-L169)의 class weight ID 존재와 현재 정확한 weight를 구분. 기본 pool에서 Genesis context 제거하고 현재 출처 검증. 일반 반지 fixture의 94/48/34 candidate ID 비교(검증된 patch 기준으로 수정 가능한 테스트), 실제 사용자 반지 스크린샷의 ilvl 모름 상태까지 차단.
- 특수 cap은 실제 베이스 및 룬의 stat을 반영. [State.limits](https://github.com/2HB-2HB/poe2-coach/blob/514245717ee1e91e20648d1e4ed7178db41e0b97/app/poe2coach/craft/coach.py#L75-L105)는 희귀 주얼만 2P2S를 적용한다. 일반 ring의 cap-changing implicit와 Serle 같은 socket-bound cap는 별도 검증 전 제작 추천을 보류. crafted cap도 ordinary cap과 독립. 베이스가 현 시즌에서 얻을 수 있는지는 별도.
- [sim.py 특수 essence](https://github.com/2HB-2HB/poe2-coach/blob/514245717ee1e91e20648d1e4ed7178db41e0b97/app/poe2coach/craft/sim.py#L375-L399)는 Essence of the Breach를 rare-replace로 분류하지만 Rolled 생성 시 fractured 플래그 없이 append한다. [1.0 공식 변경 DB 미러](https://poe2db.tw/us/Version_1.0.0)와 [Crafted Modifiers](https://poe2db.tw/us/Crafted_Modifiers)는 Breach가 fractured crafted +20% max quality라고 명시. 실제 결과는 일반 접사처럼 삭제 가능하게 두지 말고 fractured 상태로 보존 및 crafted count 처리. 해당 특수 재화의 실제 game input/eligibility 미확인이면 연습과 추천을 차단.
- 최종 통합에서는 각 공통 행동의 성공/실패 전이, 재료별 증거 및 실제 재현 여부를 기계 판독 스키마에 넣고, 두 독립 연구를 patch/부위/역할/동일 상태의 행동으로 비교한다. 단순 데이터 수 경쟁이 아니라 잘못된 조언과 위험한 조작을 줄이는 것이 목표.
