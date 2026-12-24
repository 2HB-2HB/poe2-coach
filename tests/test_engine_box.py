"""Home 2026-12-25: the build tab's PoB2 engine box takes room while there's nothing to do. It hides when the
engine works and is the newest PoB2, and shows when it fails or a newer PoB2 is out."""
import os
import sys
import tempfile
import tkinter as tk
import unittest
from pathlib import Path
from types import SimpleNamespace

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'app'))
os.environ.setdefault('LOCALAPPDATA', tempfile.mkdtemp())

from tkinter import ttk  # noqa: E402

from poe2coach.ui import page_build  # noqa: E402


class EngineBox(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        try:
            cls.root = tk.Tk()
        except tk.TclError:
            raise unittest.SkipTest('no display')

    @classmethod
    def tearDownClass(cls):
        cls.root.destroy()

    def page(self, engine_ok):
        pg = SimpleNamespace()
        frame = ttk.Frame(self.root)
        frame.pack()
        vis = ttk.Frame(frame)
        vis.pack()
        pg.eng_box = ttk.LabelFrame(frame, text='PoB2')
        pg.eng_box.pack(side='bottom', before=vis)
        pg._eng_before = vis
        pg.state = SimpleNamespace(engine_ok=engine_ok, settings=SimpleNamespace(), status=lambda m: None)
        pg._engine_box = page_build.BuildPage._engine_box.__get__(pg)
        return pg

    def test_hide_and_show(self):
        pg = self.page(True)
        pg._engine_box(False)
        self.assertEqual(pg.eng_box.winfo_manager(), '')
        pg._engine_box(True)
        self.assertEqual(pg.eng_box.winfo_manager(), 'pack')

    def test_news_newest_hides_newer_shows(self):
        pg = self.page(True)
        pg.pob_btn = ttk.Button(self.root)
        pg.engine_var = tk.StringVar(self.root, value='사용 가능')
        import datetime
        pg.state.settings = SimpleNamespace(pob_latest='v0.28.0', pob_latest_day=datetime.date.today().isoformat())
        eng = SimpleNamespace(version=lambda: 'v0.28.0')
        page_build.BuildPage._pob_news(pg, eng)
        self.assertEqual(pg.eng_box.winfo_manager(), '')
        pg.state.settings.pob_latest = 'v0.29.0'
        page_build.BuildPage._pob_news(pg, eng)
        self.assertEqual(pg.eng_box.winfo_manager(), 'pack')


if __name__ == '__main__':
    unittest.main()
