"""Home 2026-12-24: F6 on an alt (Shadow · Infiltrator 62) put level 62 onto the Ranger build. The panel line
"레벨 62 인필트레이터" tells who is on screen; a different class/ascendancy never changes the loaded build."""
import sys
import unittest
from pathlib import Path
from types import SimpleNamespace

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'app'))

from poe2coach import builds_store as B  # noqa: E402

PANEL = '캐릭터이름\n레벨 62 인필트레이터\n남은 모든 것\nConquerors of Wraeclast 리그\n힘 209\n민첩 90'


class Who(unittest.TestCase):
    def test_panel_line(self):
        self.assertEqual(B.who_from_text(PANEL), {'class': 'Shadow', 'asc': 'Infiltrator'})
        self.assertEqual(B.level_from_text(PANEL), 62)

    def test_squashed_ocr_and_english(self):
        self.assertEqual(B.who_from_text('레벨62 인필 트레이터'), {'class': 'Shadow', 'asc': 'Infiltrator'})
        self.assertEqual(B.who_from_text('Level 67 Deadeye'), {'class': 'Ranger', 'asc': 'Deadeye'})
        self.assertEqual(B.who_from_text('레벨 12 레인저'), {'class': 'Ranger', 'asc': None})
        self.assertEqual(B.who_from_text('레벨 40 위치헌터'), {'class': 'Mercenary', 'asc': 'Witchhunter'})

    def test_unsure_is_none(self):
        self.assertIsNone(B.who_from_text('레벨 62'))
        self.assertIsNone(B.who_from_text('요구 사항: 레벨 45, 민첩 80'))
        self.assertIsNone(B.who_from_text('레벨 62 인필트레이터\n레벨 70 데드아이'))     # select screen list
        self.assertIsNone(B.who_from_text(''))

    def test_other_character(self):
        ranger = SimpleNamespace(class_name='Ranger', ascendancy='Deadeye')
        self.assertTrue(B.other_character({'class': 'Shadow', 'asc': 'Infiltrator'}, ranger))
        self.assertTrue(B.other_character({'class': 'Ranger', 'asc': 'Pathfinder'}, ranger))
        self.assertFalse(B.other_character({'class': 'Ranger', 'asc': 'Deadeye'}, ranger))
        self.assertFalse(B.other_character({'class': 'Ranger', 'asc': None}, ranger))
        self.assertFalse(B.other_character(None, ranger))
        self.assertFalse(B.other_character({'class': 'Shadow', 'asc': None}, None))
        self.assertFalse(B.other_character({'class': 'Ranger', 'asc': 'Deadeye'},
                                           SimpleNamespace(class_name='Ranger', ascendancy='None')))

    def test_official_names(self):
        self.assertEqual(B.asc_kr('Infiltrator'), '인필트레이터')
        self.assertEqual(len(B.ascendancies()), 26)


class WhoSlips(unittest.TestCase):
    """Home 2026-12-27: "레벨 82 애컬라이트 오브 차율라" (Monk) read as level only."""

    def test_long_names_with_one_ocr_slip(self):
        monk = {'class': 'Monk', 'asc': 'Acolyte of Chayula'}
        for t in ('레벨 82 애컬라이트 오브 차율라', '레벨 82 애컬라이트 오브 차을라', '레벨 82 에컬라이트오브차율라 미궁 은신처',
                  '레벨 82 애컬라이트 오브'):
            self.assertEqual(B.who_from_text(t), monk, t)

    def test_short_or_cut_names_stay_unsure(self):
        self.assertIsNone(B.who_from_text('레벨 62 데드아0'))
        self.assertIsNone(B.who_from_text('레벨 82 디사이플'))
        self.assertIsNone(B.who_from_text('레벨 82 스피'))

    def test_every_official_name_reads_itself(self):
        for en, v in B.ascendancies().items():
            self.assertEqual(B.who_from_text('레벨 50 ' + v['kr']), {'class': v['class'], 'asc': en}, en)


class NearCutWholeCheck(unittest.TestCase):
    def run_check(self, whole):
        from poe2coach.ui import app as appmod
        seen = []
        app = SimpleNamespace(_f6_seq=3, root=None, state=SimpleNamespace(settings=SimpleNamespace(ocr_language='ko')),
                              _whole_text=lambda shot, ctx, lang: whole, _whole_rows=lambda shot: [],
                              _level_found=lambda ctx, lv: seen.append((lv, app._lv_text)))
        app._press_stale = lambda seq, what: appmod.App._press_stale(app, seq, what)
        old = appmod.run_bg
        appmod.run_bg = lambda root, work, done, fail=None, **k: done(work())
        try:
            appmod.App._level_whole_check(app, None, ('shot',), '레벨 82', 82, 3, lambda: True)
        finally:
            appmod.run_bg = old
        return seen

    def test_whole_picture_names_the_character(self):
        whole = '캐릭터\n레벨 82 애컬라이트 오브 차율라\n미궁 은신처'
        self.assertEqual(self.run_check(whole), [(82, whole)])

    def test_other_level_in_whole_is_not_used(self):
        self.assertEqual(self.run_check('레벨 70 데드아이'), [(82, '레벨 82')])


class AppPath(unittest.TestCase):
    def test_level_kept_on_other_character(self):
        from poe2coach.ui import app as A
        calls, cards = [], []
        fake = SimpleNamespace()
        fake.state = SimpleNamespace(build=SimpleNamespace(class_name='Ranger', ascendancy='Deadeye'),
                                     settings=SimpleNamespace(advice_card=True, build_is_mine=True), status=lambda m: calls.append(m))
        fake.pages = {'빌드': SimpleNamespace(set_char_level=lambda lv, source='': calls.append(('set', lv)) or 't',
                                             offer_level=lambda lv: calls.append(('offer', lv)))}
        fake.card = SimpleNamespace(show=lambda ctx, rows, t: cards.append(rows))
        fake._other_character = A.App._other_character.__get__(fake)
        fake._panel_rows = A.App._panel_rows.__get__(fake)
        fake._lv_text = PANEL
        A.App._level_found(fake, None, 62)
        self.assertNotIn(('set', 62), calls)
        self.assertEqual(cards[0][0][0], '다른 캐릭터예요')
        self.assertTrue(any('인필트레이터' in r[0] for r in cards[0]))
        fake._lv_text = '레벨 62 데드아이'
        A.App._level_found(fake, None, 62)
        self.assertIn(('set', 62), calls)
        fake._lv_text = '레벨 62'                                # only the number: offered, nothing written
        A.App._level_found(fake, None, 63)
        self.assertNotIn(('set', 63), calls)
        self.assertIn(('offer', 63), calls)
        fake.state.build = None                                  # no character at all yet: nothing to spoil
        fake._lv_text = '레벨 64'
        A.App._level_found(fake, None, 64)
        self.assertIn(('set', 64), calls)


class Characters(unittest.TestCase):
    """Each character (class/ascendancy) keeps its own level and registered gear; the Ranger's records stay."""
    def setUp(self):
        import tempfile
        from poe2coach import paths, gear_store
        self.tmp = Path(tempfile.mkdtemp())
        self._ud = paths.user_dir
        paths.user_dir = lambda: self.tmp
        self._owner = gear_store._OWNER
        gear_store._OWNER = None

    def tearDown(self):
        from poe2coach import paths, gear_store
        paths.user_dir = self._ud
        gear_store._OWNER = self._owner

    def state(self, level):
        from poe2coach.ui.common import AppState
        st = AppState.__new__(AppState)
        st.settings = SimpleNamespace(char_level=level, use_my_gear=False, build_is_mine=True, save=lambda: None)
        st.app, st.listeners = None, []
        return st

    def summary(self, cls, asc):
        return SimpleNamespace(class_name=cls, ascendancy=asc)

    def test_switch_keeps_each_level_and_gear(self):
        from poe2coach import gear_store, chars
        (self.tmp / 'gear.json').write_text('{"Helmet": {"text": "ranger helm", "name": "h"}}', encoding='utf-8')
        st = self.state(67)
        st.set_build(None, self.summary('Ranger', 'Deadeye'))
        self.assertEqual(gear_store.load()['Helmet']['text'], 'ranger helm')      # old gear stays the Ranger's
        self.assertEqual(chars.level_of('Ranger/Deadeye'), 67)
        st.set_build(None, self.summary('Shadow', 'Infiltrator'))
        self.assertEqual(st.settings.char_level, 0)                              # new character: unknown
        self.assertEqual(gear_store.load(), {})                                  # no Ranger gear on the alt
        gear_store.put('Helmet', 'alt helm')
        chars.set_level(gear_store.owner(), 62)
        st.settings.char_level = 62
        st.set_build(None, self.summary('Ranger', 'Deadeye'))
        self.assertEqual(st.settings.char_level, 67)
        self.assertEqual(gear_store.load()['Helmet']['text'], 'ranger helm')
        self.assertEqual(gear_store.load(gear_store.DEFAULT)['Helmet']['text'], 'ranger helm')   # sync's view
        st.set_build(None, self.summary('Shadow', 'Infiltrator'))
        self.assertEqual((st.settings.char_level, gear_store.load()['Helmet']['text']), (62, 'alt helm'))

    def test_early_stage_without_ascendancy_is_the_same_character(self):
        from poe2coach import gear_store, chars
        st = self.state(67)
        st.set_build(None, self.summary('Ranger', 'Deadeye'))
        st.set_build(None, self.summary('Ranger', 'None'))                       # lvl 1-14 stage file
        self.assertEqual((gear_store.owner(), st.settings.char_level), ('Ranger/Deadeye', 67))
        st.set_build(None, self.summary('Shadow', ''))                           # alt before its ascendancy
        chars.set_level(gear_store.owner(), 20)
        gear_store.put('Boots', 'alt boots')
        st.settings.char_level = 20
        st.set_build(None, self.summary('Shadow', 'Infiltrator'))               # took it: same record, same gear
        self.assertEqual(gear_store.owner(), 'Shadow/Infiltrator')
        self.assertEqual(st.settings.char_level, 20)
        self.assertEqual(gear_store.load()['Boots']['text'], 'alt boots')
        self.assertNotIn('Shadow/', chars.load())

    def test_reference_build_first_never_takes_old_records(self):
        """Review 8371c88: a Shadow guide opened before the Ranger must not take the old gear.json or level."""
        from poe2coach import gear_store, chars
        (self.tmp / 'gear.json').write_text('{"Helmet": {"text": "ranger helm", "name": "h"}}', encoding='utf-8')
        st = self.state(67)
        st.settings.build_is_mine = False
        st.set_build(None, self.summary('Shadow', 'Infiltrator'))               # a guide, looked at
        self.assertIsNone(gear_store.first_owner())
        self.assertEqual(chars.load(), {})
        self.assertEqual(st.settings.char_level, 67)
        st.settings.build_is_mine = True
        st.set_build(None, self.summary('Ranger', 'Deadeye'))                   # my Ranger
        self.assertEqual(gear_store.first_owner(), 'Ranger/Deadeye')
        self.assertEqual(gear_store.load()['Helmet']['text'], 'ranger helm')
        self.assertEqual(chars.level_of('Ranger/Deadeye'), 67)
        self.assertTrue((self.tmp / 'gear.before-2.1.7.json').is_file())         # untouched backup
        st.settings.build_is_mine = False
        st.set_build(None, self.summary('Witch', 'Lich'))                       # another guide later
        self.assertEqual((gear_store.owner(), st.settings.char_level), ('Ranger/Deadeye', 67))

    def test_wrong_first_owner_can_be_fixed(self):
        from poe2coach import gear_store
        (self.tmp / 'gear.json').write_text('{"Helmet": {"text": "ranger helm", "name": "h"}}', encoding='utf-8')
        st = self.state(62)
        st.set_build(None, self.summary('Shadow', 'Infiltrator'))               # 2.1.6 took it wrongly
        st.set_build(None, self.summary('Ranger', 'Deadeye'))
        gear_store.put('Boots', 'ranger boots (new file)')
        self.assertEqual(gear_store.claim_default(), 'Ranger/Deadeye')
        self.assertEqual(gear_store.load()['Helmet']['text'], 'ranger helm')
        self.assertTrue((self.tmp / 'gear_ranger_deadeye.before-claim.json').is_file())   # kept, not deleted

    def test_sync_never_mixes_first_owners(self):
        from poe2coach import gear_store, sync
        (self.tmp / 'gear.json').write_text('{"Helmet": {"text": "ranger helm", "name": "h"}}', encoding='utf-8')
        st = self.state(67)
        st.set_build(None, self.summary('Ranger', 'Deadeye'))
        out = sync.collect()
        self.assertEqual(out['gear/Helmet']['owner'], 'Ranger/Deadeye')
        sync.apply({'gear/Helmet': {'text': 'shadow helm', 'name': 'h', 'owner': 'Shadow/Infiltrator'},
                    'gear/Boots': None})
        self.assertEqual(gear_store.load(gear_store.DEFAULT)['Helmet']['text'], 'ranger helm')
        sync.apply({'gear/Helmet': {'text': 'new ranger helm', 'name': 'h', 'owner': 'Ranger/Deadeye'}})
        got = gear_store.load(gear_store.DEFAULT)['Helmet']
        self.assertEqual(got['text'], 'new ranger helm')
        self.assertNotIn('owner', got)

    def test_sync_needs_the_other_pcs_owner(self):
        from poe2coach import gear_store, sync
        (self.tmp / 'gear.json').write_text('{"Helmet": {"text": "ranger helm", "name": "h"}}', encoding='utf-8')
        st = self.state(67)
        st.set_build(None, self.summary('Ranger', 'Deadeye'))
        self.assertEqual(sync.collect()['meta/gear_owner'], 'Ranger/Deadeye')
        for owner in (None, 'Shadow/Infiltrator'):               # older coach / another first character
            sync.apply({'gear/Helmet': None}, remote_owner=owner)     # a removal only
            sync.apply({'gear/Boots': {'text': 'b', 'name': 'b'}}, remote_owner=owner)
            self.assertEqual(sorted(gear_store.load(gear_store.DEFAULT)), ['Helmet'])
        sync.apply({'gear/Helmet': None}, remote_owner='Ranger/Deadeye')
        self.assertEqual(gear_store.load(gear_store.DEFAULT), {})

    def test_f6_switches_to_the_alts_build(self):
        from poe2coach.ui import app as A
        from poe2coach import chars, builds_store
        bid = builds_store.save_code('code', 'alt build')
        d = chars.load()
        d['Shadow/Infiltrator'] = {'level': 50, 'build': bid, 'seen': 1}
        chars._save(d)
        opened, cards = [], []
        fake = SimpleNamespace()
        fake.state = SimpleNamespace(build=SimpleNamespace(class_name='Ranger', ascendancy='Deadeye'),
                                     settings=SimpleNamespace(advice_card=True, build_is_mine=True), status=lambda m: None)
        fake.pages = {'빌드': SimpleNamespace(open_saved=lambda b, auto_calc=False: opened.append(b),
                                             set_char_level=lambda *a, **k: self.fail('Ranger level touched'))}
        fake.card = SimpleNamespace(show=lambda ctx, rows, t: cards.append(rows))
        fake._other_character = A.App._other_character.__get__(fake)
        fake._panel_rows = A.App._panel_rows.__get__(fake)
        fake._lv_text = PANEL
        A.App._level_found(fake, None, 62)
        self.assertEqual(opened, [bid])
        self.assertEqual(chars.level_of('Shadow/Infiltrator'), 62)
        self.assertEqual(cards[0][0][0], '캐릭터를 바꿨어요')


if __name__ == '__main__':
    unittest.main()
