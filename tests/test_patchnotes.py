"""Patch notes filtered to a build (parser on a small made-up page, matching, build terms, tab smoke)."""
import os
import sys
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace as NS
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'app'))

from poe2coach import patchnotes as P      # noqa: E402

PAGE = '''<html><body><h4>Community Wiki</h4>
<h1>9.9.9 Patch Notes</h1>
<h2><strong>Skill Changes</strong><a href="#x"></a></h2>
<h3>Bow Skill Changes</h3>
<ul><li><a href="/us/Ice_Shot">Ice Shot</a>: Now deals 10% more damage (previously 5%).</li>
<li>Rain of Arrows: Now fires more arrows.</li></ul>
<h2>Ascendancy Changes</h2><h3>Gemling Legionnaire</h3>
<ul><li>Quality effects updated for:<ul><li>Ice Shot: Now has 1% less of something.</li></ul></li></ul>
<h3>Deadeye</h3><ul><li>The Gathering Winds passive was changed.</li></ul>
<h2>Bug Fixes</h2><ul><li>Fixed a bug where Martial Tempo did nothing.</li>
<li>Fixed a bug where Iced Shotgun broke.</li></ul>
<h5 class="text-uppercase">Sites</h5><ul><li>Not a note</li></ul></body></html>'''


def summary():
    gem = lambda n, s: NS(name=n, support=s)      # noqa: E731
    return NS(groups=[NS(gems=[gem('Ice Shot', False), gem('Martial Tempo', True)])],
              items={'Weapon 1': NS(text='Rarity: UNIQUE\nWidowhail\nSilk Bow')},
              ascendancy='Deadeye', class_name='Ranger', nodes=[])


class Parse(unittest.TestCase):
    def test_sections_nesting_and_end(self):
        ns = P.parse(PAGE, '9.9.9', 'u')
        texts = [n.text for n in ns]
        self.assertNotIn('Not a note', texts)                     # footer cut off
        ice = next(n for n in ns if n.text.startswith('Ice Shot: Now deals'))
        self.assertEqual(ice.section, 'Skill Changes · Bow Skill Changes')
        self.assertEqual(ice.kind, '수치 변경')
        nested = next(n for n in ns if 'less of something' in n.text)
        self.assertEqual(nested.parent, 'Quality effects updated for:')
        self.assertEqual(next(n for n in ns if 'Martial' in n.text).kind, '버그 수정')
        self.assertEqual(ice.section_ko, '스킬 변경 · 활 스킬 변경')

    def test_versions_newest_first(self):
        idx = '<a href="/us/Version_1.0.0">a</a><a href="/us/Version_1.0.0B">b</a><a href="/us/Version_1.1.0">c</a>'
        self.assertEqual(P.versions_from_index(idx), ['Version_1.1.0', 'Version_1.0.0B', 'Version_1.0.0'])
        self.assertEqual(P.label('Version_1.0.0B'), '1.0.0b')

    def test_match_build_whole_words_and_other_ascendancy(self):
        ns = P.parse(PAGE, '9.9.9', 'u')
        terms = P.build_terms(summary())
        names = [t[1] for t in terms]
        self.assertIn('Widowhail', names)
        self.assertIn('Martial Tempo', names)
        hit = P.match(ns, terms)
        texts = [n.text for n in hit]
        self.assertFalse(any('Iced Shotgun' in t for t in texts))     # whole words only
        self.assertTrue(any('Martial Tempo' in t for t in texts))
        raw = [{'name': 'Ranger', 'ascendancies': [{'name': 'Deadeye'}]},
               {'name': 'Mercenary', 'ascendancies': [{'name': 'Gemling Legionnaire'}]}]
        every = P.all_ascendancies(raw)
        other = [n for n in hit if P.other_ascendancy(n, 'Deadeye', every)]
        self.assertEqual([n.text for n in other], ['Ice Shot: Now has 1% less of something.'])
        cls = P.match(ns, P.class_terms('Ranger', 'Deadeye', raw))
        self.assertTrue(any('Gathering Winds' in n.text for n in cls))

    def test_fetch_and_cache_no_real_network(self):
        pages = {P.INDEX: '<a href="/us/Version_9.9.9">x</a>', P.BASE + '/us/Version_9.9.9': PAGE}
        with tempfile.TemporaryDirectory() as tmp, mock.patch.dict(os.environ, {'LOCALAPPDATA': tmp}):
            got = P.fetch(get=pages.__getitem__)
            self.assertTrue(got)
            again, when = P.cached()
            self.assertEqual(len(again), len(got))
            self.assertTrue(when)


class Tab(unittest.TestCase):
    def test_tab_renders_my_build_first(self):
        try:
            import tkinter as tk
            root = tk.Tk()
        except Exception:
            self.skipTest('no display')
        from poe2coach.ui.page_patch import PatchPage, MINE

        class S:
            build = summary()

            def on_build(self, fn):
                pass

            def get_tree(self):
                raise RuntimeError('no tree')

            def status(self, _t):
                pass
        try:
            with tempfile.TemporaryDirectory() as tmp, mock.patch.dict(os.environ, {'LOCALAPPDATA': tmp}):
                page = PatchPage(root, S())
                page.notes = P.parse(PAGE, '9.9.9', 'u')
                page.view.set(MINE)
                page.render()
                text = page.out.text.get('1.0', 'end')
                self.assertIn('9.9.9 · 내 빌드 관련 4줄', text)
                # my build's lines first, then the newest patch in full (latest first, 2026-12-24)
                self.assertLess(text.index('Ice Shot: Now deals'), text.index('9.9.9 전체'))
                self.assertLess(text.index('9.9.9 전체'), text.index('Rain of Arrows'))
                self.assertEqual(page._head_info['hits'], 4)
                self.assertFalse(page._head_info['ko'])           # no translation for 9.9.9: original + badge
                # review ec8bcf7: a search that hides every hit says "under this filter", with the full count
                page.q.set('Rain of Arrows')
                page.render()
                self.assertEqual(page._head_info['hits'], 0)
                self.assertTrue(page._head_info['filtered'])
                self.assertEqual(page._head_info['unfiltered'], 4)
                page.q.set('')
                page.fix.set(False)
                page.render()
                self.assertEqual(page._head_info['hits'], 3)
                self.assertEqual(page._head_info['unfiltered'], 4)
        finally:
            root.destroy()


if __name__ == '__main__':
    unittest.main()


class CommonWordGem(unittest.TestCase):
    def test_one_word_support_needs_gem_form(self):
        ns = [P.Note('1', 't', 's', 'Bolts Pierce an additional target'),
              P.Note('1', 't', 's', 'Pierce: Now grants more'),
              P.Note('1', 't', 's', 'Pierce Support now costs less'),
              P.Note('1', 't', 'Pierce', 'whatever')]
        hit = P.match(ns, [('보조 젬', 'Pierce', 'Pierce')])
        self.assertEqual([n.text for n in hit], ['Pierce: Now grants more', 'Pierce Support now costs less',
                                                  'whatever'])


class FailedRefresh(unittest.TestCase):
    def test_empty_index_or_page_keeps_old_cache(self):
        pages = {P.INDEX: '<a href="/us/Version_9.9.9">x</a>', P.BASE + '/us/Version_9.9.9': PAGE}
        with tempfile.TemporaryDirectory() as tmp, mock.patch.dict(os.environ, {'LOCALAPPDATA': tmp}):
            P.fetch(get=pages.__getitem__)
            before, when = P.cached()
            with self.assertRaises(RuntimeError):
                P.fetch(get={P.INDEX: '<html>no links</html>'}.__getitem__)
            with self.assertRaises(RuntimeError):
                P.fetch(get={P.INDEX: pages[P.INDEX], P.BASE + '/us/Version_9.9.9': '<html></html>'}.__getitem__)
            after, when2 = P.cached()
            self.assertEqual(len(after), len(before))
            self.assertEqual(when, when2)
