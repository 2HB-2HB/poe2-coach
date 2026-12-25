"""Review 88829b0: two gems the game gives one Korean name ("고정" = Pin and Pinned) are never guessed."""
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'app'))

from poe2coach import datastore                  # noqa: E402
from poe2coach.items import korean               # noqa: E402


def gem_copy(name, grade=None):
    lines = ['아이템 종류: 보조 젬', '희귀도: 젬', name, '--------', '물리']
    if grade:
        lines.append(grade)
    return '\n'.join(lines + ['--------'])


class GemNameClash(unittest.TestCase):
    def test_every_shared_name_is_listed_and_not_aliased(self):
        clash = datastore.gem_name_clashes()
        self.assertEqual(clash.get('고정'), ['Pin', 'Pinned'])
        seen = {}
        for en, ko in datastore.gem_names_now().items():
            seen.setdefault(ko, set()).add(en)
        aliases = datastore.gem_aliases()
        for ko, ens in seen.items():
            if len(ens) > 1:
                self.assertIn(ko, clash)
                self.assertNotIn(ko, aliases, ko)      # never one of them by guess
            else:
                self.assertEqual(aliases.get(ko), next(iter(ens)), ko)

    def head(self, text):
        t = korean.translate(text)
        return t.english.splitlines()[2], t.notes

    def test_grade_decides(self):
        self.assertEqual(self.head(gem_copy('고정', '등급: 1'))[0], 'Pin')
        self.assertEqual(self.head(gem_copy('고정', '등급: 2 (아이템 레벨 16)'))[0], 'Pinned')

    def test_no_grade_is_unsure(self):
        name, notes = self.head(gem_copy('고정'))
        self.assertEqual(name, '고정')                   # not sent to PoB2 as either gem
        self.assertTrue(any('확인 필요' in n for n in notes))

    def test_old_name_and_other_gems(self):
        self.assertEqual(self.head(gem_copy('고정 I'))[0], 'Pin')
        self.assertEqual(self.head(gem_copy('기습 공격'))[0], datastore.gem_aliases()['기습 공격'])
        self.assertEqual(self.head(gem_copy('실명 I'))[0], datastore.gem_aliases()['기습 공격'])


if __name__ == '__main__':
    unittest.main()
