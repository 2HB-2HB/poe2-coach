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
        r = W.check(ws('몬스터 피해 20% 증가', '이 지역에서 발견하는 아이템의 희귀도 14% 증폭'))
        self.assertEqual(r['verdict'], 'go')
        self.assertEqual(r['mods'], 1)              # the rarity line is a reward, not a danger mod

    def test_first_boss_one_step_stricter(self):
        r = W.check(ws('몬스터 피해 20% 증가'), first_boss=True)
        self.assertEqual(r['verdict'], 'care')

    def test_clear_warning(self):
        r = W.check(ws('몬스터의 원소 저항 +30%', '몬스터의 생명력 40% 증폭'))
        self.assertTrue(r['clear_warn'])

    def test_english_line_shown_in_korean(self):
        self.assertEqual(W.korean('-10% maximum Player Resistances'), '플레이어 저항 최대치 -10%')
        r = W.check(ws('Monsters fire 2 additional Projectiles').replace('아이템 종류: 경로석', 'Item Class: Waystones'))
        self.assertEqual([h['id'] for h in r['hits']], ['extra_proj'])


class Tiers(unittest.TestCase):
    def m(self, tier, deaths=0, failed=False, back=1):
        return {'end': 1, 'tier': tier, 'deaths': deaths, 'failed': failed, 'back': back}

    def test_stable_and_push(self):
        maps = [self.m(11)] * 10 + [self.m(12)] * 4 + [self.m(13, deaths=2)] * 3
        sp = W.stable_push(maps)
        self.assertEqual((sp['stable'], sp['push'], sp['provisional']), (12, 13, True))

    def test_confirmed_needs_ten(self):
        sp = W.stable_push([self.m(11)] * 10)
        self.assertEqual((sp['stable'], sp['provisional']), (11, False))

    def test_waystone_return_and_fail(self):
        self.assertIsNone(W.stable_push([self.m(12, back=0)] * 10)['stable'])
        self.assertIsNone(W.stable_push([self.m(12, failed=True)] + [self.m(12)] * 9)['stable'])


if __name__ == '__main__':
    unittest.main()
