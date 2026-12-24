"""Home 2026-12-24: reward price tags stayed over the map after the expedition window closed. They now go away
on the first NEW click or Esc after they appear (key state only, no new screen read). Review 18fdbfd: a quick
new press right after they appear must count; a button held since before must not until it is let go."""
import sys
import time
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'app'))

from poe2coach.win import price_tags as P  # noqa: E402

L, R, ESC = 0x01, 0x02, 0x1B


class FakeRoot:
    def after_cancel(self, job):
        pass


def st(down=(), since=()):
    return {vk: (vk in down, vk in since) for vk in (L, R, ESC)}


class Close(unittest.TestCase):
    def tags(self, at_show, ticks):
        t = P.PriceTags.__new__(P.PriceTags)
        t.root, t.pool, t._job, t._pending, t.token = FakeRoot(), [], None, None, 0
        seq = iter([at_show] + ticks)
        t.states = lambda: next(seq, st())
        t.shown = True
        t.shown_at = time.monotonic()
        t._held = {vk for vk, (d, _s) in t.states().items() if d}      # what show() does
        return t

    def run_ticks(self, t, n):
        for _ in range(n):
            t.tick()

    def test_quick_new_click_hides_at_once(self):
        t = self.tags(st(), [st(), st(since=[L])])        # +80 ms nothing, +160 ms a fresh click
        self.run_ticks(t, 2)
        self.assertFalse(t.shown)

    def test_esc_hides(self):
        t = self.tags(st(), [st(down=[ESC])])
        t.tick()
        self.assertFalse(t.shown)

    def test_button_held_before_counts_only_after_release(self):
        t = self.tags(st(down=[L]), [st(down=[L]), st(down=[L], since=[L]), st(), st()])
        self.run_ticks(t, 4)
        self.assertTrue(t.shown)                          # held from before, then let go: still up
        t.states = lambda: st(down=[L])                   # a new press
        t.tick()
        self.assertFalse(t.shown)

    def test_nothing_pressed_stays(self):
        t = self.tags(st(), [st()] * 10)
        self.run_ticks(t, 10)
        self.assertTrue(t.shown)

    def test_no_screen_read_in_tick(self):
        src = Path(P.__file__).read_text(encoding='utf-8')
        body = src[src.index('def begin'):src.index('def _window')]
        self.assertNotIn('grab', body)
        self.assertNotIn('ocr', body)


class WhileReading(unittest.TestCase):
    """Review 4a3af22: Esc / a click / leaving the game while F6's picture is still being priced means the window
    is gone: the late answer is not shown, and an old press never shows over a newer one."""
    def tags(self, seq):
        t = P.PriceTags.__new__(P.PriceTags)
        t.root, t.pool, t._job, t.shown, t._held, t.token, t._pending = FakeRoot(), [], None, False, set(), 0, None
        it = iter(seq)
        t.states = lambda: next(it, st())
        return t

    def test_esc_while_reading_drops_the_answer(self):
        t = self.tags([st(), st(), st(down=[ESC]), st()])
        tok = t.begin()
        t.tick()
        self.assertTrue(t.still_wanted(tok))
        t.tick()
        self.assertFalse(t.still_wanted(tok))

    def test_nothing_pressed_shows(self):
        t = self.tags([st()] * 5)
        tok = t.begin()
        for _ in range(4):
            t.tick()
        self.assertTrue(t.still_wanted(tok))
        t.done(tok)
        self.assertIsNone(t._pending)

    def test_held_f6_click_ignored_until_released(self):
        t = self.tags([st(down=[L]), st(down=[L]), st(), st(down=[L])])
        tok = t.begin()
        t.tick()
        t.tick()
        self.assertTrue(t.still_wanted(tok))
        t.tick()
        self.assertFalse(t.still_wanted(tok))

    def test_newer_press_wins(self):
        t = self.tags([st()] * 4)
        old = t.begin()
        new = t.begin()
        self.assertFalse(t.still_wanted(old))
        self.assertTrue(t.still_wanted(new))

    def test_left_the_game(self):
        t = self.tags([st()] * 3)
        tok = t.begin()
        t.cancel_pending('game left the front')
        self.assertFalse(t.still_wanted(tok))


if __name__ == '__main__':
    unittest.main()
