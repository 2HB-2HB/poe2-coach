"""Atlas progress table + reward log: manual states, one entry per claimed reward, profiles kept apart."""
import os
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'app'))

from poe2coach import atlas_progress as AP      # noqa: E402


class Progress(unittest.TestCase):
    def test_states_rewards_profiles_restart(self):
        with tempfile.TemporaryDirectory() as tmp, mock.patch.dict(os.environ, {'LOCALAPPDATA': tmp}):
            a = AP.profile_key('Conquerors', '소프트코어', '레인저')
            b = AP.profile_key('Conquerors', '하드코어', '레인저')
            self.assertEqual(AP.state_of(a, 'gate_west'), '미확인')
            self.assertEqual(AP.next_state(a, 'gate_west'), '발견')
            self.assertEqual(AP.next_state(a, 'gate_west'), '완료')         # done is not "reward claimed"
            self.assertEqual(AP.state_of(b, 'gate_west'), '미확인')         # other profile untouched
            # repeat reward: patch-era clear without a point is simply not logged; two real claims = two entries
            AP.add_reward(a, '신성의 중재자 처치 (반복)', '기본 아틀라스', 1, True)
            AP.add_reward(a, '신성의 중재자 처치 (반복)', '기본 아틀라스', 1, True)
            self.assertEqual(len(AP.load(a)['rewards']), 2)
            self.assertEqual(AP.totals(a), {'기본 아틀라스': 2})
            self.assertEqual(AP.totals(b), {})
            with self.assertRaises(ValueError):
                AP.add_reward(a, 'x', '심연', 0, False)
            rid = AP.load(a)['rewards'][0]['id']
            AP.remove_reward(a, rid)
            self.assertEqual(AP.totals(a), {'기본 아틀라스': 1})
            # "restart": everything comes back from disk
            self.assertEqual(AP.state_of(a, 'gate_west'), '완료')
            self.assertIn(a, AP.profiles())

    def test_no_screen_or_auto_tick_code(self):
        src = (ROOT / 'app' / 'poe2coach' / 'atlas_progress.py').read_text(encoding='utf-8')
        for word in ('winapi', 'grab(', 'clipboard', 'after('):
            self.assertNotIn(word, src)


if __name__ == '__main__':
    unittest.main()
