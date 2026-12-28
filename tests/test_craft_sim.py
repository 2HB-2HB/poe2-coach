"""Crafting simulator: virtual item from a chosen base, currency rules, omens, and copy text the coach reads."""
import random
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'app'))

from poe2coach.craft import moddb, sim  # noqa: E402
from poe2coach.items import reader  # noqa: E402


class CraftSim(unittest.TestCase):
    def setUp(self):
        self.rng = random.Random(7)
        self.it = sim.SimItem('Gemini Bow', 82)

    def test_basic_route_and_limits(self):
        it, r = self.it, self.rng
        sim.use(it, 'transmute', r)
        self.assertEqual((it.rarity, len(it.mods)), ('Magic', 1))
        sim.use(it, 'augment', r)
        self.assertEqual(len(it.mods), 2)
        self.assertEqual((it.count('prefix'), it.count('suffix')), (1, 1))
        with self.assertRaises(sim.SimError):
            sim.use(it, 'augment', r)
        sim.use(it, 'regal', r)
        while len(it.mods) < 6:
            sim.use(it, 'exalt', r)
        self.assertEqual((it.count('prefix'), it.count('suffix')), (3, 3))
        with self.assertRaises(sim.SimError):
            sim.use(it, 'exalt', r)
        groups = [m.mod.group for m in it.mods]
        self.assertEqual(len(groups), len(set(groups)))
        self.assertTrue(all(m.mod.level <= 82 for m in it.mods))

    def test_item_level_limits_mods(self):
        it = sim.SimItem('Gemini Bow', 10)
        sim.use(it, 'alchemy', self.rng)
        self.assertEqual(len(it.mods), 4)
        self.assertTrue(all(m.mod.level <= 10 for m in it.mods))

    def test_failed_use_leaves_item_alone(self):
        with self.assertRaises(sim.SimError):
            sim.use(self.it, 'chaos', self.rng)
        self.assertEqual((self.it.rarity, self.it.mods, self.it.used), ('Normal', [], {}))

    def test_omens(self):
        it, r = self.it, self.rng
        sim.use(it, 'alchemy', r)
        while len(it.mods) < 6:
            sim.use(it, 'exalt', r)
        prefixes = {m.mod.id for m in it.mods if m.side == 'prefix'}
        sim.use(it, 'chaos', r, omens=['dextral_erasure'])
        self.assertTrue(prefixes <= {m.mod.id for m in it.mods})        # only a suffix was removed
        self.assertEqual(it.used.get('omen:dextral_erasure'), 1)
        sim.use(it, 'annul', r, omens=['sinistral_annulment'])
        self.assertEqual(it.count('prefix'), 2)
        sim.use(it, 'exalt', r, omens=['sinistral_exaltation'])
        self.assertEqual(it.count('prefix'), 3)

    def test_essence(self):
        b = moddb.base('Gemini Bow')
        ess = moddb.essences_for(b)
        normal = next(em for em in ess if not sim.is_perfect(em[0]))
        with self.assertRaises(sim.SimError):                  # essences upgrade a MAGIC item (poe2db, 1.0)
            sim.use(self.it, 'essence', self.rng, normal)
        sim.use(self.it, 'transmute', self.rng)
        self.it.mods = []                                      # empty magic item: the essence mod is the first
        sim.use(self.it, 'essence', self.rng, normal)
        self.assertEqual(self.it.rarity, 'Rare')
        self.assertEqual(self.it.mods[0].mod.id, normal[1].id)
        with self.assertRaises(sim.SimError):
            sim.use(self.it, 'essence', self.rng, normal)

    def test_copy_text_reads_back(self):
        it, r = self.it, self.rng
        sim.use(it, 'alchemy', r)
        sim.use(it, 'exalt', r)
        item = reader.read(sim.to_text(it))
        self.assertEqual((item.base, item.item_level, item.rarity), ('Gemini Bow', 82, 'Rare'))
        explicit = [m for m in item.mods if m.kind != 'implicit']
        self.assertEqual(len(explicit), 5)
        self.assertEqual(len(item.mods) - len(explicit), 1)      # the base implicit (Gemini Bow has one)
        # the game counts tiers up (highest = best); ours is 1 = best
        for rolled, mod in zip(sorted(it.mods, key=lambda x: (x.side != 'prefix', -x.mod.level)), explicit):
            self.assertEqual(mod.tier, sim.game_tier('Gemini Bow', rolled.mod))
        self.assertTrue(all(ko for _s, ko, _t, _n in sim.ko_mods(it)))


if __name__ == '__main__':
    unittest.main()
