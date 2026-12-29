"""낄지 · 팔지 · 버릴지 (user list 2026-12-29 #1): one answer from the three-uses lines; unsure never becomes drop."""
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'app'))

from poe2coach.evaluate import decide   # noqa: E402


def uses(wear=('', 'dim'), craft=('빈 칸 없음: 바꾸려면 지우기부터 (비싸요)', 'warn'), sell=('이 부위에서 값나가는 옵션이 거의 없어요 (상점·재료)', 'dim')):
    return [('장착', *wear), ('제작', *craft), ('판매', *sell)]


class Decide(unittest.TestCase):
    def test_equip_first(self):
        d = decide(uses(sell=('비싼 옵션 3개', 'good')), {'style': 'good', 'short': '교체 추천'}, True, True)
        self.assertEqual((d['pick'], d['label']), ('equip', '낄 것'))

    def test_pending_while_compare_runs(self):
        self.assertEqual(decide(uses(), None, True, True)['pick'], 'pending')

    def test_sell_when_not_better(self):
        d = decide(uses(sell=('비싼 옵션 3개가 높은 등급', 'good')), {'style': 'bad', 'short': '지금 장비가 더 좋아요'}, True, True)
        self.assertEqual(d['pick'], 'sell')

    def test_unsure_is_hold_not_drop(self):
        d = decide(uses(), {'style': 'warn', 'short': '판단 보류: 못 읽은 줄 1개'}, True, True)
        self.assertEqual(d['pick'], 'hold')
        d = decide(uses(sell=('못 읽은 줄 1개: … (판단 보류)', 'warn')), {'style': 'bad', 'short': 'x'}, True, True)
        self.assertEqual(d['pick'], 'hold')

    def test_drop(self):
        d = decide(uses(), {'style': 'bad', 'short': '지금 장비가 더 좋아요'}, True, True)
        self.assertEqual((d['pick'], d['label']), ('drop', '버릴 것'))

    def test_craft_base(self):
        d = decide(uses(craft=('제작 시작 재료 후보', 'gold'), sell=('베이스·아이템 레벨이 좋을 때만 값이 나가요', 'dim')),
                   {'style': 'bad', 'short': 'x'}, True, True)
        self.assertEqual(d['pick'], 'craft')

    def test_unique_price(self):
        d = decide(uses(sell=('시세 버튼으로 가격 확인', 'gold')), {'style': 'bad', 'short': 'x'}, True, True)
        self.assertEqual(d['label'], '시세 확인')

    def test_guide_only_never_equip_or_drop(self):
        # review b3e5c92: compared only with the reference build's item (my gear not registered)
        d = decide(uses(), {'style': 'good', 'short': '참고 빌드 장비보다 좋아요', 'mine': False}, True, True)
        self.assertEqual((d['pick'], d['label']), ('hold', '참고 빌드 대비 후보'))
        d = decide(uses(), {'style': 'bad', 'short': '참고 빌드 장비보다 약해요', 'mine': False}, True, True)
        self.assertEqual(d['pick'], 'hold')
        d = decide(uses(sell=('쓸 만한 옵션 1개', 'gold')), {'style': 'bad', 'short': 'x', 'mine': False}, True, True)
        self.assertEqual(d['pick'], 'hold')
        d = decide(uses(sell=('비싼 옵션 3개', 'good')), {'style': 'bad', 'short': 'x', 'mine': False}, True, True)
        self.assertEqual(d['pick'], 'sell')                 # a valuable mod is still worth selling

    def test_unknown_price_or_craft_is_hold(self):
        # review 9fc1ae9: a worse item with no price data / unread craft lines is not "버릴 것"
        bad = {'style': 'bad', 'short': '지금 장비가 더 좋아요', 'mine': True}
        for craft in (('빈 칸을 알아보지 못했어요', 'dim'), ('빈 칸 확인 불가: 번역 안 된 줄', 'dim'),
                      ('미확인 아이템: 먼저 감정하세요', 'warn'), ('판단 못 해요', 'dim')):
            self.assertEqual(decide(uses(craft=craft), bad, True, True)['pick'], 'hold', craft)
        d = decide(uses(sell=('이 부위 값나가는 옵션 정보가 없어요', 'dim')), bad, True, True)
        self.assertEqual(d['pick'], 'hold')

    def test_mine_compare_keeps_clear_answers(self):
        d = decide(uses(), {'style': 'bad', 'short': '지금 장비가 더 좋아요', 'mine': True}, True, True)
        self.assertEqual(d['pick'], 'drop')

    def test_no_build(self):
        self.assertEqual(decide(uses(), None, False, True)['pick'], 'hold')


if __name__ == '__main__':
    unittest.main()
