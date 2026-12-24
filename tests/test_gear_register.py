"""F7 -> my gear -> build, end to end (home 1.8.9: register() was never called since 1.1.2, so "내 장비를 빌드에
적용" always said there was no gear)."""
import os
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'app'))

try:
    import tkinter as tk
    _r = tk.Tk()
    _r.destroy()
    HAS_TK = True
except Exception:
    HAS_TK = False

FIX = Path(__file__).resolve().parent / 'fixtures' / 'deadeye-10div-t15.code'
COPY = {s: f'Item Class: {c}\nRarity: Rare\n{n}\n{b}\n--------\nItem Level: 80\n--------\n+80 to maximum Life\n'
           '+35% to Cold Resistance\n'
        for s, c, n, b in (('Helmet', 'Helmets', 'Storm Crown', 'Sorcerous Tiara'),
                           ('Boots', 'Boots', 'Dread Stride', 'Quickslip Shoes'),
                           ('Gloves', 'Gloves', 'Grim Grasp', 'Vaal Wraps'), ('Belt', 'Belts', 'Rage Cord', 'Long Belt'))}


@unittest.skipUnless(HAS_TK, 'no display')
class RegisterGear(unittest.TestCase):
    def setUp(self):
        self.old = os.environ.get('LOCALAPPDATA')
        os.environ['LOCALAPPDATA'] = tempfile.mkdtemp()
        from tkinter import messagebox
        from poe2coach.ui import common
        from poe2coach.build import pob_code
        self.mb = messagebox
        self._yes, self._info, self._warn = messagebox.askyesno, messagebox.showinfo, messagebox.showwarning
        self.asked = []
        messagebox.askyesno = lambda *a, **k: (self.asked.append(a), True)[1]
        messagebox.showinfo = messagebox.showwarning = lambda *a, **k: self.asked.append(a)
        self.root = tk.Tk()
        self.st = common.AppState(self.root)
        xml = pob_code.decode(FIX.read_text(encoding='utf-8').strip())
        self.st.set_build(xml, pob_code.summary(xml))
        from poe2coach.ui.page_item import ItemPage
        self.page = ItemPage(self.root, self.st)
        self.root.update()

    def tearDown(self):
        self.mb.askyesno, self.mb.showinfo, self.mb.showwarning = self._yes, self._info, self._warn
        self.root.destroy()
        if self.old is None:
            os.environ.pop('LOCALAPPDATA', None)
        else:
            os.environ['LOCALAPPDATA'] = self.old

    def test_f7_while_registering_saves_and_applies(self):
        from poe2coach import gear_store
        self.page.registering.set(True)
        self.page.receive(COPY['Helmet'])
        self.page.receive(COPY['Boots'])
        self.assertEqual(set(gear_store.load()), {'Helmet', 'Boots'})
        self.page.apply_gear()
        self.assertEqual(sorted(self.st.gear_slots), ['Boots', 'Helmet'])

    def test_not_registering_or_window_click_saves_nothing(self):
        from poe2coach import gear_store
        self.page.receive(COPY['Helmet'])            # registering off
        self.assertEqual(gear_store.load(), {})
        self.page.registering.set(True)
        self.page._picked('Helmet')                             # only looking at a window slot
        self.assertEqual(gear_store.load(), {})

    def test_evaluating_never_fills_a_slot(self):
        """home 2026-12-24: an item picked up in the field and evaluated showed up in the equipment window."""
        from poe2coach import gear_store
        for s in ('Helmet', 'Gloves', 'Belt'):
            self.page.receive(COPY[s])               # registering off = evaluate only
        self.assertEqual(gear_store.load(), {})
        self.assertEqual(self.page.window, {})
        self.assertEqual(self.page.recent[0].strip(), COPY['Belt'].strip())     # newest first, in its own list
        self.assertEqual(len(self.page.recent), 3)
        self.page._open_recent(COPY['Helmet'])                   # looking again changes nothing
        self.assertEqual(self.page.window, {})
        self.assertEqual(gear_store.load(), {})

    def test_registering_fills_slot_and_window(self):
        from poe2coach import gear_store
        self.page.registering.set(True)
        self.page.receive(COPY['Helmet'])
        self.assertEqual(set(self.page.window), {'Helmet'})
        self.assertEqual(set(gear_store.load()), {'Helmet'})
        self.assertTrue(self.page.doll.owner.get('Helmet'))

    def test_old_window_items_move_to_recent(self):
        """Items an older version put in the window without registering leave it; registered ones stay."""
        from poe2coach import gear_store
        from poe2coach.ui import page_item
        gear_store.put('Helmet', COPY['Helmet'], 'Storm Crown')
        keep, rec, moved = page_item.tidy_window({'Helmet': COPY['Helmet'], 'Boots': COPY['Boots']}, [])
        self.assertEqual(keep, {'Helmet': COPY['Helmet']})
        self.assertEqual(rec, [COPY['Boots']])
        self.assertEqual(moved, 1)
        self.assertEqual(set(gear_store.load()), {'Helmet'})       # registered gear untouched

if __name__ == '__main__':
    unittest.main()
