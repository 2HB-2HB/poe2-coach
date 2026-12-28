"""Write data/rules.json: the crafting rules this research relies on, with status and sources (from reference/rule_answers.json)."""
import json
import sys
from pathlib import Path

OUT = Path(__file__).resolve().parents[1] / 'data/rules.json'
ans = {a['q']: a for a in json.loads((Path(sys.argv[1]) / 'reference/rule_answers.json').read_text(encoding='utf-8'))['answers']}
# id, rule, code-friendly value, status, question number whose sources back it, tests
R = [
    ('affix_limits', '희귀는 접두 3 + 접미 3, 마법은 1 + 1, 희귀 주얼은 2 + 2. 플라스크·호신부는 마법까지만.', {'rare': [3, 3], 'magic': [1, 1], 'rare_jewel': [2, 2]}, 'game_text', None, ['C1', 'C2']),
    ('min_mod_level', '상위 재화는 최소 옵션 레벨 35(엑잘·제왕·카오스) / 44(진화·확장), 완벽한 재화는 50 / 70. 새로 붙는 옵션에만 적용.', {'greater': 35, 'perfect': 50, 'greater_magic': 44, 'perfect_magic': 70}, 'official', 6, ['B1', 'B2', 'B3']),
    ('min_mod_level_exception', '그 옵션 종류가 통째로 못 나오게 되는 경우에는 예외로 계속 나올 수 있음(희귀도 최고 레벨 47 + 완벽한 엑잘 50).', True, 'game_text', 6, ['B1', 'B2']),
    ('crafted_limit', '제작 옵션은 아이템당 1개. 상위/일반/하위 에센스, 완벽한·특수 에센스, 합금, 균열·심연의 에센스가 모두 그 칸을 씀. 새 제작 옵션이 옛것을 대신하지 않음.', 1, 'official_limit + player_reported(상위 에센스)', 1, ['G1', 'G2']),
    ('crafted_limit_astrid', "아스트리드의 창의성 룬이 있으면 2개. 캐릭터당 룬 1개.", 2, 'player_reported', 1, []),
    ('fracture', '분열의 오브: 분열될 수 있는 옵션 4개 이상 필요. 훼손 옵션은 안 셈. 무작위 1개가 고정됨.', {'min_fracturable': 4}, 'game_text', 4, ['D1', 'D2', 'D3']),
    ('fracture_twice', '이미 분열 옵션이 있는 아이템에 분열의 오브가 되는지.', None, 'unconfirmed(가이드 2곳은 거절된다고 함)', 4, []),
    ('desecrated_limit', '훼손 옵션은 아이템당 1개, 분열 불가. 꽉 찬 아이템에 뼈를 쓰면 무작위 1개가 지워지고, 좌/우측 강령술이면 그 쪽에서 지워짐.', 1, 'game_text + player_reported(쪽)', 7, ['E1', 'E2', 'E3']),
    ('bones', '턱뼈=무기·화살통, 갈비뼈=방어구(방패·집중구 포함), 빗장뼈=목걸이·반지·허리띠, 두개골=주얼. 갉힌 뼈는 아이템 레벨 64까지, 고대 뼈는 옵션 레벨 40 이상.', {'gnawed_max_ilvl': 64, 'ancient_min_mod_level': 40}, 'game_text', 12, ['E4']),
    ('lord_omens', '군주·군왕·검은 피의 징조는 무기와 장신구 훼손에만. 방어구에는 군주 전용 접두가 없고 셉터에는 군주 옵션이 없음.', ['weapon', 'jewellery'], 'game_text', 5, ['E5']),
    ('forgemark', '제련의 징표(철 = 무기·화살통, 가죽 = 방어구·허리띠, 금 = 목걸이·반지): 고른 줄이 재련 때 새 무작위 분열 옵션으로 바뀜. 개수 제한 없음, 재련은 한 번. 분열 옵션이 있으면 못 찍음. 기본 등급은 아이템 레벨 64까지, 상위 35 / 완벽한 50.', {'basic_max_ilvl': 64, 'greater': 35, 'perfect': 50}, 'game_text', 2, ['F1', 'F2', 'F3']),
    ('forgemark_side', '새 옵션은 표시한 줄과 같은 쪽(접두/접미)으로 나옴. 훼손 옵션에도 찍을 수 있고, 그러면 다시 훼손할 수 있음.', True, 'player_reported', 2, ['F4']),
    ('forgemark_upgrade', '등급 상승 재련 재료는 아이템 레벨 35 이하, 액트 1~2에서만 나옴.', {'max_ilvl': 35}, 'game_text', 2, []),
    ('bloodmark', '피의 징표: 접미만, 아이템당 1개, 옵션 레벨 65 전용 풀. 분열 옵션이 있으면 못 찍음.', {'side': 'suffix', 'max': 1, 'mod_level': 65}, 'game_text', 3, []),
    ('after_reforge', '재련 뒤에도 카오스·소멸·엑잘·에센스·합금·훼손은 다른 줄에 계속 됨. 분열 줄은 안 지워짐.', True, 'player_reported', 4, []),
    ('whittling', '절사의 징조는 옵션 레벨이 가장 낮은 줄을 지움. 분열 줄은 제외(추정). 공개 전 훼손 옵션은 레벨 1로 봄(1.0 이전 보고).', 'lowest_mod_level', 'game_text + unconfirmed(공개된 훼손 옵션)', 5, ['A4', 'I7']),
    ('unobtainable_omens', '상위 소멸, 좌우 대관식, 좌우 연금술, 동질화, 타락의 징조는 지금 구할 수 없음.', ['greater_annulment', 'coronation', 'alchemy', 'homogenising', 'corruption'], 'market_list + guides', 5, []),
    ('catalyst', '기폭제 품질은 맞는 옵션의 수치만 올림. 촉진하는 찬미의 징조를 켜면 다음 엑잘이 품질을 전부 쓰고 그 종류가 더 잘 나옴. 배율은 공개되지 않음.', None, 'game_text', 8, []),
    ('sanctify', '축성: 옵션마다 0.78~1.22배. 축성된 아이템은 더 못 고침.', [0.78, 1.22], 'game_text', None, ['H1', 'H3']),
    ('vaal', '바알 오브 결과(변화 없음, 옵션 재굴림, 타락 부여, 소켓/품질)의 확률은 공식 발표가 없음.', None, 'guide_claim', 9, []),
    ('hinekora', '히네코라의 자물쇠: 다음 재화 결과를 미리 보여 줌. 아이템을 조금이라도 바꾸면 사라짐. 뼈 결과가 보이는지는 미확인.', True, 'official', 10, []),
    ('sockets', '장인의 오브: 갑옷·양손 무기 2개, 나머지 1개. 셉터는 자료가 엇갈림.', {'two_hand_or_body': 2, 'other': 1}, 'guide_claim', 11, []),
    ('rune_pools', "빈칸이 있을 때 특정 룬을 끼우면 새 옵션 묶음이 후보에 들어옴(장갑: 콜르의 사냥·카틀라의 순흑, 장화: 우트레드의 성좌, 투구: 보라나의 학살, 갑옷: 메드베드의 보살핌, 무기: 스루드의 완력). 끼운 룬은 못 빼고, 타락·축성된 아이템에는 못 끼움.",
     {'gloves': ["Kolr's Hunt", "Katla's Gloom"], 'boots': ["Uhtred's Sidereus"], 'helmet': ["Vorana's Carnage"], 'body_armour': ["Medved's Tending"], 'weapon': ["Thrud's Might"]}, 'game_data', None, ['K1']),
    ('genesis_only', '창세수(균열 나무) 전용 옵션은 일반 반지·허리띠 후보에 넣지 않음.', True, 'game_data', None, ['I1', 'I2']),
]
EXTRA = {'affix_limits': ['https://poe2db.tw/us/Modifiers'], 'sanctify': ['https://poe2db.tw/us/Stackable_Currency'],
         'rune_pools': ['https://github.com/PathOfBuildingCommunity/PathOfBuilding-PoE2 (ModRunes.lua, ModItem.lua, v0.28.1)', 'https://www.pathofexile.com/forum/view-thread/3975218'],
         'genesis_only': ['https://github.com/PathOfBuildingCommunity/PathOfBuilding-PoE2 (ModItem.lua: genesis_tree tags)', 'https://conquestcapped.com/guides/path-of-exile-2/genesis-tree/'],
         'crafted_limit': ['https://www.pathofexile.com/forum/view-thread/3932540']}
rows = []
for rid, text, value, status, q, tests in R:
    src = [{'url': s['url'].replace(' (local: ', ' (').replace('local: ', ''), 'kind': s.get('kind'), 'date': s.get('date') or None} for s in (ans[q]['sources'] if q else [])]
    rows.append({'id': rid, 'rule': text, 'value': value, 'status': status, 'sources': [{'url': u, 'kind': 'official' if 'pathofexile.com' in u else 'game_data', 'date': None} for u in EXTRA.get(rid, [])] + src,
                 'test_in_game': ans[q].get('test_in_game') if q and 'unconfirmed' in status else None, 'tests': tests})
OUT.write_text('{"meta": ' + json.dumps({'game_patch': '1.0.1', 'read': '2026-12-28', 'status_words': {
    'official': '공식 패치 노트', 'game_text': '게임 안 설명문', 'game_data': '게임 데이터(PoB2)', 'player_reported': '플레이어가 직접 해 본 보고', 'guide_claim': '가이드 주장', 'unconfirmed': '미확인'}}, ensure_ascii=False)
    + ', "rules": [\n' + ',\n'.join(json.dumps(r, ensure_ascii=False) for r in rows) + '\n]}\n', encoding='utf-8')
print(len(rows), 'rules', [r['id'] for r in rows if not r['sources']])
