"""'거래소에서 비슷한 매물': the search holds every 꼭 target, leaves 선택 ones out, names what it can't check
(review 37b1cfe)."""
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'app'))

from poe2coach.craft import coach            # noqa: E402
from poe2coach.market import prices          # noqa: E402

BOW = 'Gemini Bow'
PHYS = coach.Target('LocalPhysicalDamagePercent', 'prefix', label='물리%')
SPEED = coach.Target('LocalIncreasedAttackSpeed', 'suffix', label='공속')


def ids(q):
    return [f['id'] for f in q['query']['stats'][0]['filters']]


class Search(unittest.TestCase):
    def test_two_musts_both_required(self):
        q, missing = prices.target_search(BOW, [PHYS, SPEED])
        self.assertEqual(len(ids(q)), 2)
        self.assertEqual(missing, [])

    def test_optional_left_out(self):
        opt = coach.Target('LocalIncreasedAttackSpeed', 'suffix', label='공속', optional=True)
        q, missing = prices.target_search(BOW, [PHYS, opt])
        self.assertEqual(len(ids(q)), 1)
        self.assertEqual(missing, [])

    def test_unmappable_must_is_named(self):
        dese = coach.Target('훼손:Kurgal:Something', 'suffix', label='훼손 줄')
        q, missing = prices.target_search(BOW, [PHYS, dese])
        self.assertEqual(len(ids(q)), 1)
        self.assertEqual(missing, ['훼손 줄'])
        url, miss = prices.target_link(BOW, [dese], 'Standard')
        self.assertEqual(miss, ['훼손 줄'])
        self.assertIn('Standard', url)


if __name__ == '__main__':
    unittest.main()
