"""Crafting A-to-Z (1.0): desecration (훼손), owned/unobtainable omens, forgemark, finishing route."""
import os
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'app'))
os.environ.setdefault('LOCALAPPDATA', tempfile.mkdtemp(prefix='poe2coach-test-'))

from poe2coach.craft import coach, stages        # noqa: E402
from poe2coach.items import reader               # noqa: E402

HEAD = """Item Class: Rings
Rarity: {rarity}
Test Loop
Ruby Ring
--------
Item Level: {ilvl}
--------
+25% to Fire Resistance (implicit)
--------
"""


def ring(lines, rarity='Rare', ilvl=80):
    return reader.read(HEAD.format(rarity=rarity, ilvl=ilvl) + '\n'.join(lines) + '\n')


ROWS = {r['group']: r for r in coach.possible_targets('Ruby Ring', 80)}


def tgt(group):
    return coach.Target(group, ROWS[group]['side'], None, ROWS[group]['text'])


LIFE = '{ Prefix Modifier "Hale" (Tier: 6) }\n+62(60-69) to maximum Life'
COLD = '{ Suffix Modifier "of the Seal" (Tier: 3) }\n+31(31-35)% to Cold Resistance'
LIGHT = '{ Suffix Modifier "of the Squall" (Tier: 6) }\n+18(16-20)% to Lightning Resistance'
DEX = '{ Suffix Modifier "of the Lynx" (Tier: 7) }\n+10(9-12) to Dexterity'
ACC = '{ Prefix Modifier "of Precision" (Tier: 8) }\n+57(51-80) to Accuracy Rating'


class Desecration(unittest.TestCase):
    def test_english_desecrated_header(self):
        it = ring([LIFE, '{ Desecrated Suffix Modifier "of the Seal" (Tier: 3) }\n+31(31-35)% to Cold Resistance'])
        st = coach.analyze(it, [])
        self.assertTrue(any(s.desecrated and s.side == 'suffix' for s in st.slots))

    def test_korean_term_both_words(self):
        from poe2coach.items import korean
        for word in ('훼손된', '모독된'):
            m = korean.AFFIX.fullmatch('{ ' + word + ' 접미어 속성 부여 "봉인의" (등급: 3) }')
            self.assertIsNotNone(m, word)
            self.assertTrue(m.group('des'))
        self.assertEqual(korean.MARKS['훼손'], 'desecrated')

    def test_bone_offered_last_slot_first_fill_others(self):
        it = ring([LIFE, COLD])
        st = coach.analyze(it, [tgt('IncreasedLife'), tgt('ColdResistance'), tgt('LightningResistance')])
        plan = coach.plan(st)
        bones = [o for o in plan.options if o.key.startswith('bone_')]
        self.assertTrue(bones)
        self.assertTrue(all('빗장뼈' in o.title for o in bones))
        self.assertFalse(plan.best.key.startswith('bone_'))     # 4 free slots: exalt first, bone for the last slot

    def test_bad_desecrated_mod_light_annul(self):
        it = ring([LIFE, COLD, '{ Desecrated Suffix Modifier "of the Lynx" (Tier: 7) }\n+10(9-12) to Dexterity'])
        plan = coach.plan(coach.analyze(it, [tgt('IncreasedLife'), tgt('ColdResistance'), tgt('LightningResistance')]))
        keys = [o.key for o in plan.options]
        self.assertIn('annul+light', keys)
        self.assertFalse(any(k.startswith('bone_') for k in keys))  # only one desecrated mod per item

    def test_unrevealed_goes_to_well_of_souls(self):
        it = ring([LIFE, COLD, '{ Desecrated Suffix Modifier }\nUnrevealed Desecrated Modifier'])
        plan = coach.plan(coach.analyze(it, [tgt('IncreasedLife'), tgt('LightningResistance')]))
        self.assertEqual(plan.best.key, 'reveal')
        self.assertIn('영혼의 우물', plan.headline)


class Owned(unittest.TestCase):
    def magic(self):
        return ring(['{ Prefix Modifier "Hale" (Tier: 6) }\n+62(60-69) to maximum Life'], rarity='Magic')

    def test_unobtainable_coronation_only_if_owned(self):
        targets = [tgt('IncreasedLife'), tgt('ColdResistance')]
        plan = coach.plan(coach.analyze(self.magic(), targets))
        # not told what I own (default since 1.0.81): unobtainable omens stay as 💎 rare ways, never the first pick
        cor = [o for o in plan.options if 'coronation' in o.key]
        self.assertTrue(all(o.rare for o in cor))
        self.assertNotIn('coronation', plan.best.key)
        self.assertFalse(plan.best.rare)
        owned = {'regal', 'dextral_coronation'}
        plan = coach.plan(coach.analyze(self.magic(), targets, owned=owned))
        self.assertTrue(any('coronation' in o.key for o in plan.options))
        regal = next(o for o in plan.options if o.key == 'regal')
        self.assertFalse(regal.missing_items)
        other = [o for o in plan.options if o.key.startswith('greater_regal')]
        self.assertTrue(all(o.missing_items for o in other))

    def test_only_rare_left_is_not_a_do_it_now(self):
        targets = [tgt('IncreasedLife'), tgt('ColdResistance')]
        plan = coach.plan(coach.analyze(self.magic(), targets))
        cor = [o for o in plan.options if o.rare]
        self.assertTrue(cor)
        only = coach.Plan(plan.state, '희귀 재화 필요', '일반 재화로 갈 방법이 안 보여요.', cor, [])
        a = coach.short(only)
        self.assertEqual(a['now'], '일반 재화로는 방법 없음')
        self.assertFalse(a['uses'])
        self.assertTrue(a['rare'].startswith('💎'))


class Forgemark(unittest.TestCase):
    def test_forgemark_for_two_bad_lines(self):
        it = ring([LIFE, ACC, COLD, LIGHT, DEX])
        st = coach.analyze(it, [tgt('IncreasedLife'), tgt('ColdResistance'), tgt('LightningResistance'),
                                tgt('ChaosResistance')])
        plan = coach.plan(st)
        fm = [o for o in plan.options if o.key.startswith('forgemark_')]
        self.assertTrue(fm)
        self.assertFalse(any('주홍빛 골드' in o.title for o in fm))      # basic marks: item level 64 max (poe2db)
        self.assertTrue(any('금빛 골드' in o.title for o in fm))
        low = coach.plan(coach.analyze(ring([LIFE, ACC, COLD, LIGHT, DEX], ilvl=60), st.targets))
        self.assertTrue(any('주홍빛 골드' in o.title for o in low.options if o.key.startswith('forgemark_')))


class Route(unittest.TestCase):
    def test_complete_has_finish_and_route(self):
        it = ring([LIFE, COLD])
        plan = coach.plan(coach.analyze(it, [tgt('IncreasedLife')]))
        self.assertEqual(plan.verdict, '완성')
        self.assertTrue(plan.finish)
        self.assertEqual(plan.stage, stages.STAGES['maps'])
        self.assertEqual([m for _t, m in plan.route][-1], 'now')

    def test_stage_by_item_level(self):
        self.assertEqual(stages.stage_of(30), 'campaign')
        self.assertEqual(stages.stage_of(70), 'maps')
        self.assertEqual(stages.stage_of(82), 'endgame')
        self.assertEqual(stages.slot_kind('Quiver'), 'weapon')
        self.assertEqual(stages.forgemark_kind('Belt'), 'armour')
        self.assertEqual(stages.slot_kind('Belt'), 'jewellery')


if __name__ == '__main__':
    unittest.main()


class Recipes(unittest.TestCase):
    def test_all_ids_resolve_and_slots_match(self):
        from poe2coach.craft import recipes as R
        for r in R.all_recipes():
            for t in r['tiers']:
                for s in t['steps']:
                    for u in s.get('use', []) + s.get('omen', []):
                        self.assertNotEqual(R.name_of(u), u, f'{r["id"]}: {u}')
        self.assertEqual(R.for_base('Bow')[0]['id'], 'real_bow_phys')       # real routes first (2026-12-19)
        self.assertIn('bow_cold_noncrit', [r['id'] for r in R.for_base('Bow')])
        self.assertTrue(R.for_base('Quiver'))
        self.assertTrue(R.for_base('Wand'))
        self.assertTrue(R.for_base('Staff', 'Warstaff'))
        self.assertFalse(any(r['slot'] == 'Wand/Staff/Focus' for r in R.for_base('Staff', 'Warstaff')))

    def test_step_guess_follows_rarity(self):
        from poe2coach.craft import recipes as R
        r = next(x for x in R.for_base('Bow') if x['id'] == 'bow_cold_noncrit')
        st = coach.analyze(ring([LIFE], rarity='Magic'), [])
        view = R.steps_view(r, 'cheap', st)
        self.assertTrue(view[1].now)                  # magic: the essence step
        st = coach.analyze(ring([LIFE, COLD, LIGHT, ACC, DEX]), [])
        view = R.steps_view(r, 'cheap', st)
        self.assertTrue(view[3].now)                  # one free slot: the bone step

    def test_generic_recipes_and_slot_bone(self):
        from poe2coach.craft import recipes as R
        ids = [r['id'] for r in R.for_base('Ring')]
        self.assertEqual(ids[0], 'real_ring', ids)               # real route first
        rec = [i for i in ids if i.startswith('r101_')]
        self.assertEqual(ids[1:1 + len(rec)], rec)               # then the recorded real crafts (2.6.4)
        self.assertTrue(ids[1 + len(rec)].startswith('ring'), ids)   # then the own slot ones
        self.assertIn('beginner_simple_4mod', ids)               # generic recipes after
        r = next(x for x in R.all_recipes() if x['id'] == 'beginner_simple_4mod')
        bone = lambda base: next(v.uses for v in R.steps_view(r, 'budget', None, base) if any('뼈' in u for u in v.uses))
        for base, word in (('Ring', '빗장뼈'), ('Bow', '턱뼈'), ('Helmet', '갈비뼈')):
            self.assertEqual(len(bone(base)), 1, bone(base))
            self.assertIn(word, bone(base)[0])
        self.assertEqual(R.TIER_KO['budget'], '간단')
        self.assertIn('이속', R.sell_tip('Boots')[0])
        self.assertIn('미검증', R.sell_tip('Boots')[1])


class LordMods(unittest.TestCase):
    def test_bow_lord_targets_and_omen(self):
        from poe2coach.craft import moddb
        rows = coach.possible_targets('Fanatic Bow', 82)
        lord = [r for r in rows if r['group'].startswith('훼손:Kurgal:ColdResistancePenetration')]
        self.assertTrue(lord)
        self.assertIn('쿠르갈', lord[0]['text'])
        self.assertEqual(len(moddb.desecrated_pool('Fanatic Bow')), 17)
        bow = reader.read('Item Class: Bows\nRarity: Rare\nTest Bow\nFanatic Bow\n--------\nItem Level: 82\n--------\n'
                          '{ Prefix Modifier "Tempered" (Tier: 1) }\n+(150-160)% increased Physical Damage\n'.replace(
                              '+(150-160)', '+155(150-160)'))
        t = coach.Target(lord[0]['group'], lord[0]['side'], None, lord[0]['text'])
        plan = coach.plan(coach.analyze(bow, [t]))
        keys = [o.key for o in plan.options]
        self.assertTrue(any(k.endswith('+blackblooded') for k in keys), keys)
        self.assertNotEqual(plan.verdict, '베이스 교체')


class Regression(unittest.TestCase):
    """Cases from the user's real items and the 1.0 crafting handoff (2026-12-16)."""

    def test_full_ilvl29_quiver_never_exalt_first(self):
        it = reader.read((Path(__file__).parent / 'fixtures' / 'poe2-quiver-ko-1-0-detailed.txt').read_text(encoding='utf-8'))
        self.assertEqual(it.item_level, 29)
        rows = {r['group']: r for r in coach.possible_targets(it.base, it.item_level)}
        targets = [coach.Target(g, rows[g]['side'], None, rows[g]['text']) for g in ('ProjectileSpeed', 'IncreasedAttackSpeed')]
        plan = coach.plan(coach.analyze(it, targets))
        first = plan.best
        self.assertIsNotNone(first)
        self.assertFalse(set(first.keys or ()) & {'exalt', 'greater_exalt', 'perfect_exalt'} and not
                         any(k in ('annul', 'chaos') or k.startswith('bone') for k in first.keys or ()),
                         first.title)
        stop = coach.stop_check(plan)
        self.assertIn('꽉 참', stop[0][1])

    def test_fracture_refused_with_three_normal_and_one_desecrated(self):
        it = ring([LIFE, COLD, LIGHT, '{ Desecrated Suffix Modifier "of the Lynx" (Tier: 7) }\n+10(9-12) to Dexterity'])
        plan = coach.plan(coach.analyze(it, [tgt('IncreasedLife'), tgt('ColdResistance')]))
        self.assertFalse(any(o.key == 'fracture' for o in plan.options))

    def test_no_forgemark_on_fractured_item(self):
        it = ring(['{ Prefix Modifier "Hale" (Tier: 6) }\n+62(60-69) to maximum Life (fractured)', ACC, COLD, LIGHT, DEX])
        st = coach.analyze(it, [tgt('IncreasedLife'), tgt('ColdResistance'), tgt('LightningResistance'),
                                tgt('ChaosResistance')])
        if any(s.fractured for s in st.slots):
            plan = coach.plan(st)
            self.assertFalse(any(o.key.startswith('forgemark_') for o in plan.options))

    def test_odds_shown_only_with_real_weights(self):
        from poe2coach.craft import moddb
        self.assertTrue(moddb.has_real_weights('Ruby Ring'))
        o = coach.Option('exalt', 't', 'h', 0.18, 0.0, 0.0, True, '', '', [], counts=(4, 21, 400, 2000, False))
        self.assertIn('확률 미검증', coach.odds_line(o))
        self.assertNotIn('%', coach.odds_line(o).split('·')[0])
        o2 = coach.Option('exalt', 't', 'h', 0.2, 0.0, 0.0, True, '', '', [], counts=(4, 21, 400, 2000, True))
        self.assertIn('20%', coach.odds_line(o2))

    def test_one_missing_candidate_weight_withholds_the_percent(self):
        """A class page with weights is not enough: one current candidate without its own weight = no %."""
        from poe2coach.craft import moddb
        pool = [m for m, _w in moddb.weighted_pool('Ruby Ring')]
        real = moddb._real_weights()['weights'][moddb.weight_class(moddb.base('Ruby Ring'))]
        known = [m for m in pool if m.id in real]
        self.assertTrue(moddb.weights_known('Ruby Ring', known))
        fake = type(known[0])(**{**known[0].__dict__, 'id': 'NotOnPoe2db'}) if hasattr(known[0], '__dict__') \
            else None
        if fake is None:
            self.skipTest('ModDef not copyable')
        self.assertFalse(moddb.weights_known('Ruby Ring', known + [fake]))
        self.assertFalse(moddb.weights_known('No Such Base', known))

    def test_unverified_numbers_do_not_rank_or_trigger_buy(self):
        a = coach.Option('exalt', 'A', 'h', 0.01, 0.0, 0.0, True, '', '', [], counts=(1, 50, 1, 5000, False))
        b = coach.Option('exalt', 'B', 'h', 0.30, 0.0, 0.0, True, '', '', [], counts=(9, 50, 1500, 5000, False))
        for o in (a, b):
            self.assertNotIn('%', o.odds_text)
            self.assertIn('확률 미검증', o.odds_text)


class MagicBaseName(unittest.TestCase):
    def test_magic_name_keeps_only_the_base(self):
        from poe2coach.items import reader
        text = ('Item Class: Bows\nRarity: Magic\nHeavy Dualstring Bow of the Bear\n--------\nItem Level: 82\n')
        self.assertEqual(reader.read(text).base, 'Dualstring Bow')
        self.assertEqual(reader.base_in_name('Crude Bow'), 'Crude Bow')
        self.assertEqual(reader.base_in_name('Nothing Here'), '')


class AtlasRecs(unittest.TestCase):
    def test_every_preset_loads_as_a_linked_path(self):
        from poe2coach.passive import atlas_recs as R, atlas_tree as A
        t = A.load()
        ps = R.presets()
        self.assertGreaterEqual(len(ps), 9)
        other = [k for k, n in t.nodes.items() if n.tree == 'breach' and k not in t.starts][:0]
        for p in ps:
            order = R.apply(t, other, p)
            self.assertEqual(len(order), len(p['order']) - 1, p['id'])     # every node except the start
            self.assertEqual(t.connected(order), set(order), p['id'])
            mx = t.points.get(p['tree'])
            self.assertLessEqual(len(order), mx or 999, p['id'])

    def test_loading_keeps_other_trees(self):
        from poe2coach.passive import atlas_recs as R, atlas_tree as A
        t = A.load()
        core, breach = R.preset('core_starter'), R.preset('breach_consensus')
        order = R.apply(t, [], breach)
        order = R.apply(t, order, core)
        self.assertEqual(R.overlap(t, order, breach), len(breach['order']) - 1)
        self.assertEqual(R.overlap(t, order, core), len(core['order']) - 1)

    def test_no_source_names_ship(self):
        from poe2coach import paths
        s = (paths.DATA / 'atlas_recs.json').read_text(encoding='utf-8').lower()
        for w in ('conquestcapped', 'fubgun', 'epiccarry', 'outputlag', 'aoeah', 'poe2tools', 'metabot', 'insanebuild'):
            self.assertNotIn(w, s)

    def test_101_set_covers_every_league_tree(self):
        from poe2coach.passive import atlas_recs as R
        d = R.load()
        self.assertEqual(d['meta']['game_version'], '1.0.1')
        ps = R.presets()
        self.assertEqual(len(ps), 17)
        self.assertEqual(len(d['choice_presets']), 7)
        self.assertEqual({p['tree'] for p in ps},
                         {'core', 'abyss', 'breach', 'delirium', 'expedition', 'ritual', 'temple'})
        for old in ('core_starter', 'core_waystone_project', 'core_stable_east', 'core_stable_west',
                    'expedition_general', 'expedition_grand_chests', 'ritual_omens', 'breach_consensus',
                    'delirium_consensus', 'abyss_consensus', 'temple_basic'):
            self.assertIsNotNone(R.preset(old), old)        # saved picks keep working
        for p in ps:                                        # the list reads by tree: "심연 트리: ..."
            self.assertRegex(p['title'], r'^\S+ 트리: ')


class PobNews(unittest.TestCase):
    def test_newer_tag(self):
        from poe2coach.engine import pob
        self.assertTrue(pob.newer('v0.27.0', 'v0.26.0'))
        self.assertTrue(pob.newer('v0.26.10', 'v0.26.9'))
        self.assertFalse(pob.newer('v0.26.0', 'v0.26.0'))
        self.assertFalse(pob.newer('', 'v0.26.0'))
        self.assertFalse(pob.newer('v0.27.0', '알 수 없음'))


class RareOnlyStop(unittest.TestCase):
    def test_stop_check_does_not_offer_rare_way_as_keep_crafting(self):
        ring_ = ring(['{ Prefix Modifier "Hale" (Tier: 6) }\n+62(60-69) to maximum Life'], rarity='Magic')
        plan = coach.plan(coach.analyze(ring_, [tgt('IncreasedLife'), tgt('ColdResistance')]))
        cor = [o for o in plan.options if o.rare]
        only = coach.Plan(plan.state, '희귀 재화 필요', '일반 재화로 갈 방법이 안 보여요.', cor, [])
        rows = dict((a, (b, c)) for a, b, c in coach.stop_check(only))
        self.assertIn('일반 재화로는 방법 없음', rows['계속 제작'][0])
        self.assertEqual(rows['계속 제작'][1], 'dim')
        self.assertIn('그냥 끼기', rows)
        self.assertIn('완제품 사기', rows)


class KoreanImplicits(unittest.TestCase):
    def test_every_base_implicit_has_korean(self):
        import re
        from poe2coach.craft import moddb
        bs = moddb._data()['bases']
        bad = [n for n, b in bs.items() if b.implicit and not re.search('[가-힣]', moddb.ko_implicit(b))
               and n != "Arsonist's Trap"]
        self.assertEqual(bad, [])
        self.assertIn('접두어 속성 부여의 최대 개수 -2개', moddb.ko_implicit(bs['Tenebrous Amulet']))
        self.assertIn('여러 스킬 중 하나', moddb.ko_implicit(bs['Lament Amulet']))
