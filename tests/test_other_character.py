"""Home 2026-12-24: F6 on an alt (Shadow · Infiltrator 62) put level 62 onto the Ranger build. The panel line
"레벨 62 인필트레이터" tells who is on screen; a different class/ascendancy never changes the loaded build."""
import sys
import unittest
from pathlib import Path
from types import SimpleNamespace

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'app'))

from poe2coach import builds_store as B  # noqa: E402

PANEL = '캐릭터이름\n레벨 62 인필트레이터\n남은 모든 것\nConquerors of Wraeclast 리그\n힘 209\n민첩 90'


class Who(unittest.TestCase):
    def test_panel_line(self):
        self.assertEqual(B.who_from_text(PANEL), {'class': 'Shadow', 'asc': 'Infiltrator'})
        self.assertEqual(B.level_from_text(PANEL), 62)

    def test_squashed_ocr_and_english(self):
        self.assertEqual(B.who_from_text('레벨62 인필 트레이터'), {'class': 'Shadow', 'asc': 'Infiltrator'})
        self.assertEqual(B.who_from_text('Level 67 Deadeye'), {'class': 'Ranger', 'asc': 'Deadeye'})
        self.assertEqual(B.who_from_text('레벨 12 레인저'), {'class': 'Ranger', 'asc': None})
        self.assertEqual(B.who_from_text('레벨 40 위치헌터'), {'class': 'Mercenary', 'asc': 'Witchhunter'})

    def test_unsure_is_none(self):
        self.assertIsNone(B.who_from_text('레벨 62'))
        self.assertIsNone(B.who_from_text('요구 사항: 레벨 45, 민첩 80'))
        self.assertIsNone(B.who_from_text('레벨 62 인필트레이터\n레벨 70 데드아이'))     # select screen list
        self.assertIsNone(B.who_from_text(''))

    def test_other_character(self):
        ranger = SimpleNamespace(class_name='Ranger', ascendancy='Deadeye')
        self.assertTrue(B.other_character({'class': 'Shadow', 'asc': 'Infiltrator'}, ranger))
        self.assertTrue(B.other_character({'class': 'Ranger', 'asc': 'Pathfinder'}, ranger))
        self.assertFalse(B.other_character({'class': 'Ranger', 'asc': 'Deadeye'}, ranger))
        self.assertFalse(B.other_character({'class': 'Ranger', 'asc': None}, ranger))
        self.assertFalse(B.other_character(None, ranger))
        self.assertFalse(B.other_character({'class': 'Shadow', 'asc': None}, None))
        self.assertFalse(B.other_character({'class': 'Ranger', 'asc': 'Deadeye'},
                                           SimpleNamespace(class_name='Ranger', ascendancy='None')))

    def test_official_names(self):
        self.assertEqual(B.asc_kr('Infiltrator'), '인필트레이터')
        self.assertEqual(len(B.ascendancies()), 26)


class AppPath(unittest.TestCase):
    def test_level_kept_on_other_character(self):
        from poe2coach.ui import app as A
        calls, cards = [], []
        fake = SimpleNamespace()
        fake.state = SimpleNamespace(build=SimpleNamespace(class_name='Ranger', ascendancy='Deadeye'),
                                     settings=SimpleNamespace(advice_card=True), status=lambda m: calls.append(m))
        fake.pages = {'빌드': SimpleNamespace(set_char_level=lambda lv, source='': calls.append(('set', lv)) or 't')}
        fake.card = SimpleNamespace(show=lambda ctx, rows, t: cards.append(rows))
        fake._other_character = A.App._other_character.__get__(fake)
        fake._lv_text = PANEL
        A.App._level_found(fake, None, 62)
        self.assertNotIn(('set', 62), calls)
        self.assertEqual(cards[0][0][0], '다른 캐릭터예요')
        self.assertTrue(any('인필트레이터' in r[0] for r in cards[0]))
        fake._lv_text = '레벨 62 데드아이'
        A.App._level_found(fake, None, 62)
        self.assertIn(('set', 62), calls)
        fake._lv_text = '레벨 62'                                # class not read: same as before (no guess)
        A.App._level_found(fake, None, 63)
        self.assertIn(('set', 63), calls)


if __name__ == '__main__':
    unittest.main()
