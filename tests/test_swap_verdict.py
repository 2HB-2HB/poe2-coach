"""Review 2026-12-19: the "swap" advice never goes green when a resistance falls under the cap or a key number
was not calculated; unread lines still hold it."""
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'app'))

from poe2coach import evaluate   # noqa: E402


def res(dps, ehp, fire=(75, 75)):
    return {'rows': [{'key': 'CombinedDPS', 'name': 'DPS', 'before': 100, 'after': 105, 'pct': dps},
                     {'key': 'TotalEHP', 'name': '유효 생명력', 'before': 100, 'after': 100, 'pct': ehp},
                     {'key': 'FireResist', 'name': '화염 저항', 'before': fire[0], 'after': fire[1], 'pct': None}]}


class SwapVerdict(unittest.TestCase):
    def test_resist_under_cap_is_not_green(self):
        v = evaluate.swap_verdict(res(5.0, 0.0, (75, 50)))
        self.assertEqual(v['style'], 'warn')
        self.assertIn('화염 저항 75% → 50%', v['text'])

    def test_uncalculated_ehp_holds(self):
        v = evaluate.swap_verdict(res(5.0, None))
        self.assertEqual(v['style'], 'warn')
        self.assertNotIn('그대로', v['text'])

    def test_all_good_stays_green(self):
        self.assertEqual(evaluate.swap_verdict(res(5.0, 0.0))['style'], 'good')

    def test_unread_holds(self):
        self.assertIn('보류', evaluate.swap_verdict(res(5.0, 0.0), unread=2)['text'])


if __name__ == '__main__':
    unittest.main()
