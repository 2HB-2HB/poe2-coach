"""2.7.3 (user "쥬얼도 등록하게끔해줘"): a jewel copied from the game registers like the rest of my gear: it goes
into a passive-tree socket of the build (the build's own jewel there is replaced in the calculation), every line
is kept, and it lives in gear_store so the home -> work sync carries it."""
import os
import sys
import tempfile
import unittest
import xml.etree.ElementTree as ET
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'app'))
os.environ['LOCALAPPDATA'] = tempfile.mkdtemp(prefix='poe2coach-test-')

from poe2coach import evaluate, gear_store          # noqa: E402
from poe2coach.build import pob_code                 # noqa: E402
from poe2coach.items import reader                   # noqa: E402

JEWEL = ('아이템 종류: 주얼\n아이템 희귀도: 희귀\n둠 별\n루비\n--------\n아이템 레벨: 80\n--------\n'
         '최대 생명력 4% 증가\n화염 저항 +12%\n--------\n패시브 스킬 트리의 할당된 주얼 소켓에 장착합니다.\n')
CODE = (ROOT / 'tests' / 'fixtures' / 'deadeye-10div-t15.code').read_text(encoding='utf-8').strip()


class Jewel(unittest.TestCase):
    def setUp(self):
        os.environ['LOCALAPPDATA'] = tempfile.mkdtemp(prefix='poe2coach-test-')

    def test_read_as_jewel(self):
        ev = evaluate.read(JEWEL)
        self.assertTrue(ev.jewel)
        self.assertEqual(ev.slots, [])
        self.assertEqual(ev.unknown, [])

    def test_slot_pick_and_apply(self):
        xml = pob_code.decode(CODE)
        s = pob_code.summary(xml)
        socks = sorted(s.jewels)
        key = gear_store.jewel_slot(socks, JEWEL, set())
        self.assertEqual(key, f'Jewel {socks[0]}')
        gear_store.put(key, JEWEL, '둠 별')
        self.assertEqual(gear_store.jewel_slot(socks, JEWEL, set()), f'Jewel {socks[1]}')   # next free socket
        out, put, bad = gear_store.apply(xml)
        self.assertIn(key, put)
        self.assertEqual(bad, [])
        root = ET.fromstring(out)
        by_id = {it.get('id'): it.text for it in root.iter('Item')}
        sock = next(so for so in root.iter('Socket') if so.get('nodeId') == socks[0])
        self.assertIn('Ruby', by_id[sock.get('itemId')])
        self.assertIn('increased maximum Life', by_id[sock.get('itemId')])
        self.assertIn(socks[0], pob_code.summary(out).jewels)

    def test_no_socket_is_kept_loose_not_calculated(self):
        key = gear_store.jewel_slot([], JEWEL, set())
        self.assertEqual(key, 'Jewel ?1')
        gear_store.put(key, JEWEL, '둠 별')
        xml = pob_code.decode(CODE)
        out, put, _bad = gear_store.apply(xml)
        self.assertEqual(put, [])
        self.assertIn(key, gear_store.load())                       # kept for later
        self.assertTrue(gear_store.is_jewel_slot(key))

    def test_socket_not_taken_is_not_applied(self):
        gear_store.put('Jewel 999999', JEWEL, '둠 별')
        _out, put, _bad = gear_store.apply(pob_code.decode(CODE))
        self.assertNotIn('Jewel 999999', put)

    def test_full_sockets_never_overwrite_after_a_new_round(self):
        # review 2026-12-29 08:20: A in the only socket, register toggled (new round), B must not replace A
        a = JEWEL
        b = JEWEL.replace('둠 별', '빛 조각').replace('화염 저항 +12%', '냉기 저항 +15%')
        key = gear_store.jewel_slot(['100'], a, set())
        gear_store.put(key, a, 'A')
        key_b = gear_store.jewel_slot(['100'], b, set())          # fresh round, as after a restart
        self.assertEqual(key_b, 'Jewel ?1')
        gear_store.put(key_b, b, 'B')
        d = gear_store.load()
        self.assertEqual(d['Jewel 100']['text'], a)               # A still saved, untouched
        self.assertEqual(d['Jewel ?1']['text'], b)

    def test_untranslated_lines_are_counted(self):
        # review 2026-12-29 07:47: a line left out of the calculation is said when gear is applied
        odd = JEWEL.replace('화염 저항 +12%', '화염 저항 +12%\n코치가 모르는 신비한 옵션 3')
        gear_store.put('Jewel 100', odd, 'A')
        gear_store.put('Jewel 200', JEWEL, 'B')
        self.assertEqual(gear_store.partial(), {'Jewel 100': 1})
        self.assertEqual(gear_store.partial(['Jewel 200']), {})

    def test_same_name_unique_keeps_the_build_spot(self):
        socks = ['100', '200']
        uniq = JEWEL.replace('아이템 희귀도: 희귀\n둠 별', '아이템 희귀도: 희귀\n특별한 별')
        self.assertEqual(gear_store.jewel_slot(socks, uniq, set(), {'200': '특별한 별'}), 'Jewel 200')


class Page(unittest.TestCase):
    def setUp(self):
        import tkinter as tk
        os.environ['LOCALAPPDATA'] = tempfile.mkdtemp()
        try:
            self.root = tk.Tk()
        except tk.TclError:
            self.skipTest('no display')
        from poe2coach.ui.app import App
        self.app = App(self.root)

    def tearDown(self):
        root = getattr(self, 'root', None)
        if root is not None:
            root.destroy()

    def test_register_from_the_item_tab(self):
        xml = pob_code.decode(CODE)
        self.app.state.set_build(xml, pob_code.summary(xml), gear=False)
        p = self.app.pages['아이템 평가']
        p.registering.set(True)
        p.inp.set(JEWEL)
        p.run()
        g = gear_store.load()
        keys = [k for k in g if gear_store.is_jewel_slot(k)]
        self.assertEqual(len(keys), 1)
        self.assertTrue(gear_store.JEWEL.match(keys[0]))
        self.assertEqual(len(p.jewels.rows), 1)
        self.assertTrue(p.jewels.rows[0][2])                       # placed in a taken socket


if __name__ == '__main__':
    unittest.main()
