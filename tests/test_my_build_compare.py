"""내 빌드 (user 2026-12-28): the loaded build is the target; my gems are kept apart from it (synced per character);
목표 vs 내 것 ranks gear changes by what PoB2 says they give and says when mine can stay."""
import json
import os
import sys
import tempfile
import types
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'app'))


def gem_copy(name, lv=None, kind='스킬 젬'):
    rows = [f'아이템 종류: {kind}', '희귀도: 젬', name, '--------']
    if lv is not None:
        rows.append(f'레벨: {lv}')
    return '\n'.join(rows + ['--------'])


class MyGems(unittest.TestCase):
    def setUp(self):
        os.environ['LOCALAPPDATA'] = tempfile.mkdtemp()
        from poe2coach import gear_store
        gear_store._OWNER = None

    def test_parse_and_store(self):
        from poe2coach import my_gems
        info = my_gems.put(gem_copy('얼음 화살', 15))
        self.assertEqual((info['en'], info['level'], info['support']), ('Ice Shot', 15, False))
        self.assertEqual(my_gems.load()['Ice Shot']['level'], 15)
        sup = my_gems.put(gem_copy('갈래', kind='보조 젬'))
        self.assertTrue(sup['support'])
        self.assertIsNone(sup['level'])                    # no level line: not guessed
        with self.assertRaises(my_gems.NotAGem):
            my_gems.put('아이템 종류: 장갑\n희귀도: 희귀\n무언가\n꿰맨 장갑\n--------')

    def test_unknown_name_is_refused(self):
        from poe2coach import my_gems
        with self.assertRaises(my_gems.NotAGem):
            my_gems.put(gem_copy('없는 젬 이름', 3))

    def test_gems_file_per_character(self):
        from poe2coach import my_gems, gear_store
        gear_store.set_owner('Ranger/Deadeye')
        my_gems.put(gem_copy('얼음 화살', 20))
        gear_store.set_owner('Monk/Acolyte of Chayula')
        self.assertEqual(my_gems.load(), {})
        self.assertIn('Ice Shot', my_gems.load('Ranger/Deadeye'))

    def test_sync_carries_gems(self):
        from poe2coach import my_gems, gear_store, sync
        gear_store.set_owner('Ranger/Deadeye')
        my_gems.put(gem_copy('얼음 화살', 20))
        out = sync.collect()
        key = 'cgem/Ranger/Deadeye/Ice Shot'
        self.assertIn(key, out)
        rec = out[key]
        os.environ['LOCALAPPDATA'] = tempfile.mkdtemp()     # the other PC
        gear_store._OWNER = None
        gear_store.set_first_owner('Ranger/Deadeye')
        sync.apply({key: rec})
        self.assertEqual(my_gems.load('Ranger/Deadeye')['Ice Shot']['level'], 20)
        sync.apply({key: None})
        self.assertEqual(my_gems.load('Ranger/Deadeye'), {})
        self.assertIn('내 젬', sync.label(key))


class Judge(unittest.TestCase):
    def r(self):
        from poe2coach.upgrade_plan import SlotResult
        return SlotResult('Gloves', 'mine', 'target')

    def test_verdicts(self):
        from poe2coach.upgrade_plan import judge
        mine = {'CombinedDPS': 1000, 'TotalEHP': 10000, 'Life': 2000, 'FireResist': 75}
        up = judge(mine, dict(mine, CombinedDPS=1200), self.r())
        self.assertEqual(up.verdict, 'upgrade')
        self.assertAlmostEqual(up.dps_pct, 20.0)
        keep = judge(mine, dict(mine, CombinedDPS=990), self.r())
        self.assertEqual(keep.verdict, 'keep')           # mine is as good or better: stays
        same = judge(mine, dict(mine), self.r())
        self.assertEqual(same.verdict, 'keep')
        mixed = judge(mine, dict(mine, CombinedDPS=1300, FireResist=60), self.r())
        self.assertEqual(mixed.verdict, 'mixed')          # more DPS but the fire cap is lost
        mine = dict(mine)
        none = judge({}, {}, self.r())
        self.assertEqual(none.verdict, 'unknown')


class Summary(unittest.TestCase):
    """Review 1b5730c: a failed or partial run never reads as "nothing to change"."""

    def test_lines(self):
        try:
            from poe2coach.ui.upgrade_view import summary_lines
        except ImportError:
            self.skipTest('no tkinter')
        from poe2coach.upgrade_plan import SlotResult, judge
        k = SlotResult('Ring 1', 'a', 'b', verdict='keep')
        u = SlotResult('Gloves', 'a', 'b', verdict='unknown')
        good = summary_lines(True, [], [k, k], [], [k, k])
        self.assertIn('같거나 좋아요', good[0][0])
        mixed = summary_lines(True, [], [k], [u], [k, u])
        self.assertNotIn('바꿀 장비가 없어요', ' '.join(t for t, _c in mixed))
        self.assertIn('계산을 못', mixed[0][0])
        self.assertIn('비교할 칸이 없어요', summary_lines(True, [], [], [], [])[0][0])
        self.assertEqual(summary_lines(False, [], [], [u], [u]), [])
        # only DPS calculated (no EHP): "keep" can't be said
        r = judge({'CombinedDPS': 1000}, {'CombinedDPS': 1000}, SlotResult('Boots', 'a', 'b'))
        self.assertEqual(r.verdict, 'unknown')
        r = judge({'CombinedDPS': 1000}, {'CombinedDPS': 1300}, SlotResult('Boots', 'a', 'b'))
        self.assertEqual(r.verdict, 'upgrade')
        self.assertTrue(r.partial)


class GearOrder(unittest.TestCase):
    def setUp(self):
        os.environ['LOCALAPPDATA'] = tempfile.mkdtemp()
        from poe2coach import gear_store
        gear_store._OWNER = None

    def test_ranked_by_gain_with_fake_engine(self):
        from poe2coach import gear_store, upgrade_plan as U
        from poe2coach.build import pob_code
        code = (Path(__file__).resolve().parent / 'fixtures' / 'deadeye-10div-t15.code').read_text().strip()
        xml = pob_code.decode(code)
        s = pob_code.summary(xml)
        for slot in ('Gloves', 'Body Armour', 'Ring 1'):
            gear_store.put(slot, s.items[slot].text.replace('Rarity: RARE', 'Rarity: RARE'), slot)
        mine_xml = gear_store.apply(xml)[0]
        alts = {}
        for slot in ('Gloves', 'Body Armour', 'Ring 1'):
            alts[gear_store.apply(xml, skip={slot})[0]] = slot
        gain = {'Gloves': 1100, 'Body Armour': 1300, 'Ring 1': 980}

        class Eng:
            def evaluate(self, xmls):
                out = []
                for x in xmls:
                    if x == mine_xml:
                        out.append({'stats': {'CombinedDPS': 1000, 'TotalEHP': 5000}})
                    else:
                        out.append({'stats': {'CombinedDPS': gain[alts[x]], 'TotalEHP': 5000}})
                return out
        res = U.gear(Eng(), xml)
        order = [(r.slot, r.verdict) for r in res['slots']]
        self.assertEqual(order[:2], [('Body Armour', 'upgrade'), ('Gloves', 'upgrade')])
        self.assertIn(('Ring 1', 'keep'), order)
        self.assertIn('Helmet', res['unregistered'])
        self.assertNotIn('Flask 1', res['unregistered'])

    def test_skip_keeps_build_item(self):
        from poe2coach import gear_store
        from poe2coach.build import pob_code
        code = (Path(__file__).resolve().parent / 'fixtures' / 'deadeye-10div-t15.code').read_text().strip()
        xml = pob_code.decode(code)
        gear_store.put('Gloves', 'Rarity: RARE\nMy Grip\nVaal Wraps\n--------\n+10 to maximum Life\n', 'x')
        _x, put, _b = gear_store.apply(xml, skip={'Gloves'})
        self.assertEqual(put, [])


class GemCompare(unittest.TestCase):
    def test_states(self):
        from poe2coach import upgrade_plan as U
        G = types.SimpleNamespace
        summ = G(groups=[G(title='Ice Shot', gems=[G(name='Ice Shot', level=19, support=False, enabled=True),
                                                   G(name='Fork', level=1, support=True, enabled=True),
                                                   G(name='Pierce', level=1, support=True, enabled=True)]),
                         G(title='Snipe', gems=[G(name='Snipe', level=19, support=False, enabled=True)])])
        mine = {'Ice Shot': {'level': 20}, 'Fork': {'level': None, 'support': True},
                'Snipe': {'level': 12}, 'Frost Bomb': {'level': 5, 'name': '서리 폭탄'}}
        out = dict(U.gems(summ, mine))
        st = {r[0]: r[3] for rows in out.values() for r in rows}
        self.assertEqual(st['얼음 화살'], 'ok')
        self.assertEqual(st['저격'], 'low')
        self.assertEqual(st['갈래'], 'ok')                 # a support: having it is enough
        self.assertIn('missing', st.values())
        self.assertEqual(out['빌드에 없는 내 젬'][0][3], 'extra')


if __name__ == '__main__':
    unittest.main()
