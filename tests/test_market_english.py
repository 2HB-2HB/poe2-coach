"""Price tab scan 2026-12-28: names/lines that still showed English or raw markup."""
import os
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'app'))
os.environ.setdefault('LOCALAPPDATA', tempfile.mkdtemp(prefix='poe2coach-test-'))

from poe2coach import datastore            # noqa: E402
from poe2coach.craft import moddb          # noqa: E402
from poe2coach.market import board         # noqa: E402


class PriceTabKorean(unittest.TestCase):
    def test_runeforged_bases_and_new_names(self):
        self.assertEqual(datastore.ko_name('Runeforged Warden Bow'), '룬벼림 간수 활')     # was an English->English row
        self.assertEqual(datastore.ko_name('Runemastered Lavish Crown'), '룬숙련 아낌없는 왕관')
        self.assertEqual(datastore.ko_name('Gatecrasher'), '관문파괴자')
        self.assertEqual(datastore.ko_name('Bat Idol'), '박쥐 우상')

    def test_unique_line_markup_off(self):
        for line in moddb._unique_lines().values():
            if isinstance(line, str):
                self.assertNotRegex(line, r'\[[^\]]*\|')
                self.assertNotRegex(line, r'[A-Za-z][가-힣]+\]')

    def test_card_drops_stat_ids_and_markup(self):
        got = board._no_stat_ids(['벽 생성', 'wall maximum length +% [65]', '대상 [Crush|타쇄]',
                                  '모든 장비: 접미어 +1개, local maximum mods allowed + [1]'])
        self.assertEqual(got, ['벽 생성', '대상 타쇄', '모든 장비: 접미어 +1개'])


if __name__ == '__main__':
    unittest.main()
