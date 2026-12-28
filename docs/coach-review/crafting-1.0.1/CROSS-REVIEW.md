# 1.0.1 제작 연구 교차검증 및 코치 반영 우선순위

2026-12-28 KST. 독립 조사 [동결본 c65e98c](https://github.com/2HB-2HB/poe2-coach/tree/c65e98c16c824e773f75ac6a07f448a2a43d54a8/docs/coach-review/crafting-1.0.1) 이후 Claude의 [확정본 85cd762](https://github.com/2HB-2HB/poe2-coach/tree/85cd76248ce28f0edb6580f8ad242b7c519ece2a/research/crafting-1.0.1) 및 [최신 f26dcb0](https://github.com/2HB-2HB/poe2-coach/tree/f26dcb0166325a016c2e266de10eb4bb1dee29c7/research/crafting-1.0.1)를 확인했다. 양쪽 모두 개요를 한 차례 읽었던 이력을 문서에 남겼으며 각각 최종본 고정 후 비교했다. 완전히 블라인드였다고 표현하지 않는다. 비교용 데이터와 검토 문서만 추가, 앱/원본 변경 없음.

## 1. 실제 대조 결과

| 항목 | 버니 조사 | Claude 조사 |
|---|---:|---:|
| 범위 | 27 장비 라벨 + 경로석·고유 별도, 일부 무기군 보류 | 27 부위, 도끼/도리깨/클로 보류 |
| 자본대 | 기초 91 경로 + 49역할×4 = 196 후보(중복 역할 포함) | 696 부위×목적×자본 행, 675 적용 가능 + 21 해당 없음 |
| 실증 분류 | 제작자 요약 29/사용자 스크린샷1 등, 실기 재현0 | 레시피65 실제 사례 연결, 가이드115·계산35·이론21·응용273·설계166·해당없음21 |
| 원문 | 230개 고유 링크 + 사용자 사례1, 출처 유형 혼합 | 사례474행(종전465행 이후 갱신), 사례 URL281(동일 문서 여러 사례 포함) |
| 단계 검사 | 별도 합성 수학/보호/데이터 검사 | 675 레시피 및 4,526 분기 검사, PoB 3,303 완료형 입력, 39 고의 오류 검사 보고 |
| 특수 데이터 | 2,508 테이블+ID, 에센스82·증강319명칭 별도 | 2,015 bare mod ID, mod_groups.json 직접 읽음 |

Claude recipes.json 696행 및 cases.json 474행을 파일 줄 범위를 나눠 JSON으로 읽었으며, coverage.json으로 65/115/35/21/273/166/21을 검산했다. 종전 465·233/274/168 요약 대신 최신 자료로 비교. 6차 영상 문서는 별도로 검토했다.

- 출처 URL은 앵커/끝 슬래시 등을 정규화 후 **공통 27개**, 우리에만193개, Claude 사례에만254개. 모집단이 달라 고유 성공 사례 수로 합하지 않는다. 우리 쪽은 코드/공식/DB·Reddit 등도 포함한다.
- 접사 ID: Claude가 테이블명을 생략했으므로 우리 2,508 테이블+ID를 bare ID2,484개로 변환. **교집합1,696, 그룹·면·레벨 일치1,696/1,696, 차이0**. 우리만788 ID 텍스트, Claude만319. 공통 원천 PoB2라 게임 실증과 다르다. 수치/태그/테이블 충돌24개와 실제 사용 가능 여부는 별도 검증. 미포함 데이터 자동 활성화 금지.
- 우리 196 자본대 후보 모두 Claude의 가까운 목적과 동일 자본대에 대응, 360개 연결 및 서로 다른 Claude304 레시피 ID. 392행은 해당 후보와 연결하지 않음. [comparison-catalog.json](comparison-catalog.json)에 모든 연결/남은 ID 목록을 기록. 출혈은 카오스 상태이상이 아니며 특수 radius/Diamond 주얼은 일반 주얼과 다름. 인접 역할 연결이지 정확한 레시피 동치 판정은 아님.

## 2. 양쪽 일치 + 현행 코치 상태

| 규칙 | 결론 | 최신 2.6.1 소스 |
|---|---|---|
| Genesis 일반 반지·벨트 제외 | 채택 | 수정 확인. 진주 반지 예제47→34, 6.5%는 해당 소스 추정 |
| 일반3P3S, 주얼2P2S, 마법 유틸1P1S | 채택, 특수 cap 별도 | 주얼 추천 제한 반영, 시뮬레이터 지원 별도 |
| 최소 접사 레벨과 전체 그룹 제외 예외 | [게임 설명](https://poe2db.tw/us/Minimum_Modifier_Level), 아이템 레벨 확인 | floor_keep/min_ilvl 확인, Exalt35/50 및 Transmute/Augment44/70 |
| 일반 에센스 Magic→Rare | [현행 설명](https://poe2db.tw/us/Essence) | 2.5.9~2.6.0 흰 장비 오류/특수 Rare replace 수정 |
| 분열 가능 후보4 이상, 훼손 제외 | [현행 DB](https://poe2db.tw/us/Fractured_Modifiers) | 기존 테스트 pass, 최신 조건 확인 |
| 기본 재련/갉힌 뼈 ilvl64, 상위/완벽35/50, Ancient40 | [제련 DB](https://poe2db.tw/us/Forgemarks) | 2.5.9 이후 경계 적용, 주얼 별도 |
| 군주 징조 무기/장신구 | 채택, Focus/Shield/Quiver 분류 불명 보류 | 2.5.9 이후 gate 확인 |
| 축성/타락 안전 차단 | 채택, 특수 허용 액션 별도 | 최신 Sanctified 문제→중단 소스 확인 |

## 3. 차이·미확정 조건

1. **Crafted 한도:** 양쪽 기본1, Astrid 장착 예외 +1 일치. Claude는 거의 모든 에센스/합금이 crafted이고 상위 에센스 뒤 거절이 있었다고 분류. 그러나 6차 Q1은 첫 crafted가 상위 에센스였는지 명시되지 않았다고 기록. [현재 DB](https://poe2db.tw/us/Crafted_Modifiers)의 Breach는 명시적인 crafted+fractured, 나머지 개별 보장 옵션에는 동일 표시가 없는 경우가 있다. 정확한 실제 플래그와 액션이 기준; 식별 불명인 두 번째 crafted는 위험 보류. 일반 에센스 출신이라고 곧바로 전부 허용하거나 전부 거절하지 말고 실물 Alt/복사 상태와 여분에서 사용가능 조건 검증. 독립 지팡이 사례에서도 Astrid 필요 여부 미확정.
2. **완벽 에센스/합금 대상 면이 가득 찼을 때:** Claude 영상 Q9 및 가이드는 그 면에서 삭제된다고 설명. [현재 sim](https://github.com/2HB-2HB/poe2-coach/blob/02a6fa07cd72a034e094d2b4e6d5fe78de4db1a1/app/poe2coach/craft/sim.py#L376-L401)은 양쪽 랜덤 삭제 후 잘못된 면이면 중단. 현행 공식 문구는 random removal만 확인. 대상 P/S, 반대면 징조, 그룹 중복/분열 조건을 분리해 실제 게임 확인 전 확정 보장 금지.
3. **공개 훼손의 재련 표시:** Claude Lolcohol 및 커뮤니티 자료는 공개 훼손 표시와 재훼손 가능 주장. [현재 추천](https://github.com/2HB-2HB/poe2-coach/blob/02a6fa07cd72a034e094d2b4e6d5fe78de4db1a1/app/poe2coach/craft/coach.py#L1268-L1285), [sim](https://github.com/2HB-2HB/poe2-coach/blob/02a6fa07cd72a034e094d2b4e6d5fe78de4db1a1/app/poe2coach/craft/sim.py#L425-L433)은 훼손 제외. 공개/미공개, 분열 유무, 표시 상태와 재련 후를 구분. 현재 문구는 기존 분열 위에 새 표시 금지이지 반대 순서(표시 후 분열 후 재련)를 직접 입증하지 않는다.
4. **6차 영상:** Claude [검증 문서](https://github.com/2HB-2HB/poe2-coach/blob/f26dcb0166325a016c2e266de10eb4bb1dee29c7/research/crafting-1.0.1/round6/SIMULATION.md) 15개 중 글/설명 기반10, 자막 의존4, 충돌1(V06). V01/V12 표시→분열→재련, V04 공개 훼손 절사, V08 훼손 업그레이드는 규칙 검증 전 보류. V06은 소멸이 표식을 지운다는 반대 보고가 있어 차단. 성공 제작 수에 더하지 않는다. 타임스탬프와 원문 링크는 추가 조사 근거.
5. **예산과 비용:** Claude 5/30/600D 구간은 제안, 12/28 00:12 UTC 기준 1D=23C=371Ex 시세도 현재 호가 아님. 1회 재료비에서 베이스/재시도/누락 재화 제외. 우리 쪽의 목표별 개선과 보호선·가격 값을 결합. 미러급은 가격/6 T1만으로 판정 금지. 예산은 사용자 동적 선택, 시장·완제품과 비교.
6. **ID 범위:** 788/319 차이는 범위 차이이며 오답 아님. 특수 table+ID·출처·등장 가능성 재검증 후 합친다. 우리 Coin/Corrupted/augment, Claude 넓은 분류/사례/시세·단계 시험은 상호 보완.

## 4. 코치 우선순위

Claude [2.5.6 실행 결과](https://github.com/2HB-2HB/poe2-coach/blob/f26dcb0166325a016c2e266de10eb4bb1dee29c7/research/crafting-1.0.1/tests/results_2.5.6.json) 19 pass/14 fail/4 unsupported는 과거 결과. [2.6.1 최신 소스](https://github.com/2HB-2HB/poe2-coach/tree/02a6fa07cd72a034e094d2b4e6d5fe78de4db1a1) 및 [CI](https://github.com/2HB-2HB/poe2-coach/actions/runs/52259002651) 성공을 확인했으나 해당 37개를 현재 버전에서 재실행한 것은 아님.

P1:
- A2 필수 훼손 슬롯 예약. [현재 code](https://github.com/2HB-2HB/poe2-coach/blob/02a6fa07cd72a034e094d2b4e6d5fe78de4db1a1/app/poe2coach/craft/coach.py#L840-L857) 여전히 두 줄 엑잘을 생성하고 [감점](https://github.com/2HB-2HB/poe2-coach/blob/02a6fa07cd72a034e094d2b4e6d5fe78de4db1a1/app/poe2coach/craft/coach.py#L1132-L1143)만 적용. 두 접두 빈칸, 접미 full, Kurgal 필수일 때 단일 추가만 추천. 필수 예약 hard gate, 선별 위험 모드만 표시. 실제 사용자의 완성 반지 유지.
- I5 [Alchemy 게임 문구](https://poe2db.tw/us/Rarity)는 일반/마법 모두 희귀 4줄. [현재 sim](https://github.com/2HB-2HB/poe2-coach/blob/02a6fa07cd72a034e094d2b4e6d5fe78de4db1a1/app/poe2coach/craft/sim.py#L346-L350)은 Normal만 허용. Magic 기존 1/2줄 보존/교체는 원문이 상세하지 않으므로 여분에서 actual state 결과 확인 후 코치/시뮬레이터/문구 통일.
- G1 Breach dual flag, 실제 cap/보존선/최소 수치 검사. [독립 최종 6절](FINAL-RESEARCH.md)과 [보호 gate](protected-affix-gate-07.md).
- F4 및 동일 면 perfect: 3절에 제시된 원문/저가 fixture 검증 후. I3 1.0.1 수치 현 버전 다시 대조, C3/E6/H3/K1 미지원 기능도 현재 직접 시험 전 pass 아님.
- 코치 기존 43개 레시피 유지. 과거와 현재의 테스트 결과 구분. UI 전면 개편/앱 실행 변경 없음.

## 5. 권장 통합 기준

Claude의 696개 목적/단계/실패 분기와 사례·시세를 기본 후보로, 우리의 table+ID·특수 출처·증강 인덱스 및 [확률/비용/손실 상태 전이](algorithm-design-06.md)와 결합. 동일 베이스·태그·면·레벨·액션·결과에 맞춰 다시 검증. 현재 장비 유지/완제품 구입/직접 제작 세 선택을 제공하고 합법성, 보호선/예약, 상태 전이, 증거, 확률 및 비용, 실제 PoB 개선 순으로 평가. 시세/확률 unknown=null, 샘플 loss0≠완전 안전.

1. 현재 2.6.1에서 과거 37개 기준 + 예약·정확 보호선/dual flag·Alchemy 검사를 재실행. 
2. 독립 PoB parsing/단계 검사와 실제 옵션/선택 범위/보존선을 비교. Claude 테스트 4,526 분기는 확인된 규칙 안에서의 성공이지 게임 실기/성공 확률이 아니다.
3. 6차 모순 규칙과 특수 분기는 실제 여분에서 확인. 비용과 확률 증거가 없는 고가/미러 루프는 자동 추천 보류.
4. 두 동결본 보존. 검증 성공한 경로부터 코치 후보 변경 및 회귀 검사. 자동 합병 금지.

기계 판독 [comparison-catalog.json](comparison-catalog.json) (고정 커밋 ea835a09b3a45f963c80689a8093c730653bec49 / blob e0cc618d8f4d8090678426bdd3764c3fdf73179d)에 양쪽 ID·URL, 자본대 연결 및 현재 소스 상태 기록. 실제 게임 조작0; 두 연구 원본과 기본 브랜치 변경0.
