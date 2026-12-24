"""Review 040d16a: .build stage titles, ascendancy-gated stage switch, weapon-set note."""
import json
import os
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'app'))

from poe2coach.build import game_build as G    # noqa: E402
from poe2coach.passive import tree as T        # noqa: E402

FIX = ROOT / 'tests' / 'fixtures' / 'plan-22-30.build'


def _tree():
    for p in (ROOT / 'app' / 'poe2coach' / 'data' / 'tree-1.0.0.json', Path(os.environ.get('POE2COACH_TREE', ''))):
        if p.is_file():
            return T.load(p)
    return None


class Titles(unittest.TestCase):
    def test_stage_titles(self):
        f = G.level_range_from_name
        self.assertEqual(f('lvl 75 Cluster Swap'), (75, 100))
        self.assertEqual(f('lvl 90 Cluster traps'), (90, 100))
        self.assertEqual(f('lvl 65+ Concussive'), (65, 100))
        self.assertEqual(f('lvl 22-30 - Ice Shot'), (22, 30))
        self.assertEqual(f('lvl 31 - 51'), (31, 51))
        self.assertIsNone(f('Early - [1.0] Fubgun Ice Shot Deadeye'))


class Stages(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tree = _tree()
        if not cls.tree:
            raise unittest.SkipTest('tree data missing')

    def builds(self, extra_asc=0, weapon2=False):
        d = json.loads(FIX.read_text(encoding='utf-8-sig'))
        a = G.parse(json.dumps(d).encode(), 'a.build')
        asc = [k for k, v in self.tree.raw.items() if v.get('ascendancyId') == 'Ranger1' and not v.get('isAscendancyStart')
               and self.tree.nodes.get(k) and self.tree.nodes[k].ident
               and self.tree.nodes[k].ident not in {p if isinstance(p, str) else p.get('id') for p in d['passives']}]
        d2 = dict(d, name='lvl 75 Cluster Swap',
                  passives=list(d['passives']) + [{'id': self.tree.nodes[k].ident} for k in asc[:extra_asc]])
        if weapon2:
            d2['inventory_slots'] = list(d['inventory_slots']) + [dict(d['inventory_slots'][0], inventory_id='Weapon2')]
        return a, G.parse(json.dumps(d2).encode(), 'b.build')

    def test_new_ascendancy_nodes_hold_the_switch(self):
        a, b = self.builds(extra_asc=2)
        self.assertEqual(b.level_range, (75, 100))
        self.assertEqual(len(G.stage_needs(a, b, self.tree)), 2)

    def test_same_ascendancy_switches(self):
        a, b = self.builds(extra_asc=0)
        self.assertEqual(G.stage_needs(a, b, self.tree), [])

    def test_weapon_set_note(self):
        a, b = self.builds(weapon2=True)
        self.assertNotIn(G.WEAPON_SET_NOTE, G.to_pob_xml(a, self.tree)[1])
        self.assertIn(G.WEAPON_SET_NOTE, G.to_pob_xml(b, self.tree)[1])


class PageStages(unittest.TestCase):
    """Review 1b3ed54: a new import and a reopened save never jump past ascendancy nodes nobody confirmed."""
    @classmethod
    def setUpClass(cls):
        cls.tree = _tree()
        if not cls.tree:
            raise unittest.SkipTest('tree data missing')
        from poe2coach.ui import page_build
        cls.Page = page_build.BuildPage

    def files(self, three=False):
        d = json.loads(FIX.read_text(encoding='utf-8-sig'))
        asc = [k for k, v in self.tree.raw.items() if v.get('ascendancyId') == 'Ranger1'
               and self.tree.nodes.get(k) and self.tree.nodes[k].ident
               and self.tree.nodes[k].ident not in {p if isinstance(p, str) else p.get('id') for p in d['passives']}]
        a = dict(d, name='lvl 65+ Concussive')
        b = dict(d, name='lvl 75 Cluster Swap', passives=list(d['passives']) + [{'id': self.tree.nodes[asc[0]].ident}])
        out = [('a.build', json.dumps(a).encode()), ('b.build', json.dumps(b).encode())]
        if three:                                    # 90 takes the same ascendancy as 75 (review 91a1895)
            c = dict(b, name='lvl 90 Cluster traps')
            out.append(('c.build', json.dumps(c).encode()))
        return out

    def page(self, level, tree_ok=True):
        P = self.Page

        class Box:
            def __init__(self):
                self.i, self.vals = -1, []

            def current(self, i=None):
                if i is None:
                    return self.i
                self.i = i

            def __setitem__(self, k, v):
                self.vals = v

        class Var:
            def set(self, v):
                pass

        tree = self.tree

        def get_tree():
            if not tree_ok:
                raise RuntimeError('no tree')
            return tree

        notes = []
        state = type('S', (), {})()
        state.settings = type('St', (), {'char_level': level})()
        state.get_tree = get_tree
        state.status = notes.append
        pg = type('Pg', (), {})()
        pg.state, pg.stage, pg.code, pg.notes = state, Box(), Var(), notes
        pg.pick_stage = lambda: None
        pg.fill_saved = lambda: None
        for name in ('apply_game_builds', 'stage_ranges', '_stage_needs', '_held_text', '_stage_held',
                     '_level_stage_for_new'):
            setattr(pg, name, getattr(P, name).__get__(pg))
        return pg

    def test_new_import_holds_before_new_ascendancy(self):
        pg = self.page(90)
        pg.apply_game_builds(self.files(), save=False, stage=None)
        self.assertEqual(pg.stage.current(), 0)                 # stays on 65+ Concussive
        self.assertTrue(any('전직 노드' in n for n in pg.notes))

    def test_reopen_keeps_the_saved_stage(self):
        for saved in (0, 1):                                    # hand-picked either way: restored as is
            pg = self.page(90)
            pg.apply_game_builds(self.files(), save=False, stage=saved)
            self.assertEqual(pg.stage.current(), saved)

    def test_new_import_counts_from_the_first_stage(self):
        for level in (75, 90):
            pg = self.page(level)
            pg.apply_game_builds(self.files(three=True), save=False, stage=None)
            self.assertEqual(pg.stage.current(), 0, level)
            self.assertTrue(any('전직 노드' in n for n in pg.notes), level)

    def test_no_new_ascendancy_goes_to_the_level_stage(self):
        d = json.loads(FIX.read_text(encoding='utf-8-sig'))
        files = [(f'{n}.build', json.dumps(dict(d, name=f'lvl {n}+ x')).encode()) for n in (65, 75, 90)]
        pg = self.page(90)
        pg.apply_game_builds(files, save=False, stage=None)
        self.assertEqual(pg.stage.current(), 2)
        self.assertFalse(pg.notes)

    def test_reopen_three_stage_keeps_pick(self):
        for saved in (1, 2):
            pg = self.page(65)
            pg.apply_game_builds(self.files(three=True), save=False, stage=saved)
            self.assertEqual(pg.stage.current(), saved)

    def test_same_title_restores_the_picked_file(self):
        """Review 6253168: two stages share name/level/author but differ inside; the second one comes back."""
        d = json.loads(FIX.read_text(encoding='utf-8-sig'))
        a = dict(d, name='lvl 75 Same')
        b = dict(d, name='lvl 75 Same', passives=list(d['passives'])[:-1])
        c = dict(d, name='lvl 90 Later')
        two = [('Same.build', json.dumps(a).encode()), ('Same (2).build', json.dumps(b).encode())]
        pg = self.page(75)
        pg.apply_game_builds(two, save=False, stage=None)
        titles = [t for _i, t in pg.stage_rows]
        self.assertEqual(len(set(titles)), 2)                    # told apart on screen
        k = next(i for i, g in enumerate(pg.game_builds) if len(g.passives) == len(b['passives']))
        key = pg.game_builds[k].stage_key
        for files in (list(reversed(two)), two + [('Later.build', json.dumps(c).encode())]):
            pg = self.page(75)
            pg.apply_game_builds(files, save=False, stage=0, stage_title='lvl 75 Same', stage_key=key)
            got = pg.game_builds[pg.stage.current()]
            self.assertEqual(len(got.passives), len(b['passives']))

    def test_failed_import_keeps_mine_flag(self):
        """Review 26c1c71: a failed new import (bad files or tree error) never changes the 'my character' tick."""
        flags = []
        pg = self.page(70, tree_ok=False)
        pg._mine_flag = lambda v: flags.append(v)
        from poe2coach.ui import page_build
        orig = page_build.messagebox.showwarning
        page_build.messagebox.showwarning = lambda *a, **k: None
        try:
            self.assertFalse(pg.apply_game_builds(self.files(), save=True, mine=True))
            self.assertFalse(pg.apply_game_builds([('x.build', b'nope')], save=True, mine=True))
        finally:
            page_build.messagebox.showwarning = orig
        self.assertEqual(flags, [])

    def test_failed_check_is_not_a_pass(self):
        pg = self.page(90)
        pg.apply_game_builds(self.files(), save=False, stage=None)
        pg.state.get_tree = lambda: (_ for _ in ()).throw(RuntimeError('x'))
        self.assertIn('확인하지 못해서', pg._stage_held(1))


class OfficialFormat(unittest.TestCase):
    """Review c597b02: the Build Planner format allows id strings or objects for skills / supports, and
    level_interval on passives and supports."""
    @classmethod
    def setUpClass(cls):
        cls.tree = _tree()

    def gb(self, skills, passives=None):
        d = json.loads(FIX.read_text(encoding='utf-8-sig'))
        d['skills'] = skills
        if passives is not None:
            d['passives'] = passives
        return G.parse(json.dumps(d).encode(), 'x.build')

    def test_strings_and_objects_same(self):
        eq, ff = 'Metadata/Items/Gems/SkillGemEarthquake', 'Metadata/Items/Gems/SupportGemFastForward'
        a = self.gb([{'id': eq, 'support_skills': [ff]}])
        b = self.gb([{'id': eq, 'support_skills': [{'id': ff}]}])
        c = self.gb([eq])
        self.assertEqual(a.skills[0]['supports'], [ff])
        self.assertEqual(a.skills[0]['supports'], b.skills[0]['supports'])
        self.assertEqual(c.skills[0]['id'], eq)
        if self.tree:
            xa, xb = G.to_pob_xml(a, self.tree, level=40)[0], G.to_pob_xml(b, self.tree, level=40)[0]
            self.assertEqual(xa, xb)
            self.assertIn(b'Earthquake', G.to_pob_xml(c, self.tree, level=40)[0])

    def test_bad_entries_reported(self):
        g = self.gb([123, {'id': 'Metadata/Items/Gems/SkillGemEarthquake', 'support_skills': [5]}])
        self.assertTrue(any('읽지 못한 항목 2개' in n for n in g.notes))

    def test_single_number_interval_warned(self):
        eq, ff = 'Metadata/Items/Gems/SkillGemEarthquake', 'Metadata/Items/Gems/SupportGemFastForward'
        g = self.gb([{'id': eq, 'level_interval': 30, 'support_skills': [{'id': ff, 'level_interval': [30, 60]}]}])
        self.assertTrue(any('레벨 구간 1개' in n for n in g.notes))
        self.assertEqual(g.skills[0]['level_interval'], (1, 100))
        ok = self.gb([{'id': eq, 'level_interval': [10, 20]}])
        self.assertFalse(any('레벨 구간' in n for n in ok.notes))

    def test_level_windows(self):
        if not self.tree:
            self.skipTest('tree data missing')
        d = json.loads(FIX.read_text(encoding='utf-8-sig'))
        pid = d['passives'][-1] if isinstance(d['passives'][-1], str) else d['passives'][-1]['id']
        passives = [p for p in d['passives'] if (p if isinstance(p, str) else p['id']) != pid]
        passives.append({'id': pid, 'level_interval': [30, 60]})
        eq, ff = 'Metadata/Items/Gems/SkillGemEarthquake', 'Metadata/Items/Gems/SupportGemFastForward'
        g = self.gb([{'id': eq, 'support_skills': [{'id': ff, 'level_interval': [30, 60]}]}], passives)
        key = self.tree.ident_to_key[pid]
        for level, inside in ((29, False), (30, True), (60, True), (61, False)):
            xml = G.to_pob_xml(g, self.tree, level=level)[0].decode()
            nodes = G.ET.fromstring(xml).find('Tree/Spec').get('nodes').split(',')
            self.assertEqual(key in nodes, inside, level)
            names = [x.get('nameSpec') for x in G.ET.fromstring(xml).iter('Gem')]
            self.assertEqual(len(names), 2 if inside else 1, (level, names))        # support only inside 30-60


if __name__ == '__main__':
    unittest.main()
