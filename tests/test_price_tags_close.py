"""Home 2026-12-24: reward price tags stayed over the map after the expedition window closed. They now go away
on the first click or Esc after they appear (key state only, no new screen read)."""
import sys
import time
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'app'))

from poe2coach.win import price_tags as P  # noqa: E402


class FakeRoot:
    def after_cancel(self, job):
        pass


class Close(unittest.TestCase):
    def tags(self, presses):
        t = P.PriceTags.__new__(P.PriceTags)
        t.root, t.pool, t._job = FakeRoot(), [], None
        seq = iter(presses)
        t.pressed = lambda: next(seq, False)
        t.shown, t.shown_at = True, time.monotonic() - 1.0
        return t

    def test_click_or_esc_hides(self):
        t = self.tags([False, False, True])
        t.tick()
        t.tick()
        self.assertTrue(t.shown)
        t.tick()
        self.assertFalse(t.shown)

    def test_the_f6_press_itself_does_not_hide(self):
        t = self.tags([True])
        t.shown_at = time.monotonic()                 # just shown
        t.tick()
        self.assertTrue(t.shown)

    def test_no_screen_read_in_tick(self):
        src = Path(P.__file__).read_text(encoding='utf-8')
        body = src[src.index('def tick'):src.index('def ensure')]
        self.assertNotIn('grab', body)
        self.assertNotIn('ocr', body)


if __name__ == '__main__':
    unittest.main()
