"""Keep a small secret (the GitHub key for PC sync) on this PC only, locked to this Windows user (DPAPI).

The key is never written to settings.json, logs, the synced data or the repo. Another Windows user or another PC
cannot read the file. Off Windows (tests) the file is only readable by the owner.
"""
from __future__ import annotations

import base64
import os
import sys
from pathlib import Path

from .. import paths

FILE = 'sync_key.dat'


def _path() -> Path:
    return paths.user_dir() / FILE


if sys.platform == 'win32':
    import ctypes
    from ctypes import wintypes

    class _Blob(ctypes.Structure):
        _fields_ = [('cbData', wintypes.DWORD), ('pbData', ctypes.POINTER(ctypes.c_char))]

    def _blob(data: bytes):
        buf = ctypes.create_string_buffer(data, len(data))
        return _Blob(len(data), ctypes.cast(buf, ctypes.POINTER(ctypes.c_char))), buf

    def _protect(data: bytes) -> bytes:
        crypt = ctypes.windll.crypt32
        inp, _keep = _blob(data)
        out = _Blob()
        if not crypt.CryptProtectData(ctypes.byref(inp), 'POE2Coach sync', None, None, None, 0, ctypes.byref(out)):
            raise OSError('CryptProtectData failed')
        try:
            return ctypes.string_at(out.pbData, out.cbData)
        finally:
            ctypes.windll.kernel32.LocalFree(out.pbData)

    def _unprotect(data: bytes) -> bytes:
        crypt = ctypes.windll.crypt32
        inp, _keep = _blob(data)
        out = _Blob()
        if not crypt.CryptUnprotectData(ctypes.byref(inp), None, None, None, None, 0, ctypes.byref(out)):
            raise OSError('CryptUnprotectData failed')
        try:
            return ctypes.string_at(out.pbData, out.cbData)
        finally:
            ctypes.windll.kernel32.LocalFree(out.pbData)
else:
    def _protect(data: bytes) -> bytes:
        return b'plain:' + base64.b64encode(data)

    def _unprotect(data: bytes) -> bytes:
        if not data.startswith(b'plain:'):
            raise OSError('not readable here')
        return base64.b64decode(data[6:])


def save(secret: str):
    p = _path()
    tmp = p.with_suffix('.tmp')
    tmp.write_bytes(_protect(secret.encode('utf-8')))
    try:
        os.chmod(tmp, 0o600)
    except OSError:
        pass
    tmp.replace(p)


def load() -> str:
    try:
        return _unprotect(_path().read_bytes()).decode('utf-8')
    except (OSError, ValueError):
        return ''


def clear():
    try:
        _path().unlink()
    except OSError:
        pass
