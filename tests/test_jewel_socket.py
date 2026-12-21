"""Jewel sockets on the passive tree (user screenshot 2026-12-21): Korean name, typo-tolerant search, the
build's jewel shown on the socket."""
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'app'))
sys.path.insert(0, str(Path(__file__).resolve().parent))

from poe2coach.build import pob_code  # noqa: E402

FIX = Path(__file__).resolve().parent / 'fixtures'


class Sockets(unittest.TestCase):
    def test_names_and_search(self):
        from test_overlay_align import load_tree
        t = load_tree()
        if t is None:
            raise unittest.SkipTest('no tree file')
        socks = [n for n in t.nodes.values() if n.socket]
        self.assertGreater(len(socks), 20)
        self.assertTrue(all(n.label == '주얼 소켓' for n in socks))
        for q in ('soket', 'socket', '소켓', '쥬얼', '주얼', 'jewl'):
            found = t.find(q)
            self.assertTrue(found and all(n.socket for n in found), q)
        self.assertEqual([n.label for n in t.find('원소 조정')][:1], ['원소 조종'])   # one-letter typo

    def test_build_jewels_parsed(self):
        b = pob_code.summary(pob_code.decode((FIX / 'deadeye-10div-t15.code').read_text().strip()))
        self.assertEqual(set(b.jewels), {'31683', '32671', '36634'})
        self.assertIn('Emerald', b.jewels['31683'].text)


if __name__ == '__main__':
    unittest.main()
