"""1.0.1 patch: Korean lines (our translation), latest-first header, triggered skills, atlas change notes."""
import json
import sys
import types
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'app'))

from poe2coach import patchnotes as P    # noqa: E402

DATA = ROOT / 'app' / 'poe2coach' / 'data'


class Korean(unittest.TestCase):
    def test_lines_and_sections(self):
        n = P.Note('1.0.1', 't', 'Bug Fixes', 'Fixed 7 client crashes.')
        self.assertEqual(n.text_ko, '클라이언트 충돌 7가지 수정.')
        self.assertEqual(n.section_ko, '버그 수정')
        asc = P.Note('1.0.1', 't', 'Ascendancy Changes · Knight', 'x')
        self.assertEqual(asc.section_ko, '전직 변경 · Knight')        # no official Korean name: English kept
        self.assertTrue(P.has_korean('1.0.1'))
        self.assertFalse(P.has_korean('1.0.0'))
        self.assertIsNone(P.Note('1.0.0', 't', 'Bug Fixes', 'Fixed 7 client crashes.').text_ko)

    def test_no_made_up_ascendancy_names(self):
        lines = json.loads((DATA / 'patch_ko' / '1.0.1.json').read_text(encoding='utf-8'))['lines']
        for bad in ('팬텀', '글래디에이터', '인퍼널리스트'):
            self.assertFalse(any(bad in v for v in lines.values()), bad)

    def test_newest_first(self):
        notes = [P.Note(v, 't', 's', 'x') for v in ('1.0.0', '1.0.1', '1.0.0c', '1.0.0b')]
        self.assertEqual(P.ordered_versions(notes), ['1.0.1', '1.0.0c', '1.0.0b', '1.0.0'])
        self.assertEqual(P.newest(notes), '1.0.1')


class Triggers(unittest.TestCase):
    def test_ice_tipped_arrows_brings_ice_fragments(self):
        gem = types.SimpleNamespace(name='Ice-Tipped Arrows', support=False)
        summary = types.SimpleNamespace(groups=[types.SimpleNamespace(gems=[gem])], items={}, ascendancy='',
                                        class_name='', nodes=[])
        terms = P.build_terms(summary)
        self.assertIn(('발동 스킬', 'Ice Fragments', '얼음 파편'), terms)
        note = P.Note('1.0.1', 't', 'Bug Fixes', 'Fixed a bug that was causing Ice Fragments triggered by some '
                                                  'skills to be unable to travel a long distance.')
        self.assertEqual(len(P.match([note], terms)), 1)


class AtlasNotes(unittest.TestCase):
    def test_changed_nodes_exist(self):
        notes = json.loads((DATA / 'atlas_patch_notes.json').read_text(encoding='utf-8'))
        tree = json.loads((DATA / 'atlas_tree.json').read_text(encoding='utf-8'))
        names = {n['skill']: n['name_en'] for n in tree['nodes']}
        self.assertEqual({names[k] for k in notes['nodes']},
                         {'On the Wind', 'Secrets of the Ancients', 'Armaments of Evil', 'Civil Contentment',
                          'Light of the Draíocht'})


if __name__ == '__main__':
    unittest.main()
