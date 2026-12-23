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
        tried = [('Helmet', 'Life', '+160 to maximum Life', 'free', b''),
                 ('Belt', 'Life', '+120 to maximum Life', 'swap', b''),
                 ('Ring 1', 'dps', 'x', 'free', b''), ('Ring 2', 'Life', 'y', 'free', b'')]
        res = [{'stats': dict(MINE, Life=1700)}, {'stats': dict(MINE, Life=1640)},
               {'stats': dict(MINE, CombinedDPS=65000)}, {'stats': dict(MINE)}]
        g = G.gains(MINE, tried, res)
        self.assertEqual([x[0] for x in g['Life']], ['Helmet', 'Belt'])   # zero gain dropped, best first
        self.assertEqual(g['dps'][0][:2], ('Ring 1', 5000))
        G.attach(short, g)
        m = G.marks(short)
        self.assertEqual(m['Helmet'], [('Life', 200, 'free')])
        self.assertEqual(m['Ring 1'], [('dps_rare', 5000, 'free')])
        self.assertEqual(m['Belt'], [('Life', 140, 'swap')])

    def test_ladder_reach_and_next_wall(self):
        lad = G.ladder(1, MINE, REF, 'ref')
        self.assertEqual(set(lad['status']), set(range(1, 17)))
        if lad['wall']:
            t = lad['wall']['tier']
            self.assertGreater(t, 1)
            self.assertTrue(all(v > 0 for _k, v in lad['wall']['new']))
            self.assertLess(lad['reach'], t)
        strong = dict(MINE, CombinedDPS=1e9, Life=1e6, EnergyShield=1e6, Evasion=1e7, Armour=1e7,
                      FireResist=75, ColdResist=75, LightningResist=75, ChaosResist=75)
        self.assertEqual(G.ladder(1, strong, REF, 'ref')['reach'], 16)
        self.assertIsNone(G.ladder(1, strong, REF, 'ref')['wall'])

    def test_ladder_counts_a_rising_shortfall(self):
        # review 8095f88: DPS already short at T1 and its target keeps rising -> T2 is still a wall (+more needed)
        dps_only = dict(MINE, CombinedDPS=1, FireResist=75, ColdResist=75, LightningResist=75)
        lad = G.ladder(1, dps_only, None, '')
        self.assertEqual(lad['wall']['tier'], 2)
        self.assertEqual(lad['wall']['new'][0][0], 'dps_rare')
        t1 = next(x.need for x in G.targets(1, dps_only) if x.key == 'dps_rare')
        t2 = next(x.need for x in G.targets(2, dps_only) if x.key == 'dps_rare')
        self.assertAlmostEqual(lad['wall']['new'][0][1], t2 - t1)
        # a higher picked tier: the wall is above it
        self.assertEqual(G.ladder(10, dps_only, None, '')['wall']['tier'], 11)

    def test_ladder_unknown_is_not_short(self):
        miss = dict(MINE, CombinedDPS=1e9, FireResist=75, ColdResist=75)       # lightning not calculated
        miss.pop('LightningResist', None)
        lad = G.ladder(1, miss, None, '')
        self.assertEqual(lad['status'][1], 'unknown')
        self.assertEqual(lad['reach'], 0)
        self.assertIn('LightningResist', lad['unknown'])

    def test_ladder_no_dps_is_pending_not_all_clear(self):
        # review 83c6c3b: resists 75, no DPS number at all -> not "nothing more up to 16"
        no_dps = {'FireResist': 75, 'ColdResist': 75, 'LightningResist': 75}
        lad = G.ladder(1, no_dps, {}, '')
        self.assertIsNone(lad['wall'])
        self.assertIn('dps_rare', lad['unknown'])
        strong = dict(MINE, CombinedDPS=1e9, Life=1e6, EnergyShield=1e6, Evasion=1e7, Armour=1e7,
                      FireResist=75, ColdResist=75, LightningResist=75, ChaosResist=75)
        self.assertEqual(G.ladder(1, strong, REF, 'ref')['unknown'], [])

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

    def test_game_copy_gear_is_read(self):
        # home 1.9.0: registered gear keeps the game's copy format -> 0 slots were tried
        from poe2coach.items import reader
        t = (FIX.parent / 'poe2-quiver-ko-1-0-detailed.txt').read_text(encoding='utf-8')
        p = reader.english_for_pob(reader.read(t))
        self.assertEqual(G._base_of(p), ('RARE', 'Broadhead Quiver'))
        self.assertEqual(G.explicit_count(p), 6)
        self.assertEqual(G.item_level(p), 29)
        xml = pob_code.with_items(pob_code.decode(FIX.read_text(encoding='utf-8').strip()), {'Weapon 2': p})
        tried = G.variants(xml, [G.Target('dps_rare', 1e6, 1, 'rule', '')])
        self.assertIn('Weapon 2', {s for s, *_ in tried})

    def test_plan_order_and_free_slots_first(self):
        tg = [G.Target('dps_rare', 9e4, 6e4, 'rule', '', [('Weapon 1', 2e4, 'a', 'free')]),
              G.Target('LightningResist', 75, 62, 'confirmed', '',
                       [('Boots', 41, 'b', 'swap'), ('Amulet', 41, 'e', 'unknown'), ('Ring 2', 45, 'c', 'free'),
                        ('Gloves', 41, 'f', 'free')]),
              G.Target('FireResist', 75, 65, 'confirmed', '', [('Ring 2', 41, 'd', 'free')]),
              G.Target('Life', 1326, 1123, 'estimate', '', [])]
        steps = G.plan(tg)
        self.assertEqual([s[0] for s in steps], ['FireResist', 'LightningResist', 'Life', 'dps_rare'])
        self.assertEqual(steps[1][2], 'Gloves')                   # a free place on an item no step uses yet
        self.assertEqual(steps[1][5], 'free')
        self.assertIsNone(steps[2][2])                            # nothing to add -> "change that item"
        tg[1].gains = [('Boots', 41, 'b', 'swap'), ('Amulet', 41, 'e', 'unknown')]
        self.assertEqual(G.plan(tg)[1][2:6:3], ('Amulet', 'unknown'))   # unknown before a swap
        tg[1].gains = [('Ring 2', 41, 'c', 'free')]
        self.assertEqual(G.plan(tg)[1][5], 'unknown')             # 2nd step on the same item: place not sure


RING = 'Rarity: RARE\nA\nSapphire Ring\nItem Level: 80\nImplicits: 1\n+25% to Cold Resistance\n'


class AffixRoom(unittest.TestCase):
    # review 466de29: a 5-mod rare is not "free" for every mod; prefixes and suffixes are counted apart
    def test_two_prefix_three_suffix_ring_has_no_suffix_room(self):
        t = RING + ('+60 to maximum Life\n+20 to maximum Mana\n'
                    '+30% to Fire Resistance\n+30% to Cold Resistance\n+20 to Dexterity\n')
        r = G.affix_room(t, 'Sapphire Ring')
        self.assertEqual((r['prefix'], r['suffix']), (1, 0))
        xml = pob_code.with_items(pob_code.decode(FIX.read_text(encoding='utf-8').strip()), {'Ring 2': t})
        rows = [x for x in G.variants(xml, [G.Target('LightningResist', 75, 50, 'confirmed', '')]) if x[0] == 'Ring 2']
        self.assertEqual([x[3] for x in rows], ['swap'])

    def test_three_prefix_two_suffix_ring_has_suffix_room(self):
        t = RING + ('+60 to maximum Life\n+20 to maximum Mana\nAdds 3 to 5 Physical Damage to Attacks\n'
                    '+30% to Fire Resistance\n+20 to Dexterity\n')
        r = G.affix_room(t, 'Sapphire Ring')
        self.assertEqual((r['prefix'], r['suffix']), (0, 1))
        self.assertIn('IncreasedLife', r['groups'])               # same group can't be added twice

    def test_magic_one_and_one(self):
        t = 'Rarity: MAGIC\nSapphire Ring of the Whelpling\nItem Level: 50\nImplicits: 1\n+20% to Cold Resistance\n+20 to maximum Life\n'
        r = G.affix_room(t, 'Sapphire Ring')
        self.assertEqual((r['prefix'], r['suffix']), (0, 1))

    def test_corrupted_items_are_not_tried(self):
        t = RING + '+60 to maximum Life\nCorrupted\n'
        self.assertTrue(G.affix_room(t, 'Sapphire Ring')['corrupted'])
        xml = pob_code.with_items(pob_code.decode(FIX.read_text(encoding='utf-8').strip()), {'Ring 2': t})
        self.assertNotIn('Ring 2', {x[0] for x in G.variants(xml, [G.Target('Life', 3000, 1000, 'estimate', '')])})

    def test_unknown_line_is_not_free(self):
        t = RING + '+60 to maximum Life\nSomething no mod explains 12\n'
        r = G.affix_room(t, 'Sapphire Ring')
        self.assertIsNone(r['prefix'])
        self.assertIsNone(r['suffix'])

    def test_game_copy_headers_give_the_side(self):
        from poe2coach.items import reader
        t = (FIX.parent / 'poe2-quiver-ko-1-0-detailed.txt').read_text(encoding='utf-8')
        r = G.affix_room(reader.english_for_pob(reader.read(t)), 'Broadhead Quiver')
        self.assertEqual((r['prefix'], r['suffix']), (0, 0))      # 3 prefix + 3 suffix headers

    def test_fewer_lines_than_places_with_hybrids_is_still_free(self):
        t = ('Rarity: RARE\nA\nSorcerous Tiara\nItem Level: 80\nImplicits: 0\n'
             '+50 to maximum Energy Shield\n+80 to maximum Life\n+30% to Cold Resistance\n')
        r = G.affix_room(t, 'Sorcerous Tiara')
        self.assertEqual((r['prefix'], r['suffix']), (1, 2))


    def test_reference_build_is_bundled(self):
        p = Path(G.__file__).resolve().parent / 'data' / 'reference' / 'deadeye_t15.code'
        self.assertTrue(pob_code.summary(pob_code.decode(p.read_text(encoding='utf-8').strip())).items)


if __name__ == '__main__':
    unittest.main()
