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


if __name__ == '__main__':
    unittest.main()
