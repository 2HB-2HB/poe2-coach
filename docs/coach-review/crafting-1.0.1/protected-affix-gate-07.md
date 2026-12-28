# 7차 최종 통합 준비 — 보호해야 할 접사의 값은 제약 조건

2026-12-28 KST. [9개 합성 데이터 검사](protected-affix-fixtures-07.json) 9/9 통과. 실제 코치·게임 테스트는 하지 않았으며 사용자 실물 아이템과 기본 브랜치에 변경 없음. [17시 알고리즘 보완](algorithm-design-06.md)에 연결하는 수락 기준.

## 관찰한 2.6.0 소스
- [Target.met_by](https://github.com/2HB-2HB/poe2-coach/blob/514245717ee1e91e20648d1e4ed7178db41e0b97/app/poe2coach/craft/coach.py#L36-L49)는 group/side/tier까지 검사한다. 현재 수치 37%를 유지해야 하는 별도 값 또는 접사 식별자는 정의되지 않음.
- [Coach._simulate](https://github.com/2HB-2HB/poe2-coach/blob/514245717ee1e91e20648d1e4ed7178db41e0b97/app/poe2coach/craft/coach.py#L454-L478)는 난수 표본마다 이전 충족 목표가 이후에도 있는지 세고 손실 비율을 반환한다. 37→35% 같은 tier 내 재롤, 유저가 원하는 목표에는 없지만 유지할 다른 좋은 줄, 드문 손실 분기를 표본에서 놓친 경우를 별도로 지키지 못함.
- [Ranking](https://github.com/2HB-2HB/poe2-coach/blob/514245717ee1e91e20648d1e4ed7178db41e0b97/app/poe2coach/craft/coach.py#L1002-L1041) 및 [Stop check](https://github.com/2HB-2HB/poe2-coach/blob/514245717ee1e91e20648d1e4ed7178db41e0b97/app/poe2coach/craft/coach.py#L1575-L1605)의 p_loss 0일 때 반드시 지킬 줄을 잃지 않는 듯한 문구는 structural proof가 아님. 예제로 실제 손실 확률이 (합성) 0.1%인 시도를 1,000번 독립 샘플링해도 전부 무손실일 확률은 약 36.77%. POE2 실제 odds가 아니다.
- [Fractured modifier](https://poe2db.tw/us/Fractured_Modifiers)처럼 명시적으로 고정된 속성을 해당 삭제 연산에서 제외하는 조건과 임의 블록 기반 후보를 구분.

## 수락 기준
목표(goal: 유효한 그룹/티어/최소값)와 보호(keep: 정확한 기존 ID, 접두·접미, 실제 값 또는 유저 지정 최소값, 고정 여부)를 별도 필드로 둔다. 이미 있는 좋은 수치가 희귀도 추가보다 가치 있다면 해당 줄을 보존하는 정책을 우선한다. 행동마다 먼저 재화 사용 조건과 보호줄의 가능한 변경·삭제·재롤 결과를 전수 범주로 확인. exact_value 또는 minimum_value 정책을 명시하고, 동일 group/tier만 남았다고 보호 조건을 통과시키지 않는다.

- protected_risk = impossible / possible / unresolved / illegal. 사용자 '보호' 정책인 경우 **impossible** + 합법 행동만 1순위 '지금 사용'. 샘플 0건만으로 impossible 판정 금지. 가능한 손실 또는 검증 못한 분기는 별도 위험 선택/보류/완제품 구입이나 새 베이스 비교, 실제 보호가 되는 경우에만 확률·가격으로 순위화.
- 희귀도 부가 목표 달성 가능성이 커도 기존 보호 줄 제거가 가능한 연산은 strict 추천에 표시하지 않는다.
- 샘플 fixture: Rare Pearl Ring 가정 ilvl75, chaos P37% 보호, cold P39% 원치 않는 줄, cast20%/fire40%/cold31% 3S 모두 보호, 마지막 P1 빈자리. 1회 일반 Exalt는 합법/가드 통과 조건이면 기존 줄 보존이나 빈자리 소모. 실패하면 다음 상태부터 계산하고 `1/p`를 자동 기대 비용으로 제시하지 않음. 접두 한정 삭제는 보호 chaos가 후보이므로 차단(Cold만 제거하는 것이 아니다). chaos가 실제 분열된 별도 합성 입력이면 호환 삭제 연산에서 제거 후보가 아님. 접미 한정 삭제는 모든 S 보호라 차단. 37→35 같은 그룹 유지도 exact 보호 실패.
- 실제 데이터 누락/미공개/특수 출처 여부 불명은 unresolved로 분리; 소스 확인 전 권장 중지. 모든 방법 위험하고 완성품 견적 없음이면 "현재 장비 유지. 비교 가격 미확인." 구매 추천 자체도 미검증 가격 단정 금지.
- 기존 UI를 새로 설계할 필요 없이 추천 카드, 상태/확률/실패 문구에서 일관되게 적용. 실제 코치 회귀는 fixture의 정상 복사·화폐 양·원본 상태 보존과 함께 실행한 뒤 배포 판단. 사용자 스크린샷 그대로의 실제 ilvl·아이템 상태를 가정하지 않는다.
