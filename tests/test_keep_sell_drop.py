"""낄지 · 팔지 · 버릴지 (user list 2026-12-29 #1): one answer from the three-uses lines; unsure never becomes drop."""
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'app'))

from poe2coach.evaluate import decide   # noqa: E402


def uses(wear=('', 'dim'), craft=('판단 못 해요', 'dim'), sell=('이 부위에서 값나가는 옵션이 거의 없어요 (상점·재료)', 'dim')):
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

    def test_no_build(self):
        self.assertEqual(decide(uses(), None, False, True)['pick'], 'hold')


if __name__ == '__main__':
    unittest.main()
