"""빌드 설계: button checks against monster life, button groups, budget lines, tab smoke."""
import os
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'app'))

from poe2coach import design as D                # noqa: E402
from poe2coach.build import pob_code             # noqa: E402

XML = b'''<PathOfBuilding2><Build level="90" className="Ranger" ascendClassName="Deadeye" mainSocketGroup="1"/>
<Tree activeSpec="1"><Spec title="A" nodes="1,2,3"/></Tree>
<Skills activeSkillSet="1"><SkillSet id="1">
<Skill enabled="true" label="main"><Gem nameSpec="Ice Shot" gemId="Metadata/Items/Gems/SkillGemIceShot"/>
<Gem nameSpec="Martial Tempo" gemId="Metadata/Items/Gems/SupportGemMartialTempo"/></Skill>
<Skill enabled="true" label="herald"><Gem nameSpec="Herald of Ice" gemId="Metadata/Items/Gems/SkillGemHeraldOfIce"/></Skill>
<Skill enabled="true" label="mark"><Gem nameSpec="Freezing Mark" gemId="Metadata/Items/Gems/SkillGemFreezingMark"/></Skill>
<Skill enabled="true" label="nuke"><Gem nameSpec="Snipe" gemId="Metadata/Items/Gems/SkillGemSnipe"/></Skill>
<Skill enabled="false" label="old"><Gem nameSpec="Lightning Arrow" gemId="Metadata/Items/Gems/SkillGemLightningArrow"/></Skill>
</SkillSet></Skills>
<Items activeItemSet="1"><Item id="1">Rarity: UNIQUE
Widowhail
Recurve Bow</Item><Item id="2">Rarity: RARE
Doom Coil
Ruby Ring
+30 to maximum Life</Item><ItemSet id="1"><Slot name="Weapon 1" itemId="1"/><Slot name="Ring 1" itemId="2"/></ItemSet>
</Items></PathOfBuilding2>'''


class Checks(unittest.TestCase):
    def test_life_table_and_tiers(self):
        self.assertEqual(D.area_level(15), 79)
        self.assertEqual(D.monster_life(79), 24852)
        r = D.Rules(tier=15, more_life_pct=50)
        self.assertAlmostEqual(r.life('normal'), 24852 * 1.5)
        self.assertIsNone(r.life('rare'))                         # not verified -> no number

    def test_pass_fail_and_withheld(self):
        r = D.Rules(tier=15)
        stats = {1: {'AverageHit': 30000, 'CombinedDPS': 100000}, 2: {'CombinedDPS': 150000},
                 4: {'CombinedDPS': 200000}}
        res = {c.kind: c for c in D.checks(r, stats)}
        self.assertTrue(res['normal'].ok)                          # 30k hit > 24.9k life
        self.assertIsNone(res['rare'].ok)                          # multiplier unknown: withheld, not guessed
        self.assertIn('보류', res['rare'].note)
        r.rare_mult, r.boss_mult = 5.0, 300.0
        res = {c.kind: c for c in D.checks(r, stats)}
        self.assertTrue(res['rare'].ok)                            # 124k life / 150k dps < 3 s
        self.assertFalse(res['boss'].ok)                           # 7.46M / 200k = 37 s > 30 s
        self.assertIn('필요 DPS', res['boss'].need)

    def test_no_engine(self):
        res = D.checks(D.Rules(), {})
        self.assertTrue(all(c.ok is None for c in res))


class Groups(unittest.TestCase):
    def test_default_buttons_and_with_groups(self):
        s = pob_code.summary(XML)
        plan = D.default_buttons(s)
        kinds = {t: (k, o) for _i, t, k, o in plan}
        self.assertEqual(kinds['Ice Shot'], ('button', 1))
        self.assertEqual(kinds['Herald of Ice'][0], 'always')
        self.assertEqual(kinds['Freezing Mark'], ('button', 2))
        self.assertEqual(kinds['Snipe'], ('button', 3))
        self.assertEqual(kinds['Lightning Arrow'][0], 'off')
        self.assertEqual(D.groups_for(plan, 1), [1, 2])
        self.assertEqual(D.groups_for(plan, 2), [1, 2, 3])
        x = pob_code.summary(pob_code.with_groups(XML, D.groups_for(plan, 1)))
        self.assertEqual([g.enabled for g in x.groups], [True, True, False, False, False])


class Budget(unittest.TestCase):
    def test_rows_prices_and_line(self):
        s = pob_code.summary(XML)
        rows = D.gear_rows(s)
        by = {r.slot: r for r in rows}
        self.assertEqual(by['Weapon 1'].rarity, 'Unique')
        self.assertEqual(by['Weapon 1'].item_class, 'Bows')
        self.assertTrue(by['Ring 1'].recipes)                      # ring recipes from recipes.json
        D.price_rows(rows, 'Standard', ninja=lambda lg, it: {'value': 640, 'listings': 12})
        self.assertEqual(by['Weapon 1'].price_chaos, 640)
        self.assertIn('거래소', by['Ring 1'].price_note)
        total, left, line = D.budget_line(rows, 320, 10)
        self.assertEqual(total, 640)
        self.assertAlmostEqual(left, 8.0)
        self.assertIn('가격 모르는 칸 1개', line)


class Tab(unittest.TestCase):
    def test_tab_checks_without_engine(self):
        try:
            import tkinter as tk
            root = tk.Tk()
        except Exception:
            self.skipTest('no display')
        from poe2coach.ui.page_design import DesignPage

        class S:
            build = pob_code.summary(XML)
            build_xml = XML
            engine_ok = False
            settings = type('St', (), {'league': 'Standard'})()

            def on_build(self, fn):
                pass

            def status(self, _t):
                pass

            def input_summary(self):
                return '계산 입력 · 테스트'
        try:
            with tempfile.TemporaryDirectory() as tmp, mock.patch.dict(os.environ, {'LOCALAPPDATA': tmp}):
                p = DesignPage(root, S())
                p.load_groups()
                self.assertEqual(p.glb.size(), 5)
                p.glb.selection_set(2)
                p.cycle_group()                                 # mark: button -> always on
                self.assertEqual(p.plan[2][2], 'always')
                self.assertEqual(p.plan[3][3], 2)               # nuke renumbered to button 2
                p.run_checks()
                text = p.out.text.get('1.0', 'end')
                self.assertIn('계산 엔진 미연결', text)
                self.assertIn('보류', text)
        finally:
            root.destroy()


if __name__ == '__main__':
    unittest.main()


class Review1021(unittest.TestCase):
    def test_failed_two_button_set_is_not_replaced_by_four(self):
        r = D.Rules(tier=15, rare_mult=5.0, boss_mult=300.0)
        res = {c.kind: c for c in D.checks(r, {1: {'AverageHit': 30000}, 4: {'CombinedDPS': 200000}},
                                           errors={2: 'PoB 오류'})}
        self.assertIsNone(res['rare'].ok)
        self.assertIn('2버튼 계산 실패', res['rare'].value)
        self.assertIn('PoB 오류', res['rare'].note)
        self.assertIsNotNone(res['boss'].ok)                       # 4-button line still judged on its own

    def test_marks_are_buttons(self):
        self.assertIsNone(D.ALWAYS_ON.search("Sniper's Mark"))
        self.assertIsNone(D.ALWAYS_ON.search('Resonance'))
        self.assertIsNotNone(D.ALWAYS_ON.search('Herald of Ice'))


class DeadeyeT15Case(unittest.TestCase):
    """First real test case: the 10-div Ice Shot Deadeye built for T15 by the build-design thread."""

    def setUp(self):
        from pathlib import Path
        from poe2coach.build import pob_code
        code = (Path(__file__).parent / 'fixtures' / 'deadeye-10div-t15.code').read_text().strip()
        self.summary = pob_code.summary(pob_code.decode(code))

    def test_buttons_match_the_design(self):
        plan = D.default_buttons(self.summary)
        buttons = {t: o for _i, t, kind, o in plan if kind == 'button'}
        self.assertEqual(buttons, {'Ice Shot': 1, 'Snipe': 2, 'Freezing Mark': 3, 'Ice-Tipped Arrows': 4})
        always = {t for _i, t, kind, _o in plan if kind == 'always'}
        self.assertTrue({'Herald of Ice', 'Combat Frenzy', 'Mirage Deadeye'} <= always)

    def test_monster_model_loaded(self):
        r = D.load_rules()
        self.assertEqual((r.magic_mult, r.rare_mult, r.boss_mult), (2.48, 8.0, 29.0))
        self.assertIn('추정', r.source)
        r.more_life_pct = 30
        self.assertEqual(round(r.life('rare')), 258461)


class Review1023(unittest.TestCase):
    """Boss verdict on the estimated x29 multiplier is '가정상', with a tougher-boss scenario beside it."""

    def test_boss_assumed(self):
        r = D.load_rules()
        self.assertEqual(r.estimated, ('boss_mult',))
        stats = {1: {'AverageHit': 40000}, 2: {'TotalDPS': 1e6}, 4: {'TotalDPS': 25000}}
        boss = [c for c in D.checks(r, stats) if c.kind == 'boss'][0]
        self.assertTrue(boss.ok and boss.assumed)          # 720,708 / 25,000 = 28.8 s
        self.assertIn('28.8', boss.value)
        self.assertIn('72.1', boss.note)                   # x2.5 scenario
        rare = [c for c in D.checks(r, stats) if c.kind == 'rare'][0]
        self.assertFalse(rare.assumed)

    def test_typed_value_is_not_estimated(self):
        r = D.load_rules()
        r.estimated = ()
        boss = [c for c in D.checks(r, {1: {}, 2: {}, 4: {'TotalDPS': 25000}}) if c.kind == 'boss'][0]
        self.assertFalse(boss.assumed)
