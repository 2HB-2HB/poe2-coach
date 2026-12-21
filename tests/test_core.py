"""Core tests (no network, no game). Run: python -m unittest discover -s tests (from the project folder)."""
import json
import os
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'app'))
os.environ.setdefault('LOCALAPPDATA', tempfile.mkdtemp(prefix='poe2coach-test-'))
FIX = ROOT / 'tests' / 'fixtures'

from poe2coach import evaluate, textutil                               # noqa: E402
from poe2coach.build import pob_code, planner                          # noqa: E402
from poe2coach.craft import coach, moddb                               # noqa: E402
from poe2coach.items import reader, korean                             # noqa: E402
from poe2coach.market import prices                                    # noqa: E402
from poe2coach.passive import overlay_math, atlas, tree as T           # noqa: E402
from poe2coach.win import winapi                                       # noqa: E402

QUIVER = (FIX / 'poe2-quiver-ko-1-0-detailed.txt').read_text(encoding='utf-8')
ENGLISH_RING = """Item Class: Rings
Rarity: Rare
Doom Loop
Ruby Ring
--------
Item Level: 75
--------
+25% to Fire Resistance (implicit)
--------
+62 to maximum Life
+31% to Cold Resistance
+18% to Lightning Resistance
"""


class Items(unittest.TestCase):
    def test_korean_quiver(self):
        it = reader.read(QUIVER)
        self.assertEqual(it.base, 'Broadhead Quiver')
        self.assertEqual(it.rarity, 'Rare')
        self.assertEqual(it.item_level, 29)
        self.assertEqual(it.unknown_lines, [])
        sides = [m.affix for m in it.mods if m.kind == 'explicit']
        self.assertEqual(sides.count('prefix'), 3)
        self.assertEqual(sides.count('suffix'), 3)

    def test_english_ring(self):
        it = reader.read(ENGLISH_RING)
        self.assertEqual((it.base, it.rarity, it.item_level), ('Ruby Ring', 'Rare', 75))
        self.assertEqual(len([m for m in it.mods if m.kind == 'implicit']), 1)

    def test_unknown_line_is_marked(self):
        tr = korean.translate(QUIVER.replace('민첩 +6', '이런 옵션은 없음 +6'))
        self.assertTrue(tr.unknown_lines)

    def test_ko_line(self):
        self.assertEqual(moddb.ko_line('Gain 18 Life per Enemy Killed'), '처치한 적 하나당 생명력 18 획득')
        self.assertEqual(textutil.template('+(5-8) to Strength'), '# to Strength')

    def test_evaluate(self):
        ev = evaluate.read(QUIVER)
        self.assertEqual(ev.slots, ['Weapon 2'])
        self.assertIn('희귀', ev.verdict)
        self.assertEqual(evaluate.read(ENGLISH_RING).slots, ['Ring 1', 'Ring 2'])


class Build(unittest.TestCase):
    def setUp(self):
        self.xml = (FIX / 'ranger62.xml').read_bytes()

    def test_roundtrip(self):
        code = pob_code.encode(self.xml)
        self.assertEqual(pob_code.decode(code), self.xml)
        with self.assertRaises(ValueError):
            pob_code.decode('https://pobb.in/abc')

    def test_stages(self):
        root = pob_code.ET.fromstring(self.xml)
        st = pob_code.stages(self.xml)
        self.assertTrue(st['specs'])
        x2 = pob_code.with_stage(self.xml, 1, None, None)
        self.assertEqual(pob_code.ET.fromstring(x2).find('Tree').get('activeSpec'), '1')

    def test_summary_and_edits(self):
        s = pob_code.summary(self.xml)
        self.assertEqual((s.class_name, s.level), ('Ranger', 62))
        self.assertIn('Weapon 2', s.items)
        self.assertEqual(pob_code.summary(pob_code.with_level(self.xml, 70)).level, 70)
        gem = next(g for g in moddb.datastore.pob_items()['gems'] if g['name'] == 'Pierce I')
        x2 = pob_code.with_gem(self.xml, s.main_group, None, gem, 1)
        g2 = pob_code.summary(x2).groups[s.main_group - 1]
        self.assertEqual(g2.gems[-1].name, 'Pierce I')


class Craft(unittest.TestCase):
    def setUp(self):
        self.item = reader.read(QUIVER)
        self.rows = {r['group']: r for r in coach.possible_targets(self.item.base, self.item.item_level)}

    def target(self, group):
        r = self.rows[group]
        return coach.Target(group, r['side'], None, r['text'])

    def test_complete(self):
        plan = coach.plan(coach.analyze(self.item, [self.target('GlobalIncreaseProjectileSkillGemLevel')]))
        self.assertEqual(plan.verdict, '완성')

    def test_full_item_suggests_reroll_or_clear(self):
        plan = coach.plan(coach.analyze(self.item, [self.target('IncreasedAttackSpeed')]))
        self.assertEqual(plan.verdict, '진행')
        self.assertTrue(plan.options)
        self.assertTrue(any(k in plan.best.key for k in ('chaos', 'annul', 'essence', 'bone')))
        self.assertIn('지금 할 일', plan.headline)

    def test_no_target(self):
        self.assertEqual(coach.plan(coach.analyze(self.item, [])).verdict, '목표 고르기')

    def test_magic_to_rare_mentions_essence_or_regal(self):
        magic = reader.read("""Item Class: Rings
Rarity: Magic
Ruby Ring of the Whale
--------
Item Level: 80
--------
+25% to Fire Resistance (implicit)
--------
+70 to maximum Life
""".replace('Ruby Ring of the Whale', 'Ruby Ring'))
        rows = {r['group']: r for r in coach.possible_targets('Ruby Ring', 80)}
        life = next(g for g in rows if 'Life' in g and rows[g]['side'] == 'prefix' and 'Increased' in g or g == 'IncreasedLife')
        cold = next(g for g in rows if g == 'ColdResistance')
        st = coach.analyze(magic, [coach.Target(life, 'prefix'), coach.Target(cold, 'suffix')])
        plan = coach.plan(st)
        keys = ' '.join(o.key for o in plan.options)
        self.assertIn('regal', keys)
        self.assertTrue(any(o.uses for o in plan.options))

    def test_odds_text(self):
        """Every option text (main card, '다른 방법', headline) shows a % only when its odds are verified."""
        plan = coach.plan(coach.analyze(self.item, [self.target('IncreasedAttackSpeed')]))
        self.assertTrue(plan.options)
        for o in plan.options:
            if coach.verified_odds(o):
                self.assertIn('%', o.odds_text)
            else:
                self.assertNotIn('%', o.odds_text, o.odds_text)
        if not coach.verified_odds(plan.best):
            self.assertNotEqual(plan.verdict, '구매 검토')          # no buy advice from an unverified number
            self.assertNotIn('%', plan.headline.split(', 이미 있는')[0])


class Passive(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        p = ROOT / 'app' / 'poe2coach' / 'data' / 'tree-1.0.0.json'
        cls.tree = T.load(p) if p.is_file() else None

    def test_path_and_planner(self):
        if not self.tree:
            self.skipTest('tree data missing')
        t = self.tree
        goal = t.find('Heavy Buffer')[0]
        path = t.path_to('Ranger', [], goal.key)
        self.assertTrue(path and path[-1] == goal.key)
        b = planner.make('테스트', t, [], path[:5])
        self.assertEqual(len(b['passives']), 5)
        anchors = t.anchors_near(path)
        self.assertEqual(len(anchors), 3)

    def test_fit(self):
        world = [(0, 0), (1000, 0), (0, 1000)]
        screen = [(100 + 0.3 * x, 50 + 0.3 * y) for x, y in world]
        f = overlay_math.fit(world, screen)
        self.assertAlmostEqual(f.scale, 0.3, places=6)
        with self.assertRaises(ValueError):
            overlay_math.fit(world, [(100, 50), (400, 50), (900, 900)])

    def test_atlas_record_roundtrip(self):
        plan = atlas.record('테스트', ['A', 'B'], (100, 100), (600, 100), [(200, 200), (300, 100)])
        self.assertEqual(plan.points[0], [200.0, 200.0])
        atlas.save(plan)
        self.assertTrue(any(p.name == '테스트' for p in atlas.load_all()))
        from poe2coach.win import overlay as ov
        sc = ov.atlas_scene(plan)
        f = overlay_math.fit([p for _, p in sc.anchors], [(50, 50), (300, 50)])
        self.assertAlmostEqual(f.to_screen(plan.points[0])[0], 100.0)


class Guides(unittest.TestCase):
    def test_guide_file_by_level(self):
        import os, tempfile
        from unittest import mock
        from poe2coach import guides
        with tempfile.TemporaryDirectory() as tmp, mock.patch.dict(os.environ, {'LOCALAPPDATA': tmp}):
            src = os.path.join(tmp, 'sample guide.json')
            with open(src, 'w', encoding='utf-8') as f:
                json.dump({'id': 'sample', 'title': '샘플', 'url': 'https://example.com/guide',
                           'tips': [{'min': 28, 'max': 33, 'when': '31레벨', 'text': '젬 바꾸기'},
                                    {'min': 1, 'max': 100, 'text': '민첩 우선'}]}, f, ensure_ascii=False)
            dest = guides.import_file(src)
            self.assertTrue(dest.is_file())
            g = next(x for x in guides.load_all() if x.id == 'sample')
            now, soon, always = g.for_level(31)
            self.assertTrue(any('31' in (t.when or '') for t in now))
            self.assertTrue(always)
            self.assertTrue(g.url.startswith('https://'))
            bad = os.path.join(tmp, 'bad.json')
            with open(bad, 'w', encoding='utf-8') as f:
                f.write('{"tips": []}')
            with self.assertRaises(ValueError):
                guides.import_file(bad)

    def test_parse_text(self):
        from poe2coach import guides
        tips = guides.parse_text('1-12: 번개 화살\n- 피뢰침도\n31+: 얼음 화살\n항상: 민첩 우선')
        self.assertEqual([(t.min, t.max) for t in tips], [(1, 12), (1, 12), (31, 100), (1, 100)])

    def test_pob_notes(self):
        from poe2coach import guides
        xml = b'<PathOfBuilding2><Notes>^xE8C547Title\n^7line</Notes></PathOfBuilding2>'
        self.assertEqual(guides.pob_notes(xml), 'Title\nline')


class GameBuildFiles(unittest.TestCase):
    def test_build_file_to_pob(self):
        from poe2coach.build import game_build
        p = ROOT / 'app' / 'poe2coach' / 'data' / 'tree-1.0.0.json'
        if not p.is_file():
            self.skipTest('tree data missing')
        gb = game_build.load(FIX / 'plan-22-30.build')
        self.assertEqual(gb.level_range, (22, 30))
        xml, notes = game_build.to_pob_xml(gb, T.load(p))
        s = pob_code.summary(xml)
        self.assertEqual((s.class_name, s.ascendancy, s.level), ('Ranger', 'Deadeye', 30))
        self.assertGreater(len(s.nodes), 30)
        self.assertEqual(s.groups[0].title, 'Ice Shot')
        self.assertIn('Weapon 1', s.items)
        g = game_build.guide_from([gb])
        self.assertTrue(g.for_level(25)[0])

    def test_level_range_from_name(self):
        from poe2coach.build.game_build import level_range_from_name as f
        self.assertEqual(f('1-14/act 1 - x'), (1, 14))
        self.assertEqual(f('lvl 60+ - x'), (60, 100))
        self.assertIsNone(f('Early - [1.0] x'))


class Market(unittest.TestCase):
    def test_trade_url(self):
        it = reader.read(QUIVER)
        url = prices.trade_url(it, 'Standard')
        self.assertTrue(url.startswith(prices.TRADE))
        self.assertIn('stat_', url)

    def test_quotes(self):
        q = prices.parse_quotes('10 ex\n20 엑잘\n1 div\nabc', div_in_ex=100)
        self.assertEqual((q.count, q.median_ex, q.skipped), (3, 20, 1))


class Windows(unittest.TestCase):
    def test_hotkey_parse(self):
        mods, vk = winapi.parse_combo('Ctrl+Alt+I')
        self.assertEqual(vk, ord('I'))
        self.assertTrue(mods & winapi.MOD_CONTROL and mods & winapi.MOD_ALT)
        with self.assertRaises(ValueError):
            winapi.parse_combo('I')
        mods, vk = winapi.parse_combo('F6')              # bare F-keys are allowed (taken only while the game is in front)
        self.assertEqual((mods, vk), (winapi.MOD_NOREPEAT, 0x75))
        self.assertTrue(winapi.game_only('F6'))
        self.assertTrue(winapi.game_only('Ctrl+F6'))         # any F-key combo: only while the game is in front
        self.assertFalse(winapi.game_only('Ctrl+Alt+I'))
        hk = winapi.Hotkeys({'smart': 'F6', 'item': ''})
        self.assertEqual(hk.combos, {'smart': 'F6'})     # empty = not used, never registered

    def test_one_screenshot_to_bmp(self):
        W, H = 7, 5
        data = bytes(v for y in range(H) for x in range(W) for v in (x * 10, y * 20, 200, 255))
        b = winapi.bmp_bytes((W, H, data), (1, 1, 6, 4))
        self.assertEqual(b[:2], b'BM')
        import struct
        w, h = struct.unpack('<ii', b[18:26])
        self.assertEqual((w, h), (5, 3))
        row = 5 * 3 + 1                                  # padded to 4 bytes
        self.assertEqual(len(b), 54 + row * 3)
        self.assertEqual(b[54 + row * 2:54 + row * 2 + 3], bytes((10, 20, 200)))   # top-left (bottom-up rows)

    def test_hotkey_migration_keeps_my_keys(self):
        from poe2coach.ui.common import migrate_hotkeys, OLD_DEFAULT_HOTKEYS, DEFAULT_HOTKEYS
        new = migrate_hotkeys(dict(OLD_DEFAULT_HOTKEYS))
        self.assertEqual(new, DEFAULT_HOTKEYS)            # untouched old defaults -> F6/F7/F8
        mine = dict(OLD_DEFAULT_HOTKEYS, craft='Ctrl+Q')
        self.assertEqual(migrate_hotkeys(mine)['craft'], 'Ctrl+Q')
        clash = dict(OLD_DEFAULT_HOTKEYS, item='F7')      # my own F7 wins over the new default
        got = migrate_hotkeys(clash)
        self.assertEqual(got['item'], 'F7')
        self.assertEqual(got['copied'], '')
        later = dict(DEFAULT_HOTKEYS, smart='F9', toggle='')
        self.assertEqual(migrate_hotkeys(later)['smart'], 'F9')
        self.assertEqual(migrate_hotkeys(later)['toggle'], '')

    def test_no_screen_reading_on_a_timer(self):
        """GGG policy: one screen/clipboard read per manual key press. The overlay has no follow loop left and
        nothing but the key handlers (and the Enter/A keys of the manual align screen) takes a screenshot."""
        import re
        src = ROOT / 'app' / 'poe2coach'
        ov = (src / 'win' / 'overlay.py').read_text(encoding='utf-8')
        for name in ('_tick', '_collect', '_start_follow'):
            self.assertNotIn(f'def {name}', ov)
        callers = []
        for f in src.rglob('*.py'):
            text = f.read_text(encoding='utf-8')
            for m in re.finditer(r'(capture_screen|winapi\.grab|read_clipboard)\(', text):
                callers.append(f'{f.name}:{text[:m.start()].count(chr(10)) + 1}')
        allowed = {'winapi.py', 'app.py', 'page_passive.py', 'page_item.py', 'page_craft.py'}
        self.assertTrue(all(c.split(':')[0] in allowed for c in callers), callers)
        # every screenshot goes through winapi.grab (checks the game is in front), and only app.py's key handlers
        # call it. capture_screen itself is used inside winapi.py only (1.0.14: the old align screen's
        # double-click / Enter / A no longer capture; they wait for F6).
        shots = [c for c in callers if c.split(':')[0] != 'winapi.py' and 'read_clipboard' not in c]
        for f in src.rglob('*.py'):
            if f.name == 'winapi.py':
                continue
            self.assertNotIn('capture_screen(', f.read_text(encoding='utf-8'), f.name)
        self.assertIn('def use_shot', ov)
        app = (src / 'ui' / 'app.py').read_text(encoding='utf-8')
        grabs = [c for c in shots if c.startswith('app.py')]
        self.assertTrue(grabs)
        for m in re.finditer(r'winapi\.grab\(', app):
            owner = app[:m.start()].rsplit('\n    def ', 1)[1].split('(')[0]
            self.assertIn(owner, ('_smart_capture', 'read_level'), owner)
        app = (src / 'ui' / 'app.py').read_text(encoding='utf-8')
        init = app[app.index('def __init__'):app.index('def apply_hotkeys')]
        self.assertNotIn('read_clipboard', init)          # nothing read at start-up

    def test_settings_combo_normalize(self):
        from poe2coach.ui.page_settings import normalize_combo
        self.assertEqual(normalize_combo(' ctrl + alt + k '), 'Ctrl+Alt+K')
        self.assertEqual(normalize_combo('shift+f5'), 'Shift+F5')
        self.assertEqual(normalize_combo('K'), '')


if __name__ == '__main__':
    unittest.main()


class BuildFind(unittest.TestCase):
    """Build search = open poe.ninja + one-press import of a copied PoB code / pobb.in link (user 2026-12-20)."""

    def test_links(self):
        from poe2coach.build import pob_code as p
        self.assertEqual(p.pobb_id('https://pobb.in/w4Olvz-UyIdu'), 'w4Olvz-UyIdu')
        self.assertEqual(p.pobb_id(' https://pobb.in/abcd1234/raw '), 'abcd1234')
        self.assertIsNone(p.pobb_id('https://evil.example/pobb.in/abcd'))
        self.assertIsNone(p.pobb_id('eNrtXQ'))
        self.assertEqual(p.ninja_builds_url('Conquerors of Wraeclast', 'Deadeye'),
                         'https://poe.ninja/poe2/builds/conquerorsofwraeclast?class=Deadeye')
        self.assertEqual(p.ninja_builds_url('', 'None'), 'https://poe.ninja/poe2/builds/standard')
