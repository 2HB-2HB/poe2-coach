"""Make a copy of Path of Building 2's Lua source that stock LuaJIT can run (Linux tests only).

    python3 tools/luajit_compat.py <official pob2 folder> <out folder> [lua-utf8.so]

PoB2 v0.28+ needs the lua-utf8 C module (Windows: runtime/lua-utf8.dll). On Linux build it from starwing/luautf8
(MIT): gcc -O2 -shared -fPIC -I<luajit headers> lutf8lib.c -o lua-utf8.so, and pass it as the third argument.

PoB2 ships its own LuaJIT (runtime/lua51.dll) with a few extras the stock one lacks:
    a += 1 (also -= *= /= %= ^= ..=)      ->  a = a + (1)
    a?.b   (nil-safe field)              ->  (a or {}).b
    continue (inside loops)              ->  goto continue_N  with  ::continue_N::  before the loop's end
    const x = ...                        ->  local x = ...
    |a, b| -> expr                       ->  function(a, b) return expr end
The Windows app never uses this: it runs PoB2 with PoB2's own lua51.dll. Only the test runs here need it.
The copy keeps every other byte; files without these extras are copied as they are.
"""
from __future__ import annotations

import re
import shutil
import sys
from pathlib import Path

TOKEN = re.compile(r'''
    (?P<lcomment>--\[(?P<eq1>=*)\[.*?\](?P=eq1)\])
  | (?P<comment>--[^\n]*)
  | (?P<lstring>\[(?P<eq2>=*)\[.*?\](?P=eq2)\])
  | (?P<string>"(?:\\.|[^"\\\n])*"|'(?:\\.|[^'\\\n])*')
  | (?P<name>[A-Za-z_]\w*)
  | (?P<number>0[xX][0-9a-fA-F.]+|\d+\.?\d*(?:[eE][+-]?\d+)?|\.\d+(?:[eE][+-]?\d+)?)
  | (?P<nl>\n)
  | (?P<op>\.\.\.|\.\.=|\.\.|::|==|~=|<=|>=|\+=|-=|\*=|/=|%=|\^=|\?\.|\?\[|[^\n])
''', re.S | re.X)

COMPOUND = {'+=': '+', '-=': '-', '*=': '*', '/=': '/', '%=': '%', '^=': '^', '..=': '..'}
STOP = {'end', 'else', 'elseif', 'until', 'then', 'do', 'local', 'return', 'if', 'for', 'while', 'repeat', 'function',
        'break', 'goto'}


def tokens(src):
    out = []
    for m in TOKEN.finditer(src):
        kind = m.lastgroup
        if kind in ('eq1', 'eq2'):
            kind = 'lcomment' if m.group('lcomment') else 'lstring'
        t = m.group(0)
        if kind == 'op' and t in (' ', '\t', '\r'):
            continue
        out.append((kind, t, m.start(), m.end()))
    return out


def code(toks):
    return [t for t in toks if t[0] not in ('comment', 'lcomment')]


def prefix_start(toks, i):
    """Index of the first token of the prefix expression that ends at toks[i] (Name / a.b / a[x] / f(x) / (e))."""
    j = i
    while j >= 0:
        kind, t = toks[j][0], toks[j][1]
        if t in (')', ']'):
            close, open_ = t, '(' if t == ')' else '['
            depth = 0
            while j >= 0:
                if toks[j][1] == close:
                    depth += 1
                elif toks[j][1] == open_:
                    depth -= 1
                    if depth == 0:
                        break
                j -= 1
            # "(expr)" alone or f(...) / a[...]: keep walking if a name / ) / ] comes right before
            if j > 0 and (toks[j - 1][0] in ('name', 'string') and toks[j - 1][1] not in STOP
                          or toks[j - 1][1] in (')', ']')):
                j -= 1
                continue
        elif kind == 'name' and t not in STOP and t not in ('and', 'or', 'not', 'in', 'nil', 'true', 'false'):
            pass
        else:
            return j + 1
        if j > 0 and toks[j - 1][1] in ('.', ':'):
            j -= 2
            continue
        return j
    return 0


def rhs_end(toks, i, src):
    """Index after the last token of the expression that starts at toks[i] (ends at a newline / ; / end / else ...
    at bracket depth 0)."""
    depth = 0
    j = i
    while j < len(toks):
        kind, t = toks[j][0], toks[j][1]
        if kind == 'nl' and depth == 0:
            return j
        if t in ('(', '[', '{'):
            depth += 1
        elif t in (')', ']', '}'):
            if depth == 0:
                return j
            depth -= 1
        elif depth == 0 and (t == ';' or kind == 'name' and t in ('end', 'else', 'elseif', 'until', 'local',
                                                                    'return', 'break')):
            return j
        j += 1
    return j


def fix_compound(src):
    while True:
        toks = [t for t in tokens(src) if t[0] not in ('comment', 'lcomment')]
        at = next((k for k, t in enumerate(toks) if t[0] == 'op' and t[1] in COMPOUND), None)
        if at is None:
            return src
        s = prefix_start(toks, at - 1)
        e = rhs_end(toks, at + 1, src)
        lhs = src[toks[s][2]:toks[at - 1][3]]
        rhs = src[toks[at + 1][2]:toks[e - 1][3]]
        new = f'{lhs} = {lhs} {COMPOUND[toks[at][1]]} ({rhs})'
        src = src[:toks[s][2]] + new + src[toks[e - 1][3]:]


def fix_safe_nav(src):
    while True:
        toks = [t for t in tokens(src) if t[0] not in ('comment', 'lcomment', 'nl')]
        at = next((k for k, t in enumerate(toks) if t[0] == 'op' and t[1] in ('?.', '?[')), None)
        if at is None:
            return src
        s = prefix_start(toks, at - 1)
        inner = src[toks[s][2]:toks[at - 1][3]]
        nxt = toks[at + 1][1] if at + 1 < len(toks) else ''
        if toks[at][1] == '?[':
            src = src[:toks[s][2]] + f'({inner} or {{}})[' + src[toks[at][3]:]
        elif nxt == '[':                                  # a?.[k]
            src = src[:toks[s][2]] + f'({inner} or {{}})' + src[toks[at][3]:]
        elif nxt == ':':                                  # a?.:m(...): nil-safe method call -> nil
            src = src[:toks[s][2]] + f'({inner} or __pob_nil)' + src[toks[at][3]:]
            if '__pob_nil = ' not in src:
                src = ('local __pob_nil = setmetatable({}, {__index = function() return function() return nil end end}) '
                       + src)
        else:
            src = src[:toks[s][2]] + f'({inner} or {{}}).' + src[toks[at][3]:]


def fix_continue(src):
    stack, pending, inserts, n, prev = [], False, [], 0, None
    for kind, t, a, b in tokens(src):
        if kind != 'name':
            if kind not in ('comment', 'lcomment', 'nl'):
                prev = t
            continue
        if t in ('for', 'while'):
            pending = True
        elif t == 'do':
            stack.append(['loop' if pending else 'do', None])
            pending = False
        elif t in ('if', 'function'):
            stack.append([t, None])
        elif t == 'repeat':
            stack.append(['repeat', None])
        elif t in ('end', 'until'):
            fr = stack.pop()
            if fr[1]:
                inserts.append((a, f'::{fr[1]}:: '))
        elif t == 'continue' and prev not in ('goto', '::'):
            for fr in reversed(stack):
                if fr[0] in ('loop', 'repeat'):
                    if not fr[1]:
                        n += 1
                        fr[1] = f'continue_{n}'
                    inserts.append((a, ('goto', fr[1])))
                    break
        prev = t
    for pos, what in sorted(inserts, key=lambda x: -x[0]):
        if isinstance(what, tuple):
            src = src[:pos] + 'goto ' + what[1] + src[pos + len('continue'):]
        else:
            src = src[:pos] + what + src[pos:]
    return src


def fix_const(src):
    toks = [t for t in tokens(src) if t[0] not in ('comment', 'lcomment', 'nl')]
    for k in range(len(toks) - 2, -1, -1):
        if toks[k][0] == 'name' and toks[k][1] == 'const' and toks[k + 1][0] == 'name':
            src = src[:toks[k][2]] + 'local' + src[toks[k][3]:]
    return src


def fix_lambda(src):
    while True:
        toks = [t for t in tokens(src) if t[0] not in ('comment', 'lcomment')]
        at = None
        for k, t in enumerate(toks):
            if t[1] == '|':
                j = k + 1
                while j < len(toks) and (toks[j][0] == 'name' or toks[j][1] == ','):
                    j += 1
                if j + 2 < len(toks) and toks[j][1] == '|' and toks[j + 1][1] == '-' and toks[j + 2][1] == '>':
                    at = (k, j)
                    break
        if at is None:
            return src
        k, j = at
        args = src[toks[k][3]:toks[j][2]].strip()
        body = j + 3
        depth, e = 0, body
        while e < len(toks):
            t = toks[e][1]
            if t in ('(', '[', '{'):
                depth += 1
            elif t in (')', ']', '}'):
                if depth == 0:
                    break
                depth -= 1
            elif depth == 0 and (t == ',' or toks[e][0] == 'nl'):
                break
            e += 1
        expr = src[toks[body][2]:toks[e - 1][3]]
        src = src[:toks[k][2]] + f'function({args}) return {expr} end' + src[toks[e - 1][3]:]


def convert(src: str) -> str:
    if not re.search(r'\+=|-=|\*=|/=|%=|\^=|\.\.=|\?\.|\?\[|\bcontinue\b|\bconst\b|\|', src):
        return src
    return fix_lambda(fix_const(fix_continue(fix_safe_nav(fix_compound(src)))))


def main(src_dir: Path, out_dir: Path, utf8_so: Path | None = None):
    if out_dir.exists():
        shutil.rmtree(out_dir)
    shutil.copytree(src_dir, out_dir)
    if utf8_so:
        shutil.copy2(utf8_so, out_dir / 'runtime' / 'lua-utf8.so')
    changed = 0
    for p in (out_dir / 'src').rglob('*.lua'):
        if 'Export' in p.parts or 'spec' in p.parts:
            continue
        text = p.read_text(encoding='utf-8', errors='surrogateescape')
        new = convert(text)
        if new != text:
            p.write_text(new, encoding='utf-8', errors='surrogateescape')
            changed += 1
    print(changed, 'files changed ->', out_dir)


if __name__ == '__main__':
    main(Path(sys.argv[1]), Path(sys.argv[2]), Path(sys.argv[3]) if len(sys.argv) > 3 else None)
