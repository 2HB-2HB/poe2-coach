"""A small interpreter for the NSIS commands KeepPrevEngine uses, run on real folders with failures injected.

The installer only runs on Windows, so the tests run the function's own text from installer/poe2coach.nsi here:
Push/Pop/Exch/StrCpy/Call, LogicLib ${If}/${AndIf}/${OrIf}/${IfNot}/... chains (evaluated left to right, as
LogicLib does), ${FileExists}, ${Errors} (reading it clears the flag, like IfErrors), ClearErrors, CreateDirectory,
CopyFiles, Rename, RMDir /r, Goto/labels, Return and Abort (review 16037d8: a failure matrix, not string order).
"""
import re
import shutil
from pathlib import Path


class Aborted(Exception):
    pass


class Killed(Exception):
    pass


def functions(nsi_text: str) -> dict:
    out, cur, name = {}, None, None
    for raw in nsi_text.splitlines():
        line = raw.split(';', 1)[0].strip() if not raw.strip().startswith('MessageBox') else raw.strip()
        if line.startswith('Function '):
            name, cur = line.split()[1], []
        elif line == 'FunctionEnd' and cur is not None:
            out[name], cur = cur, None
        elif cur is not None and line:
            cur.append(line)
    return out


class Sim:
    """fail_rename / fail_copy: 1-based numbers of the Rename / CopyFiles calls that fail (the copy leaves half a
    folder). kill_at: stop (like a killed process) before the n-th change to the disk."""

    def __init__(self, nsi_text: str, instdir: Path, fail_rename=(), fail_copy=(), kill_at=None, update=0):
        self.fns = functions(nsi_text)
        self.v = {'INSTDIR': str(instdir), 'UPDATE': str(update)}
        self.stack, self.err = [], False
        self.fail_rename, self.fail_copy, self.kill_at = set(fail_rename), set(fail_copy), kill_at
        self.n_rename = self.n_copy = self.n_ops = 0

    # ---- helpers
    def sub(self, s):
        s = s.strip().strip('"')
        s = re.sub(r'\$(INSTDIR|UPDATE|R\d)', lambda m: self.v.get(m.group(1), ''), s)
        return s.replace('\\', '/')

    def op(self):
        self.n_ops += 1
        if self.kill_at is not None and self.n_ops >= self.kill_at:
            raise Killed()

    def test(self, cond):
        cond = cond.strip()
        m = re.fullmatch(r'\$\{FileExists\}\s+"(.+)"', cond)
        if m:
            p = self.sub(m.group(1))
            if p.endswith('/*.*'):
                return Path(p[:-4]).is_dir()
            return Path(p).exists()
        if cond == '${Errors}':
            e, self.err = self.err, False
            return e
        m = re.fullmatch(r'(\S+)\s*(==|!=|=)\s*(\S+)', cond)
        if m:
            a, b = self.sub(m.group(1)), self.sub(m.group(3))
            return (a == b) if m.group(2) in ('==', '=') else (a != b)
        raise ValueError(cond)

    # ---- run
    def call(self, name):
        return self.run(self.fns[name])

    def run(self, lines):
        labels = {l[:-1]: i for i, l in enumerate(lines) if re.fullmatch(r'\w+:', l)}
        i = 0
        while i < len(lines):
            line = lines[i]
            m = re.match(r'\$\{(If|IfNot)\}\s+(.*)', line)
            if m:
                val = self.test(m.group(2)) != (m.group(1) == 'IfNot')
                j = i + 1
                while True:                                   # the And/Or chain right under it
                    c = re.match(r'\$\{(AndIf|AndIfNot|OrIf|OrIfNot)\}\s+(.*)', lines[j])
                    if not c:
                        break
                    kind = c.group(1)
                    if kind.startswith('And'):
                        val = val and (self.test(c.group(2)) != kind.endswith('Not'))
                    else:
                        val = val or (self.test(c.group(2)) != kind.endswith('Not'))
                    j += 1
                if val:
                    i = j
                else:
                    i = self._skip(lines, j)                  # to just after ${Else} or ${EndIf}
                continue
            if line == '${Else}':                             # reached from the true branch: jump past EndIf
                i = self._end(lines, i + 1) + 1
                continue
            if line == '${EndIf}' or re.fullmatch(r'\w+:', line):
                i += 1
                continue
            word, _, rest = line.partition(' ')
            if word == 'Goto':
                i = labels[rest.strip()] + 1
                continue
            if word == 'Return':
                return
            if word == 'Abort':
                raise Aborted()
            self.do(word, rest)
            i += 1

    def _end(self, lines, i):
        depth = 0
        while True:
            l = lines[i]
            if re.match(r'\$\{(If|IfNot)\}', l):
                depth += 1
            elif l == '${EndIf}':
                if depth == 0:
                    return i
                depth -= 1
            i += 1

    def _skip(self, lines, i):
        depth = 0
        while True:
            l = lines[i]
            if re.match(r'\$\{(If|IfNot)\}', l):
                depth += 1
            elif l == '${EndIf}':
                if depth == 0:
                    return i + 1
                depth -= 1
            elif l == '${Else}' and depth == 0:
                return i + 1
            i += 1

    def do(self, word, rest):
        args = re.findall(r'"[^"]*"|\S+', rest)
        if word == 'Push':
            self.stack.append(self.sub(args[0]))
        elif word == 'Pop':
            self.v[args[0][1:]] = self.stack.pop()
        elif word == 'Exch':
            k = args[0][1:]
            self.v[k], self.stack[-1] = self.stack[-1], self.v.get(k, '')
        elif word == 'StrCpy':
            self.v[args[0][1:]] = self.sub(args[1])
        elif word == 'Call':
            self.call(args[0])
        elif word == 'ClearErrors':
            self.err = False
        elif word == 'CreateDirectory':
            self.op()
            Path(self.sub(args[0])).mkdir(parents=True, exist_ok=True)
        elif word == 'RMDir':
            self.op()
            shutil.rmtree(self.sub(args[-1]), ignore_errors=True)
        elif word == 'Rename':
            self.op()
            self.n_rename += 1
            a, b = Path(self.sub(args[0])), Path(self.sub(args[1]))
            if self.n_rename in self.fail_rename or not a.exists() or b.exists():
                self.err = True
            else:
                a.rename(b)
        elif word == 'CopyFiles':
            self.op()
            self.n_copy += 1
            src, dst = self.sub(args[-2]), Path(self.sub(args[-1]))
            src = Path(src[:-4] if src.endswith('/*.*') else src)
            files = sorted(p for p in src.rglob('*') if p.is_file())
            if self.n_copy in self.fail_copy:
                files, self.err = files[:len(files) // 2], True
            for f in files:
                t = dst / f.relative_to(src)
                t.parent.mkdir(parents=True, exist_ok=True)
                shutil.copy2(f, t)
        elif word in ('MessageBox', 'ExecShell', 'SetShellVarContext'):
            pass
        else:
            raise ValueError(f'unknown command {word}')
