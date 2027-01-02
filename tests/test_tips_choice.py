import os
import sys
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "app"))


class ChoiceTipNoConflict(unittest.TestCase):
    """Review 22e5baa: the tooltip said "바꿀 수 있어요" and then the note said it can't be changed."""

    def rows(self, r):
        import types
        from poe2coach.ui.page_tips import TipsPage
        got = []
        fake = types.SimpleNamespace(acts=types.SimpleNamespace(show_tip=lambda e, rows: got.extend(rows)))
        TipsPage._act_tip(fake, None, r)
        return [t for t, _c in got]

    def test_only_changeable_rewards_say_swap_later(self):
        import json
        from poe2coach import paths
        d = json.loads((paths.DATA / 'tips.json').read_text(encoding='utf-8'))
        for act in d['campaign_rewards']['acts']:
            for r in act['rewards']:
                ch = r.get('choice') or {}
                if not ch.get('options'):
                    continue
                says = any('바꿀 수 있어요' in t for t in self.rows(r))
                self.assertEqual(says, ch.get('changeable') is True, r.get('zone_kr'))
