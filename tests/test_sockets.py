import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'app'))

from poe2coach.items import reader, sockets
from poe2coach.ui.paperdoll import doll_sockets

GLOVES = """아이템 종류: 장갑
아이템 희귀도: 희귀
시험 장갑
파우아비늘 장갑
--------
에너지 보호막: 34
--------
홈: S S 
--------
아이템 레벨: 60
--------
냉기 저항 +14% (rune)
--------
마나 최대치 +18
"""


BOW = """Item Class: Bows
Rarity: Rare
Test Bow
Recurve Bow
--------
Sockets: S S 
--------
Item Level: 60
--------
{line} (rune)
--------
+18 to maximum Mana
"""


class Sockets(unittest.TestCase):
    def test_rune_named_from_its_line_and_empty_socket(self):
        it = reader.read(GLOVES)
        self.assertEqual(sockets.socket_count(it), 2)
        got = sockets.socketed(it)
        self.assertEqual(len(got), 2)
        self.assertTrue(got[0] and 'Rune' in got[0])
        self.assertIsNone(got[1])

    def test_two_same_runes_one_line(self):
        it = reader.read(GLOVES.replace('냉기 저항 +14% (rune)', '냉기 저항 +28% (rune)'))
        got = sockets.socketed(it)
        self.assertEqual(got[0], got[1])
        self.assertTrue(got[0])

    def test_unknown_line_is_filled_not_guessed(self):
        it = reader.read(GLOVES.replace('냉기 저항 +14% (rune)', '마나 최대치 +999 (rune)'))
        self.assertEqual(sockets.socketed(it), ['', None])

    def test_two_runes_same_line_not_named(self):
        bow = BOW.format(line='+150 to Accuracy Rating')
        info = sockets.socket_info(reader.read(bow))
        self.assertEqual(info['slots'][0], '')
        self.assertTrue(info['uncertain'])

    def test_one_or_two_runes_not_guessed(self):
        bow = BOW.format(line='+120 to Accuracy Rating')
        info = sockets.socket_info(reader.read(bow))
        self.assertTrue(info['uncertain'])
        self.assertEqual(info['filled'], 1)
        self.assertNotIn('Greater Vision Rune', info['slots'])

    def test_text_and_picture_same_count(self):
        info = sockets.socket_info(reader.read(GLOVES))
        self.assertEqual((info['count'], info['filled'], info['uncertain']), (2, 1, False))

    def test_pob_text(self):
        class It:
            text = 'Rarity: RARE\nX\nY\nSockets: S S S\nRune: Desert Rune\nRune: Storm Rune\n'
        self.assertEqual(doll_sockets(It()), ['Desert Rune', 'Storm Rune', None])


if __name__ == '__main__':
    unittest.main()
