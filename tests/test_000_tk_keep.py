"""Loaded first by discovery: keeps every Tk root alive until the run ends.

A destroyed root that is only reachable through garbage cycles can be freed by the cyclic GC while a background
thread is allocating; Tcl then aborts the whole run ("Tcl_AsyncDelete: async handler deleted by the wrong thread",
exit 134). Holding a reference means the interpreter is never freed off the main thread."""
import tkinter
import unittest

_ROOTS = []
_orig_init = tkinter.Tk.__init__


def _keep_init(self, *a, **k):
    _orig_init(self, *a, **k)
    _ROOTS.append(self)


if not getattr(tkinter.Tk.__init__, '_keeps_roots', False):
    _keep_init._keeps_roots = True
    tkinter.Tk.__init__ = _keep_init


class KeepRoots(unittest.TestCase):
    def test_hook_installed(self):
        self.assertTrue(getattr(tkinter.Tk.__init__, '_keeps_roots', False))
