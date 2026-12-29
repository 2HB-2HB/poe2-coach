"""Weapon set I / II passives and skills (user 2026-12-29 "무기 패시브 세 가지 다 고쳐")."""
import os
import sys
import tempfile
import unittest
import xml.etree.ElementTree as ET
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'app'))
sys.path.insert(0, str(ROOT / 'tests'))

from poe2coach import my_tree_store, skill_sets, upgrade_plan as U   # noqa: E402
from poe2coach.build import pob_code                                # noqa: E402

XML = b"""<PathOfBuilding2><Build className="Ranger" ascendClassName="Deadeye" level="80" mainSocketGroup="1"/>
<Tree activeSpec="1"><Spec treeVersion="0_4" nodes="1,2,3,4,5"><WeaponSet1 nodes="2"/><WeaponSet2 nodes="3,4"/></Spec></Tree>
<Skills activeSkillSet="1"><SkillSet id="1">
<Skill enabled="true" set1="true" set2="false"><Gem nameSpec="Ice Shot" gemId="Metadata/Items/Gems/SkillGemIceShot"/></Skill>
<Skill enabled="true"><Gem nameSpec="Snipe" gemId="Metadata/Items/Gems/SkillGemSnipe"/></Skill>
</SkillSet></Skills></PathOfBuilding2>"""


class Code(unittest.TestCase):
    def test_summary_reads_sets(self):
        s = pob_code.summary(XML)
        self.assertEqual(s.weapon_sets, {'1': ['2'], '2': ['3', '4']})
        self.assertEqual([g.weapon_set for g in s.groups], [1, None])

    def test_my_split_replaces_the_build_lists(self):
        x = pob_code.with_node_set(XML, ['1', '2', '3', '5'], sets={'1': {'5'}, '2': {'3', '9'}})
        s = pob_code.summary(x)
        self.assertEqual(s.weapon_sets, {'1': ['5'], '2': ['3']})          # 9 is not in my tree: left out
        self.assertEqual(s.nodes, ['1', '2', '3', '5'])                  # every node stays in 'nodes'

    def test_unsplit_keeps_the_build_lists(self):
        x = pob_code.with_node_set(XML, ['1', '2', '3'])
        self.assertEqual(pob_code.summary(x).weapon_sets, {'1': ['2'], '2': ['3', '4']})

    def test_skill_choice(self):
        x = pob_code.with_skill_sets(XML, {'g:Metadata/Items/Gems/SkillGemSnipe||1': 2, 'g:Metadata/Items/Gems/SkillGemIceShot||1': None})
        g = pob_code.summary(x).groups
        self.assertEqual([x.weapon_set for x in g], [1, 2])               # None = the build's own kept
        sk = ET.fromstring(x).find('Skills/SkillSet').findall('Skill')[1]
        self.assertEqual((sk.get('set1'), sk.get('set2')), ('false', 'true'))


class Store(unittest.TestCase):
    def test_old_trees_stay_unsplit_and_split_survives_reads(self):
        with tempfile.TemporaryDirectory() as tmp, mock.patch.dict(os.environ, {'LOCALAPPDATA': tmp}):
            my_tree_store.add_read('Ranger', {'1', '2', '3'}, visible={'1', '2', '3'})
            self.assertIsNone(my_tree_store.load_sets('Ranger'))           # saved before the split: not guessed
            my_tree_store.save_sets('Ranger', {'1': {'2', '7'}, '2': {'2', '3'}})
            self.assertEqual(my_tree_store.load_sets('Ranger'), {'1': {'2'}, '2': {'3'}})   # one set per node
            my_tree_store.add_read('Ranger', {'1', '2', '4'}, visible={'3', '4'})          # 3 refunded
            self.assertEqual(my_tree_store.load_sets('Ranger'), {'1': {'2'}, '2': set()})
            self.assertEqual(my_tree_store.load('Ranger'), {'1', '2', '4'})
            my_tree_store.save_sets('Ranger', None)
            self.assertIsNone(my_tree_store.load_sets('Ranger'))

    def test_skill_choice_store(self):
        with tempfile.TemporaryDirectory() as tmp, mock.patch.dict(os.environ, {'LOCALAPPDATA': tmp}):
            skill_sets.choose('b1', 'g:Metadata/Items/Gems/SkillGemIceShot||1', 2)
            skill_sets.choose('b1', 'g:Metadata/Items/Gems/SkillGemSnipe||1', 1)
            skill_sets.choose('b2', 'g:Metadata/Items/Gems/SkillGemIceShot||1', 1)
            skill_sets.choose('b1', 3, 1)                                   # a list number: not a skill key
            self.assertEqual(skill_sets.load('b1'), {'g:Metadata/Items/Gems/SkillGemIceShot||1': 2, 'g:Metadata/Items/Gems/SkillGemSnipe||1': 1})
            skill_sets.choose('b1', 'g:Metadata/Items/Gems/SkillGemIceShot||1', None)
            self.assertEqual(skill_sets.load('b1'), {'g:Metadata/Items/Gems/SkillGemSnipe||1': 1})
            self.assertEqual(skill_sets.load('nope'), {})


class Compare(unittest.TestCase):
    def test_per_set_only_when_mine_is_split(self):
        tsets = {'1': ['2'], '2': ['3', '4']}
        p = U.passives(None, ['1', '2', '3', '4'], {'1', '2', '3'}, tsets, None)
        self.assertIsNone(p['sets'])
        self.assertTrue(p['target_split'])
        p = U.passives(None, ['1', '2', '3', '4'], {'1', '2', '3', '5'}, tsets, {'1': {'3'}, '2': {'5'}})
        self.assertEqual(p['sets']['1'], {'target': 1, 'mine': 1, 'missing': 1, 'extra': 1})
        self.assertEqual(p['sets']['2'], {'target': 2, 'mine': 1, 'missing': 2, 'extra': 1})
        self.assertEqual(p['moved'], 2)          # 2 (I in target, shared in mine) and 3 (II vs I)


class State(unittest.TestCase):
    def test_choice_applied_to_my_build_only(self):
        with tempfile.TemporaryDirectory() as tmp, mock.patch.dict(os.environ, {'LOCALAPPDATA': tmp}):
            from poe2coach import builds_store
            from poe2coach.ui.common import AppState
            bid = builds_store.save_code(pob_code.encode(XML), 't')
            skill_sets.choose(bid, 'g:Metadata/Items/Gems/SkillGemSnipe||1', 2)
            st = AppState.__new__(AppState)
            st.settings = mock.Mock(use_my_gear=False, build_is_mine=False)
            st.listeners = []
            st.set_build(XML, pob_code.summary(XML))
            self.assertEqual(st.skill_sets, {2: 2})
            self.assertEqual(st.build.groups[1].weapon_set, 2)
            self.assertIs(st.target_xml, XML)                          # the target stays the build as loaded


class Identity(unittest.TestCase):
    """Review 9e3e310: a choice follows the skill (gem + slot), never its place in the list or another build."""
    SWAPPED = XML.replace(b'<Skill enabled="true" set1="true" set2="false"><Gem nameSpec="Ice Shot" '
                          b'gemId="Metadata/Items/Gems/SkillGemIceShot"/></Skill>\n'
                          b'<Skill enabled="true"><Gem nameSpec="Snipe" gemId="Metadata/Items/Gems/SkillGemSnipe"/></Skill>',
                          b'<Skill enabled="true"><Gem nameSpec="Snipe" gemId="Metadata/Items/Gems/SkillGemSnipe"/></Skill>\n'
                          b'<Skill enabled="true" set1="true" set2="false"><Gem nameSpec="Ice Shot" '
                          b'gemId="Metadata/Items/Gems/SkillGemIceShot"/></Skill>')

    def test_keys_follow_the_gem(self):
        self.assertNotEqual(self.SWAPPED, XML)
        self.assertEqual(pob_code.skill_keys(XML), {1: 'g:Metadata/Items/Gems/SkillGemIceShot||1', 2: 'g:Metadata/Items/Gems/SkillGemSnipe||1'})
        self.assertEqual(pob_code.skill_keys(self.SWAPPED), {1: 'g:Metadata/Items/Gems/SkillGemSnipe||1', 2: 'g:Metadata/Items/Gems/SkillGemIceShot||1'})
        x = pob_code.with_skill_sets(self.SWAPPED, {'g:Metadata/Items/Gems/SkillGemSnipe||1': 2})               # Snipe is now first: it gets II
        self.assertEqual([g.weapon_set for g in pob_code.summary(x).groups], [2, 1])
        dup = XML.replace(b'</SkillSet>', b'<Skill enabled="true"><Gem nameSpec="Snipe" '
                          b'gemId="Metadata/Items/Gems/SkillGemSnipe"/></Skill></SkillSet>')
        self.assertEqual(pob_code.skill_keys(dup)[3], 'g:Metadata/Items/Gems/SkillGemSnipe||2')

    def test_other_build_and_new_load_never_take_a_choice(self):
        with tempfile.TemporaryDirectory() as tmp, mock.patch.dict(os.environ, {'LOCALAPPDATA': tmp}):
            from poe2coach import builds_store
            from poe2coach.ui.common import AppState
            a = builds_store.save_code(pob_code.encode(XML), 'A')
            skill_sets.choose(a, 'g:Metadata/Items/Gems/SkillGemSnipe||1', 2)
            other = XML.replace(b'SkillGemSnipe', b'SkillGemRainOfArrows').replace(b'"Snipe"', b'"Rain of Arrows"')
            st = AppState.__new__(AppState)
            st.settings = mock.Mock(use_my_gear=False, build_is_mine=False)
            st.listeners = []
            st.set_build(other, pob_code.summary(other))                # A still current: no Snipe here
            self.assertEqual(st.skill_sets, {})
            st.set_build(XML, pob_code.summary(XML), build_id='')        # a build not saved yet: nothing applied
            self.assertEqual(st.skill_sets, {})
            st.set_build(self.SWAPPED, pob_code.summary(self.SWAPPED), build_id=a)   # A's other stage order
            self.assertEqual(st.skill_sets, {1: 2})
            self.assertEqual(st.build.groups[0].title, 'Snipe')


class Window(unittest.TestCase):
    def test_split_by_clicks_and_used_in_calc(self):
        from test_overlay_align import load_tree
        t = load_tree()
        if not t:
            self.skipTest('tree data missing')
        try:
            import tkinter as tk
            root = tk.Tk()
        except Exception:
            self.skipTest('no display')
        from poe2coach.ui import tree_view as TV
        goal = t.find('Heavy Buffer')[0].key
        real = t.path_to('Ranger', [], goal)[:4]
        a, b2 = real[1], real[2]

        class B:
            class_name = 'Ranger'
            nodes = sorted(real)
            weapon_nodes = []
            weapon_sets = {'2': [a]}

        class S:
            build = B()
            build_xml = XML
            engine_ok = False
            gear_put = 0

            def status(self, _t):
                pass

            def gear_is_mine(self):
                return True

        class Page:
            read_nodes = set(real)
            _saved_cls = None

            def winfo_toplevel(self):
                return root

            def _saved_label(self):
                pass
        with tempfile.TemporaryDirectory() as tmp, mock.patch.dict(os.environ, {'LOCALAPPDATA': tmp}):
            try:
                my_tree_store.save('Ranger', set(real))
                w = TV.TreeWindow(Page(), S(), t)
                root.update()
                self.assertIn('빌드의 무기 세트: I 0점 · II 1점', w.ws_var.get())   # build-only view: the build's
                w.show.set('both')
                w.recolor()
                self.assertIsNone(w.sets)
                self.assertIn('아직 안 나눔', w.ws_var.get())
                self.assertIsNone(w.calc_sets())
                w.mode.set('wset')
                w.click(a)                                     # shared -> I
                self.assertEqual(w.sets['1'], {a})
                self.assertEqual(w._oval[a][0], TV.C_WS['1'])
                w.click(a)                                     # I -> II
                w.click(b2)
                self.assertEqual(w.sets, {'1': {b2}, '2': {a}})
                self.assertEqual(my_tree_store.load_sets(w.key), {'1': {b2}, '2': {a}})
                self.assertIn('I 1점 · II 1점', w.ws_var.get())
                x = pob_code.with_node_set(XML, sorted(real), sets=w.calc_sets())
                self.assertEqual(pob_code.summary(x).weapon_sets, {'1': [b2], '2': [a]})
                w.click(a)                                     # II -> shared
                self.assertEqual(w.sets['2'], set())
                outside = next(k for k in t.nodes if k not in real)
                before = {k: set(v) for k, v in w.sets.items()}
                w.click(outside)                               # not in my tree: nothing
                self.assertEqual(w.sets, before)
                with mock.patch.object(TV.messagebox, 'askyesno', return_value=True):
                    w.sets_from_build()
                self.assertEqual(w.sets, {'1': set(), '2': {a}})
            finally:
                root.destroy()


if __name__ == '__main__':
    unittest.main()
