import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'app'))

from poe2coach import waystone as W   # noqa: E402

KO = """아이템 종류: 경로석
아이템 희귀도: 희귀
재앙의 길
경로석 (15등급)
--------
경로석 등급: 15
--------
아이템 레벨: 80
--------
{lines}
"""


def ws(*lines):
    return KO.format(lines='\n'.join(lines))


class Check(unittest.TestCase):
    def test_reads_tier_and_class(self):
        t = ws('무리 규모 10% 증폭')
        self.assertTrue(W.is_waystone(t))
        self.assertEqual(W.tier(t), 15)
        self.assertFalse(W.is_waystone('아이템 종류: 장갑\n아이템 희귀도: 희귀\n'))

    def test_res_and_pen_together_stop(self):
        r = W.check(ws('플레이어 저항 최대치 -10%', '몬스터 피해가 15%의 원소 저항 관통'))
        self.assertEqual(r['survival'], 3 + 2 + 2)
        self.assertEqual(r['verdict'], 'stop')

    def test_easy_map_goes(self):
        r = W.check(ws('몬스터 피해 20% 증가', '이 지역에서 발견하는 아이템의 희귀도 14% 증폭', '지역에 얼음 지대 존재'),
                    build_fit=True)
        self.assertEqual(r['verdict'], 'go')
        self.assertEqual(r['unknown'], [])
        self.assertEqual(r['mods'], 2)              # the rarity line is a reward, not a danger mod

    def test_unknown_line_is_not_green(self):
        r = W.check(ws('몬스터 피해 20% 증가', '처음 보는 이상한 줄 30%'), build_fit=True)
        self.assertEqual(r['verdict'], 'check')
        self.assertEqual(r['unknown'], ['처음 보는 이상한 줄 30%'])

    def test_empty_copy_is_not_green(self):
        self.assertEqual(W.check(KO.format(lines=''))['verdict'], 'check')

    def test_other_build_is_not_green(self):
        r = W.check(ws('몬스터 피해 20% 증가'), build_fit=False)
        self.assertEqual(r['verdict'], 'check')
        self.assertEqual(W.check(ws('몬스터 피해 20% 증가'))['verdict'], 'check')     # no build loaded
        def pob(gems, active='1'):
            return (f'<PathOfBuilding><Build ascendClassName="Deadeye"/><Skills activeSkillSet="{active}">'
                    f'<SkillSet id="1"><Skill enabled="true">{gems}</Skill></SkillSet>'
                    f'<SkillSet id="2"><Skill><Gem nameSpec="Ice Shot"/></Skill></SkillSet></Skills></PathOfBuilding>')
        self.assertEqual(W.build_fit(pob('<Gem nameSpec="Ice Shot" enabled="true"/>')), True)
        self.assertEqual(W.build_fit(pob('<Gem nameSpec="Lightning Arrow"/>')), False)
        self.assertEqual(W.build_fit(pob('<Gem nameSpec="Ice Shot" enabled="false"/>')), False)
        self.assertEqual(W.build_fit(pob('<Gem nameSpec="Lightning Arrow"/>', active='2')), True)
        self.assertEqual(W.build_fit(open('/mnt/project-files/builds/djzark-deadeye-98/build.xml').read())
                         if Path('/mnt/project-files/builds/djzark-deadeye-98/build.xml').exists() else True, True)
        self.assertEqual(W.build_fit(b'<Build ascendClassName="Titan"/>'), False)
        # review 9c47927: an unknown active set id and an unreadable build are never green
        self.assertEqual(W.build_fit(pob('<Gem nameSpec="Ice Shot"/>', active='9')), False)
        self.assertEqual(W.build_fit('<PathOfBuilding><Build ascendClassName="Deadeye"/><Skills><Gem nameSpec="Ice Shot"'),
                         False)

    def test_zero_revives(self):
        r = W.check(ws('몬스터 피해 20% 증가').replace('경로석 등급: 15', '경로석 등급: 15\n부활 횟수: 0'))
        self.assertEqual(r['verdict'], 'care')

    def test_first_boss_one_step_stricter(self):
        r = W.check(ws('몬스터 피해 20% 증가'), first_boss=True, build_fit=True)
        self.assertEqual(r['verdict'], 'care')

    def test_clear_warning(self):
        r = W.check(ws('몬스터의 원소 저항 +30%', '몬스터의 생명력 40% 증폭'))
        self.assertTrue(r['clear_warn'])

    def test_english_line_shown_in_korean(self):
        self.assertEqual(W.korean('-10% maximum Player Resistances'), '플레이어 저항 최대치 -10%')
        r = W.check(ws('Monsters fire 2 additional Projectiles').replace('아이템 종류: 경로석', 'Item Class: Waystones'))
        self.assertEqual([h['id'] for h in r['hits']], ['extra_proj'])


class Tiers(unittest.TestCase):
    def m(self, tier, deaths=0, failed=False, back=1, **kw):
        return dict({'end': 1, 'tier': tier, 'deaths': deaths, 'failed': failed, 'back': back, 'confirmed': True,
                     'profile': 'A'}, **kw)

    def test_stable_and_push(self):
        maps = [self.m(11)] * 10 + [self.m(12)] * 4 + [self.m(13, deaths=2)] * 3
        sp = W.stable_push(maps, 'A')
        self.assertEqual((sp['stable'], sp['push'], sp['provisional']), (12, 13, True))

    def test_other_character_not_counted(self):
        maps = [self.m(15)] * 10
        self.assertIsNone(W.stable_push(maps, 'B')['stable'])
        self.assertEqual(W.stable_push(maps, 'B')['not_counted'], 10)

    def test_unconfirmed_and_auto_closed_not_counted(self):
        self.assertIsNone(W.stable_push([self.m(12, confirmed=False)] * 10, 'A')['stable'])
        self.assertIsNone(W.stable_push([self.m(12, auto_closed=True)] * 10, 'A')['stable'])

    def test_no_profile_maps_not_counted(self):
        self.assertIsNone(W.stable_push([self.m(12, profile='')] * 10, '')['stable'])

    def test_t15_push_is_not_t16(self):
        sp = W.stable_push([self.m(15)] * 10, 'A')
        self.assertEqual((sp['stable'], sp['push'], sp['top']), (15, None, True))

    def test_confirmed_needs_ten(self):
        sp = W.stable_push([self.m(11)] * 10, 'A')
        self.assertEqual((sp['stable'], sp['provisional']), (11, False))

    def test_waystone_return_and_fail(self):
        self.assertIsNone(W.stable_push([self.m(12, back=0)] * 10, 'A')['stable'])
        self.assertIsNone(W.stable_push([self.m(12, failed=True)] + [self.m(12)] * 9, 'A')['stable'])


if __name__ == '__main__':
    unittest.main()
