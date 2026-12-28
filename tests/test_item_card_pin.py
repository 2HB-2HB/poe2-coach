"""User 2026-12-28: Alt pins the item card (hold, or tap until the next tap); in the pinned card a line with a game
keyword ("비취의 유산") is underlined and hovering it shows the game's own explanation. No keyword = no card."""
import os
import sys
import tempfile
import time
import types
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'app'))


class Find(unittest.TestCase):
    def test_game_keywords_only(self):
        from poe2coach.ui import keyword_tip as K
        got = K.find('비취의 유산')
        self.assertEqual(got[0][0], '비취의 유산')
        self.assertIn('+2000', got[0][1]['ko_text'])
        self.assertEqual([k for k, _ in K.find('최대 생명력 4% 증가')], [])
        # the monster modifier "Fire Resistant" (also 화염 저항 in Korean) must not explain a player's line
        self.assertNotIn('Fire Resistant', [e['en'] for _k, e in K.find('화염 저항 +12%')])
        self.assertEqual([k for k, _ in K.find('회피를 +100')], ['회피'])          # a particle may follow
        self.assertEqual([k for k, _ in K.find('회피율')], [])                     # not part of another word


class Pin(unittest.TestCase):
    def setUp(self):
        import tkinter as tk
        os.environ['LOCALAPPDATA'] = tempfile.mkdtemp()
        try:
            self.root = tk.Tk()
        except tk.TclError:
            self.skipTest('no display')

    def tearDown(self):
        self.root.destroy()

    def _tip(self):
        from poe2coach.ui.paperdoll import ItemTip
        f = __import__('tkinter').Frame(self.root)
        f.pack()
        tip = ItemTip(f)
        item = types.SimpleNamespace(text='Rarity: UNIQUE\nCoach Belt\nHeavy Belt\n--------\nLegacy of Jade\n')
        tip.show('Belt', item, 100, 100)
        self.root.update()
        return tip

    def test_hold_and_tap(self):
        tip = self._tip()
        self.assertIsNotNone(tip.win)
        tip._alt_press()
        self.assertTrue(tip.pinned)
        tip.hide()                                   # mouse left the slot: stays while pinned
        self.assertIsNotNone(tip.win)
        tip.show('Ring', types.SimpleNamespace(text='Rarity: RARE\nX\nY\n'), 1, 1)
        self.assertEqual(tip.key, 'Belt')            # other slots don't replace a pinned card
        tip._alt_down -= 1                           # held 1 s, then let go: closes like the game
        tip._alt_release()
        self.assertIsNone(tip.win)
        tip = self._tip()
        tip._alt_press()
        tip._alt_release()                           # a tap: stays pinned
        self.assertTrue(tip.pinned and tip.sticky)
        tip.hide()
        self.assertIsNotNone(tip.win)
        tip._alt_press()                             # next tap lets go
        self.assertIsNone(tip.win)
        self.assertFalse(tip.pinned)

    def test_new_items_close_a_pinned_card(self):
        from poe2coach.ui.paperdoll import Paperdoll
        doll = Paperdoll(self.root)
        doll.pack()
        item = types.SimpleNamespace(text='Rarity: RARE\nX\nVaal Wraps\n--------\n+10 to maximum Life\n')
        doll.tip.show('Gloves', item, 10, 10)
        doll.tip._alt_press()
        doll.tip._alt_release()
        self.assertTrue(doll.tip.pinned)
        doll.set({})
        self.assertIsNone(doll.tip.win)
        self.assertFalse(doll.tip.pinned)

    def test_focus_leaving_the_coach_unpins_sticky(self):
        tip = self._tip()
        tip._alt_press()
        tip._alt_release()
        top = tip.owner.winfo_toplevel()
        orig = top.focus_get
        top.focus_get = lambda: None                 # another program has the keyboard
        try:
            tip._focus_out(types.SimpleNamespace(widget=top), top)
            self.root.after(100)
            self.root.update()
            time.sleep(0.1)
            self.root.update()
        finally:
            top.focus_get = orig
        self.assertIsNone(tip.win)

    def test_has_mod_lines_are_shown(self):
        from poe2coach.ui.paperdoll import item_lines
        rows = [t for t, _k in item_lines('Rarity: UNIQUE\nX\nY\nHas Alt Variant: true\n--------\n'
                                          'Has no Attribute Requirements\n+10 to maximum Life\n')]
        self.assertTrue(any('Attribute' in r or '능력치' in r or '요구' in r for r in rows), rows)
        self.assertFalse(any('Alt Variant' in r for r in rows))

    def test_escape_and_click_unpin(self):
        tip = self._tip()
        tip._alt_press()
        tip._alt_release()
        tip.unpin()                                  # Esc / click outside call this
        self.assertIsNone(tip.win)

    def test_underlined_line_shows_game_text(self):
        import tkinter as tk
        from poe2coach.ui import keyword_tip as K
        tip = self._tip()
        box = tip.win.winfo_children()[0]
        labs = [w for w in box.winfo_children() if isinstance(w, tk.Label)]
        jade = [w for w in labs if w.cget('text') == '비취의 유산']
        if not jade:
            self.skipTest('line not translated here')
        self.assertIn('underline', str(jade[0].cget('font')))
        tip._alt_press()
        tip._alt_release()
        tip.kw.show(K.find('비취의 유산'), jade[0])
        self.root.update()
        texts = [w.cget('text') for w in tip.kw.win.winfo_children()[0].winfo_children() if isinstance(w, tk.Label)]
        self.assertTrue(any('+2000' in t for t in texts))
        self.assertIn(K.SOURCE, texts)


if __name__ == '__main__':
    unittest.main()
