"""Gem tooltips follow patch 1.0.1 (poe2db text fetched 2026-12-30) and say which patch they show."""
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'app'))

from poe2coach import datastore  # noqa: E402


def mods(name):
    return [t for k, t in datastore.load('gem_tooltips.json')['gems'][name]['lines'] if k == 'mod']


class Patch101(unittest.TestCase):
    def test_file_says_its_patch(self):
        data = datastore.load('gem_tooltips.json')
        self.assertEqual(data['_patch'], '1.0.1')
        self.assertEqual(data['missing'], [])

    def test_changed_numbers(self):
        self.assertIn('보조 대상 스킬이 덫 2개 추가 투척', mods('Multitrap'))
        self.assertIn('보조 대상 스킬로 주는 피해 20% 감폭', mods('Multitrap'))
        self.assertIn('버프 효과가 지속되는 동안 덫 스킬이 덫 2개 추가 투척', mods('Contingency Plan'))
        props = [t for k, t in datastore.load('gem_tooltips.json')['gems']['Streamlined Rounds']['lines']]
        self.assertFalse(any('소모 배율' in t for t in props))
        cyc = [t for k, t in datastore.load('gem_tooltips.json')['gems']['Cyclone']['lines']]
        self.assertTrue(any('(38—72)%' in t for t in cyc))

    def test_new_supports(self):
        gems = datastore.load('gem_tooltips.json')['gems']
        self.assertEqual(gems['Toxic Residue']['ko'], '맹독성 찌꺼기')
        self.assertEqual(gems['Scattered Fragments']['ko'], '흩어진 파편')

    def test_accent_names(self):
        self.assertEqual(datastore.ko_name("Morrigan's Insight"), '모리건의 통찰')
        self.assertEqual(datastore.fold("Oisín's Oath"), "oisin's oath")


class TipFooter(unittest.TestCase):
    def test_source_line(self):
        from poe2coach.ui import gem_tip
        self.assertIsNotNone(gem_tip.find("Morrigan's Insight"))
        self.assertIn('1.0.1', gem_tip.source_line())
        gem_tip._tips, saved = None, gem_tip._meta
        try:
            gem_tip.tips()
            gem_tip._meta = {}
            self.assertIn('미확인', gem_tip.source_line())
        finally:
            gem_tip._tips = None


if __name__ == '__main__':
    unittest.main()
