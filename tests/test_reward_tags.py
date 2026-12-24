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


class RuneBook(unittest.TestCase):
    """Home 2026-12-24 (2560x1440): expedition "룬형태 조합" book on the far left, F6 with the mouse elsewhere."""
    T1 = {'Ancient Rune of Control': (0.001057, 'Runes'), 'Rune of Accumulation': (0.02809, 'Runes'),
          'Rune of Liberation': (0.03728, 'Runes'), 'Rune of the Hunt': (0.03625, 'Runes'),
          'Thaumaturgic Flux (Level 15)': (0.01018, 'Expedition'), 'Adaptive Alloy': (0.03029, 'Verisium'),
          'Regal Orb': (0.002781, 'Currency')}
    L1 = ['1x 통제의 고대 룬', '1x 축적의 룬', '1x 해방의 룬', '1x 사냥의 룬', '1x 마석학 유동체 (15레벨)',
          '1x 적응형 합금', '3x 제왕의 오브']
    T2 = {'Warding Rune of Equinox': (0.01217, 'Runes'), 'Warding Rune of Bodyguards': (0.01119, 'Runes'),
          'Warding Rune of Armature': (0.00387, 'Runes'), 'Warding Rune of Obsession': (0.00317, 'Runes'),
          'Warding Rune of Hollowing': (0.00273, 'Runes')}
    L2 = ['1x 공동화의 수호하는 룬', '1x 호위병의 수호하는 룬', '1x 지점의 수호하는 룬', '1x 집착의 수호하는 룬',
          '1x 골조의 수호하는 룬']
    SIDE = ['대광장', '몬스터 레벨: 65', 'Conquerors of Wraeclast 리그', '지도 목표', '극악무도한 모독 처치',
            '선도자의 유산', '고대 관문으로 이동하기', '생명력 1,087/1,087', '마나 578/578']

    def rows(self, lines):
        out = [(480, 215 + 63 * i, 715, 245 + 63 * i, t) for i, t in enumerate(lines)]
        return out + [(2200, 70 + 40 * i, 2540, 95 + 40 * i, t) for i, t in enumerate(self.SIDE)]

    def check(self, table, lines, best):
        whole = '\n'.join(r[4] for r in self.rows(lines))
        names = {c['en'] for c in reward_pick.find_choices(whole, reward_pick._offline_forms())}
        self.assertLessEqual(set(table), names)            # every row known offline (no network needed to start)
        forms = reward_pick.name_forms(table)
        tags, sure = reward_pick.single_list(reward_pick.row_tags(self.rows(lines), forms, table, META))
        self.assertTrue(sure)
        self.assertEqual(len(tags), len(lines))
        self.assertEqual([t['en'] for t in tags if t.get('best')], [best])
        # the mouse in the middle of the game (no row within reach): the near-mouse path finds nothing
        self.assertEqual(reward_pick.one_list(tags, (1280, 720)), ([], False))

    def test_first_book_all_seven_rows(self):
        self.check(self.T1, self.L1, 'Rune of Liberation')       # 해방의 룬: 1.0 name from EE2/poe2db data

    def test_second_book_warding_runes(self):
        self.check(self.T2, self.L2, 'Warding Rune of Equinox')

    # the real whole-window OCR of that press (1.9.5 capture): last syllable "룬" dropped, "1x" read as lx / 1)(
    REAL = [[339, 167, 435, 186, "루형태 조합"], [76, 206, 337, 253, "也囹圉色色"], [76, 269, 337, 316, "也요匽色圉"], [76, 332, 337, 379, "쬐雹요色囷"], [76, 458, 337, 504, "也囹&色흐"], [488, 219, 688, 240, "lx 공동화의 수호하는"], [489, 282, 688, 303, "lx 호위병의 수호하는"], [509, 345, 688, 366, "1)( 지점의 수호하는"], [509, 408, 688, 429, "lx 집착의 수호하는"], [509, 471, 688, 492, "1)( 골조의 수호하는"], [439, 1135, 658, 1166, ", .`팀 주구견를'恥수仝 가"], [1139, 189, 1421, 225, "게임 일시 정지 중"], [1793, 473, 1872, 498, "훂후결."], [1971, 638, 2021, 648, "체크표인트"], [2485, 66, 2540, 85, "대광장"], [2395, 101, 2540, 120, "•• 몬스터 레발 65"], [2263, 139, 2540, 161, "Cohquerors öfWräeclast 리그"], [2422, 173, 2538, 192, "일시적 우선권"], [2403, 207, 2538, 228, "세울4(한국) 서버"], [2392, 239, 2468, 263, "5따리 。"], [2449, 346, 2524, 365, "지도 목표"], [2337, 383, 2522, 406, "十 극악무도한 모독 처치"], [2431, 436, 2524, 455, "지도 콘텐츠"], [2379, 554, 2493, 572, "선도자의 유산"], [2282, 588, 2531, 616, "- 고대 관문으로이동%/로(-"], [2441, 641, 2491, 659, "대탐험"], [2248, 685, 2491, 702, "- 킹스마치의 폐허로 이동하기"], [2397, 726, 2493, 744, "일다의 사냥"], [2299, 771, 2492, 788, "- 일다의 야영지로가기"], [2379, 812, 2493, 830, "실라스의 군주"], [2310, 857, 2500, 876, "최후의 보루로 이동하기曇"], [55, 1087, 114, 1111, "생명려"], [55, 1122, 117, 1143, "보호막"], [147, 1089, 272, 1112, "1,087/1,087"], [209, 1121, 271, 1144, "81/81"], [2392, 1089, 2483, 1112, "578/578"], [2407, 1121, 2483, 1144, "10/100"], [2302, 1122, 2362, 1143, "정신 력"], [2136, 1330, 2155, 1341, "M4"]]

    def test_real_capture_prices_the_book(self):
        from unittest import mock
        whole = '\n'.join(r[4] for r in self.REAL)
        rows = [tuple(r) for r in self.REAL]
        with mock.patch.object(reward_pick, 'priced_names', return_value=(self.T2, META)):
            res = reward_pick.price_choices(whole, 'Conquerors of Wraeclast', rows)
        self.assertEqual(len(res), 3)                       # one list found (mouse was at 777,906, away from it)
        tags = res[2]
        self.assertEqual(len(tags), 5)
        self.assertTrue(all(t['count_read'] for t in tags))
        self.assertEqual([t['en'] for t in tags if t.get('best')], ['Warding Rune of Equinox'])
        self.assertTrue(any(r[0].startswith('★') and '지점의 수호하는 룬' in r[0] for r in res[0]))



class LoopWatchdog(unittest.TestCase):
    def test_stuck_window_loop_is_logged_once(self):
        import io, time, contextlib, types
        from poe2coach.ui import app as appmod
        fake = types.SimpleNamespace(_alive=time.monotonic() - 10)
        buf = io.StringIO()
        with contextlib.redirect_stdout(buf):
            appmod.start_watchdog(fake, limit=0.5)
            time.sleep(1.6)
            fake._alive = time.monotonic()
            time.sleep(1.2)
            fake._alive = None
        out = buf.getvalue()
        self.assertEqual(out.count('window loop busy'), 1)
        self.assertIn('window loop back', out)


class SmallUnits(unittest.TestCase):
    """User 2026-12-24: on the in-game card a price under 1 divine is said in exalted (or chaos)."""
    R = {'exalted': 315.5, 'chaos': 25.96}

    def test_say_price(self):
        self.assertEqual(prices.say_price(0.03728, 'divine', self.R), '11.8 엑잘')
        self.assertTrue(prices.say_price(2.0, 'divine', self.R).startswith('2 디바인'))
        # a chaos is worth ~12 exalted in POE2: tiny prices stay in exalted, never chaos (review 2026-12-24)
        self.assertEqual(prices.say_price(0.0002, 'divine', self.R), '0.1 엑잘 미만')
        self.assertEqual(prices.say_short(0.0002, 'divine', self.R), '0.1 ex 미만')
        self.assertEqual(prices.to_small(0.0002, 'divine', self.R)[1], 'exalted')

    def test_card_box_in_exalted(self):
        from poe2coach.market import price_view
        v = price_view.with_price({'currency': True, 'stack': 1}, {'value': 0.03728, 'one': 0.03728, 'unit': 'divine',
                                                                  'rates': self.R, 'source': 's'})
        self.assertEqual(v['value']['unit'], 'exalted')
        self.assertEqual(v['value']['unit_name'], 'Exalted Orb')
        self.assertIn('11.8', v['value']['big'])
        big = price_view.with_price({}, {'value': 3.5, 'unit': 'divine', 'rates': self.R, 'source': 's'})
        self.assertEqual(big['value']['unit'], 'divine')


class AmbiguousCutName(unittest.TestCase):
    """Review ec8bcf7: a cut name is sure only when NO known name (priced or offline) shares that start."""
    def test_unpriced_lookalike_blocks_the_guess(self):
        from unittest import mock
        offline = reward_pick.name_forms({'Rune of Testing A', 'Rune of Testing B'})
        offline = [(n, en, shown) for n, en, shown in offline]
        # two made-up items: '시험하는 룬가' (priced) and '시험하는 룬나' (no price), OCR read '1x 시험하는 룬'
        priced = [('시험하는룬가', 'Rune of Testing A', '시험하는 룬가')]
        every = priced + [('시험하는룬나', 'Rune of Testing B', '시험하는 룬나')]
        with mock.patch.object(reward_pick, '_offline_forms', return_value=every):
            found = reward_pick.find_choices('1x 시험하는 룬', priced)
            self.assertTrue(found and found[0].get('ambiguous'))
            table = {'Rune of Testing A': (5.0, 'Runes'), 'Rune of Testing C': (0.01, 'Runes'),
                     'Rune of Testing D': (0.02, 'Runes')}
            forms = priced + [('값싼룬다', 'Rune of Testing C', '값싼 룬다'), ('값싼룬라', 'Rune of Testing D', '값싼 룬라')]
            rows = [(480, 200, 715, 230, '1x 시험하는 룬'), (480, 263, 715, 293, '1x 값싼 룬다'),
                    (480, 326, 715, 356, '1x 값싼 룬라')]
            tags = reward_pick.row_tags(rows, forms, table, META)
            self.assertEqual(tags[0]['price'], '미확인')
            self.assertFalse(any(t.get('best') for t in tags))          # no gold mark while a row is unnamed
            card = reward_pick.card_rows(reward_pick.rank(reward_pick.choices_of_tags(tags), table), META,
                                         near={t['en'] for t in tags})
            self.assertFalse(any(r[0].startswith('★') for r in card))

    def test_two_priced_rows_away_from_mouse_are_not_a_list(self):
        forms = reward_pick.name_forms(RuneBook.T2)
        rows = RuneBook().rows(RuneBook.L2[:2])
        self.assertEqual(reward_pick.single_list(reward_pick.row_tags(rows, forms, RuneBook.T2, META)), ([], False))


class AmbiguousSurvivesRank(unittest.TestCase):
    """Review 147e86a: a full A row + a cut row guessed as A must not merge; either order, no ★."""
    def test_both_orders(self):
        a = {'en': 'A', 'shown': 'A', 'count': 1, 'count_read': True}
        cut = dict(a, ambiguous=True, fuzzy=0.5)
        c = {'en': 'C', 'shown': 'C', 'count': 1, 'count_read': True}
        d = {'en': 'D', 'shown': 'D', 'count': 1, 'count_read': True}
        table = {'A': (5.0, 'x'), 'C': (0.1, 'x'), 'D': (0.2, 'x')}
        for rows in ([a, cut, c, d], [cut, a, c, d]):
            ranked = reward_pick.rank(rows, table)
            self.assertEqual(len(ranked), 4)
            self.assertTrue(any(r.get('ambiguous') and r['total'] is None for r in ranked))
            self.assertTrue(any(r['en'] == 'A' and r['total'] == 5.0 for r in ranked))
            card = reward_pick.card_rows(ranked, META, near={'A', 'C', 'D'})
            self.assertFalse(any(r[0].startswith('★') for r in card))


if __name__ == '__main__':
    unittest.main()
