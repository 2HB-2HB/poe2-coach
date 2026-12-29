"""시세 흐름 (user list 2026-12-29 #6): rising / falling in words from poe.ninja's 7-day change + daily points."""
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'app'))

from poe2coach.market import board, price_view   # noqa: E402


class Trend(unittest.TestCase):
    def test_no_number_no_trend(self):
        self.assertIsNone(board.trend(None, [1, 2]))

    def test_up_down_flat(self):
        self.assertEqual(board.trend(12.0, [0, 3, 6, 9, 12])['dir'], 'up')
        self.assertIn('▲ 오르는 중 (7일 +12%)', board.trend(12.0)['text'])
        self.assertEqual(board.trend(-20.0)['dir'], 'down')
        self.assertIn('거의 그대로', board.trend(2.0)['text'])

    def test_turn_after_a_rising_week(self):
        t = board.trend(15.0, [0, 10, 20, 25, 15])      # 125 -> 115 = -8% on the last day
        self.assertTrue(t['turn'])
        self.assertIn('마지막 하루는 -8% 내림', t['text'])
        self.assertFalse(board.trend(15.0, [0, 5, 10, 14, 15])['turn'])

    def test_turn_after_a_falling_week(self):
        t = board.trend(-30.0, [0, -10, -20, -35, -30])
        self.assertTrue(t['turn'])
        self.assertIn('오름', t['text'])

    def test_hover_card_and_f7_box_carry_it(self):
        row = {'id': 'x', 'en': 'Divine Orb', 'ko': '신성한 오브', 'cat': 'currency', 'value': 1.0, 'unit': 'divine',
               'rates': {'exalted': 300}, 'week': -9.0, 'spark': [0, -3, -6, -9]}
        self.assertEqual(board.card(row)['trend']['dir'], 'down')
        v = price_view.with_price({}, {'value': 2.0, 'unit': 'divine', 'rates': {}, 'change': 9.0,
                                       'spark': [0, 3, 6, 9]})
        self.assertIn('오르는 중', v['value']['trend'])


if __name__ == '__main__':
    unittest.main()
