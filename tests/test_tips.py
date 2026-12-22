import unittest

from poe2coach import campaign, tips as T


class Tips(unittest.TestCase):
    def test_data_loads(self):
        self.assertGreaterEqual(len(T.tips()['tips']), 20)
        self.assertGreaterEqual(len(T.instill()['recipes']), 900)

    def test_campaign_fixes(self):
        line = ' '.join(campaign.reward_line(r) for r in campaign.key_rewards(campaign.zone('G4_2_2')))
        self.assertIn('+2', line)                                   # Journey's End was missing
        self.assertTrue(campaign.key_rewards(campaign.zone('G_Endgame_Town')))   # Doryani +2
        whak = campaign.zone('G4_3_1')['rewards']
        self.assertEqual(len(whak), 1)                               # one pick-one, not 4 separate rewards
        self.assertIn('카옴', campaign.reward_line(whak[0]))
        self.assertFalse([q for q in campaign.data()['quests'] if q.get('act') == 'Act 7'])

    def test_effect_lines_hide_raw(self):
        for r in T.instill()['recipes']:
            for line in T.effect_lines(r):
                self.assertNotRegex(line, r'[A-Za-z_]{3,}')
                self.assertNotIn('[', line)

    def test_cost_and_taken(self):
        r = T.by_name('Honed Blade')[0]
        div, ex = T.recipe_cost(r)
        self.assertGreater(div, 0)
        live = {e: 1.0 for e in r['emotions']}
        live['_ex_per_div'] = 100
        self.assertEqual(T.recipe_cost(r, live), (3.0, 300.0))
        self.assertEqual(T.recipe_cost(r, {'_ex_per_div': 100}), (None, None))
        nid = r['tree_ids'][0]
        self.assertIn('효과 없음', T.taken_note(r, (), {nid}))
        self.assertIn('빌드 계획', T.taken_note(r, {nid}, ()))
        self.assertEqual(T.taken_note(r, (), ()), '')

    def test_search(self):
        self.assertTrue(T.search('냉기'))
        self.assertTrue(T.search('honed blade'))


if __name__ == '__main__':
    unittest.main()


class EnglishLeftovers(unittest.TestCase):
    def test_negative_range(self):
        from poe2coach.craft import moddb
        self.assertEqual(moddb.ko_line('-(12-6)% to amount of [Hit|Damage] Prevented by [Deflect|Deflection]'),
                         '튕겨내기로 방지하는 피해량 -(12-6)%')

    def test_number_in_sentence(self):
        from poe2coach.craft import moddb
        self.assertEqual(moddb.ko_line('+(20-21) to [Spirit] while you have at least 200 [Dexterity]'),
                         '민첩이 200 이상인 상태에서 정신력 +(20-21)')

    def test_composed_only_from_game_parts(self):
        from poe2coach.craft import moddb
        self.assertEqual(moddb.ko_line('+1 to Level of all Barrage Skills'), '모든 연발 사격 스킬 레벨 +1')
        self.assertEqual(moddb.ko_line('+1 to Level of all Nonexistent Thing Skills'),
                         '+1 to Level of all Nonexistent Thing Skills')      # no Korean name: stays as it was
        self.assertIn('반경 내 소형 패시브 스킬이', moddb.ko_line(
            '[SmallPassive|Small Passive] Skills in Radius also grant +(2-4)% to [Resistances|Fire Resistance]'))


class InstillRate(unittest.TestCase):
    def test_live_prices_never_use_bundled_rate(self):
        from poe2coach import tips as T
        rec = next(r for r in T.instill()['recipes'] if r.get('emotions'))
        live = {n: 0.1 for n in rec['emotions']}
        div, ex = T.recipe_cost(rec, live)
        self.assertAlmostEqual(div, 0.1 * len(rec['emotions']))
        self.assertIsNone(ex)
