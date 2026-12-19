"""F6 on a reward list: a price tag beside each row (positions from the same one OCR of the key press)."""
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'app'))

from poe2coach.market import reward_pick, prices    # noqa: E402
from poe2coach.win import winapi, price_tags        # noqa: E402

TABLE = {'Thaumaturgic Flux (Level 18)': (0.0343, 'Expedition'),
         'Thaumaturgic Flux (Level 17)': (0.0823, 'Expedition'),
         'Thaumaturgic Flux (Level 15)': (0.2602, 'Expedition'),
         'Thaumaturgic Flux (Level 9)': (1.0, 'Expedition'),
         'Thaumaturgic Flux (Level 8)': (0.0494, 'Expedition')}
META = {'unit': 'divine', 'rates': {'exalted': 283.2, 'chaos': 19.97}, 'league': 'Conquerors of Wraeclast'}


class Tags(unittest.TestCase):
    def rows(self):
        names = [18, 17, 16, 15, 9, 8]
        return [(380, 60 + 51 * i, 780, 90 + 51 * i, f'1x 마석학 유동체 ({lv}레벨)') for i, lv in enumerate(names)] + \
            [(380, 400, 760, 430, '2x 마석학 유동체 (17레벨)')]

    def test_inventory_beside_the_list_is_left_out(self):
        forms = reward_pick.name_forms(TABLE)
        rows = [(380, 60, 780, 90, '1x 마석학 유동체 (18레벨)'), (380, 111, 780, 141, '1x 마석학 유동체 (17레벨)'),
                (1500, 300, 1800, 330, '1x 마석학 유동체 (9레벨)')]           # inventory far right, priciest
        tags = reward_pick.row_tags(rows, forms, TABLE, META)
        self.assertEqual(len(tags), 3)
        keep, sure = reward_pick.one_list(tags, (500, 100))
        self.assertTrue(sure)
        self.assertEqual([t['label'] for t in keep], ['마석학 유동체 (18Lv)', '마석학 유동체 (17Lv)'])
        self.assertEqual([t['label'] for t in keep if t.get('best')], ['마석학 유동체 (17Lv)'])
        self.assertEqual(reward_pick.one_list(tags, (1000, 900)), ([], False))      # mouse on nothing: no tags

    def test_unsure_list_gets_no_star(self):
        """Review 2026-12-19: list edges not found -> no ★ and a plain list, even for a name near the mouse."""
        ranked = [{'en': 'A', 'shown': 'A', 'total': 5.0, 'each': 5.0, 'count': 1, 'count_read': True},
                  {'en': 'B', 'shown': 'B', 'total': 2.0, 'each': 2.0, 'count': 1, 'count_read': True}]
        meta = {'unit': 'divine', 'rates': {}, 'league': 'L'}
        sure = reward_pick.card_rows(ranked, meta, settings_league='L', near={'A', 'B'})
        self.assertTrue(any(t.startswith('★') for t, _k in sure))
        rows = reward_pick.card_rows(ranked, meta, settings_league='L', near={'A', 'B'}, unsure=True)
        self.assertFalse(any(t.startswith('★') for t, _k in rows))
        self.assertTrue(any('범위' in t for t, _k in rows))

    def test_each_row_priced_best_marked(self):
        forms = reward_pick.name_forms(TABLE)
        tags = reward_pick.row_tags(self.rows(), forms, TABLE, META)
        self.assertEqual(len(tags), 7)
        by = {t['label']: t for t in tags}
        self.assertIn('마석학 유동체 (18Lv)', by)
        self.assertEqual(by['마석학 유동체 (16Lv)']['price'], '시세 없음')        # known name, no poe.ninja price
        self.assertIsNone(by['마석학 유동체 (16Lv)']['total'])
        best = [t for t in tags if t.get('best')]
        self.assertEqual([t['label'] for t in best], ['마석학 유동체 (9Lv)'])        # 1 div is the top
        self.assertTrue(best[0]['price'].startswith('1 div'))
        two = by['2x 마석학 유동체 (17Lv)']                                          # count x level price
        self.assertAlmostEqual(two['total'], 2 * 0.0823)
        self.assertEqual(by['마석학 유동체 (18Lv)']['price'], '9.71 ex')

    def test_short_price(self):
        r = META['rates']
        self.assertEqual(prices.say_short(1.0, 'divine', r), '1 div (283 ex)')
        self.assertEqual(prices.say_short(0.2602, 'divine', r), '73.7 ex')

    def test_ocr_boxes_to_screen(self):
        text, rows = winapi.parse_ocr_boxes('10\t20\t110\t40\t1x 마석학 유동체 (18레벨)\nbad line\n', (100, 50), 1)
        self.assertEqual(rows, [(110, 70, 210, 90, '1x 마석학 유동체 (18레벨)')])
        self.assertEqual(text, '1x 마석학 유동체 (18레벨)')
        _t, rows2 = winapi.parse_ocr_boxes('10\t20\t110\t40\tx', (0, 0), 2)
        self.assertEqual(rows2[0][:4], (5, 10, 55, 20))

    def test_layout_column_right_of_rows_and_centred(self):
        forms = reward_pick.name_forms(TABLE)
        tags = reward_pick.row_tags(self.rows(), forms, TABLE, META)
        placed = price_tags.layout(tags, (0, 0, 2560, 1440))
        xs = {x for _g, x, _y, _w, _h in placed}
        self.assertEqual(len(xs), 1)
        self.assertGreater(min(xs), 780)
        for g, _x, y, _w, h in placed:
            self.assertLessEqual(abs((y + h / 2) - (g['box'][1] + g['box'][3]) / 2), 1)
        # no room on the right: the column goes left of the rows
        placed2 = price_tags.layout(tags, (0, 0, 820, 1440))
        self.assertLess(placed2[0][1] + placed2[0][3], 380 + 1)


if __name__ == '__main__':
    unittest.main()
