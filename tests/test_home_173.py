"""Home test 1.7.3 (2026-12-22): F7 drew the card from whatever sat on the item tab, Kakao trade got English names."""
import sys
import types
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'app'))

from poe2coach.market import prices  # noqa: E402
from poe2coach.items import reader  # noqa: E402

GLOVES = ("아이템 종류: 장갑\n아이템 희귀도: 희귀\n혼란 유발의 장악\n파우아비늘 장갑\n--------\n아이템 레벨: 60\n--------\n"
          "냉기 저항 +18%\n")


class ItemTabTakesF7(unittest.TestCase):
    def test_item_page_receives(self):
        from poe2coach.ui.page_item import ItemPage
        self.assertTrue(hasattr(ItemPage, 'receive'))
        seen = []
        pg = types.SimpleNamespace(ev='old quiver', inp=types.SimpleNamespace(set=seen.append),
                                   run=lambda: seen.append('run'))
        ItemPage.receive(pg, 'armour text')
        self.assertIsNone(pg.ev)                    # never the previous item if this read fails
        self.assertEqual(seen, ['armour text', 'run'])

    def test_card_from_the_item_just_read(self):
        from poe2coach.ui.app import App
        cards = []
        page = types.SimpleNamespace(ev=None, registering=types.SimpleNamespace(get=lambda: False))

        def show(title, text):
            page.ev = None if text == 'bad' else types.SimpleNamespace(item=text, slots=[])
            return page
        app = types.SimpleNamespace(show=show, card=types.SimpleNamespace(show=lambda ctx, rows, *a, **k: cards.append(rows)),
                                    state=types.SimpleNamespace(settings=types.SimpleNamespace(advice_card=True, league='L'),
                                                                build_xml=None, status=lambda m: None))
        import poe2coach.ui.app as appmod
        orig = appmod.item_view
        try:
            appmod.item_view = lambda ev, comparing, league: (None, [(ev.item, 'title')])
            App.copied_item(app, 'item', 'armour', (1, 2))
            App.copied_item(app, 'item', 'quiver', (1, 2))
            App.copied_item(app, 'item', 'bad', (1, 2))
        finally:
            appmod.item_view = orig
        self.assertEqual(cards[0], [('armour', 'title')])
        self.assertEqual(cards[1], [('quiver', 'title')])
        self.assertIn('못', cards[2][0][0])          # a failed read says so on the game


class KakaoTrade(unittest.TestCase):
    def test_korean_site_gets_korean_names(self):
        it = reader.read(GLOVES)
        self.assertEqual(it.name, '혼란 유발의 장악')        # not "Coach Candidate"
        q = prices.trade_query(it, korean=True)['query']
        self.assertEqual(q['type'], '파우아비늘 장갑')
        self.assertEqual(prices.trade_query(it)['query']['type'], 'Pauascale Gloves')
        self.assertIn('%ED%8C%8C', prices.trade_url(it, 'L', korean=True))


class StaleTreeRead(unittest.TestCase):
    """Review c78d6e3: a slow F6 read for build A never lands in B's tree (switch, A->B->A, newer read)."""

    def _run(self, change, still=None):
        import threading, time
        from poe2coach.ui import page_passive, common
        from poe2coach.passive import snap
        saved, fails, slow = [], [], threading.Event()
        pg = types.SimpleNamespace(key='A', read_nodes=set(), state=types.SimpleNamespace(status=lambda m: None),
                                   marking=False, marks=[])
        pg.tree = lambda: object()
        pg._read_class = lambda: 'Ranger'
        pg.tree_key = lambda: pg.key
        pg._saved_cls = 'A'
        pg.pin_key = lambda: None
        pg._read_finish = lambda *a, **k: saved.append(pg.key)
        o1, o2 = snap.locate_fixed, snap.read_tree
        try:
            snap.locate_fixed = lambda t, shot: (slow.wait(2), 'fit')[1]
            snap.read_tree = lambda *a, **k: (set(range(30)), 'fit')
            page_passive.PassivePage.read_fixed(pg, ('shot',), lambda: fails.append(1), still=still)
            change(pg)
            slow.set()
            time.sleep(0.3)
            common.pump_results()
        finally:
            snap.locate_fixed, snap.read_tree = o1, o2
        return saved

    def test_switch_drops_the_old_read(self):
        def switch(pg):
            pg.key = pg._saved_cls = 'B'
        self.assertEqual(self._run(switch), [])

    def test_a_b_a_drops_it_too(self):
        def aba(pg):
            pg._read_token += 1                 # the switch to B ended the read session; back on A now
        self.assertEqual(self._run(aba), [])

    def test_same_build_still_saves(self):
        self.assertEqual(self._run(lambda pg: None), ['A'])

    def test_newer_f6_press_drops_it(self):
        press = {'seq': 1}                          # review 71518b9: B read another screen while A's tree read ran
        mine = press['seq']
        self.assertEqual(self._run(lambda pg: press.update(seq=2), still=lambda: press['seq'] == mine), [])
        self.assertEqual(self._run(lambda pg: None, still=lambda: True), ['A'])


class UniqueModsInKorean(unittest.TestCase):
    """Home 1.7.4: price list unique mods showed English with [Physical|Physical] markup."""

    def test_markup_off_and_korean(self):
        from poe2coach.craft import moddb
        ko = moddb.ko_line('Adds (3-4) to (5-8) [Cold] damage to [Attack|Attacks]')
        self.assertNotIn('[', ko)
        self.assertIn('냉기', ko)
        self.assertIn('(3-4)', ko)                          # ranges kept
        self.assertEqual(moddb.plain('Zzz [A|Bb] [C]'), 'Zzz Bb C')   # unknown line: markup off, English kept
        self.assertEqual(moddb.ko_line('Zzz [A|Bb] unknown'), 'Zzz Bb unknown')

    def test_poe2db_unique_lines(self):
        from poe2coach.craft import moddb
        ko = moddb.ko_line('Enemies [Chill|Chilled] by your [Hit|Hits] increase damage taken by [Chill] [BuffMagnitude|Magnitude]')
        self.assertIn('냉각', ko)
        self.assertNotIn('#', moddb.ko_line('(1-50)% less Life Regeneration Rate'))


class SlotFilter(unittest.TestCase):
    def test_price_list_by_slot(self):
        from poe2coach.market import board
        rows = [{'id': 'a', 'en': 'A', 'cat': 'unique', 'base': 'Broadhead Quiver'},
                {'id': 'b', 'en': 'B', 'cat': 'unique', 'base': 'Utility Belt'},
                {'id': 'c', 'en': 'C', 'cat': 'currency', 'base': ''}]
        self.assertEqual([r['id'] for r in board.view(rows, 'all', '', 'name:asc', slot='화살통')], ['a'])
        self.assertEqual(len(board.view(rows, 'all', '', 'name:asc', slot=board.ALL_SLOTS)), 3)
        self.assertEqual(board.slots(rows), ['화살통', '허리띠'])
        self.assertEqual(board.slot_of({'base': 'Mageblood'}), '기타')


if __name__ == '__main__':
    unittest.main()
