"""2.7.2 (home 2026-12-29 "옵션이 몇개 짤려서보여"): a registered item's hover card shows every option line of the
Korean copy; a line with no English stays in Korean, marked as left out of the calculation, and no "--------" or
English requirement lines leak onto the card."""
import os
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'app'))
os.environ.setdefault('LOCALAPPDATA', tempfile.mkdtemp(prefix='poe2coach-test-'))

from poe2coach.items import korean, reader          # noqa: E402
from poe2coach.ui import paperdoll                   # noqa: E402

BELT = ('아이템 종류: 허리띠\n아이템 희귀도: 고유\n마법사의 피\n특수 허리띠\n--------\n요구 사항:\n레벨: 44\n--------\n'
        '아이템 레벨: 82\n--------\n플라스크 회복량의 20%를 즉시 회복 (implicit)\n--------\n자수정의 유산\n토파즈의 유산\n'
        '루비의 유산\n플레이어가 보유한 중복된 마법사의 유산 하나당 모든 마법사의 유산 효과 44% 증가\n--------\n'
        '피 속에 마법이 흐른다.\n')


class Lines(unittest.TestCase):
    def test_legacy_lines_are_translated(self):
        for ko, en in (('자수정의 유산', 'Legacy of Amethyst'), ('토파즈의 유산', 'Legacy of Topaz'),
                       ('루비의 유산', 'Legacy of Ruby')):
            self.assertEqual(korean.translate_stat(ko), en)
        it = reader.read(BELT)
        self.assertEqual(it.unknown_lines, [])
        pob = reader.english_for_pob(it)
        for en in ('Legacy of Amethyst', 'Legacy of Topaz', 'Legacy of Ruby'):
            self.assertIn(en, pob)

    def test_card_keeps_every_line(self):
        rows = paperdoll.korean_lines(BELT)
        texts = [r[0] for r in rows]
        for ko in ('자수정의 유산', '토파즈의 유산', '루비의 유산', '플라스크 회복량의 20%를 즉시 회복'):
            self.assertIn(ko, texts)
        self.assertNotIn('피 속에 마법이 흐른다.', texts)                 # flavour text is not an option
        self.assertTrue(all(ok for _t, _k, ok in rows))
        self.assertEqual(dict((t, k) for t, k, _ in rows)['플라스크 회복량의 20%를 즉시 회복'], 'implicit')
        self.assertFalse(any('--------' in t or 'Requirements' in t or 'Level' in t for t in texts))

    def test_unknown_line_shows_in_korean_and_left_out(self):
        text = BELT.replace('루비의 유산\n', '루비의 유산\n세상에 없는 옵션 줄 17% 증가\n')
        rows = paperdoll.korean_lines(text)
        row = next(r for r in rows if r[0].startswith('세상에 없는'))
        self.assertFalse(row[2])                                         # shown, marked: not in the calculation
        self.assertIn('세상에 없는 옵션 줄 17% 증가', reader.read(text).unknown_lines)

    def test_english_card_has_no_separators_or_requirements(self):
        en = reader.english_for_pob(reader.read(BELT))
        texts = [t for t, _ in paperdoll.item_lines(en)]
        self.assertFalse(any(t.startswith(('--------', 'Requirements', 'Level:', 'Str:')) for t in texts))
        self.assertTrue(texts)

    def test_roll_ranges_and_marks_are_tidied(self):
        rare = ('아이템 종류: 장갑\n아이템 희귀도: 희귀\n둠 그립\n꿰맨 장갑\n--------\n에너지 보호막: 53\n--------\n'
                '요구 사항:\n레벨: 55\n--------\n홈: S S\n--------\n아이템 레벨: 80\n--------\n'
                '시전 속도 8% 증가 (rune)\n--------\n최대 에너지 보호막 +26\n지능 +15\n')
        rows = paperdoll.korean_lines(rare)
        d = {t: k for t, k, _ in rows}
        self.assertEqual(d.get('에너지 보호막: 53'), 'base')
        self.assertEqual(d.get('시전 속도 8% 증가'), 'rune')
        self.assertIn('최대 에너지 보호막 +26', d)
        self.assertIn('지능 +15', d)


if __name__ == '__main__':
    unittest.main()


class Registered(unittest.TestCase):
    def test_card_uses_the_registered_korean_copy(self):
        from poe2coach import gear_store
        d = {'Belt': {'text': BELT}}
        orig = gear_store.load
        gear_store.load = lambda name=None: d
        try:
            class It:
                text = reader.english_for_pob(reader.read(BELT))
            self.assertEqual(paperdoll.registered_korean('Belt', It()), BELT)
            class Other:
                text = 'Rarity: Rare\nX\nHeavy Belt\n'
            self.assertEqual(paperdoll.registered_korean('Belt', Other()), '')   # another item in that slot
        finally:
            gear_store.load = orig


class EnglishCard(unittest.TestCase):
    def test_implicit_mark_is_read_as_kind(self):
        rows = paperdoll.item_lines('Rarity: UNIQUE\nMageblood\nUtility Belt\n--------\nRequirements:\nLevel: 44\n'
                                    '--------\n20% of Flask Recovery applied Instantly (implicit)\n')
        self.assertEqual(len(rows), 1)
        self.assertEqual(rows[0][1], 'implicit')
        self.assertNotIn('(implicit)', rows[0][0])
