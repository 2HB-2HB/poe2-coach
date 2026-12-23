import sys
import time
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'app'))

try:
    import tkinter as tk
    _root = tk.Tk()
    _root.destroy()
    HAS_TK = True
except Exception:
    HAS_TK = False


@unittest.skipUnless(HAS_TK, 'no display')
class HoverCard(unittest.TestCase):
    def test_card_hides_when_pointer_leaves_the_item_inside_the_canvas(self):
        from poe2coach.ui.page_tips import _Scroll
        r = tk.Tk()
        r.geometry('600x400')
        try:
            def draw(c, w):
                c.create_rectangle(10, 10, 100, 60, fill='red', tags='g')
                c.tag_bind('g', '<Motion>', lambda e: v.show_tip(e, [('hi', 'gold')]))
                return 400
            v = _Scroll(r, draw)
            v.pack(fill='both', expand=True)

            def pump():
                for _ in range(10):
                    r.update()
                    time.sleep(0.02)
            pump()
            v.c.event_generate('<Motion>', x=50, y=30, warp=True)
            pump()
            self.assertTrue(v.tip.winfo_ismapped())
            v.c.event_generate('<Motion>', x=300, y=300, warp=True)
            pump()
            self.assertFalse(v.tip.winfo_ismapped())
        finally:
            r.destroy()


if __name__ == '__main__':
    unittest.main()
