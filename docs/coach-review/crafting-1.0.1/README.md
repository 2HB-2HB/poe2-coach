# POE2 1.0.1 범용 제작 연구 — 1차 체크포인트 (2026-12-28)

> **2026-12-28 Claude 교차검토 1차 정정(최신):** [6개 오류 원출처 검증·수정 및 이견](RECIPE-REVIEW-RESPONSE-01.md). 현재 [catalog.json](catalog.json)과 [final-catalog.json](final-catalog.json)이 수정본이며, 아래 독립 조사 수량/고정 커밋은 정정 이전 역사적 스냅샷이다. A03/A11/A14/W22/B04/U03 수정; crafted 두 번째 사용 기본 차단, 개별 플래그 실게임 검증 보류. 196개 자본별 후보 보존. 현재 출처 236 고유 URL + 1 사용자 사례, seed 슬롯 28개(장비 26개; 한손검은 05-10/05-11에 유지).

> **양쪽 최종 교차검증:** [비교 결과/코치 반영 우선순위](CROSS-REVIEW.md) · [비교 카탈로그](comparison-catalog.json) · [고정 커밋 451208c](https://github.com/2HB-2HB/poe2-coach/commit/451208c6840f2ec912272d7f1ddab0f9d23a1dec). 공통 bare 접사 ID1,696 그룹·면·레벨 일치, 196 자본대 후보와 304 Claude 레시피 인접 매핑. 자동 합병 및 실제 게임 검증 아님.

> **2026-12-28 독립 최종 (7차)**: [최종 보고서](FINAL-RESEARCH.md) · [기계 판독 카탈로그](final-catalog.json) · [동결 커밋 c65e98c](https://github.com/2HB-2HB/poe2-coach/commit/c65e98c16c824e773f75ac6a07f448a2a43d54a8). 91 초기 경로, 49×4 자본 후보, 2,508 접사 ID, 230 고유 출처 URL. 게임 실기·동등 완제품 시세 미검증. 최종 규칙 및 후속 실제 테스트 기준은 최종본 우선. Claude 비교는 이 동결본 이후 별도 기록.


**검토용 자료, 프로그램에 아직 반영하지 않음.** 현빈 목표는 전 장비, 전 피해 유형 및 운용 역할에서 저자본·중자본·고자본·미러급 제작 루트를 확보하고, 실제 결과를 통해 코치가 선택을 비교하게 하는 것이다. 미러급에 한정하지 않는다. Claude Duet과 **각자 동일 전체 범위를 독립 조사**하고 검증 후 병합한다. 91개 출처 항목(이 중 하나는 익명 플레이 사례), 15개 공통 제작 방식, 91 역할·부위별 경로 초안 중 30개는 제작자 사례 요약/사용자 스크린샷 경로로 표시했다. 이는 91개 성공 실험이나 검증 완료를 뜻하지 않는다. 영상 제목만 확인한 것, 구버전 응용, 구체적인 절차 미확인 자료는 분리했다. 실제 게임/시뮬레이터 실험과 현 시세는 아직 직접 검증하지 않았다.

- [17시 6차 보완: 제작 추천 상태 전이·가중치 버전·진주 반지 후보 비교·13개 산술/데이터 검사](algorithm-design-06.md) · [검증 JSON](algorithm-fixtures-06.json) · [카오스 지팡이 실제 사례와 비용 분기](final-evidence-caster.md)
- [6차 심층검토: 특수 옵션 972개 추가(이전 3~5차와 합쳐 2,508개), 에센스 82×클래스 매핑 769, 증강 319종·702슬롯 행, 재화 사용 조건 및 코치 코드 차이](budget-checkpoint-06.md) · [특수 접사](special-mod-index-06.json) · [에센스/룬](essence-rune-index-06.json) · [베이스 후보/13 데이터 검사](special-base-candidates-06.json) · [차율라/덫 무재화 검증 계획](validation-fixtures-06.md)
- [15시 5차 심층검토: 27개 프로필·696개 접사 ID·22역할×4자본 88후보, 덫/검/육척봉/부적/창/방패/특수 주얼](budget-checkpoint-05.md) · [베이스별 옵션·목표·합성 계산 JSON](base-mod-index-05.json)
- [13:00 심층검토: 22 대표 베이스·1,216개 접사 ID 및 19 역할×4 자본 분기](budget-checkpoint-04.md) · [베이스별 접사 인덱스](base-mod-index-04.json)
- [11:04 심층검토: 네 부위 201개 접사 ID, Eldra 5후보, 자본별 20분기 및 복구 비용](budget-checkpoint-03.md) · [선택 접사 JSON](mod-slice-03.json)
- [10:20 심층검토: 물리 활 대안, 화살통 분열 차단, 신발 역할 분기, 주얼 후속 검증](budget-checkpoint-02.md)
- [09:20 후속 심층검토: 동일 무기 자본별 12개 후보 및 주얼 안전 가드](budget-checkpoint-01.md)
- [정규화 JSON](catalog.json): 역할, 제작 목표, 베이스, 공통 방식, 절차, 실패, 출처/신뢰도, 검증 상태.
- 기존 앱 데이터와 코드(main 포함)는 변경하지 않음. 검증 결과의 근거 중심 병합만 추후 검토.

## 단계별 기준

| 자본 단계 | 목표 | 중단 기준 |
|---|---|---|
| 저자본 | 필수 1~2옵션 + 유효 보조 1~2줄, 3~4 유효줄 목표. 매물과 제작 1회 비용을 우선 비교. 고가 표식·축성·좋은 줄 삭제 금지. | 필수 충족, 실전 T15 진입에 충분하면 유지 |
| 중자본 | 필수 상위 티어 + 보조 2~3줄, 4~5 유효줄. 반제품 및 목표 훼손 하나를 비교. 현재 아이템을 지우지 않는 경로 우선. | 추가 제작 기대비용이 동등 완제품 교체가보다 크면 중단 |
| 고자본 | 목표 접두/접미까지 5~6 유효줄; 확률·실패 처리와 예산을 명시. 보호 옵션은 분열 등 합법적 고정 활용. 특수 옵션은 실제 빌드에 필요한 경우만. | 필수 손실 확률 허용 안 되면 현재 완성품 보존 |
| 미러급 후보 | 해당 빌드 최상위 6유효, 각 수치 및 특수효과·품질·소켓·축성의 실제 영향 검증. 미러 가능 상태와 시장 거래 비교. 미러급 여부는 외부 매물/실제 PoB 계산 전 단정 금지. | 리스크나 기대비용이 한도를 넘거나 실제 개선이 미미하면 완제품 구매/미러 서비스 비교 |

### 역할별 옵션 우선순위 (개별 저·중·고·미러 루트 검증 필요)
- **wand**: P 스킬 레벨>주문 피해 증폭·빌드 피해; S 시전속도>유효 치명/위축/능력치; 차율라만 카오스·위축 특화. 초반 3 유효, 중반 4~5, 고자본 6, 고가 +1 합금/축성 후보.
- **staff**: P 스킬/증폭, S cast/crit/빌드별 특수. 피해 분열은 고가, 스킬 비분열 축성 경로와 비용 비교.
- **attack_weapon**: 실제 스킬 계산 기준 PDPS/EDPS, 스킬레벨, AS, 치명. 저가 높은 base DPS/필수 1~2, 중가 유효 flat+%/속도, 고가 추가 혼합/스킬, 미러는 로컬 수치 및 특수 옵션.
- **body**: 생존 부족 보완. 생명/ES/회피/방어도/Spirit 중 필수 선택, P3 제한. S 저항/deflect. 저가 방어+2저항, 중가 2방어+저항, 고가 3방어 또는 Spirit 조합, 미러 수치/특수 재련.
- **helmet**: 빌드 필수 스킬 또는 방어/생명, 저항; 저가 3유효, 중가 4유효, 고가 특수 minion/rarity + 5~6유효, 미러 실제 ES/소환 실효 검증.
- **gloves**: 공격은 flat/스킬/AS, 주문은 ES/시전/빌드별 규칙; 저가 2~3유효, 중가 3~4, 고가 5~6, 미러 특수 +2와 좋은 flat 보존.
- **boots**: 이속 최우선; 25~30% 진입, 30%+생존/저항 중급, 35%+5~6유효 고급, 미러는 수치/희귀도/특수·실제 이동속도.
- **ring**: 피해 유형별 증가 주문 vs flat 공격. 저가 1딜+1~2저항, 중가 딜2+저항2, 고가 딜+또는 생존/희귀도 3P3S, 미러 특수 베이스/촉매/훼손.
- **amulet**: 스킬/정신력/주 능력치 필수, low +2 또는 필요한 Spirit, mid +3/3~4유효, high +3/5~6유효, mirror 품질/축성 +4/+5는 해당 태그 조건에서만.
- **belt**: 호신부 슬롯/생명·마나/저항 필수. 저가 3유효, 중가 4~5, high 6 및 충전 특화, 미러 특수 Genesis/혈표식 별도.
- **focus**: 스킬+1 및 ES/증폭, 저항/시전; 저가 +1+2유효, 중가 +1+3~4, 고가 +1+증폭+ES+3S, 미러 특수와 수치 비교.
- **shield**: 막기·방어 유형/생명/저항. 3/4/5~6유효 단계, 특수 처리 별도.
- **quiver**: 활 damage/스킬·flat/AS/치명. 비용 대비 실제 주스킬 DPS; 3~4/4~5/5~6유효 및 최고 수치.
- **jewel**: 최대 4 일반 모드. low 2~3유효, mid 3유효 고수치, high 4유효, mirror 전용 특수 socket/유효 수치; 일괄 6줄 목표 금지.
- **utility**: 마법 flask/charm 2개 접사; 등급별 적정 base/수치·품질이며 희귀화나 6줄 가정 금지. Waystone은 수익성 및 위험 필터.
- **unique**: 고유 매물 및 특수 효과만; 일반 budget 3~6 affix 모델 미적용.

## 공통 제작 방식

### M1 마법 베이스 + 에센스
- 선행 조건: 정상/마법, 해당 에센스 적용 가능 · 1P1S를 확인, 목표 옵션군 중복 금지 · 에센스가 어느 쪽을 추가하는지와 빈자리 확인
- 단계: 좋은 필수 한 줄 마법 구매 또는 진화+확장 → 상위/일반 에센스로 희귀화하여 지정 옵션 추가 → 잘못 붙은 경우 같은 방법 재사용 가능 여부 검토; 희귀화 후 일반 에센스 불가 → 방향 엑잘로 필요 면 채움, 훼손용 마지막 자리 예약
- 실패: 가치 낮은 베이스면 판매/새 베이스; 보호 옵션이 있는 희귀에서는 삭제 무작정 금지
- 보장 범위: 에센스가 지정한 옵션만; 다른 추후 옵션은 RNG

### M2 희귀 반제품 구매 → 추가/마지막 슬롯
- 선행 조건: 빈 접두/접미 존재 · 타락·축성 여부 확인 · 기존 보존 옵션 식별
- 단계: 반제품 vs 완제품·비용 비교 → 목표 면에 일반/상위/완벽 엑잘, 필요시 방향 징조 → 마지막 1자리 훼손 또는 합법적인 마무리 → 완료 또는 차선 목표면 중단
- 실패: 풀 접사에서 무작위 재료 사용 금지; M4/M5/M8 조건 검토
- 보장 범위: 빈자리에 추가하는 경우 기존 접사 유지; 원하는 추가 옵션 RNG

### M3 분열 고정 + 반복 카오스
- 선행 조건: 희귀, 분열 가능 옵션 4개 이상 · 이미 분열/표식 여부 및 허용 상태 확인 · 최종 축성할 수치라면 스킬 레벨을 고정하지 않는 선택 고려
- 단계: 희귀 4개 분열가능 줄 확보; 원하는 숫자 신성 작업 후 분열 → 분열 성공 전 다른 줄 고정되면 해당 계획 중단/판매 → 고정 옵션 활용하여 나머지 줄 정리, 카오스 반복 → 섞인 면 보호가 중요하면 M4/M5
- 실패: 분열 실패는 되돌릴 수 없으며 다른 베이스 필요
- 보장 범위: 선택 분열 아님; 분열된 줄 보존

### M4 면 제한 카오스/소멸/엑잘 + 절사
- 선행 조건: 제거될 모든 후보의 mod level 및 보호 여부 파악 · 방향은 제거/추가 중 정확히 어느 쪽을 제한하는지 별도 적용 · 양면 빈자리 여부 확인
- 단계: 일반 소멸/카오스와 방향 제약의 제거 후보 비교 → 절사는 최저 속성 레벨의 제거 가능 줄 전부 확인; 보호 줄 포함·불명일 땐 추천하지 않음 → 공격/방어 등 원하는 추가 면은 빈자리/그룹까지 검사 → 실제 결과 재복사 후 다음 행동 계산
- 실패: 원하는 줄이 제거되면 중단 후 목적 재설정; 삭제 확률과 새 옵션 확률을 분리
- 보장 범위: 방향/최저 레벨 규칙이지 원하는 옵션 보장 아님

### M5 빈자리 훼손 → 공개 → 재시도
- 선행 조건: 일반 희귀, 훼손 이미 없음 · 종류별 뼈(해당 장착 슬롯) · 원하는 면에 빈 자리, ilvl/군주 후보 확인
- 단계: 면을 정해야 하면 좌/우 강령술, 올바른 뼈 → 검은 피/군왕/군주 징조는 해당 군주 계열 랜덤 보장, 원하는 줄/세 후보 전부 보장 아님 → 영혼의 우물에서 3후보 중 선택, 메아리는 공개 단계 1회 리롤 → 실패 확정 후 빛+소멸로 훼손 줄만 지우고 재시도
- 실패: 훼손/표식 기존 존재·풀 슬롯이면 차단 또는 삭제 위험 따로 표시; 모드가 확정된 후 메아리 적용 금지
- 보장 범위: 빈 슬롯에서 기존 줄 유지, 공개 선택과 원하는 줄의 등장 분리

### M6 합금/완벽·타락 에센스 선택 교체
- 선행 조건: 희귀, crafted count 제한; Astrid 추가 crafted는 유효 소켓 필요 · 목표 그룹 충돌 없음 · 추가될 면에 빈자리 또는 제거될 동일 면 확인
- 단계: 보존하고 싶은 면의 반대쪽 제거 방향 징조 활용 검토 → 올바른 합금/에센스 지정 옵션을 추가하며 eligible 후보 하나 제거 → 가능한 유효 옵션 제거 후보가 여러 개면 전부 표시 → 추가 후 모든 조건 재확인
- 실패: 앞선 좋은 줄을 잃으면 해당 루트에서 멈추거나 복구 비용 재평가
- 보장 범위: 새 줄 종류 확정, 제거는 무작위; 유효 후보 하나일 때만 특정 제거 확정

### M7 촉매 가중 엑잘
- 선행 조건: 장신구 및 촉매 해당 태그·정확한 대상군 검증 · 가중 엑잘 조합과 여러 줄 추가 시 실제 빈자리 수 · 기존 품질 보유
- 단계: 목표에 해당하는 촉매로 품질 설정 → 촉진하는 찬미 징조 + 필요한 방향 엑잘 → 가중치 소비됨; 재시도 시 다시 품질 필요 → 마지막에는 실제 착용용 촉매/품질 재적용
- 실패: 후보가 많고 수치 낮으면 보호 옵션 유지, 재화/완제품 비교
- 보장 범위: 태그 가중치 증가이지 flat/% 피해 및 목표 T1 확정 아님

### M8 신규 재련 표식 선택 교체
- 선행 조건: 이미 분열 줄 없음, 재련 전 · 선택 제거할 줄 확인 · 상위/완벽 재료와 item level 제한 및 무기·방어구·장신구 적합
- 단계: 나쁜 줄을 직접 선택하여 표식으로 대체 → 필요한 모든 표식을 재련 전에 붙임 → 재련 벤치에서 무작위 새 분열 접사 → 좋은 결과만 계속; 실패하면 재련 재도전은 새 베이스
- 실패: 좋지 않은 새 줄도 분열 고정될 수 있음; 절대 반복 가능한 소멸로 표현 금지
- 보장 범위: 고른 줄 제거, 결과 불확정

### M9 피의 표식 전용 접미
- 선행 조건: 미분열/재련 전, 유형 맞는 혈액병 · 지울 접미 지정, 전용 풀 검증
- 단계: 접미 선택하여 피의 표식 부여 → 재련 후 전용 Bloodforged 접미 공개 → 성공할 경우만 나머지 제작 → 이미 분열/재련은 금지
- 실패: 고정된 잘못된 옵션은 되돌릴 수 없음; 새 베이스
- 보장 범위: 전용 풀 접근, 특정 옵션 확정 아님

### M10 품질·소켓·신성·축성/타락 마무리
- 선행 조건: 베이스 요구치, 품질·소켓·제작 옵션과 착용 시 계산 검증 · 분열 값은 미리 맞춤 · 최종 변형 전에 모든 작업 완료
- 단계: 품질과 적합한 소켓/룬/목걸이 부여 → 신성 오브는 허용되는 기존 값 범위 재굴림(전체 변경 주의) → 축성 또는 타락은 선택; 서로 다른 결과·상태 구분 → 실패시 같은 아이템 재축성 보장 없음
- 실패: 완성품 보호가 목표면 종료; 축성/타락 도박은 별도 베이스
- 보장 범위: 일반 신성/축성/타락 차이; 축성 숫자는 78~122% 변동, 분열 옵션 제외

### M11 저레벨 상승형 재련
- 선행 조건: 아이템레벨 35 이하 등 현재 상승형 재료 제한 확인 · 해당 모드 상위 티어와 베이스를 확인 · 아직 분열/재련 없음
- 단계: 올릴 좋은 줄 선택 → 상승형 재련 표식을 여러 개 붙인 뒤 한 번 재련 → 실제 상위 티어 분열 결과 확인 → 캠페인에서 사용; 종결 ilvl82에는 적용하지 않음
- 실패: 레벨 높은 베이스에 사용 가능한 것으로 안내 금지
- 보장 범위: 해당 재료가 허용하는 티어 상승, 일반 무작위 재련과 구분

### M12 고유 아이템·특수 변형 분리
- 선행 조건: 정확한 고유 베이스 및 변형 구매 가능 여부 · 이미 타락/축성인지 확인
- 단계: 고유 완제품/소켓/옵션 비교 구매 → 품질·소켓·신성은 허용 상태만 → 타락/바알 함양 등 실제 고유 전용 규칙만 따로 모델링
- 실패: 일반 희귀 엑잘/에센스/훼손 경로 적용 금지
- 보장 범위: 고유 전용 변동값과 옵션군; 특정 함양 옵션 확정 아님

### M13 일반 마법 플라스크·호신부
- 선행 조건: 일반/마법 해당 베이스 · 희귀 불가와 등급별 접사 제한
- 단계: 진화/확장으로 목적 접두+접미 1/1 → 실패 저가면 새 베이스 → 품질 허용 플라스크 마무리; 고유 별도
- 실패: 제왕/엑잘로 희귀화 금지
- 보장 범위: 추가 RNG

### M14 일반 주얼 2P2S/액체/훼손
- 선행 조건: 정확한 주얼 클래스, 일반 희귀 2P2S · 특수 일시/험악/고유 슬롯 구분.
- 단계: 마법 2줄 → 제왕 3줄 → 필요한 훼손 면에 빈자리가 있으면 예약. 훼손이 필요 없고 일반 옵션 목표라면 엑잘로 4줄 또는 3유효 중단. 액체/원시 혈석은 제거·분열 위험 별도 검토.
- 안전 추가 조건: 목표 면이 비어 있을 때만 Cranium. 반대 면만 비거나 2P2S가 꽉 찼을 때 훼손은 기존 옵션 삭제 위험; 필수 줄 보존이면 중단. Echoes/Light는 기존 적절한 훼손 후보 재시도.
- 실패: 5번째 줄/중복 훼손/고유 장착 오류 금지. 자세한 [자본별 무기 및 주얼 회귀 검토](budget-checkpoint-01.md).
- 보장 범위: 주얼 전용 규칙; 포텐트 액체의 특수 제작을 일반 5줄로 가정하지 않음.

### M15 경로석 지도 목적 제작
- 선행 조건: 해당 경로석 tier/실제 감당 가능한 옵션 조건 · 경로석 전용 고유/접사 한도
- 단계: 일반→연금 4줄→엑잘 또는 변환/확장/제왕 후 6줄 → 이익/안전/몬스터 강도 등 목적별 필터 → 위험 옵션 카오스 한 번/판매/제외 → 척추뼈 훼손 또는 바알은 선택
- 실패: 삭제된 전용 징조 금지, 위험 옵션 조합은 중단
- 보장 범위: 일반 RNG; 1.0 경로석 전용 제한

## 역할별 루트 인덱스

등급은 해당 경로의 연구 출발점이며 고정 재화 가격과 동일하지 않다. 상세 절차 및 실패 시 대응은 JSON의 `routes` 참조. 일례로 R01은 실제 플레이 결과, W02는 실제 장비에서 역설계한 후보, J05는 실제 제작자 영상 요약이며 각각 검증 수준이 다르다.


### wand
| ID | 역할 | 기본 단계 | 목표 | 방식 | 근거 |
|---|---|---|---|---|---|
| W01 | 카오스 주문 | entry | 스킬 +4; 주문 피해 증폭; 시전속도; 마나 | M1, M2, M5 | derived_current |
| W02 | 카오스 주문 / 차율라 절망 | mirror_candidate | 카오스 +4→축성 +5 가능; +1 모든 주문/마나 합금; 주문 피해 증폭; 시전속도; 위축 | M2, M5, M6, M4, M10 | adapted_from_real_build |
| W03 | 냉기 주문 | endgame | 냉기 주문/피해 증폭; 시전속도; 마나/치명타 | M1, M2, M5, M6 | derived_current |
| W04 | 화염 주문 | endgame | 화염 스킬; 주문 피해 증폭; 시전속도; 필요 시 점화 | M1, M2, M5, M6 | derived_current |
| W05 | 번개 주문 | endgame | 주문 피해 증폭; 시전속도; 치명/마나 | M1, M3, M4, M5 | derived_current |
| W06 | 마나·아크메이지 및 범용 주문 | endgame | 마나; 스킬; 증폭; 시전속도 | M1, M2, M6, M5 | derived_current |

### staff
| ID | 역할 | 기본 단계 | 목표 | 방식 | 근거 |
|---|---|---|---|---|---|
| W07 | 모든 주문 미러 후보 | mirror_candidate | 모든 주문 +4→축성 +5 가능; 주문 피해 증폭; cast/crit/mana | M3, M4, M5, M6, M10 | creator_route_summary |
| W08 | 카오스 ED/Contagion | mirror_candidate | 카오스 스킬; 증폭; 위축; 시전속도 | M3, M4, M5, M6 | creator_route_summary |
| W09 | 냉기/화염/번개 주문 | endgame | 피해증폭; 해당 원소/마나; 시전속도 및 치명 | M1, M3, M4, M5 | derived_current |

### bow
| ID | 역할 | 기본 단계 | 목표 | 방식 | 근거 |
|---|---|---|---|---|---|
| W10 | 물리 활 | endgame | % 물리; 추가 물리; 혼합 물리; 공격속도; 스킬 | M1, M4, M5, M6 | creator_route_summary |
| W11 | 가스화살 / 고물리 미러 | mirror_candidate | %물리 T1; 혼합 물리/스킬; 공격속도; 필요 투사체 | M3, M4, M5, M10 | creator_route_summary |
| W12 | 원소 활: 냉기/번개/화염 및 삼원소 | endgame | 원소별 flat/AS/스킬; 필요 냉기·번개 혼합 | M1, M2, M3, M5 | derived_current |

### crossbow
| ID | 역할 | 기본 단계 | 목표 | 방식 | 근거 |
|---|---|---|---|---|---|
| W13 | 석궁 오일/수류탄 | mirror_candidate | 물리%/flat; 화염 flat; 상태이상; 스킬 및 공격 관련 | M1, M6, M9, M5 | creator_route_summary |
| W14 | 물리/번개/냉기 공격 | endgame | flat·%물리 혹은 원소; 공격속도; 스킬 | M1, M3, M4, M5 | derived_current |

### dagger
| ID | 역할 | 기본 단계 | 목표 | 방식 | 근거 |
|---|---|---|---|---|---|
| W15 | 원소 단검 | endgame | flat 원소; 공격속도; 원소 침투/유효 접사 | M1, M5, M8 | creator_route_summary |
| W16 | 물리 단검/독 | endgame | 물리 피해; 공격속도; 치명; 빌드별 독 | M1, M3, M4, M5 | derived_current |

### spear
| ID | 역할 | 기본 단계 | 목표 | 방식 | 근거 |
|---|---|---|---|---|---|
| W17 | 물리 창 | entry | flat phys; 공격속도; 스킬 | M1, M2, M5, M10 | creator_route_summary |
| W18 | 원소/치명 창 | endgame | 해당 원소 flat; 치명; 속도; 스킬 | M1, M3, M5 | derived_current |

### quarterstaff
| ID | 역할 | 기본 단계 | 목표 | 방식 | 근거 |
|---|---|---|---|---|---|
| W19 | 물리 근접 / 회전 | endgame | %물리; flat; +근접 스킬; AS | M1, M3, M5 | derived_current |
| W20 | 원소/하이브리드 몽크 | endgame | flat 원소; AS; 스킬; 치명 | M1, M2, M5 | derived_current |

### two_hand_sword
| ID | 역할 | 기본 단계 | 목표 | 방식 | 근거 |
|---|---|---|---|---|---|
| W21 | 양손 물리검 | endgame | flat·hybrid 물리; 스킬; 공격속도 | M1, M5, M6, M8, M9 | creator_route_summary |
| W22 | 양손 원소검 | endgame | flat 원소; 공격속도; 관통 | M1, M5, M8 | creator_route_summary |

### one_hand_sword
별도 한손검 제작 후보는 [05차 베이스·자본별 인덱스](base-mod-index-05.json)의 05-10 (Messer) 및 05-11 (Molten Shortsword) 참고. W22는 양손검 경로로 이동.

### mace
| ID | 역할 | 기본 단계 | 목표 | 방식 | 근거 |
|---|---|---|---|---|---|
| W23 | 한손/양손 둔기 물리·충격 | endgame | %물리/flat; 혼합; 스킬; 속도 | M1, M3, M5 | derived_current |

### talisman
| ID | 역할 | 기본 단계 | 목표 | 방식 | 근거 |
|---|---|---|---|---|---|
| W24 | 와이번 타리스만 | endgame | %물리; flat; speed/crit | M1, M5, M4 | creator_route_summary |

### trap
| ID | 역할 | 기본 단계 | 목표 | 방식 | 근거 |
|---|---|---|---|---|---|
| W25 | 덫 무기/Amphora | endgame | 덫 레벨; %물리; 재사용대기; 추가 물리 | M2, M5, M8 | creator_route_summary |

### weapon_other
| ID | 역할 | 기본 단계 | 목표 | 방식 | 근거 |
|---|---|---|---|---|---|
| W26 | 도끼/클로/플레일 기타 | blocked | 미확정 | M12 | unverified_scope |

### body
| ID | 역할 | 기본 단계 | 목표 | 방식 | 근거 |
|---|---|---|---|---|---|
| A01 | 순수 회피 | endgame | %회피 101~110; flat 회피 262~300; hybrid 또는 생명/정신력; deflect 24~26 | M1, M2, M5, M8 | creator_route_summary |
| A02 | 순수 방어도 | endgame | flat 방어도; %방어도; 원소 적용/저항 | M1, M5, M8 | creator_route_summary |
| A03 | 순수 에너지 보호막 | endgame | flat ES +91~96 (ilvl79); %ES 68~79 (Greater Enhancement, 해당 %접두); hybrid ES 또는 정신력(택1); 저항 | M1, M3, M5 | creator_route_summary |
| A04 | 냉기 주문 Bloodforged Heart of Ice | mirror_candidate | 정신력; ES; Bloodforge Heart of Ice; 저항 | M1, M9, M5, M10 | creator_route_summary |
| A05 | 회피/ES 하이브리드 | endgame | flat/hybrid 방어; %; 생명/정신력/저항 선택 | M1, M3, M5 | derived_current |
| A06 | 방어도/ES 또는 방어도/회피 혼합 | endgame | 방어 두 종류; 생명/정신력; 저항/deflect | M1, M2, M5 | derived_current |
| A07 | 차율라 생존 회피+로컬 ES 전환 | endgame | 회피 3000 이상 후보; deflect; 저항; 영체 수호 | M2, M3, M5, M10 | adapted_from_real_build |

### helmet
| ID | 역할 | 기본 단계 | 목표 | 방식 | 근거 |
|---|---|---|---|---|---|
| A08 | 순수 ES 및 희귀도/저항 | endgame | %ES 92~100; flat ES61~73; hybrid%39~42+life42~49; 희귀도 S15~18 | M1, M2, M8, M5 | creator_route_summary |
| A09 | 소환수 | endgame | 소환수 +2; ES/생명; 정신력 효율 | M1, M5 | derived_current |
| A10 | 생명력/방어/회피/혼합 | entry | 생명 또는 두 방어 접두; 부족 저항; 필요 능력치 | M1, M2, M5 | derived_current |

### gloves
| ID | 역할 | 기본 단계 | 목표 | 방식 | 근거 |
|---|---|---|---|---|---|
| A11 | 물리·삼원소 flat 공격 | endgame | 물리12~19/22~32; 화염25~29/37~45; 냉기21~24/32~37; 번개1~4/60~71; AS | M1, M2, M3, M5 | derived_current |
| A12 | +2 근접/공격속도 | endgame | 스킬; AS14~16 해당 풀; flat/방어·저항 | M2, M3, M4, M5 | creator_route_summary |
| A13 | +2 투사체 | endgame | Kolr's Hunt 투사체 +2; flat; AS; 저항 | M3, M4, M5, M9 | creator_route_summary |
| A14 | 주문·시전속도/ES | endgame | ES; 시전속도9~12 Swift Alloy 후보; 저항/생명 | M2, M6, M5 | derived_current |
| A15 | 생존/희귀도/저항 | entry | 유효 생명/방어; 저항·능력치; 빌드별 희귀도 | M1, M2, M5 | derived_current |

### boots
| ID | 역할 | 기본 단계 | 목표 | 방식 | 근거 |
|---|---|---|---|---|---|
| A16 | 저자본 이동속도 | entry | 30% 이동; 생명100~119 또는 ES68~79; 저항 | M1, M2, M5 | derived_current |
| A17 | 35% 최고속도/희귀도 | endgame | MS35; 생명/ES; 희귀도 및 저항 | M1, M2, M5 | current_simulator_route |
| A18 | 두 접두 분열/고급 생존 | mirror_candidate | 2 P 분열; MS30; 접미 저항/희귀도 | M8, M4, M5, M6 | creator_route_summary |
| A19 | 특수 타락 도박 | high_risk | 특수 훼손/타락 옵션 | M10, M12 | video_index_only |

### focus
| ID | 역할 | 기본 단계 | 목표 | 방식 | 근거 |
|---|---|---|---|---|---|
| O01 | ES 주문/차율라 | endgame | 모든 주문 +1; 피해 증폭20~21; flat ES; 저항/시전속도 | M1, M2, M5, M6 | derived_current |
| O02 | 원소 주문 추가 피해 / 냉기 | endgame | 추가 원소 피해/증폭; 시전속도 또는 치명 | M1, M2, M6, M5 | derived_current |

### shield
| ID | 역할 | 기본 단계 | 목표 | 방식 | 근거 |
|---|---|---|---|---|---|
| O03 | 탱커 / 방어도·블록 | endgame | 방어도; 블록; 생명; 저항 및 빌드별 ward | M1, M2, M5 | derived_current |
| O04 | ES/하이브리드 마법 생존 | endgame | ES·block·저항·정신력 가능 여부 | M1, M3, M5 | derived_current |

### quiver
| ID | 역할 | 기본 단계 | 목표 | 방식 | 근거 |
|---|---|---|---|---|---|
| O05 | 물리 활 | endgame | flat 물리; 활 스킬 피해; 공격속도; 투사체/치명 | M1, M2, M5, M6 | derived_current |
| O06 | 냉기/번개/화염 활 | endgame | 원소 flat; 활 관련 피해; speed/치명 | M1, M2, M5 | derived_current |

### ring
| ID | 역할 | 기본 단계 | 목표 | 방식 | 근거 |
|---|---|---|---|---|---|
| R01 | 카오스 주문·차율라 / 사용자 실사례 | endgame | 카오스37% P, cast20/fire40/cold31 S; 희귀도 P 또는 Kurgal full ES 주문 18% | M2, M5, M4 | user_screenshot |
| R02 | 카오스 주문 저자본/중자본 | entry | 카오스 증가; 시전속도; 2+저항; 생명/마나/ES 관련 | M1, M2, M7, M5 | derived_current |
| R03 | 물리 공격 | endgame | flat phys; 공격속도/저항; 필요 생명, 희귀도 또는 2원소 추가 | M1, M7, M5, M8 | creator_route_summary |
| R04 | 냉기 공격 | endgame | flat 냉기; 다른 flat/생명; 공격·저항 | M1, M7, M5 | derived_current |
| R05 | 냉기 주문 | endgame | 냉기 피해 증가 T1 35~40; cast; 저항; 마나/생명 | M1, M2, M7, M5 | derived_current |
| R06 | 번개 공격 | endgame | flat 번개; 속도/저항; 생명/다른 flat | M1, M7, M5 | derived_current |
| R07 | 번개 주문 | endgame | 번개 증가 T1 35~40; cast; 마나/저항 | M1, M2, M7, M5 | derived_current |
| R08 | 화염 공격 | endgame | flat 화염; other flat/생명; AS; 저항 | M1, M7, M5 | derived_current |
| R09 | 화염 주문 | endgame | 화염 증가 T1 35~40; cast; 저항/mana | M1, M2, M7, M5 | derived_current |
| R10 | 삼원소 공격·브리치 | high | 3 flat 또는 물리·원소 혼합; 속도; 저항 | M1, M2, M7, M10, M12 | derived_current |
| R11 | 공격/주문 희귀도 파밍 | endgame | rarity P16~19/S15~18; 저항; 공격/주문 피해 | M1, M7, M5 | creator_route_summary |
| R12 | 마나·3저항 | entry | mana; 3저항; 남은 공격/주문/생명 | M1, M7, M5 | creator_route_summary |
| R13 | 소환수/생존/능력치 | entry | 생명; 저항; 능력치; 소환 유효 옵션 | M1, M2, M7, M5 | derived_current |
| R14 | 특수 Genesis +1 주문 | high | 전용 +1 모든 주문 및 필요한 접사 | M12, M2, M7 | special_pool |

### amulet
| ID | 역할 | 기본 단계 | 목표 | 방식 | 근거 |
|---|---|---|---|---|---|
| N01 | 저자본 주문/생존 | entry | 스킬; 정신력/마나 또는 ES; 시전속도; 저항 | M1, M2, M5 | derived_current |
| N02 | 주문 +4 미러 후보 | mirror_candidate | 스킬+3→+4 가능 품질; 정신력; 시전속도; ES | M3, M4, M5, M7, M10 | creator_route_summary |
| N03 | 근접 +5 미러 후보 | mirror_candidate | 정신력; +3 natural→품질 +4→축성 +5 후보; 저항/ES | M3, M4, M7, M10 | creator_route_summary |
| N04 | 투사체 공격 | endgame | 투사체 레벨; 정신력; 속도/저항 | M2, M8, M5 | creator_route_summary |
| N05 | 소환수/정신력 | endgame | 소환수 레벨; Spirit; ES/생명; 저항 | M1, M3, M5, M7 | derived_current |
| N06 | 능력치 스태킹/방어/생명 | endgame | 주 능력치; all attrs; 생명/mana/ES; 저항 | M1, M3, M5, M7 | derived_current |

### belt
| ID | 역할 | 기본 단계 | 목표 | 방식 | 근거 |
|---|---|---|---|---|---|
| B01 | 저자본 생명/저항 | entry | life/mana; 저항; 호신부 슬롯; 필요 충전 | M1, M2, M5 | creator_route_summary |
| B02 | 고저항/호신부 | endgame | 3저항 또는 혼합 저항; life/mana/충전 | M2, M5 | creator_route_summary |
| B03 | 소환수 Genesis 전용 | high | minion splash; Bloodforged 접미; 소환 효율/저항 | M9, M5 | creator_route_summary |
| B04 | 플라스크 충전/호신부 운용 | endgame | 플라스크 충전 T1 0.57~0.62 charges/s (접두, ilvl75); 생명/mana/저항 | M1, M2, M5 | derived_current |
| B05 | Ingenuity / Mageblood | special | 빌드별 고유 효과 및 수치 | M12, M10 | special_pool |

### jewel
| ID | 역할 | 기본 단계 | 목표 | 방식 | 근거 |
|---|---|---|---|---|---|
| J01 | Ruby 물리/근접/화염 | entry | 물리·근접·화염·방어도; rage 등 빌드 맞춤 | M14, M5 | derived_current |
| J02 | Emerald 투사체/번개/공격 | entry | 투사체·공격·원소·회피·CDR/AS | M14, M5 | derived_current |
| J03 | Sapphire 주문/냉기/카오스/ES | entry | spell/chaos/cold/triggered dmg; cast speed; ES | M14, M5 | derived_current |
| J04 | Diamond 혼합/치명타 | endgame | 해당 전역 치명/방어/공격·카오스 최대저항 후보 | M14, M5 | derived_current |
| J05 | 저가 1유효 희귀 여러 개에서 4유효 제작 | endgame | 4 유효, 목표 damage/speed/def | M14, M5 | creator_route_summary |
| J06 | 희귀 최고급 4유효/재련 | high | 4유효 또는 희소 훼손/분열 | M14, M8, M5 | derived_current |
| J07 | 험악한(Sinister) 소켓 / 자로크 | endgame | 스킬·주문 피해·카오스·시전속도 등 | M14, M12 | derived_current |
| J08 | 타임로스트/범위·고유 주얼 | special | 실제 배정 노드와 반경 / Adorned 대상 | M12, M14 | special_pool |

### life_flask
| ID | 역할 | 기본 단계 | 목표 | 방식 | 근거 |
|---|---|---|---|---|---|
| U01 | 즉시/신속 생명 회복 | entry | 부분 즉시28~30% 또는 빠른 회복66~70(ilvl81); 충전 | M13, M10 | derived_current |
| U03 | 소환수·충전 지속 | endgame | 소환수 life recovery75~80% (접두 ilvl82) + 충전 접미 1개 선택: 0.25/s (ilvl45) 또는 소모량 30~32% 감소(ilvl83; ilvl82에서는 27~29%) | M13, M10 | derived_current |

### mana_flask
| ID | 역할 | 기본 단계 | 목표 | 방식 | 근거 |
|---|---|---|---|---|---|
| U02 | 마나 회복/유지 | entry | 회복 76~80/낮은 마나 조건; 충전 효율 | M13, M10 | derived_current |

### charm
| ID | 역할 | 기본 단계 | 목표 | 방식 | 근거 |
|---|---|---|---|---|---|
| U04 | 동결/기절/감전 등 상태 대응 | entry | guard355~500/생명285~350/마나230~300/기간36~40 중 하나; charge S | M13 | derived_current |
| U05 | 희귀도 파밍/가드 | entry | rarity trigger or guard; duration/charges | M13 | derived_current |

### waystone
| ID | 역할 | 기본 단계 | 목표 | 방식 | 근거 |
|---|---|---|---|---|---|
| U06 | T15 지도 수량/위험 조절 | endgame | 6접사 중 수익성과 빌드 감당 가능 모드 | M15 | derived_current |

### unique_gear
| ID | 역할 | 기본 단계 | 목표 | 방식 | 근거 |
|---|---|---|---|---|---|
| U07 | 차율라 고유: Vertex/Doedre/Windscream | special | Vertex 저주 +3~5 특수; Doedre 효과; Windscream 추가 저주 | M12, M10 | derived_current |

## 실제 플레이 검증용: 진주 반지

- 시작: 고정 시전속도 10%, 접두 카오스 피해 37%, 접미 시전속도20/화염저항40/냉기저항31. 요구레벨 60은 ilvl이 아님(정확한 ilvl 미확인). 4줄.
- 희귀도를 목표로 엑잘 사용했으나 냉기 피해 39%가 붙어 5줄이 됐다. 정확한 엑잘 등급은 확인되지 않았다. 카오스 37%와 동티어 후보이므로 해당 옵션을 보호하고 함부로 소멸하지 않았다.
- 남은 접두에 심연 훼손을 적용하고 공개하여 에너지 보호막 최대일 때 주문 피해 18%를 선택, 총 6줄이 됐다. 희귀도는 실패했으나 유효 스탯 유지. 정확한 자재 로그/시세/후보 확률은 미확인.
- 코치 회귀 테스트: 현재 접미 3/3, 접두 1/3→2/3→3/3, 필수옵션 보호, 희귀도 불발 시 삭제 금지 판단, 훼손 후보와 계열의 확률 분리, 완성품 유지/교체 비용 비교.

## 규칙 및 검증 기준
- 현재 1.0.1과 이전 리그 구분. 방향 대관식/연금술, 상위 소멸 등 획득 중단 징조 및 삭제된 합성/재조합 경로 자동 사용 금지.
- 접사 최대치, base class, item level, rarity, implicit/crafted/fracture/desecrated/corrupted, prefix/suffix, mod group 및 실제 재료 요구조건 확인.
- 미확인 exact odds·옵션명 번역·최신 시세는 null. 스크린샷 요구레벨과 ilvl 구분. weight 증가를 확정으로 표시하지 않음.
- 상위/완벽 엑잘·카오스·제왕 minimum modifier level35/50; 등급에 맞는 항목군 예외 확인. 모든 family tiers가 제외되면 최고 가능한 family tier 예외 가능. 태그/가중 계산 시 모델과 DB 교차 검증.
- 일반 rare 3P3S, 일반 rare jewel 2P2S, magic flask/charm 1P1S; 특수 베이스 허용 규칙 따로.
- 일반 단일 desecrated; 빈자리 추가와 풀 접사 랜덤 삭제 구분. Kurgal 계열 보장은 특정 후보 보장이 아님. Echoes와 Light+Annul은 단계별 유효 조건.
- 분열 orb ≥4 분열 가능한 접사, desecrated 제외; ordinary 3+훼손 1 경로 금지. 표식은 정해진 모드를 랜덤 교체하며 결과 fracture가 확정된 목표가 아님; 한 재련 세션.
- 합금/에센스 crafted 제한 기본 1, 공인된 Astrid 예외는 정확한 base/socket 및 현재 적용 조건 확인. 희생 옵션이 1개가 아니면 특정 줄 삭제 확정으로 표시 금지.
- 축성·타락·재련은 불가역 위험. 분열된 스킬 축성으로 수치 증가 가정 금지. 여분에서 먼저 검증. 품질·소켓·Divine과 순서 및 가능성 확인.
- 현재 1.0.1 반지 damage mod occurrence 및 cast/amulet 가중 변경은 확률 상대 변화, 50%p/25%p 아님. 낮은 티어 일부 수치 변경과 T1 구분.
- 주얼의 Potent/Ancient Potent Contempt cap 증가 자체 fractured 모드로 일반 5유효줄 가정 금지. Raw Bloodstone Sevira 미출시. Refined catalysts는 jewel, 일반은 jewellery.
- 각 목표의 가치=Pob2 skill별 지속 DPS/생존/ES/저항/Spirit/mana/movement 등. 빌드 역할 별 mod relevance; 단순 숫자 합산 금지.

비용은 현재 리그 실거래 화폐 교환/판매 매물과 측정 시각을 사용한다. 모르면 `null`(0으로 처리하지 않음). 개별 시도 성공확률과 실패 후 복구비용이 확인된 때에만 기대비용을 제시한다. 같은 결과의 완제품 구매와 실제 PoB 개선을 비교한다.

## 후속 조사
1. independently corroborate original creators and Korean local terms; distinguish full transcripts vs thumbnails
2. verify exact modifier IDs, weight, tier, range, slots & crafting legality in current DB; use patch 1.0.1 official source
3. for each item/use case, independently research specific low/mid/high/mirror paths, options and failure branches; do not simply copy shared level policy
4. cost sample based on current official trade/currency exchange, timestamp and range; enough observed listings for percentile
5. replay representative cases in crafting simulator with actual item states; record proof, no live crafting
6. cross-check full Claude Duet independent research (not divide scope); diff, dedupe and preserve contradictions
7. track missing categories incl current unique/special, all weapon subtypes; compare buy vs craft and PoB delta before production

## 근거 출처
- `official_1_0` [정식 출시 패치: 주문 레벨, 피해 증폭, 재련, 분열 조건, 품질](https://pathofexile2.com/community/post/683/comment/1569) — 2026-12-11 / official
- `official_1_0_1` [1.0.1: 반지 피해 가중치·시전속도·낮은 티어 수치 등](https://pathofexile2.com/community/post/24252) — 2026-12-24 전후 / official
- `db_coronation` [대관식·상위 소멸·연금술 방향 징조 획득 중단](https://poe2db.tw/us/Version_0.3.0) — 2025-08 (0.3.0) / official_patch_mirror
- `db_omen` [징조 실제 효과](https://poe2db.tw/us/Omen) — 2026-12-28 확인 / game_data
- `db_floor` [최소 속성레벨 예외](https://poe2db.tw/Minimum_Modifier_Level) — 2026-12-28 확인 / game_data
- `db_essences` [에센스·합금 적용 유형/효과](https://poe2db.tw/us/Essence) — 2026-12-28 확인 / game_data
- `db_desecrate` [뼈·훼손·군주 후보·빛·메아리](https://poe2db.tw/us/Desecrated_Modifiers) — 2026-12-28 확인 / game_data
- `db_forgemark` [재련 표식·피의 표식·분열 제한](https://poe2db.tw/us/Forgemarks) — 2026-12-28 확인 / game_data
- `db_sanctify` [축성 78~122% 범위 및 완료 제한](https://poe2db.tw/Sanctified_Items) — 2026-12-28 확인 / game_data
- `db_fracture` [분열/재련](https://poe2db.tw/us/Fractured_Modifiers) — 2026-12-28 확인 / game_data
- `db_ring` [반지별 옵션 티어·레벨](https://poe2.labutin.gg/mods/rings/) — 1.0.1 / 12-28 확인 / game_data_view
- `db_wand` [마법봉 옵션](https://poe2.labutin.gg/mods/wands/) — 1.0.1 / 12-28 확인 / game_data_view
- `db_body` [갑옷 방어 유형별 후보](https://poe2.labutin.gg/mods/body-armours/) — 1.0.1 / 12-28 확인 / game_data_view
- `guide_generic` [1.0 검증 범용 제작 가이드](https://brandon-van-zyl.github.io/poe2-crafting-guide/) — 2026-12-12 / current_guide
- `guide_attack` [무기 물리/원소/공속/스킬](https://brandon-van-zyl.github.io/poe2-crafting-guide/recipes/weapon-attack/) — 2026-12-12 / current_guide
- `guide_caster` [자연 스킬 레벨 또는 에센스 시작](https://brandon-van-zyl.github.io/poe2-crafting-guide/recipes/weapon-caster/) — 2026-12-12 / current_guide
- `guide_armour` [방어구 공통](https://brandon-van-zyl.github.io/poe2-crafting-guide/recipes/armour/) — 2026-12-12 / current_guide
- `guide_jewellery` [장신구 저자본/촉매](https://brandon-van-zyl.github.io/poe2-crafting-guide/recipes/jewellery/) — 2026-12-12 / current_guide
- `beginner_live` [최근 실연 소개의 색인 확인; 영상 전체 미검증](https://www.youtube.com/watch?v=OtxgbJ6Mf58) — 2026-12-27 전후 / source_index_only
- `wand_practice` [+4→축성 +5 연습](https://sekhemasandbox.com/guides/chaos-spell-wand/) — 2026-12-23 / current_simulator_guide
- `staff_mirror` [미러급 지팡이 실제 제작자: 피해 분열, 스킬, 훼손, 접미](https://mobalytics.gg/poe-2/profile/animeprincess/guides/1-0-mirror-tier-caster-staff-crafting-guide-5-all-spells) — 2026-12-26 전후 / creator_report
- `staff_chaos` [카오스 지팡이 실전, 위축/합금/분열; 150D 본인 보고, 운이 좋았음](https://www.reddit.com/r/pathofexile2crafting/comments/1yuvqv5/end_game_ed_contagion_staff/) — 2026-12-28 확인 (당일) / creator_report
- `wand_campaign` [마법 +3 카오스→상위 마법 에센스→접미 두 줄→접두 훼손](https://www.reddit.com/r/pathofexile2crafting/comments/1yo7hcm/started_to_craft_for_the_first_time_in_poe2/) — 2026-12-21 전후 / creator_report
- `chayula` [절망 차율라 실착용, 제작 절차 전체는 아님](https://gall.dcinside.com/mgallery/board/view/?id=poe2&no=494050&page=1) — 2026-12-22 / creator_report
- `attack_cases` [실제 공격 무기 창작자 사례 모음; 원본/요약/추산 구분](https://exilesbase.com/blog/poe2-weapon-crafting-1-0) — 2026-12-20 게시/12-25 개정 / creator_summary
- `dagger_element` [KingPinUwU 원소 단검 8회 중 3 유효 보고; 이중 훼손/재련 순서](https://poexile.com/news/2026-12-22-kingpinuwu-double-desecrate/) — 2026-12-22 원본/12-23 정리 / creator_summary
- `dagger_video` [위 단검 원본 영상](https://www.youtube.com/watch?v=rA08humMt0Y) — 2026-12-22 / source_index_only
- `dagger_phys` [800 pDPS 단검 영상; 전체 단계 미검증](https://www.youtube.com/watch?v=nzqnuB6cTZo) — 2026-12-28 확인 (당일) / source_index_only
- `trap_actual` [Amphora +4 덫, %물리, 쿨다운, 훼손; 일부 명칭 미확인](https://www.reddit.com/r/PathOfExile2/comments/1yu7urv/genuinely_the_first_good_item_i_created_in_poe_2/) — 2026-12-27 / creator_report
- `trap_video` [덫 물리 제작 영상 색인](https://www.youtube.com/watch?v=bqGpejpYzo0) — 1.0 / 12-28 확인 / source_index_only
- `weapon_element` [4Easy 원소 무기 가성비 사례](https://poexile.com/news/2026-12-20-4easy-elemental-weapon/) — 2026-12-20 / creator_summary
- `spear` [창 저가 제작; 성공률/호가 추산 별도](https://exile.codex-wiki.com/learn/early-league-profit-crafting/) — 2026-12-24 / creator_summary
- `quarterstaff` [육척봉 범용](https://poexile.com/crafting/items/quarterstaves/) — 1.0 / 12-28 확인 / current_guide
- `quiver` [화살통 데이터 기반 경로](https://poexile.com/crafting/items/quivers/) — 1.0 / 12-28 확인 / current_guide
- `focus` [집중구](https://poexile.com/crafting/items/foci/) — 1.0 / 12-28 확인 / current_guide
- `focus_data` [집중구 현재 수치](https://ninthskygames.com/en/poe2/items/foci/mod-calculator) — 2026-12-25 / 1.0.1.2.2 / game_data_view
- `shield` [방패 클래스별](https://poexile.com/crafting/items/shields/) — 1.0 / 12-28 확인 / current_guide
- `body_evasion` [ChibaTTV 회피 3000+ 및 방어도, ES 사례 표기](https://poexile.com/crafting/items/body-armour/) — 2026-12-22 전후 / creator_summary
- `body_evasion_video` [ChibaTTV 순수회피 실연](https://www.youtube.com/watch?v=giriVDMU3eY) — 2026-12-22 전후 / source_index_only
- `body_es_video` [ChibaTTV 순수 보호막 실연](https://www.youtube.com/watch?v=WAHMnu37mkg) — 2026-12-22~23 / source_index_only
- `body_armour_old` [Arkk 순수 방어도+원소방어 적용](https://poexile.com/crafting/methods/warlord-cuirass-three-resistances/) — 2026-12-15 / creator_summary
- `body_armour_latest` [SaVeQ 방어도 3000+ 최신 색인, 단계 미검증](https://www.youtube.com/watch?v=prQjetKypAA) — 2026-12-27 / source_index_only
- `body_heart` [정신력/ES/혈액단조 스킬: 중단/재련 실패 사례](https://mobalytics.gg/poe-2/guides/cold-spellcaster-es-body-armour-heart-of-ice-crafting-guide) — 2026-12-22 개정 / creator_guide
- `body_high_old` [원래 0.5 사례, 1.0 변경 요약; 구 가격 무효](https://guides-factory.com/guides/poe2-body-armour-crafting-guide) — 2026-12-26 개정 / older_adapted
- `body_data` [방어 유형/기초 아이템](https://guides.craftman.dev/poe2/1.0/crafting/body-armours/) — 1.0 / 12-28 확인 / game_data_view
- `helmet_es` [Fre drik ES/희귀도/저항](https://poexile.com/crafting/methods/energy-shield-helmets-for-profit/) — 2026-12-15 / creator_summary
- `helmet_video` [482 ES + 이중 희귀도 사례 색인](https://www.youtube.com/watch?v=vFxVxARGLug) — 2026-12-22 / source_index_only
- `helmet_minion` [+2 소환수/ES/점유효율 실제 매물 기반 계획, 실작 미확인](https://poe2fun.com/guides/poe2-minion-helmet-crafting-guide) — 2026-12-23 이후 / worked_plan
- `paintmaster` [갑옷/투구/장갑/신발/집중구/반지 등 실제 제작자](https://mobalytics.gg/poe-2/profile/paintmaster/guides/recoup-chronomancer-gear-crafting-guide) — 2026-12-14~20 개정 / creator_guide
- `glove_melee_boot` [+2 근접 장갑/30% 이동 신발 분열·재련](https://exilesbase.com/blog/poe2-boots-gloves-crafting-1-0) — 2026-12-25 실연/12-26 요약 / creator_summary
- `glove_projectile` [+2 투사체 장갑, Kolr's Hunt](https://mobalytics.gg/poe-2/profile/animeprincess/guides/2-projectile-gloves-crafting-guide-spark-ice-shot-and-lightning-arrow-poe-2-1-0) — 2026-12-21 / creator_guide
- `glove_flat` [공격 피해 장갑, 매물 기반 마지막 빈 슬롯](https://poe2fun.com/guides/poe2-attack-gloves-crafting-guide) — 2026-12-23 이후 / worked_plan
- `boots_practice` [35% 이속/희귀도](https://sekhemasandbox.com/guides/movement-speed-boots/) — 2026-12-23 / current_simulator_guide
- `boots_guide` [이속+저항+생명](https://brandon-van-zyl.github.io/poe2-crafting-guide/recipes/boots/) — 2026-12-12 / current_guide
- `boots_gamble` [부패의 징조 저비용 도박와 고급 루트 색인](https://www.youtube.com/watch?v=suI64YlQ21g) — 2026-12-21 전후 / source_index_only
- `ring_rarity` [석쓰 희귀도 금 반지, 물리 촉매·쿠르갈·메아리](https://poexile.com/news/2026-12-25-seoks-rarity-ring/) — 2026-12-25 영상/12-26 검토 / creator_summary
- `ring_rarity_video` [한국 제작 원본](https://www.youtube.com/watch?v=iH72wb61BYQ) — 2026-12-25 / source_index_only
- `ring_attack` [공격 반지 flat/촉매/재련 실제 창작자](https://unstoppablepoe.com/en/guides/craft-rings/) — 2026-12-14 / creator_guide
- `ring_res` [마나/생명/저항](https://poexile.com/crafting/items/rings/) — 1.0 / 12-28 확인 / current_guide
- `ring_mana_latest` [mana stacking, 단계 미검증](https://www.youtube.com/watch?v=cyyPq0E-uFE) — 2026-12-27 / source_index_only
- `ring_ele_latest` [원소 공격 반지, 단계 미검증](https://www.youtube.com/watch?v=irpacXI7A48) — 2026-12-25 / source_index_only
- `genesis` [균열 창세기 나무의 전용 풀](https://devilcatpoe.com/en/leagues/breach-genesis-tree) — 2026-12-24 / current_guide
- `breach_old_invalid` [동질화·품질 분열 제거 등 구형 단계 금지](https://mobalytics.gg/poe-2/guides/attack-breach-ring-craft) — 기존 가이드 / 1.0 무효 경고 / older_adapted
- `amulet_spell` [스킬/품질·정신력·촉매 실제 경로](https://mobalytics.gg/poe-2/profile/animeprincess/guides/1-0-endgame-spellcaster-amulet-crafting-guide) — 2026-12-18 / creator_guide
- `amulet_melee` [+5 근접 목걸이 실제 축성](https://www.reddit.com/r/PathOfExile2/comments/1yuv7z6/first_5_melee_skills_amulet_craft_success/) — 2026-12-27 전후 / creator_report
- `amulet_proj` [SaVeQ 투사체 목걸이 재련](https://exile.codex-wiki.com/guides/poe-2-1-0-insane-amulet-crafting-tech-that-made-me-400/) — 2026-12-21~22 / creator_summary
- `amulet_data` [스킬별 태그·후보; 투사체 태그 별도 검증](https://poe2db.tw/us/Amulets) — 2026-12-28 확인 / game_data
- `belt_res` [SaVeQ 저항 벨트](https://poexile.com/news/2026-12-15-saveq-50d-simple-crafts/) — 2026-12-15 / creator_summary
- `belt_basic` [저자본 벨트](https://unstoppablepoe.com/en/guides/craft-belts/) — 2026-12-13 / creator_guide
- `belt_minion` [Genesis/Splash/Sevira 혈액표식 소환수 벨트](https://exile.codex-wiki.com/guides/poe2-how-i-made-500-divines-crafting-minion-belts-with-new) — 2026-12-20~21 / creator_summary
- `jewel_ex` [최신 규칙 참고, 과거 매출 실증 아님](https://guides-factory.com/guides/poe2-jewel-crafting-guide) — 2026-12-26 개정 / older_adapted
- `jewel_guide` [일반 주얼](https://brandon-van-zyl.github.io/poe2-crafting-guide/recipes/jewels/) — 2026-12-12 / current_guide
- `jewel_data` [주얼 종류·험악 슬롯](https://poe2db.tw/us/Jewels) — 2026-12-28 확인 / game_data
- `jewel_craft` [주얼 조합](https://poexile.com/crafting/items/jewels/) — 1.0 / 12-28 확인 / current_guide
- `utility` [플라스크·호신부 등](https://brandon-van-zyl.github.io/poe2-crafting-guide/uniques/other-crafting/) — 2026-12-12 / current_guide
- `flask` [플라스크 등급/접사](https://poe2db.tw/us/Flasks) — 2026-12-28 확인 / game_data
- `charm` [호신부 종류](https://poe2db.tw/us/Charms) — 2026-12-28 확인 / game_data
- `waystone` [경로석 제작과 지도별 위험](https://brandon-van-zyl.github.io/poe2-crafting-guide/endgame/waystones/) — 2026-12-12 / current_guide
- `vertex` [최정점 변형/바알 함양](https://poe2db.tw/kr/The_Vertex) — 2026-12-28 확인 / game_data
- `doedre` [고유 장갑](https://poe2db.tw/kr/Doedres_Tenure) — 2026-12-28 확인 / game_data
- `windscream` [고유 신발](https://poe2db.tw/kr/Windscream) — 2026-12-28 확인 / game_data
- `forged_catalyst` [균열 에센스 희귀 고정/재련 제한](https://poe2db.tw/us/Fractured_Modifiers) — 2026-12-28 확인 / game_data
- `local_ring` 사용자 제공 스크린샷 4→5→6, 실제 엑잘 종류/비용은 미확인 — 2026-12-27 / user_observed
- `sihan_jewel` [5개 시도, 필수옵션 보존 실패 포함, 약 3D 보고](https://poexile.com/news/2026-12-25-sihan-cheap-jewel/) — 2026-12-27 (12-25 영상) / creator_summary
- `sihan_video` [저렴한 4유효 주얼 원 사례](https://www.youtube.com/watch?v=mjU4sNpqk1E) — 2026-12-25 / creator_video
- `potent_contempt_change` [Potent/Ancient Potent Contempt 변경; +1 cap 자체 fractured](https://poexile.com/news/2026-12-08-hexxat-crafting-changes/) — 2026-12-08 / creator_patch_summary
- `bloodstone_sevira` [Not in game](https://poe2db.tw/us/Bloodstone_of_Sevira) — 2026-12-28 확인 / current_db
- `adorned` [타락 마법/희귀 주얼 효과, Sinister 제외](https://poe2db.tw/us/The_Adorned) — 2026-12-28 확인 / current_db
- `cultivation` [Vaal unique의 기존 타락 상태 조건](https://poe2db.tw/Vaal_Cultivation_Orb) — 2026-12-28 확인 / current_db
- `catalysts_current` [일반 catalyst jewellery, Refined catalyst jewel](https://poe2db.tw/Catalysts) — 2026-12-28 확인 / current_db
- `forge_video` [재련 표식 시연, 시청 전체 정밀 전사 미검증](https://www.youtube.com/watch?v=0PH-XgzJAP4) — 2026-12-28 검색 / creator_video
