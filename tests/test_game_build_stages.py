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


if __name__ == '__main__':
    unittest.main()
