"""Game-like gem board: PoB2 support rules, socket edits, Korean names; craft card and recipe agree."""
import re
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'app'))

from poe2coach import datastore  # noqa: E402
from poe2coach.build import gem_fit, pob_code  # noqa: E402

FIXTURE = Path(__file__).resolve().parent / 'fixtures' / 'deadeye-10div-t15.code'


class GemFit(unittest.TestCase):
    def test_support_rules(self):
        self.assertFalse(gem_fit.can_support('SupportAbidingHexPlayer', 'IceShotPlayer'))   # curse-only support
        fits = {g['name'] for g in gem_fit.supports_for('IceShotPlayer')}
        self.assertIn('Fork', fits)
        self.assertNotIn('Abiding Hex', fits)
        self.assertIsNone(gem_fit.can_support('NoSuchSupport', 'IceShotPlayer'))         # unknown: not hidden

    def test_postfix_expressions(self):
        self.assertTrue(gem_fit._match(['Attack', 'Bow', 'AND'], {'Attack', 'Bow'}))
        self.assertFalse(gem_fit._match(['Attack', 'Bow', 'AND'], {'Attack'}))
        self.assertTrue(gem_fit._match(['Spell', 'NOT'], {'Attack'}))

    def test_korean_names_for_new_gems(self):
        self.assertEqual(datastore.ko_name('Abundant Remnants I'), '풍부한 잔류물 I')

    def test_remove_and_add_support(self):
        xml = pob_code.decode(FIXTURE.read_text(encoding='utf-8').strip())
        s = pob_code.summary(xml)
        g = next(g for g in s.groups if g.index == s.main_group)
        n = len(g.gems)
        sup = next(x for x in g.gems if x.support)
        less = pob_code.remove_gem(xml, g.index, sup.index)
        g2 = next(x for x in pob_code.summary(less).groups if x.index == g.index)
        self.assertEqual(len(g2.gems), n - 1)
        self.assertNotIn(sup.name, [x.name for x in g2.gems])
        gem = gem_fit.gem_data(sup.gem_id, sup.name)
        back = pob_code.with_gem(less, g.index, None, gem, 20)
        g3 = next(x for x in pob_code.summary(back).groups if x.index == g.index)
        self.assertIn(sup.name, [x.name for x in g3.gems])


class CraftOneAnswer(unittest.TestCase):
    @staticmethod
    def opt(key, uses=(), keys=None):
        from poe2coach.craft import coach
        return coach.Option(key, key, '', 0.5, 0, 0, True, '', '', list(uses), keys=tuple(keys or (key,)))

    def test_step_matching_rules(self):
        from poe2coach.craft import coach
        m = coach._option_matches_step
        self.assertTrue(m(self.opt('chaos'), {'use': ['chaos']}))
        self.assertFalse(m(self.opt('exalt'), {'use': ['chaos']}))
        # the step names an omen: an option without it (or with only some of them) is a different action
        step = {'use': ['chaos'], 'omen': ['omen_dextral_erasure']}
        self.assertFalse(m(self.opt('chaos'), step))
        self.assertTrue(m(self.opt('chaos+dextral_erasure', keys=('chaos', 'dextral_erasure')), step))
        two = {'use': ['exalt'], 'omen': ['omen_greater_exalt', 'omen_sinistral_exalt']}
        self.assertFalse(m(self.opt('exalt+greater_exaltation', keys=('exalt', 'greater_exaltation')), two))
        # no omen in the step: an option that switches one on is not the same step
        self.assertFalse(m(self.opt('chaos+x', keys=('chaos', 'dextral_erasure')), {'use': ['chaos']}))
        # essence steps: the same essence only
        ice = {'use': ['ess:g_ice']}
        self.assertTrue(m(self.opt('essence:a', uses=['상위 얼음의 에센스'], keys=('essence',)), ice))
        self.assertFalse(m(self.opt('essence:b', uses=['상위 마모의 에센스'], keys=('essence',)), ice))

    def test_card_and_recipe_step_agree(self):
        from poe2coach.craft import coach, recipes as R
        from poe2coach.items import reader
        item = reader.read('Item Class: Bows\nRarity: Normal\nDualstring Bow\n--------\nItem Level: 85\n')
        targets = coach.preset_targets('Dualstring Bow', ('phys', 'aspd'))
        plan = coach.plan(coach.analyze(item, targets))
        recipe = next(r for r in R.for_base('Bow') if 'Ice' in r['archetype'] or '냉기' in r['archetype'])
        tier = 'mid' if any(t['tier'] == 'mid' for t in recipe['tiers']) else recipe['tiers'][0]['tier']
        now = coach.follow_recipe(plan, recipe, tier)
        self.assertEqual(now, 0)                                  # white base: the first step
        steps = next(t for t in recipe['tiers'] if t['tier'] == tier)['steps']
        self.assertTrue(coach._option_matches_step(plan.best, steps[now]))
        self.assertEqual(coach.short(plan)['now'], plan.best.title)

    def test_outside_recipe_is_not_marked(self):
        from poe2coach.craft import coach
        from poe2coach.items import reader
        item = reader.read('Item Class: Bows\nRarity: Normal\nDualstring Bow\n--------\nItem Level: 85\n')
        plan = coach.plan(coach.analyze(item, coach.preset_targets('Dualstring Bow', ('phys',))))
        fake = {'tiers': [{'tier': 'x', 'steps': [{'do': 'a', 'use': ['divine']}, {'do': 'b', 'use': ['vaal']}]}]}
        self.assertEqual(coach.follow_recipe(plan, fake, 'x'), -1)


if __name__ == '__main__':
    unittest.main()


class GameIcons(unittest.TestCase):
    def test_build_gems_and_items_have_pictures(self):
        from poe2coach.ui import game_icons as G
        xml = pob_code.decode(FIXTURE.read_text(encoding='utf-8').strip())
        xml = xml.decode('utf-8') if isinstance(xml, bytes) else xml
        names = set(re.findall(r'<Gem [^>]*nameSpec="([^"]+)"', xml))
        self.assertTrue(names)
        missing = [n for n in names if not G.gem_key(n)]
        self.assertLessEqual(len(missing), len(names) // 5, missing)
        m = G.meta()
        rows = -(-len({tuple(v) for v in m['gems'].values()}) // (1024 // m['gem']))
        self.assertTrue(all(y < rows * m['gem'] for _x, y in m['gems'].values()))   # every tile is on the sheet
        self.assertEqual(G.item_key('Rarity: RARE\nDoom Song\nDualstring Bow'), 'Dualstring Bow')
        self.assertEqual(G.item_key('Rarity: UNIQUE\nWidowhail\nCrude Bow'), 'Widowhail')
        self.assertEqual(G.item_key('Rarity: MAGIC\nMystic Ultimate Life Flask of the Bear'), 'Ultimate Life Flask')
        self.assertIsNone(G.item_key(''))


class SupportFamilies(unittest.TestCase):
    def eff(self, name):
        return gem_fit.effect_id(gem_fit.gem_data('', name))

    def test_one_per_family_on_a_skill(self):
        r1, r2 = self.eff('Rapid Attacks I'), self.eff('Rapid Attacks II')
        self.assertTrue(r1 and r2)
        self.assertEqual(gem_fit.same_skill_clash(r2, [r1]), 'family')
        self.assertEqual(gem_fit.same_skill_clash(r1, [r1]), 'same')
        self.assertIsNone(gem_fit.same_skill_clash(r1, [self.eff('Fork')]))
        self.assertIsNone(gem_fit.same_skill_clash(r1, []))          # replacing the slot itself: no clash

    def test_lineage_flag(self):
        lin = [k for k, v in gem_fit._fit().items() if v.get('lineage')]
        self.assertTrue(lin)
        self.assertTrue(gem_fit.is_lineage(lin[0]))
        self.assertFalse(gem_fit.is_lineage(self.eff('Fork')))


class BoardClicks(unittest.TestCase):
    def test_click_anywhere_in_box_and_right_click_removes(self):
        import tkinter as tk
        from poe2coach.ui.gem_board import SkillBoard
        try:
            root = tk.Tk()
        except tk.TclError:
            self.skipTest('no display')
        try:
            xml = pob_code.decode(FIXTURE.read_text(encoding='utf-8').strip())
            groups = pob_code.summary(xml).groups
            got = []
            b = SkillBoard(root, on_click=lambda *h: got.append(('l',) + h),
                           on_right=lambda *h: got.append(('r',) + h))
            b.cv.configure(width=600, height=600)
            b.pack()
            b.set(groups)
            root.update()
            y0, y1, gi = b.rows[0]

            class E:
                pass
            e = E()
            e.x, e.y = 560, y1 - 4                      # far right of the first box, away from the gem
            b._click(e)
            self.assertEqual(got[-1], ('l', gi, 0))
            sock = next(it for it, h in b.hits.items() if h == (gi, 1))
            x0, sy0, x1, sy1 = b.cv.coords(sock)
            e.x, e.y = (x0 + x1) / 2, (sy0 + sy1) / 2
            b._right(e)
            self.assertEqual(got[-1], ('r', gi, 1))
        finally:
            root.destroy()


class GemTooltips(unittest.TestCase):
    def test_build_gems_have_korean_tooltips(self):
        from poe2coach.ui import gem_tip
        xml = pob_code.decode(FIXTURE.read_text(encoding='utf-8').strip())
        xml = xml.decode('utf-8') if isinstance(xml, bytes) else xml
        names = set(re.findall(r'<Gem [^>]*nameSpec="([^"]+)"', xml))
        missing = [n for n in names if gem_tip.find(n) is None]
        self.assertLessEqual(len(missing), len(names) // 5, missing)
        ice = gem_tip.find('Ice Shot')
        self.assertEqual(ice['ko'], '얼음 화살')
        text = ' '.join(t for _k, t in ice['lines'])
        self.assertIn('레벨', text)
        self.assertNotIn('[1]', text)                  # internal stat ids are dropped


class LateResults(unittest.TestCase):
    """A slow PoB2 answer for an older request must not land on the current screen."""

    def setUp(self):
        import os
        import tempfile
        import tkinter as tk
        os.environ['LOCALAPPDATA'] = tempfile.mkdtemp()
        try:
            self.root = tk.Tk()
        except tk.TclError:
            self.skipTest('no display')
        from poe2coach.ui import page_gem
        from poe2coach.ui.common import AppState
        self.calls = []
        self._orig = page_gem.run_bg
        page_gem.run_bg = lambda root, work, done, fail=None, **kw: self.calls.append((done, fail))
        self.page_gem = page_gem
        self.state = AppState(self.root)
        self.state.engine = lambda: None
        xml = pob_code.decode(FIXTURE.read_text(encoding='utf-8').strip())
        self.state.set_build(xml, pob_code.summary(xml), gear=False)
        self.page = page_gem.GemPage(self.root, self.state)
        self.page.refresh()

    def tearDown(self):
        self.page_gem.run_bg = self._orig
        self.root.destroy()

    def text(self):
        return self.page.out.text.get('1.0', 'end')

    def test_old_rank_dropped_after_slot_change_and_old_pair_after_undo(self):
        p = self.page
        gi = self.state.build.main_group
        p._pick(gi, 1)
        here = {x.name for x in p._group(gi).gems}
        free = [str(i) for i, c in enumerate(p.cands) if c['name'] not in here][:2]   # not already on the skill (unusable rows sort last)
        p.lb.selection_set(free)
        p.rank()
        rank_done, rank_fail = self.calls[-1]
        p._pick(gi, 2)                                   # user moved on to another socket
        rank_fail('늦은 오류')
        rank_done([{'error': True, 'message': '늦은 결과'}])
        self.assertNotIn('늦은', self.text())
        # change a gem -> pair calc starts; undo before it answers
        here = {x.name for x in p._group(gi).gems}
        p.lb.selection_set([next(str(i) for i, c in enumerate(p.cands) if c['name'] not in here)])
        p.insert()
        self.assertEqual(len(self.calls), 2)              # the change started its own calculation
        pair_done, pair_fail = self.calls[-1]
        p.reset()
        pair_done([{'error': True, 'message': '늦은 비교'}, {}])
        pair_fail('늦은 비교 오류')
        self.assertIn('원래 빌드로 되돌렸어요', self.text())
        self.assertNotIn('늦은', self.text())

    def test_rank_for_old_level_is_not_shown_or_kept(self):
        p = self.page
        gi = self.state.build.main_group
        p._pick(gi, 1)
        here = {x.name for x in p._group(gi).gems}
        free = [i for i, c in enumerate(p.cands) if c['name'] not in here][:2]
        names = [p.cands[i]['name'] for i in free]
        p.lb.selection_set([str(i) for i in free])
        p.level.set(1)
        p.rank()
        done, _fail = self.calls[-1]
        p.level.set(2)                                   # same socket, only the level changed
        ok = {'stats': {'CombinedDPS': 100.0, 'TotalEHP': 1}}
        done([ok, {'stats': {'CombinedDPS': 150.0}}, {'stats': {'CombinedDPS': 90.0}}])
        self.assertNotIn('DPS 150', self.text())
        self.assertFalse(any(n in p.gain for n in names) and p.gain_key == p._gain_key())


class OwnedPanel(unittest.TestCase):
    """"가진 징조·재료" is a fold panel inside the craft page (no pop-up): a click on a tile saves it at once."""

    def test_click_tile_saves_and_unknown_resets(self):
        import os
        import tempfile
        import tkinter as tk
        os.environ['LOCALAPPDATA'] = tempfile.mkdtemp()
        from poe2coach.ui import game_icons
        self.assertIn('Exalted Orb', game_icons.currency_meta()['at'])
        self.assertIn('Omen of Light', game_icons.currency_meta()['at'])
        try:
            root = tk.Tk()
        except tk.TclError:
            self.skipTest('no display')
        try:
            from poe2coach.ui.app import App
            a = App(root)
            p = a.pages['제작 코치']
            p.state.settings.craft_owned = None
            n_windows = len(root.winfo_children())
            p.edit_owned()
            root.update()
            self.assertIsNotNone(p.owned_panel)
            self.assertEqual(len(root.winfo_children()), n_windows)          # nothing new at top level
            rect, key = next((r, k) for r, k in p.owned_hits.items() if k == 'exalt')
            x0, y0, x1, y1 = p.owned_cv.coords(rect)

            class E:
                pass
            e = E()
            e.x, e.y = (x0 + x1) / 2, (y0 + y1) / 2
            p._owned_click(e)
            self.assertEqual(p.state.settings.craft_owned, ['exalt'])
            p._owned_unknown()
            self.assertIsNone(p.state.settings.craft_owned)
            p.edit_owned()
            self.assertIsNone(p.owned_panel)
        finally:
            root.destroy()


class HoverCard(unittest.TestCase):
    """The atlas / passive hover card must never sit under the mouse (it blinked: Leave -> hide -> show)."""

    def test_card_never_under_pointer(self):
        import tkinter as tk
        from poe2coach.ui.common import place_tip
        try:
            root = tk.Tk()
        except tk.TclError:
            self.skipTest('no display')
        try:
            root.geometry('700x500')
            f = tk.Frame(root)
            f.pack(fill='both', expand=True)
            c = tk.Canvas(f, width=700, height=500)
            c.pack(fill='both', expand=True)
            tip = tk.Frame(f, width=380, height=260)
            root.update()
            for x, y in ((10, 10), (350, 250), (690, 490), (200, 480), (520, 30), (340, 10)):
                place_tip(tip, c, x, y)
                root.update()
                px, py = tip.winfo_x(), tip.winfo_y()
                w, h = tip.winfo_width(), tip.winfo_height()
                self.assertFalse(px <= x <= px + w and py <= y <= py + h, (x, y, px, py, w, h))
        finally:
            root.destroy()


class StageDelta(unittest.TestCase):
    def test_delta_lists_gems_gear_points(self):
        import os
        import tempfile
        import tkinter as tk
        os.environ['LOCALAPPDATA'] = tempfile.mkdtemp()
        try:
            root = tk.Tk()
        except tk.TclError:
            self.skipTest('no display')
        try:
            from poe2coach.ui.common import AppState
            from poe2coach.ui.page_build import BuildPage
            fx = Path(__file__).resolve().parent / 'fixtures'
            a = (fx / 'ranger62.xml').read_bytes()
            b = (fx / 'pob2-ice-shot-synthetic.xml').read_bytes()
            st = AppState(root)
            st.engine = lambda: None
            p = BuildPage(root, st)
            p.stage_rows = [(1, '1단계'), (2, '2단계')]
            p.stage_xml = lambda i: (a if i == 0 else b, '', None)
            d = p._delta(1, b)
            sa, sb = pob_code.summary(a), pob_code.summary(b)
            ga = {g.name for grp in sa.groups for g in grp.gems}
            gb = {g.name for grp in sb.groups for g in grp.gems}
            self.assertEqual(d['gems_in'], sorted(gb - ga))
            self.assertEqual(d['gems_out'], sorted(ga - gb))
            self.assertEqual(d['points'], len(sb.nodes) - len(sa.nodes))
            self.assertEqual((d['from'], d['to']), ('1단계', '2단계'))
            self.assertIsNone(p._delta(0, a))
        finally:
            root.destroy()


class GuideCards(unittest.TestCase):
    def test_stage_titles_and_ranges(self):
        from poe2coach.builds_store import range_from_title
        self.assertEqual(range_from_title('1. Levels 1 to 14'), (1, 14))      # the list number is not a level
        self.assertEqual(range_from_title('3. Levels 28 to 40'), (28, 40))
        try:
            from poe2coach.ui.guide_cards import short_stage
        except ImportError:
            self.skipTest('no tkinter')
        self.assertEqual(short_stage(['1. Levels 1 to 14', '2. Levels 15 to 27']), ['1~14', '15~27'])
        self.assertEqual(short_stage(['42~59레벨 · lvl 42-59 - [1.0] Ice Shot Deadeye Level',
                                      '60레벨+ · lvl 60+ - [1.0] Ice Shot Deadeye Levelin']),
                         ['42~59레벨 · lvl 42-59', '60레벨+ · lvl 60+'])

    def test_check_moves_card_to_done(self):
        import os
        import tempfile
        import tkinter as tk
        os.environ['LOCALAPPDATA'] = tempfile.mkdtemp()
        try:
            root = tk.Tk()
        except tk.TclError:
            self.skipTest('no display')
        try:
            from poe2coach.guides import Guide, Tip
            from poe2coach.ui.common import AppState
            from poe2coach.ui.page_guide import GuidePage
            from poe2coach.ui.guide_cards import load_done, tip_key, gems_in
            st = AppState(root)
            p = GuidePage(root, st)
            t1 = Tip(1, 20, '젬', 'Ice Shot + Fork', '', ('Ice Shot', 'Fork'))
            t2 = Tip(1, 20, '장비', '활: 이중시위 활', '', (), 'Dualstring Bow')
            p.all = [Guide('t', '테스트', [t1, t2])]
            p.pick['values'] = ['테스트']
            p.pick.current(0)
            p.level.set(10)
            p.show()
            self.assertTrue(any(s[0].endswith('(미리보기)') for s in p.cards.sections))   # level not registered
            self.assertIn('미등록', p.head.cget('text'))
            st.settings.char_level = 10
            p.show()
            todo = next(s for s in p.cards.sections if s[0].startswith('지금 할 것'))[2]
            self.assertEqual(len(todo), 2)
            p._toggle_done(t1)
            self.assertIn(tip_key(t1), load_done('t'))
            todo = next(s for s in p.cards.sections if s[0].startswith('지금 할 것'))[2]
            done = next(s for s in p.cards.sections if s[0] == '한 것')[2]
            self.assertEqual((todo, done), ([t2], [t1]))
            self.assertEqual(gems_in(t1), ['Ice Shot', 'Fork'])
            from poe2coach import builds_store
            orig = builds_store.current
            builds_store.current = lambda: {'id': 'other-char'}     # another character: its own checks
            try:
                p.show()
                todo = next(s for s in p.cards.sections if s[0].startswith('지금 할 것'))[2]
                self.assertEqual(len(todo), 2)
            finally:
                builds_store.current = orig
            t3 = Tip(30, 40, '젬', 'Ice Shot + Fork', '', ('Ice Shot', 'Fork'))
            self.assertNotEqual(tip_key(t1), tip_key(t3))             # same words, other stage
        finally:
            root.destroy()


class NavOrder(unittest.TestCase):
    def test_move_saves_and_reset(self):
        import tkinter as tk
        from poe2coach.ui.nav import Nav
        try:
            root = tk.Tk()
        except tk.TclError:
            self.skipTest('no display')
        try:
            saved, picked = [], []
            groups = [('A', [('a1', 'a1', ''), ('a2', 'a2', '')]), ('B', [('b1', 'b1', ''), ('b2', 'b2', '')])]
            n = Nav(root, groups, picked.append, order=['a2', 'a1', 'b1', 'b2'], on_order=saved.append)
            self.assertEqual(n.order(), ['a2', 'a1', 'b1', 'b2'])          # saved order comes back
            n.move('b2', -1)
            self.assertEqual(saved[-1], ['a2', 'a1', 'b2', 'b1'])
            n.move('a1', 5)                                                  # stays inside its group
            self.assertEqual(n.order()[:2], ['a2', 'a1'])
            n.reset_order()
            self.assertEqual(n.order(), ['a1', 'a2', 'b1', 'b2'])
            self.assertIsNone(saved[-1])
            n._press('a1', type('E', (), {'y_root': 10})())
            n._release('a1', None)
            self.assertEqual(picked, ['a1'])                                 # a plain click still opens the page
        finally:
            root.destroy()

    def test_groups_move_fold_and_come_back(self):
        """User ask 2026-12-19: groups can be reordered too, and folds stay after a restart."""
        import tkinter as tk
        from poe2coach.ui.nav import Nav
        try:
            root = tk.Tk()
        except tk.TclError:
            self.skipTest('no display')
        try:
            views = []
            groups = [('A', [('a1', 'a1', '')]), ('B', [('b1', 'b1', '')]), ('C', [('c1', 'c1', '')])]
            n = Nav(root, groups, lambda t: None, group_order=['C', 'A', 'B'], closed=['A', 'gone'],
                    on_view=views.append)
            self.assertEqual(n.order(), ['c1', 'a1', 'b1'])
            self.assertEqual(n.view()['closed'], ['A'])
            n.move_group('B', -2)
            self.assertEqual(views[-1]['groups'], ['B', 'C', 'A'])
            n._gpress('B', type('E', (), {'y_root': 10})())
            n._grelease('B', None)                                           # click on a group name folds it
            self.assertEqual(views[-1]['closed'], ['A', 'B'])
            n.fold(True)
            self.assertTrue(views[-1]['folded'])
            m = Nav(root, groups, lambda t: None, group_order=views[-1]['groups'], closed=views[-1]['closed'])
            self.assertEqual(m.order(), ['b1', 'c1', 'a1'])
            self.assertEqual(m.view()['closed'], ['A', 'B'])
            n.reset_order()
            self.assertEqual(n.order(), ['a1', 'b1', 'c1'])
        finally:
            root.destroy()


class EquipmentRightClick(unittest.TestCase):
    """Equipment panel: hover = game-like item card, right-click = calculate without that slot, then put back."""

    def test_remove_and_put_back(self):
        import os
        import tempfile
        import tkinter as tk
        os.environ['LOCALAPPDATA'] = tempfile.mkdtemp()
        xml = pob_code.decode(FIXTURE.read_text(encoding='utf-8').strip())
        s = pob_code.summary(xml)
        slot = next(k for k in s.items if k.startswith(('Body', 'Helmet', 'Boots', 'Weapon')))
        out = pob_code.summary(pob_code.without_items(xml, {slot}))
        self.assertNotIn(slot, out.items)
        self.assertEqual(len(out.items), len(s.items) - 1)
        try:
            root = tk.Tk()
        except tk.TclError:
            self.skipTest('no display')
        try:
            from poe2coach.ui.common import AppState
            from poe2coach.ui.page_build import BuildPage
            from poe2coach.ui.paperdoll import item_lines
            st = AppState(root)
            import time
            from poe2coach.ui import common as C
            calls, answers = [], []

            class Eng:
                def evaluate(self, xmls):
                    calls.append(xmls[0])
                    a = answers.pop(0) if answers else {'stats': {'Life': 1}}
                    if isinstance(a, Exception):
                        raise a
                    return [a]
            eng = Eng()
            st.engine = lambda: eng
            p = BuildPage(root, st)
            st.set_build(xml, s, gear=False)
            said = []
            st.status = said.append

            def settle(n):                                             # wait for n answers, then deliver them
                for _ in range(200):
                    if C._results.qsize() >= n:
                        break
                    time.sleep(0.01)
                C.pump_results()

            p._item_removed(slot)
            self.assertIs(st.build_xml, xml)                               # shared working build untouched
            self.assertIn(slot, st.build.items)
            self.assertEqual(p.doll.removed, {slot})
            p.calc()                                                       # second press while running: no 2nd run
            settle(1)
            self.assertEqual(len(calls), 1)                                # PoB2 asked once, for the stripped build
            self.assertNotIn(slot, pob_code.summary(calls[0]).items)
            pv = p._preview
            self.assertEqual(pv['stats'], {'Life': 1})                     # answer arrived: removal is kept
            self.assertEqual(p.doll.removed, {slot})
            self.assertIn('미리보기', p.head_var.get())
            self.assertEqual(said[-1], '장비 뺀 미리보기 계산 완료')
            answers.append(RuntimeError('boom'))
            p.calc()                                                       # retry = preview again, fails
            settle(1)
            self.assertEqual(len(calls), 2)
            self.assertEqual(pv['error'], 'boom')                          # shown, not stuck on 계산 중
            p.calc()
            settle(1)
            self.assertIsNone(pv['error'])
            # late answers after put back go through run_bg's queue and never touch the status bar
            answers.append(RuntimeError('late'))
            p.calc()
            p._item_removed(None)
            said.clear()
            st.status('다른 작업')
            settle(1)
            self.assertEqual(said, ['다른 작업'])
            self.assertIsNone(p._preview)
            # engine missing: body and status agree
            st.engine = lambda: None
            p._item_removed(slot)
            self.assertEqual(p._preview['error'], '계산 엔진 미연결')
            self.assertIn('계산 엔진 미연결', said[-1])
            st.engine = lambda: eng
            p._item_removed(slot)
            # another tab (gems) changes the working build: preview ends, items are back, no stripped build leaks
            xml2 = bytes(bytearray(xml))  # equal content, new object
            st.set_build(xml2, s, gear=False)
            self.assertIsNone(p._preview)
            self.assertFalse(p.doll.removed)
            self.assertIs(st.build_xml, xml2)
            p._item_removed(slot)
            p._item_removed(None)
            self.assertIn(slot, st.build.items)
            self.assertFalse(p.doll.removed)
            self.assertTrue(item_lines(s.items[slot].text))
            p.doll.tip.show(slot, s.items[slot], 10, 10)
            self.assertIsNotNone(p.doll.tip.win)
            p.doll.tip.hide()
        finally:
            root.destroy()
