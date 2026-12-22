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
        self.assertIn('Corrupted', ev.item.flags)
        self.assertEqual(evaluate.three_uses(ev)[1][2], 'bad')


    def test_blocked_items_say_why(self):
        for line, flag, word in (('Mirrored', 'Mirrored', '복제'), ('Unidentified', 'Unidentified', '감정')):
            ev = evaluate.read(QUIVER.replace('18% increased Attack Speed\n', '18% increased Attack Speed\n--------\n' + line + '\n'))
            self.assertIn(flag, ev.item.flags)              # the parser read the flag first
            self.assertIn(word, evaluate.three_uses(ev)[1][1])

    def test_flags_checked_before_rarity(self):
        magic = QUIVER.replace('Rarity: Rare\nGale Thirst\n', 'Rarity: Magic\n')
        self.assertIn('제작 시작', evaluate.three_uses(evaluate.read(magic))[1][1])     # normal magic unchanged
        ev = evaluate.read(magic.replace('18% increased Attack Speed\n', '18% increased Attack Speed\n--------\nUnidentified\n'))
        self.assertIn('Unidentified', ev.item.flags)
        self.assertIn('감정', evaluate.three_uses(ev)[1][1])
        ev = evaluate.read(QUIVER.replace('18% increased Attack Speed\n', '18% increased Attack Speed\n--------\nUnmodifiable\n'))
        self.assertIn('Unmodifiable', ev.item.flags)
        self.assertEqual(evaluate.three_uses(ev)[1][2], 'bad')

    def test_unsure_lines_hide_the_open_slot_count(self):
        plain = '\n'.join(ln for ln in QUIVER.split('\n') if not ln.startswith('{'))   # normal Ctrl+C copy
        self.assertIn('빈 칸', evaluate.three_uses(evaluate.read(plain))[1][1])
        ev = evaluate.read(plain + 'Zzz unknown line 12\n')
        self.assertTrue(ev.item.unknown_lines or any(m.affix is None for m in ev.item.explicit))
        line = evaluate.three_uses(ev)[1][1]
        self.assertIn('확인 불가', line)
        self.assertNotIn('빈 칸 1', line)
        self.assertIn('빈 칸', evaluate.three_uses(evaluate.read(QUIVER))[1][1])   # normal rare still shows it
        self.assertNotIn('확인 불가', evaluate.three_uses(evaluate.read(QUIVER))[1][1])


class StaleCompare(unittest.TestCase):
    """Review 10d9919: an old PoB2 answer must not overwrite the card of a newer item / build / slot."""

    def test_only_the_latest_request_lands(self):
        import threading, time
        from poe2coach.ui import page_item, common
        calls, slow = [], threading.Event()

        class FakeItem:
            pass

        class Page:
            _slot_key = lambda self: 'Weapon 2'
            _compared = lambda self, r: calls.append(('done', r))
            _compare_fail = lambda self, m: calls.append(('fail', m))

        pg = Page()
        pg.state = type('S', (), {'build_xml': 'x', 'status': lambda self, w: None, 'engine': lambda self: None})()
        a, b = FakeItem(), FakeItem()
        orig = evaluate.compare
        try:
            evaluate.compare = lambda eng, xml, item, slot: (slow.wait(2) if item is a else None) or {'it': item}
            pg.ev = type('E', (), {'item': a})()
            page_item.ItemPage.compare(pg, quiet=True)
            pg.ev = type('E', (), {'item': b})()
            page_item.ItemPage.compare(pg, quiet=True)
            time.sleep(0.3)
            slow.set()
            time.sleep(0.3)
            common.pump_results()
        finally:
            evaluate.compare = orig
        self.assertEqual([(k, r['it']) for k, r in calls], [('done', b)])

    def _run(self, change, fail_a=False):
        import threading, time
        from poe2coach.ui import page_item, common
        calls, slow = [], threading.Event()

        class Page:
            slot = 'Weapon 2'
            _slot_key = lambda self: self.slot
            _compared = lambda self, r: calls.append(('done', r))
            _compare_fail = lambda self, m: calls.append(('fail', m))

        pg = Page()
        pg.state = type('S', (), {'build_xml': 'x', 'status': lambda self, w: None, 'engine': lambda self: None})()
        a = object()
        pg.ev = type('E', (), {'item': a})()

        def fake(eng, xml, item, slot):
            slow.wait(2)
            if fail_a:
                raise RuntimeError('old')
            return {'it': item}
        orig = evaluate.compare
        try:
            evaluate.compare = fake
            page_item.ItemPage.compare(pg, quiet=True)
            change(pg)
            slow.set()
            time.sleep(0.3)
            common.pump_results()
        finally:
            evaluate.compare = orig
        return calls

    def test_stale_failure_and_switches_are_dropped(self):
        self.assertEqual(self._run(lambda pg: setattr(pg, 'ev', type('E', (), {'item': object()})()), fail_a=True), [])
        self.assertEqual(self._run(lambda pg: setattr(pg.state, 'build_xml', 'y')), [])
        self.assertEqual(self._run(lambda pg: setattr(pg, 'slot', 'Ring 1')), [])
        self.assertEqual(len(self._run(lambda pg: None)), 1)           # an untouched request still lands


if __name__ == '__main__':
    unittest.main()
