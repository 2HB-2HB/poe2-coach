"""Windows only: load PoB2's own lua51.dll and run the bridge script.

Started by engine.pob as: python -I dll_worker.py <lua51.dll> <bridge.lua>, with cwd = PoB2 src.
"""
import ctypes
import os
import sys
from pathlib import Path


def main(dll, script):
    import msvcrt
    for fd in (0, 1):                    # binary pipes: lengths in the request must stay exact
        msvcrt.setmode(fd, os.O_BINARY)
    lib_path = Path(dll)
    with os.add_dll_directory(str(lib_path.parent)):
        lib = ctypes.CDLL(str(lib_path))
        p = ctypes.c_void_p
        lib.luaL_newstate.restype = p
        lib.luaL_openlibs.argtypes = [p]
        lib.luaL_loadbuffer.argtypes = [p, ctypes.c_char_p, ctypes.c_size_t, ctypes.c_char_p]
        lib.lua_pcall.argtypes = [p, ctypes.c_int, ctypes.c_int, ctypes.c_int]
        lib.lua_close.argtypes = [p]
        lib.lua_tolstring.argtypes = [p, ctypes.c_int, ctypes.c_void_p]
        lib.lua_tolstring.restype = ctypes.c_char_p
        state = lib.luaL_newstate()
        if not state:
            return 1
        try:
            lib.luaL_openlibs(state)
            data = Path(script).read_bytes()
            if lib.luaL_loadbuffer(state, data, len(data), b'@bridge.lua'):
                _report(lib, state)
                return 2
            rc = int(lib.lua_pcall(state, 0, 0, 0))
            if rc:
                _report(lib, state)
            return rc
        finally:
            lib.lua_close(state)


def _report(lib, state):
    msg = lib.lua_tolstring(state, -1, None)
    sys.stderr.write('Lua error: ' + (msg or b'?').decode('utf-8', 'replace') + '\n')
    sys.stderr.flush()


if __name__ == '__main__':
    if os.name != 'nt' or len(sys.argv) != 3:
        raise SystemExit('Windows PoB2 worker only')
    raise SystemExit(main(sys.argv[1], sys.argv[2]))
