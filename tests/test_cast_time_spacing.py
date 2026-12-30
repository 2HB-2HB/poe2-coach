"""Doedre's Tenure "주문의 총 시전 시간 +0.1초": spaced / NBSP unit still translates, unsigned value is left
untranslated (PoB2 only reads "+0.1 seconds"), review f2c0295."""
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'app'))

from poe2coach.items import korean  # noqa: E402
from poe2coach.textutil import clean  # noqa: E402

EN = 'Spells have +0.1 seconds to Total Cast Time'


class CastTime(unittest.TestCase):
    def test_game_text(self):
        self.assertEqual(korean.translate_stat(clean('주문의 총 시전 시간 +0.1초')), EN)

    def test_space_and_nbsp(self):
        self.assertEqual(korean.translate_stat(clean('주문의 총 시전 시간 +0.1 초')), EN)
        self.assertEqual(korean.translate_stat(clean('주문의 총 시전 시간 +0.1\u00a0초')), EN)

    def test_unsigned_is_not_guessed(self):
        self.assertIsNone(korean.translate_stat(clean('주문의 총 시전 시간 0.1초')))

    def test_other_seconds_lines_kept(self):
        self.assertEqual(korean.translate_stat(clean('고양이의 은신 지속시간 +2초')), "+2 seconds to Cat's Stealth Duration")


if __name__ == '__main__':
    unittest.main()
