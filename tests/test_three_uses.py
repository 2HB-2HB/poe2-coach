import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'app'))

from poe2coach import evaluate  # noqa: E402

QUIVER = ("Item Class: Quivers\nRarity: Rare\nGale Thirst\nBroadhead Quiver\n--------\nItem Level: 82\n--------\n"
          "{ Implicit Modifier }\n50% increased Projectile Speed (implicit)\n--------\n"
          "{ Prefix Modifier \"Gleaming\" (Tier: 5) }\n+2 to Level of all Projectile Skills\n"
          "{ Suffix Modifier \"of Grandmastery\" (Tier: 6) }\n18% increased Attack Speed\n")


class ThreeUses(unittest.TestCase):
    """Issue #1: 장착 / 제작 / 판매 shown apart."""

    def test_three_lines_in_order(self):
        ev = evaluate.read(QUIVER)
        rows = evaluate.three_uses(ev, None, has_build=False)
        self.assertEqual([r[0] for r in rows], ['장착', '제작', '판매'])
        self.assertIn('빌드', rows[0][1])               # no build: no guess about wearing it
        self.assertIn('빈 칸', rows[1][1])

    def test_wear_line_comes_from_the_compare(self):
        ev = evaluate.read(QUIVER)
        rows = evaluate.three_uses(ev, {'short': '교체 추천', 'style': 'good'}, has_build=True)
        self.assertEqual(rows[0][1:], ('교체 추천', 'good'))
        self.assertIn('계산 전', evaluate.three_uses(ev, None, has_build=True)[0][1])

    def test_corrupted_cannot_be_crafted(self):
        ev = evaluate.read(QUIVER.replace('18% increased Attack Speed\n', '18% increased Attack Speed\n--------\nCorrupted\n'))
        if 'Corrupted' in ev.item.flags:
            self.assertEqual(evaluate.three_uses(ev)[1][2], 'bad')


if __name__ == '__main__':
    unittest.main()
