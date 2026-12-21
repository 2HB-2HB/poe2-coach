"""F7 price window (2026-12-21, PoE Overlay II style, ideas only): tooltip-like header with P/S rank column,
one value box (big number only from a real price, else an honest verdict), raise/lower lists, roll %, 7-day trend."""
import os
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'app'))

from poe2coach import evaluate  # noqa: E402
from poe2coach.market import price_view as PV  # noqa: E402

RARE = """Item Class: Bows
Rarity: Rare
Doom Song
Gemini Bow
--------
Quality: +20% (augment)
--------
Requirements:
Level: 77
--------
Item Level: 81
--------
{ Prefix Modifier "Merciless" (Tier: 8) }
160(155-169)% increased Physical Damage
{ Suffix Modifier "of the Lizard" }
+17% to Chaos Resistance
"""
UNIQUE = ('아이템 종류: 장화\n아이템 희귀도: 고유\n기적의 발판\n가죽판금 장화\n--------\n방어도: 30\n--------\n'
          '요구 사항:\n레벨: 11\n--------\n아이템 레벨: 30\n--------\n이동 속도 10% 증가\n최대 생명력 +40\n')
CUR = ('아이템 종류: 중첩 가능 화폐\n아이템 희귀도: 화폐\n디바인 오브\n--------\n중첩 개수: 2/20\n--------\n'
       '아이템의 무작위 옵션 수치를 바꿉니다\n')


class Model(unittest.TestCase):
    def test_rare_header_and_honest_value(self):
        ev = evaluate.read(RARE)
        v = PV.build(ev, 'Conquerors of Wraeclast', 'Doom Song')
        self.assertIn('아이템 레벨: 81', v['info'])
        tags = [m[0] for m in v['mods']]
        self.assertTrue(tags[0].startswith('P'))           # prefix rank column
        self.assertTrue(tags[1].startswith('S'))
        self.assertEqual(v['value']['kind'], 'wait')
        w = PV.with_price(v, {'value': None, 'note': '공개 시세 없음'}, ev.item)
        self.assertEqual(w['value']['kind'], 'verdict')    # no price -> no number at all
        self.assertNotIn('×', str(w))                      # never a made-up multiplier
        p = PV.with_price(v, {'value': 12.5, 'unit': 'exalted', 'low': 8, 'high': 20, 'listings': 7}, ev.item)
        self.assertEqual(p['value']['big'], '≈ 12.5')
        self.assertIn('범위 8~20', p['value']['sub'])
        self.assertEqual(p['value']['rel'], 'mid')

    def test_unique_roll_percent(self):
        ev = evaluate.read(UNIQUE)
        v = PV.build(ev, 'L', '기적의 발판')
        w = PV.with_price(v, {'value': 1.4, 'unit': 'divine', 'listings': 34, 'change': 12.3,
                              'spark': [0, 3, 12.3], 'mods': ['(10-15)% increased Movement Speed',
                                                              '+(30-50) to maximum Life']}, ev.item)
        tags = {m[4]: m[0] for m in w['mods']}
        self.assertEqual(tags.get('10% increased Movement Speed'), '0%')
        self.assertEqual(tags.get('+40 to maximum Life'), '50%')
        self.assertEqual(w['value']['rel'], 'high')

    def test_currency_stack_card(self):
        ev = evaluate.read(CUR)
        v = PV.build(ev, 'L', '디바인 오브')
        self.assertTrue(v['currency'])
        self.assertEqual(v['stack'], 2)
        w = PV.with_price(v, {'value': 786, 'one': 393, 'stack': 2, 'unit': 'exalted', 'change': -6.17,
                              'spark': [0, -3, -6.17]}, ev.item)
        self.assertEqual(w['value']['big'], '2 ⇄ 786')
        self.assertIn('2 × 393', w['value']['sub'])


class Draw(unittest.TestCase):
    def test_window_draws(self):
        import tkinter as tk
        os.environ['LOCALAPPDATA'] = tempfile.mkdtemp()
        try:
            root = tk.Tk()
        except tk.TclError:
            self.skipTest('no display')
        try:
            from poe2coach.win.card import Card
            c = Card(root)
            ev = evaluate.read(RARE)
            v = PV.build(ev, 'L', 'Doom Song')
            self.assertTrue(c.show((900, 300, 0, 0, 1800, 1440, 0), [('비교 중...', 'dim')], view=v))
            c.set_view(PV.with_price(v, {'value': 3.0, 'unit': 'divine', 'listings': 25,
                                         'change': 5.0, 'spark': [0, 2, 5]}, ev.item))
            self.assertEqual(c.view['value']['big'], '≈ 3')
            c.update([('DPS +3%', 'good')], drop=('비교 중...',))
            self.assertEqual(c.rows, [('DPS +3%', 'good')])
            self.assertIsNotNone(c.view)                    # the rows go under the window, the window stays
            c.show((900, 300, 0, 0, 1800, 1440, 0), [('plain', 'title')])
            self.assertIsNone(c.view)                       # other cards stay plain rows
        finally:
            root.destroy()


if __name__ == '__main__':
    unittest.main()


TABLET = """Item Class: Tablet
Rarity: Rare
Doom Map
Irradiated Tablet
--------
Item Level: 80
--------
10 uses remaining (implicit)
--------
Map has 31% increased number of Rare Monsters
Monsters have 12% increased Effectiveness
Map contains an additional Shrine
Map has 2 additional random Modifiers
"""


class Tablets(unittest.TestCase):
    """User 2026-12-21 "서판도 시세 검색가능하게": trade ids by wording (PoB2 TradeSiteStats) + poe.ninja uniques."""

    def test_trade_query(self):
        from poe2coach.items import reader
        from poe2coach.market import prices
        it = reader.read(TABLET)
        q = prices.trade_query(it)['query']
        ids = [f['id'] for f in q['stats'][0]['filters']]
        self.assertIn('pseudo.pseudo_number_of_uses_remaining', ids)
        self.assertIn('explicit.stat_3793155082', ids)            # rare monsters
        self.assertEqual(len(ids), 5)                              # 'Modifiers' found through the plural fallback
        self.assertEqual(q['type'], 'Irradiated Tablet')
        self.assertNotIn('filters', q)                             # no item level filter for tablets
        self.assertEqual(prices.UNIQUE_TYPES['Tablet'], 'UniqueTablets')

    def test_korean_copy(self):
        from poe2coach.items import reader
        from poe2coach.market import prices
        kr = ('아이템 종류: 서판\n아이템 희귀도: 희귀\n멸망 지도\n방사능 노출 서판\n--------\n아이템 레벨: 80\n--------\n'
              '지도에 방사능 노출 추가, 잔여 사용 횟수 10회 (implicit)\n--------\n지도에 마법 몬스터 31% 증가\n'
              '몬스터의 효율 12% 증가\n지도에 성소 1개 추가 등장\n지도에 무작위 속성 부여 2개 추가\n')
        it = reader.read(kr)
        self.assertEqual((it.item_class, it.base), ('Tablet', 'Irradiated Tablet'))
        self.assertEqual(it.unknown_lines, [])
        ids = [f['id'] for f in prices.trade_query(it)['query']['stats'][0]['filters']]
        self.assertEqual(len(ids), 5)                              # uses + 4 mods ("1 additional" = "an additional")
        v = PV.build(evaluate.read(kr), 'L', '멸망 지도')
        self.assertIn('지도에 마법 몬스터 31% 증가', [m[2] for m in v['mods']])   # shown in Korean

    def test_unmapped_mod_holds_comparison(self):
        """Review 2026-12-21: uses remaining + one unmapped mod -> no 'similar listing' price, no request made."""
        from unittest import mock
        from poe2coach.items import reader
        from poe2coach.market import prices, trade_api
        self.assertEqual(prices.generic_unmapped(reader.read(TABLET)), [])
        odd = TABLET.rstrip() + '\nMonsters fire 7 additional Glorbs\n'
        it = reader.read(odd)
        self.assertEqual(prices.generic_unmapped(it), ['Monsters fire 7 additional Glorbs'])
        with mock.patch.object(trade_api, '_call') as call, mock.patch.dict(trade_api._last, {'t': 0.0}):
            with self.assertRaises(prices.MarketError) as e:
                trade_api.price_rare(it, 'L')
            call.assert_not_called()
        self.assertIn('비교 보류', str(e.exception))

    def test_window_has_no_fake_rank(self):
        ev = evaluate.read(TABLET)
        v = PV.build(ev, 'L', 'Doom Map')
        self.assertTrue(all(m[0] in ('', 'P', 'S') for m in v['mods']))
