"""Saved builds, character level -> stage, level OCR text, my gear, tree read helpers."""
import os
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'app'))

from poe2coach import builds_store, gear_store            # noqa: E402
from poe2coach.build import pob_code                       # noqa: E402

XML = b'''<PathOfBuilding2><Build level="20" className="Ranger" ascendClassName=""/>
<Tree activeSpec="1"><Spec title="A" nodes="1,2,3"/></Tree>
<Items activeItemSet="1"><Item id="1">Rarity: NORMAL
Old Helm</Item><ItemSet id="1"><Slot name="Helmet" itemId="1"/></ItemSet></Items></PathOfBuilding2>'''


class Store(unittest.TestCase):
    def test_save_switch_delete_survives(self):
        with tempfile.TemporaryDirectory() as tmp, mock.patch.dict(os.environ, {'LOCALAPPDATA': tmp}):
            a = builds_store.save_code('CODE-A', '레인저 20')
            b = builds_store.save_files([('C:/x/1-14 leveling.build', '{"passives": []}')], '가이드')
            self.assertEqual(builds_store.current()['id'], b)
            builds_store.set_current(a, stage=3)
            self.assertEqual(builds_store.current()['stage'], 3)
            self.assertEqual(builds_store.load(a)['code'], 'CODE-A')
            self.assertEqual(builds_store.load(b)['files'][0]['name'], '1-14 leveling.build')
            again = builds_store.save_code('CODE-A', 'other name')       # same build -> same entry, keeps stage
            self.assertEqual(again, a)
            self.assertEqual(builds_store.current()['stage'], 3)
            builds_store.rename(a, '내 빌드')
            self.assertEqual(builds_store.current()['name'], '내 빌드')
            builds_store.delete(a)
            self.assertEqual([i['id'] for i in builds_store.items()], [b])
            self.assertIsNone(builds_store.load('../../etc'))

    def test_stage_for_level(self):
        r = [builds_store.range_from_title(t) for t in ('Levels 1 to 14', '레벨 15-27', '28-45 · 중반', '레벨 60+', 'Endgame')]
        self.assertEqual(r[:4], [(1, 14), (15, 27), (28, 45), (60, 100)])
        self.assertIsNone(r[4])
        self.assertEqual(builds_store.stage_for_level(r, 20), 1)
        self.assertEqual(builds_store.stage_for_level(r, 50), 2)        # gap -> last one started
        self.assertEqual(builds_store.stage_for_level(r, 77), 3)
        self.assertIsNone(builds_store.stage_for_level(r, 0))

    def test_level_from_ocr_text(self):
        words = ['레인저', 'Ranger']
        self.assertEqual(builds_store.level_from_text('하현\n레벨 23 레인저\n경험치 41%', words), 23)
        self.assertEqual(builds_store.level_from_text('요구 레벨 45\n레벨 31 레인저', words), 31)
        self.assertEqual(builds_store.level_from_text('Level 52 Ranger', words), 52)
        self.assertIsNone(builds_store.level_from_text('아이템 레벨 80\n요구 레벨 70', words))
        self.assertIsNone(builds_store.level_from_text('', words))


class Gear(unittest.TestCase):
    def test_slots_and_store(self):
        self.assertEqual(gear_store.pick_slot(['Ring 1', 'Ring 2'], {'Ring 1'}), 'Ring 2')
        self.assertEqual(gear_store.pick_slot(['Ring 1', 'Ring 2'], {'Ring 1', 'Ring 2'}), 'Ring 1')
        with tempfile.TemporaryDirectory() as tmp, mock.patch.dict(os.environ, {'LOCALAPPDATA': tmp}):
            gear_store.put('Helmet', 'text', '투구')
            self.assertIn('Helmet', gear_store.load())
            gear_store.clear()
            self.assertEqual(gear_store.load(), {})

    def test_my_gear_is_put_into_every_build(self):
        with tempfile.TemporaryDirectory() as tmp, mock.patch.dict(os.environ, {'LOCALAPPDATA': tmp}):
            gear_store.put('Helmet', 'Item Class: Helmets\nRarity: Rare\nDoom Crown\nIron Cap\n--------\n+20 to maximum Life', '투구')
            xml, put, bad = gear_store.apply(XML)
            self.assertEqual(put, ['Helmet'])
            self.assertIn(b'Doom Crown', xml)

    def test_items_and_nodes_into_build(self):
        xml = pob_code.with_items(XML, {'Helmet': 'Rarity: RARE\nNew Helm\nIron Cap', 'Ring 1': 'Rarity: MAGIC\nRing'})
        self.assertIn(b'New Helm', xml)
        self.assertIn(b'name="Ring 1"', xml)
        self.assertIn(b'itemId="2"', xml)
        xml = pob_code.with_node_set(xml, ['7', '8'])
        self.assertIn(b'nodes="7,8"', xml)


if __name__ == '__main__':
    unittest.main()


class LootLog(unittest.TestCase):
    def test_profit_per_hour(self):
        with tempfile.TemporaryDirectory() as tmp, mock.patch.dict(os.environ, {'LOCALAPPDATA': tmp}):
            self._run()

    def _run(self):
        from poe2coach import loot_store
        p = loot_store._file()
        if p.exists():
            p.unlink()
        t0 = 1_000_000.0
        loot_store.start_map(14, cost=2, now=t0)
        loot_store.add_loot('Divine Orb', 'Currency', 30, 'ninja', 'poe.ninja', now=t0 + 60)
        loot_store.add_loot('Rare boots', 'Rare', None, now=t0 + 120)
        loot_store.end_map(back=1, now=t0 + 600)
        sm = loot_store.summary()
        self.assertEqual(sm['maps'], 1)
        self.assertAlmostEqual(sm['profit'], 28)
        self.assertAlmostEqual(sm['per_hour'], 28 / 10 * 60)
        self.assertEqual(sm['unpriced'], 1)
        loot_store.add_loot('after', 'Currency', 5, now=t0 + 700)       # no map running: not counted
        self.assertAlmostEqual(loot_store.summary()['profit'], 28)


class LootLeagues(unittest.TestCase):
    """Review 19:20: maps of different leagues or units are not summed together; old records stay apart."""

    def test_league_and_unit_kept_apart(self):
        with tempfile.TemporaryDirectory() as tmp, mock.patch.dict(os.environ, {'LOCALAPPDATA': tmp}):
            from poe2coach import loot_store
            t0 = 2_000_000.0
            loot_store.start_map(15, cost=0, now=t0)                                        # old record, no league
            loot_store.add_loot('x', 'Currency', 9, 'divine', now=t0 + 10)
            loot_store.end_map(now=t0 + 300)
            loot_store.start_map(15, cost=1, now=t0 + 400, league='A', unit='divine')
            loot_store.add_loot('Divine Orb', 'Currency', 3, 'divine', league='A', now=t0 + 410)
            loot_store.add_loot('late answer', 'Currency', 50, 'divine', league='B', now=t0 + 420)   # asked in B
            loot_store.add_loot('trade', 'Rare', 40, 'exalted', league='A', now=t0 + 430)            # other unit
            loot_store.end_map(now=t0 + 1000)
            loot_store.start_map(15, cost=0, now=t0 + 1100, league='B', unit='divine')
            loot_store.add_loot('b', 'Currency', 7, 'divine', league='B', now=t0 + 1110)
            loot_store.end_map(now=t0 + 1400)
            a = loot_store.summary(league='A')
            self.assertEqual(a['maps'], 1)
            self.assertAlmostEqual(a['profit'], 2)                 # 3 - cost 1; B answer and exalted value left out
            self.assertEqual(a['mismatched'], 2)
            self.assertEqual(a['other_maps'], 2)                   # the old map and the B map
            self.assertAlmostEqual(loot_store.summary(league='B')['profit'], 7)
