"""Home test 1.0.52: F6 marking must not count other screens; node names read from the whole picture;
F7 cards lose their "working on it" rows; currency/unique description lines are not "못 읽은 줄"."""
import os
import sys
import types
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'app'))
sys.path.insert(0, str(Path(__file__).resolve().parent))

CURRENCY = ('아이템 종류: 중첩 가능 화폐\n아이템 희귀도: 화폐\n상위 주얼러 오브\n--------\n중첩 개수: 1/20\n--------\n'
            '아이템에 홈을 하나 추가합니다\n--------\n우클릭으로 이 아이템을 사용하고 홈을 추가할 아이템을 좌클릭합니다.\n')
UNIQUE = ('아이템 종류: 장화\n아이템 희귀도: 고유\n기적의 발판\n가죽판금 장화\n--------\n방어도: 30\n--------\n'
          '요구 사항:\n레벨: 11\n--------\n아이템 레벨: 30\n--------\n이동 속도 10% 증가\n최대 생명력 +40\n--------\n'
          '먼 길을 걸어온 이의 발걸음이 가볍다.\n')


class ItemCard(unittest.TestCase):
    def test_description_lines_are_not_unread(self):
        from poe2coach import evaluate
        self.assertEqual(evaluate.read(CURRENCY).unknown, [])
        self.assertEqual(evaluate.read(UNIQUE).unknown, [])

    def test_unread_mod_on_a_unique_still_counts(self):
        from poe2coach import evaluate
        text = UNIQUE.replace('최대 생명력 +40\n', '최대 생명력 +40\n뭔지 모를 이상한 옵션 줄 12\n')
        self.assertEqual(evaluate.read(text).unknown, ['뭔지 모를 이상한 옵션 줄 12'])

    def test_title_is_the_item_name(self):
        from poe2coach import evaluate
        from poe2coach.ui.app import item_card_rows, PRICE_WAIT, COMPARE_WAIT
        rows = item_card_rows(evaluate.read(CURRENCY), False)
        self.assertEqual(rows[0][0], '상위 주얼러 오브')
        self.assertEqual(rows[1][0], PRICE_WAIT)
        self.assertFalse(any('못 읽은 줄' in r[0] for r in rows))
        rows = item_card_rows(evaluate.read(UNIQUE), True)
        self.assertNotEqual(rows[0][0], '아이템')
        self.assertIn(COMPARE_WAIT, [r[0] for r in rows])
        self.assertIn(PRICE_WAIT, [r[0] for r in rows])

    def test_update_drops_placeholder(self):
        from poe2coach.win.card import Card
        from poe2coach.ui.app import PRICE_WAIT, COMPARE_WAIT
        c = Card.__new__(Card)
        c.visible, c.ctx = True, (1, 2)
        c.rows = [('이름', 'title'), (COMPARE_WAIT, 'gold'), (PRICE_WAIT, 'dim'), ('옵션', 'body')]
        shown = []
        c.show = lambda ctx, rows, seconds=12, view=None: shown.append(rows) or setattr(c, 'rows', rows)
        c.update([('시세 1 디바인', 'gold')], drop=(PRICE_WAIT,))
        c.update([('교체 추천', 'good')], drop=(COMPARE_WAIT,))
        texts = [r[0] for r in shown[-1]]
        self.assertNotIn(PRICE_WAIT, texts)
        self.assertNotIn(COMPARE_WAIT, texts)
        self.assertEqual(texts[0], '이름')
        self.assertIn('시세 1 디바인', texts)


class Marking(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        from test_overlay_align import load_tree
        cls.tree = load_tree()
        if cls.tree is None:
            raise unittest.SkipTest('tree-1.0.0.json not here (CI)')

    def fake(self):
        marks = []
        pp = types.SimpleNamespace(marks=[], marking=True,
                                   add_mark=lambda ctx, text, shot, cands=None: marks.append((text, cands)))
        cards = []
        levels = []
        card = types.SimpleNamespace(visible=False, show=lambda ctx, rows, s=0: cards.append(rows),
                                     update=lambda rows, s=0, drop=(): cards.append(rows))
        app = types.SimpleNamespace(pages={'패시브 길': pp}, card=card,
                                    state=types.SimpleNamespace(settings=types.SimpleNamespace(advice_card=True)),
                                    _level_found=lambda ctx, lv: levels.append(lv))
        from poe2coach.ui.app import App
        app._not_tree_mark = lambda ctx, lv: App._not_tree_mark(app, ctx, lv)
        return app, marks, cards, levels

    def press(self, app, near, whole):
        from poe2coach.ui.app import App
        App._marking_press(app, (1, 2), self.tree, ('shot',), near, whole)

    def test_character_sheet_is_not_a_node(self):
        app, marks, cards, levels = self.fake()
        self.press(app, '마나\n정신력', '레이클라스트의 정복자들\n레벨 37 레인저\n힘 20\n민첩 80\n마나\n정신력')
        self.assertEqual(marks, [])
        self.assertEqual(levels, [37])
        self.assertTrue(any('안 셌어요' in r[0] for rows in cards for r in rows))

    def test_name_found_in_whole_picture(self):
        app, marks, cards, levels = self.fake()
        self.press(app, '+8 민첩', '패시브 스킬\n스킬 포인트: 3\n굳센 피\n최대 생명력 8% 증가')
        self.assertEqual(len(marks), 1)
        self.assertEqual([n.ko for n in marks[0][1]], ['굳센 피'])

    def test_misread_letter_near_mouse(self):
        app, marks, cards, levels = self.fake()
        self.press(app, '굳센 미\n최대 생명력 8% 증가', '패시브 스킬\n스킬 포인트: 3')
        self.assertEqual([n.ko for n in marks[0][1]], ['굳센 피'])

    def test_unreadable_tree_still_counts_by_position(self):
        app, marks, cards, levels = self.fake()
        self.press(app, '', '패시브 스킬\n스킬 포인트: 3')
        self.assertEqual(len(marks), 1)
        self.assertEqual(marks[0][1], [])


if __name__ == '__main__':
    unittest.main()


class Review1217(unittest.TestCase):
    """ChatGPT review 2026-12-17: unknown/empty screens keep k/3, late prices stay with their map,
    no OCR'd text in the log or diag.txt."""

    def test_unknown_or_empty_screen_keeps_count(self):
        from test_overlay_align import load_tree
        tree = load_tree()
        if tree is None:
            self.skipTest('tree-1.0.0.json not here (CI)')
        m = Marking('fake')
        m.tree = tree
        for whole in ('인벤토리\n창고\n은신처', ''):
            app, marks, cards, levels = m.fake()
            m.press(app, '', whole)
            self.assertEqual(marks, [], whole)

    def test_late_price_stays_with_its_map(self):
        import tempfile
        from unittest import mock
        with tempfile.TemporaryDirectory() as tmp, mock.patch.dict(os.environ, {'LOCALAPPDATA': tmp}):
            from poe2coach import loot_store
            a = loot_store.start_map(15, now=1000.0, league='L', unit='divine')
            mid = loot_store.map_at_press()                   # F7 pressed in map A
            b = loot_store.start_map(15, now=1100.0, league='L', unit='divine')
            e = loot_store.add_loot('late', 'Currency', 2, 'divine', league='L', now=1101.0, map_id=mid)
            self.assertEqual(e['map'], a['id'])
            self.assertNotEqual(e['map'], b['id'])
            loot_store.end_map(now=1200.0)
            e = loot_store.add_loot('no map', 'Currency', 1, 'divine', league='L', now=1300.0, map_id=None)
            self.assertNotIn('map', e)

    def test_no_screen_text_in_diag(self):
        import tempfile
        from poe2coach import diag
        from poe2coach.ui.app import short_line_stats
        self.assertNotIn('비밀', short_line_stats('비밀문자열\n마나'))
        with tempfile.TemporaryDirectory() as tmp:
            log = Path(tmp) / 'log.txt'
            log.write_text("[read] F6 short lines near mouse: ['비밀문자열', '마나']\n", encoding='utf-8')
            tail = '\n'.join(diag.log_tail(log))
        self.assertNotIn('비밀문자열', tail)
        self.assertIn('(생략)', tail)
