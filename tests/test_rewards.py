import os
import sys
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..', 'app'))

from poe2coach.market import reward_pick as rp  # noqa: E402

TABLE = {'Divine Orb': (1.0, 'Currency'), 'Exalted Orb': (0.005, 'Currency'),
         'Greater Exalted Orb': (0.05, 'Currency'), 'Perfect Flux': (6.0, 'Expedition'),
         'Liquid Verisium': (0.05, 'Verisium'), 'Verisium': (0.0001, 'Verisium'),
         'Runic Alloy': (0.011, 'Verisium')}
META = {'unit': 'divine', 'rates': {'exalted': 200.0}, 'league': 'Test'}


class RewardPick(unittest.TestCase):
    def setUp(self):
        self.forms = rp.name_forms(TABLE)

    def test_korean_names_and_counts(self):
        text = '신성한 오브 x3\n완벽한 유동체\n5x 엑잘티드 오브\n룬 합금 ×2\n액체 베리시움 10개\n메드베드의 사가'
        got = {c['en']: (c['count'], c['count_read']) for c in rp.find_choices(text, self.forms)}
        self.assertEqual(got['Divine Orb'], (3, True))
        self.assertEqual(got['Perfect Flux'], (1, False))
        self.assertEqual(got['Exalted Orb'], (5, True))
        self.assertEqual(got['Runic Alloy'], (2, True))
        self.assertEqual(got['Liquid Verisium'], (10, True))
        self.assertNotIn('Verisium', got)        # the shorter name inside "액체 베리시움" is not counted twice

    def test_ocr_spacing_and_alias(self):
        got = rp.find_choices('신 성한오브 ×2\n디바인 오브', self.forms)
        self.assertEqual([(c['en'], c['count']) for c in got], [('Divine Orb', 2), ('Divine Orb', 1)])

    def test_longer_name_wins(self):
        got = rp.find_choices('상위 엑잘티드 오브', rp.name_forms({'Exalted Orb': 1, 'Greater Exalted Orb': 1}))
        self.assertEqual([c['en'] for c in got], ['Greater Exalted Orb'])

    def test_rank_and_card(self):
        text = '신성한 오브 x3\n완벽한 유동체\n엑잘티드 오브 x5'
        ranked = rp.rank(rp.find_choices(text, self.forms), TABLE)
        # Perfect Flux has no count read: not ranked first even though one is worth more
        self.assertEqual([r['en'] for r in ranked], ['Divine Orb', 'Exalted Orb', 'Perfect Flux'])
        rows = rp.card_rows(ranked, META, near={'Divine Orb'})
        self.assertEqual(rows[1][1], 'good')
        self.assertIn('★', rows[1][0])
        self.assertIn('신성한 오브 ×3', rows[1][0])
        text_all = ' '.join(r[0] for r in rows)
        self.assertIn('순위 제외', text_all)
        self.assertNotIn('★', ' '.join(r[0] for r in rows[2:]))

    def test_cut_copy_without_count_is_dropped(self):
        # whole screen read "x3", a cut line near the mouse lost the count: one choice, not two
        ranked = rp.rank(rp.find_choices('신성한 오브 x3\n신성한 오브\n완벽한 유동체 x1', self.forms), TABLE)
        self.assertEqual([(r['en'], r['count']) for r in ranked], [('Perfect Flux', 1), ('Divine Orb', 3)])

    def test_other_league_gets_no_star(self):
        ranked = rp.rank(rp.find_choices('신성한 오브 x3\n엑잘티드 오브 x5', self.forms), TABLE)
        rows = rp.card_rows(ranked, dict(META, league='Conquerors of Wraeclast'), settings_league='Standard')
        self.assertNotIn('★', ' '.join(r[0] for r in rows))
        self.assertIn('설정 리그(Standard)', ' '.join(r[0] for r in rows))
        rows = rp.card_rows(ranked, dict(META, league='Conquerors of Wraeclast'), settings_league='conquerorsofwraeclast',
                            near={'Divine Orb'})
        self.assertIn('★', rows[1][0])

    def test_one_name_is_not_a_choice(self):
        self.assertFalse(rp.looks_like_choice('신성한 오브\n중첩 개수: 3/20', self.forms))
        self.assertTrue(rp.looks_like_choice('신성한 오브\n완벽한 유동체', self.forms))

    def test_offline_check_without_network(self):
        self.assertTrue(rp.maybe_reward_text('신성한 오브 x3'))
        self.assertFalse(rp.maybe_reward_text('공격 속도 10% 증가'))


if __name__ == '__main__':
    unittest.main()


class LeagueAuto(unittest.TestCase):
    def _load(self, data):
        import json
        import tempfile
        from unittest import mock
        with tempfile.TemporaryDirectory() as tmp, mock.patch.dict(os.environ, {'LOCALAPPDATA': tmp, 'APPDATA': tmp}):
            from poe2coach import paths
            from poe2coach.ui import common
            p = paths.settings_file()
            p.parent.mkdir(parents=True, exist_ok=True)
            p.write_text(json.dumps(data), encoding='utf-8')
            return common.Settings.load()

    def test_old_standard_default_follows_season(self):
        self.assertTrue(self._load({'league': 'Standard'}).league_auto)

    def test_typed_league_stays(self):
        self.assertFalse(self._load({'league': 'Some League'}).league_auto)

    def test_saved_choice_kept(self):
        self.assertFalse(self._load({'league': 'Standard', 'league_auto': False}).league_auto)

    def test_current_league_from_index(self):
        from unittest import mock
        from poe2coach.market import prices
        data = {'economyLeagues': [{'name': 'HC X', 'hardcore': True, 'indexed': True},
                                   {'name': 'Standard', 'indexed': False},
                                   {'name': 'Conquerors of Wraeclast', 'indexed': True, 'hardcore': False}]}
        with mock.patch.object(prices, '_get', return_value=data):
            self.assertEqual(prices.current_league(), 'Conquerors of Wraeclast')
            self.assertEqual(prices.league_list()[0], 'Conquerors of Wraeclast')


class TreeScreen(unittest.TestCase):
    def test_tree_title_detected(self):
        from poe2coach.ui.app import looks_like_tree_screen
        self.assertTrue(looks_like_tree_screen('패시브 스킬\n스킬 포인트: 0\n무기 세트: 16 (16)'))
        self.assertTrue(looks_like_tree_screen('패시브스킬 전직 포인트'))
        self.assertFalse(looks_like_tree_screen('신성한 오브 x3\n완벽한 유동체'))
