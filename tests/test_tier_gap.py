import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'app'))

from poe2coach import tier_gap as G  # noqa: E402
from poe2coach.build import pob_code  # noqa: E402

FIX = Path(__file__).resolve().parent / 'fixtures' / 'deadeye-10div-t15.code'
MINE = {'CombinedDPS': 60000, 'Life': 1500, 'EnergyShield': 1600, 'Evasion': 5000, 'Armour': 0,
        'FireResist': 75, 'ColdResist': 60, 'LightningResist': 75, 'ChaosResist': 10}
REF = {'Life': 1932, 'EnergyShield': 1639, 'Evasion': 7156, 'Armour': 0, 'ChaosResist': 48}


class Targets(unittest.TestCase):
    def test_damage_ratio_is_one_at_reference_tier_and_grows(self):
        self.assertAlmostEqual(G.dmg_ratio(15), 1.0)
        self.assertLess(G.dmg_ratio(10), 1.0)
        self.assertGreater(G.dmg_ratio(16), 1.0)

    def test_targets_and_shortfalls(self):
        tg = {t.key: t for t in G.targets(15, MINE, REF, 'ref')}
        self.assertEqual(tg['ColdResist'].need, 75.0)
        self.assertTrue(tg['ColdResist'].short)
        self.assertFalse(tg['FireResist'].short)
        self.assertEqual(tg['ColdResist'].status, 'confirmed')
        self.assertAlmostEqual(tg['Life'].need, 1932)
        self.assertTrue(tg['Life'].short)
        self.assertEqual(tg['Life'].status, 'estimate')
        self.assertNotIn('Armour', tg)              # the reference does not use armour: never a target
        self.assertIn('dps_rare', tg)
        self.assertEqual(tg['dps_rare'].status, 'rule')

    def test_no_reference_means_no_defence_targets(self):
        keys = {t.key for t in G.targets(15, MINE)}
        self.assertNotIn('Life', keys)
        self.assertIn('FireResist', keys)

    def test_higher_tier_needs_more(self):
        a = {t.key: t.need for t in G.targets(10, MINE, REF)}
        b = {t.key: t.need for t in G.targets(16, MINE, REF)}
        self.assertLess(a['Life'], b['Life'])
        self.assertLess(a['dps_rare'], b['dps_rare'])


class Slots(unittest.TestCase):
    def test_best_line_lowest_roll_and_skips_owned(self):
        self.assertEqual(G.best_line('Gemini Bow', 'dps'), '+4 to Level of all Projectile Skills')
        self.assertNotIn('Projectile', G.best_line('Gemini Bow', 'dps', have='+2 to Level of all Projectile Skills'))
        self.assertIsNone(G.best_line('Gemini Bow', 'Life'))

    def test_variants_skip_uniques_and_flasks(self):
        xml = pob_code.decode(FIX.read_text(encoding='utf-8').strip())
        short = [t for t in G.targets(15, MINE, REF) if t.short]
        tried = G.variants(xml, short)
        self.assertTrue(tried)
        slots = {s for s, *_ in tried}
        self.assertFalse(slots & set(G.SKIP_SLOTS))
        s = pob_code.summary(xml)
        for slot in slots:
            self.assertIn(s.items[slot].text.splitlines()[0].split(':')[-1].strip().upper(), ('RARE', 'MAGIC'))

    def test_gains_marks(self):
        short = [G.Target('Life', 2000, 1500, 'estimate', ''), G.Target('dps_rare', 9e4, 6e4, 'rule', '')]
        tried = [('Helmet', 'Life', '+160 to maximum Life', b''), ('Belt', 'Life', '+120 to maximum Life', b''),
                 ('Ring 1', 'dps', 'x', b''), ('Ring 2', 'Life', 'y', b'')]
        res = [{'stats': dict(MINE, Life=1700)}, {'stats': dict(MINE, Life=1640)},
               {'stats': dict(MINE, CombinedDPS=65000)}, {'stats': dict(MINE)}]
        g = G.gains(MINE, tried, res)
        self.assertEqual([x[0] for x in g['Life']], ['Helmet', 'Belt'])   # zero gain dropped, best first
        self.assertEqual(g['dps'][0][:2], ('Ring 1', 5000))
        G.attach(short, g)
        m = G.marks(short)
        self.assertEqual(m['Helmet'], [('Life', 200)])
        self.assertEqual(m['Ring 1'], [('dps_rare', 5000)])

    def test_uncalculated_is_unknown_not_zero(self):
        t = G.Target('Life', 2000, None, 'estimate', '')
        self.assertIsNone(t.ratio)
        self.assertFalse(t.short)

    def test_full_items_and_item_level(self):
        xml = pob_code.decode(FIX.read_text(encoding='utf-8').strip())
        self.assertEqual(G.full_slots(xml), {'Body Armour', 'Boots'})       # 6 explicit mods each
        txt = 'Rarity: RARE\nA\nGemini Bow\nItem Level: 45\nImplicits: 1\nimp\n+1 to X\n+2 to Y'
        self.assertEqual(G.item_level(txt), 45)
        self.assertEqual(G.explicit_count(txt), 2)
        low = G.best_line('Gemini Bow', 'dps', ilvl=45)
        self.assertNotEqual(low, G.best_line('Gemini Bow', 'dps'))         # a lower item level gets a lower tier

    def test_reference_build_is_bundled(self):
        p = Path(G.__file__).resolve().parent / 'data' / 'reference' / 'deadeye_t15.code'
        self.assertTrue(pob_code.summary(pob_code.decode(p.read_text(encoding='utf-8').strip())).items)


if __name__ == '__main__':
    unittest.main()
