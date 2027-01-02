"""Run the official Path of Building 2 calculation code without its window.

Layout of a PoB2 folder (what we ship, or what "PoB2 업데이트" downloads):
    <root>/src/HeadlessWrapper.lua ...   official PoB2 Lua source
    <root>/runtime/lua/...               PoB2's Lua libraries (dkjson etc.)
    <root>/runtime/lua51.dll             PoB2's own LuaJIT build (Windows)
    <root>/runtime/lua-utf8.dll

On Windows the bridge runs in a separate Python process that loads PoB2's lua51.dll.
On other systems a LuaJIT executable with PoB2's syntax extensions must be given
(only used by the automated tests).
"""
from __future__ import annotations

import hashlib
import io
import json
import math
import os
import re
import shutil
import subprocess
import sys
import tempfile
import urllib.request
import zipfile
from dataclasses import dataclass
from pathlib import Path

MARKER = 'POE2_COACH_RESULT_V2 '

# what a usable engine folder holds (Engine.check); the installer's IsWholeEngine and the app's "이전 엔진으로"
# use the same lists, so a folder is kept, restored or offered only if it would pass this check (review f17a2ac)
ENGINE_FILES = ('src/HeadlessWrapper.lua', 'src/Launch.lua', 'src/Modules/Main.lua', 'src/Modules/CalcOffence.lua',
                'runtime/lua/dkjson.lua')
ENGINE_DIRS = ('src/TreeData/1_0',)
WINDOWS_FILES = ('runtime/lua51.dll',)          # Windows only: elsewhere a LuaJIT path is given instead


def whole_engine(root: Path, windows: bool | None = None) -> bool:
    root = Path(root)
    files = ENGINE_FILES + (WINDOWS_FILES if (os.name == 'nt' if windows is None else windows) else ())
    return all((root / f).is_file() for f in files) and all((root / d).is_dir() for d in ENGINE_DIRS)
BRIDGE = Path(__file__).with_name('bridge.lua')
PINNED_TAG = 'v0.28.0'
REPO = 'PathOfBuildingCommunity/PathOfBuilding-PoE2'
# Official runtime DLLs of PoB2 v0.25.0 - v0.28.0 (same files; checked against the GitHub repository).
KNOWN_DLLS = {
    'lua51.dll': {'b11ad41b03d7aabe379fc38c1a490cfc53d7ab7d4d99c5bfadbbb27c09883e29'},
    'lua-utf8.dll': {'5f731810915f3ee060ea9de81d128da59130c5b48f2924dbb311ac66607319a3'},
}

ERRORS = {
    'STARTUP': 'PoB2 계산 엔진을 시작하지 못했어요. 설정에서 PoB2 폴더를 확인하세요.',
    'BUILD': 'PoB2가 빌드를 읽지 못했어요. PoB2에서 빌드 코드를 다시 복사해 주세요.',
    'TREE': 'PoB2에서 패시브 트리 버전을 1.0으로 바꾼 뒤 빌드 코드를 다시 복사해 주세요.',
    'SKILL': 'PoB2에서 주력 스킬(메인 스킬)을 고른 뒤 빌드 코드를 다시 복사해 주세요.',
    'ITEM': '아이템 베이스를 PoB2가 알아보지 못했어요. 게임에서 아이템 전체를 다시 복사해 주세요.',
    'MOD': 'PoB2가 이 아이템 옵션 하나를 계산에 넣지 못해서 비교를 멈췄어요.',
    'SLOT': '이 아이템은 고른 장비 칸에 낄 수 없어요. (무기 세트나 장비 종류 확인)',
    'SKILL_CHANGED': '이 아이템을 끼면 주력 스킬이나 무기 세트가 바뀌어서 공정한 비교가 안 돼요.',
    'ZERO': '주력 스킬 DPS가 0이라 비교할 수 없어요. PoB2에서 메인 스킬을 확인하세요.',
    'OP': '알 수 없는 계산 요청이에요.',
}


class EngineError(RuntimeError):
    pass


@dataclass
class Engine:
    root: Path
    luajit: Path | None = None
    timeout: int = 120

    @property
    def src(self) -> Path:
        return self.root / 'src'

    # -------------------------------------------------------------- checks
    def check(self) -> str:
        """Return a short status text; raise EngineError when unusable."""
        if not all((self.root / n).is_file() for n in ENGINE_FILES if n.startswith('src/')):
            raise EngineError('PoB2 폴더 안에 src/HeadlessWrapper.lua가 없어요. 공식 소스 폴더를 고르세요.')
        if not (self.src / 'TreeData' / '1_0').is_dir():
            raise EngineError('PoB2 1.0 패시브 트리 데이터(TreeData/1_0)가 없어요.')
        if not (self.root / 'runtime' / 'lua' / 'dkjson.lua').is_file():
            raise EngineError('PoB2의 runtime/lua 폴더가 없어요. 소스 전체를 풀어 주세요.')
        version = self.version()
        if self.luajit:
            if not Path(self.luajit).is_file():
                raise EngineError('LuaJIT 실행 파일을 찾지 못했어요.')
            return f'PoB2 {version} (LuaJIT 직접 실행)'
        if os.name != 'nt':
            raise EngineError('Windows가 아니면 LuaJIT 실행 파일 경로가 필요해요.')
        dll = self.root / 'runtime' / 'lua51.dll'
        if not dll.is_file():
            raise EngineError('PoB2의 runtime/lua51.dll이 없어요.')
        official = sha256(dll) in KNOWN_DLLS['lua51.dll']
        return f'PoB2 {version}' + ('' if official else ' (lua51.dll이 확인된 공식 파일과 달라요)')

    def version(self) -> str:
        manifest = self.root / 'manifest.xml'
        if manifest.is_file():
            m = re.search(r'<Version number="([^"]+)"', manifest.read_text(encoding='utf-8', errors='replace'))
            if m:
                return 'v' + m.group(1)
        changelog = self.root / 'CHANGELOG.md'
        if changelog.is_file():
            m = re.search(r'\[v(\d+\.\d+\.\d+)\]', changelog.read_text(encoding='utf-8', errors='replace'))
            if m:
                return 'v' + m.group(1)
        marker = self.root / 'POE2COACH_VERSION.txt'
        if marker.is_file():
            return marker.read_text(encoding='utf-8').strip()
        return '버전 미확인'

    def prepare(self, xml: bytes) -> bytes:
        """From PoB2 v0.27.0 the campaign quest rewards (+Spirit, resistances, life ...) are nodes on the tree
        instead of Config settings, so a build without them read Spirit -90 / 0 (home, 2026-12-21). A build that
        has none of them gets every fixed one (no choice to make) for this calculation only, like v0.26's
        defaults. Rewards with a choice (tattoos, charm or flask boons) are left for the player."""
        free, every = quest_nodes(self.src)
        return with_quest_rewards(xml, free, every) if free else xml

    # -------------------------------------------------------------- running
    def _run(self, payload: bytes) -> dict:
        self.check()
        env = os.environ.copy()
        for k in ('LUA_INIT', 'LUA_INIT_5_1', 'CI', 'REGENERATE_MOD_CACHE'):
            env.pop(k, None)
        env['LUA_PATH'] = '../runtime/lua/?.lua;../runtime/lua/?/init.lua;' + env.get('LUA_PATH', '') + ';;'
        if os.name == 'nt':
            env['LUA_CPATH'] = '../runtime/?.dll;' + env.get('LUA_CPATH', '') + ';;'
        else:                                  # Linux test copies (tools/luajit_compat.py): lua-utf8.so beside the dlls
            env['LUA_CPATH'] = '../runtime/?.so;' + env.get('LUA_CPATH', '') + ';;'
        if self.luajit:
            cmd = [str(self.luajit), str(BRIDGE)]
        else:
            exe = Path(sys.executable)
            if exe.name.lower() == 'pythonw.exe' and exe.with_name('python.exe').is_file():
                exe = exe.with_name('python.exe')
            cmd = [str(exe), '-I', str(Path(__file__).with_name('dll_worker.py')),
                   str(self.root / 'runtime' / 'lua51.dll'), str(BRIDGE)]
        flags = getattr(subprocess, 'CREATE_NO_WINDOW', 0)
        try:
            out = subprocess.run(cmd, cwd=self.src, input=payload, capture_output=True, env=env,
                                 timeout=self.timeout, creationflags=flags, check=False)
        except subprocess.TimeoutExpired as exc:
            raise EngineError('PoB2 계산이 너무 오래 걸려서 멈췄어요.') from exc
        except OSError as exc:
            raise EngineError(f'PoB2 계산 프로그램을 실행하지 못했어요: {exc}') from exc
        text = out.stdout.decode('utf-8', errors='replace')
        rows = [r[len(MARKER):] for r in text.splitlines() if r.startswith(MARKER)]
        if len(rows) != 1:
            tail = (out.stderr.decode('utf-8', errors='replace') or text)[-400:]
            raise EngineError('PoB2 계산 엔진이 결과를 주지 않았어요.\n' + tail.strip())
        try:
            result = json.loads(rows[0])
        except ValueError as exc:
            raise EngineError('PoB2 결과를 읽지 못했어요.') from exc
        if result.get('error'):
            msg = ERRORS.get(result['error'], 'PoB2 계산 실패')
            detail = result.get('detail')
            if isinstance(detail, str) and detail.strip():
                msg += '\n· ' + ''.join(c for c in detail[:200] if c.isprintable())
            err = EngineError(msg)
            err.code = result['error']
            raise err
        return result

    BATCH = 25

    def evaluate(self, xmls: list[bytes]) -> list[dict]:
        """Stats for each build XML (same order). Each entry: {'skill','stats'} or {'error'}."""
        if not xmls:
            return []
        if len(xmls) > self.BATCH:
            # one bridge run with ~100 builds came back as a bare read failure (2.8.6 next-point test); runs of
            # 25 work, so big lists go in pieces (same results, same order)
            out = []
            for i in range(0, len(xmls), self.BATCH):
                out += self.evaluate(xmls[i:i + self.BATCH])
            return out
        xmls = [self.prepare(x) for x in xmls]
        parts = [b'eval\n', f'{len(xmls)}\n'.encode()]
        for x in xmls:
            x = x.replace(b'\r', b'')          # Windows text-mode stdin would change CRLF and break the lengths
            parts += [f'{len(x)}\n'.encode(), x]
        result = self._run(b''.join(parts))
        rows = result.get('results') or []
        if len(rows) != len(xmls):
            raise EngineError('PoB2 결과 개수가 맞지 않아요.')
        for r in rows:
            if r.get('error'):
                r['message'] = ERRORS.get(r['error'], 'PoB2 계산 실패')
        return rows

    def compare_item(self, xml: bytes, item_english: str, slot: str) -> dict:
        item = item_english.replace('\r', '').strip().encode('utf-8')
        xml = self.prepare(xml).replace(b'\r', b'')
        payload = b''.join([b'item\n', slot.encode('ascii') + b'\n', f'{len(xml)}\n{len(item)}\n'.encode(), xml, item])
        result = self._run(payload)
        before, after = result.get('before') or {}, result.get('after') or {}
        result['delta'] = deltas(before, after)
        return result


_QUEST_CACHE = {}


def quest_nodes(src: Path) -> tuple[tuple, frozenset]:
    """(fixed quest reward node ids, every quest reward node id) in this PoB2's 1.0 tree; empty for PoB2 builds
    that still keep quest rewards in Config (v0.26 and older)."""
    f = Path(src) / 'TreeData' / '1_0' / 'tree.lua'
    try:
        key = (str(f), f.stat().st_mtime)
    except OSError:
        return (), frozenset()
    if key not in _QUEST_CACHE:
        free, every = [], set()
        text = f.read_text(encoding='utf-8', errors='replace')
        for m in re.finditer(r'isQuestReward\s*=\s*true', text):
            start = text.rfind('\n\t\t[', 0, m.start())
            end = text.find('\n\t\t},', m.start())
            block = text[start:end if end > 0 else m.end()]
            nid = re.match(r'\s*\[(\d+)\]', block)
            if not nid:
                continue
            every.add(nid.group(1))
            if 'isMultipleChoiceVariant' not in block and 'options=' not in block:
                free.append(nid.group(1))
        _QUEST_CACHE.clear()
        _QUEST_CACHE[key] = (tuple(sorted(free, key=int)), frozenset(every))
    return _QUEST_CACHE[key]


def with_quest_rewards(xml: bytes, free, every) -> bytes:
    """Add the fixed quest reward nodes to each 1.0 <Spec nodes=\"...\"> that has no quest reward node yet."""
    if not free:
        return xml

    def spec(m):
        tag = m.group(0)
        if b'treeVersion="1_0"' not in tag:
            return tag
        nm = re.search(rb'\bnodes="([^"]*)"', tag)
        if not nm:
            return tag
        have = [n for n in nm.group(1).split(b',') if n.strip()]
        if any(n.strip().decode('ascii', 'ignore') in every for n in have):
            return tag                           # the player's own quest choices: keep them as they are
        nodes = b','.join(have + [n.encode('ascii') for n in free])
        return tag[:nm.start(1)] + nodes + tag[nm.end(1):]
    return re.sub(rb'<Spec\b[^>]*>', spec, xml)


def deltas(before: dict, after: dict) -> dict:
    out = {}
    for k in set(before) & set(after):
        a, b = before[k], after[k]
        if isinstance(a, (int, float)) and isinstance(b, (int, float)) and math.isfinite(a) and math.isfinite(b):
            out[k] = {'before': a, 'after': b, 'diff': b - a,
                      'pct': ((b / a - 1) * 100) if a not in (0, 0.0) else None}
    return out


def sha256(path: Path) -> str:
    h = hashlib.sha256()
    with open(path, 'rb') as f:
        for chunk in iter(lambda: f.read(1 << 20), b''):
            h.update(chunk)
    return h.hexdigest()


# ------------------------------------------------------------------ download / update

def latest_tag(timeout=15) -> str:
    """Latest PoB2 release tag from GitHub (api.github.com)."""
    req = urllib.request.Request(f'https://api.github.com/repos/{REPO}/releases/latest',
                                 headers={'Accept': 'application/vnd.github+json', 'User-Agent': 'POE2-Coach'})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        data = json.loads(r.read(1_000_000))
    tag = data.get('tag_name', '')
    if not re.fullmatch(r'v\d+\.\d+\.\d+', tag):
        raise EngineError('GitHub에서 PoB2 최신 버전을 확인하지 못했어요.')
    return tag


def newer(latest: str, have: str) -> bool:
    """True when tag `latest` (v0.27.0) is a newer PoB2 than `have` (v0.26.0); unknown -> False."""
    def nums(t):
        m = re.fullmatch(r'v?(\d+)\.(\d+)\.(\d+)', (t or '').strip())
        return tuple(int(x) for x in m.groups()) if m else None
    a, b = nums(latest), nums(have)
    return bool(a and b and a > b)


def keep_file(rel: Path) -> bool:
    """Which files of the official PoB2 source the engine needs (path inside the archive's top folder)."""
    top = rel.parts[0]
    tree_file = len(rel.parts) > 2 and rel.parts[1] == 'TreeData'
    # passive trees: only the .lua data (the headless engine never draws; same numbers without the ~100 MB of node
    # pictures, checked 2026-12-31 on v0.28.0)
    return (top == 'src' and (not tree_file or rel.suffix == '.lua')) \
        or (top == 'runtime' and (len(rel.parts) > 1 and rel.parts[1] == 'lua'
                                  or rel.name.lower() in ('lua51.dll', 'lua-utf8.dll', 'vcruntime140.dll',
                                                          'vcruntime140_1.dll'))) \
        or rel.name in ('LICENSE.md', 'manifest.xml', 'CHANGELOG.md')


def download(dest: Path, tag: str = PINNED_TAG, progress=None) -> str:
    """Download the official PoB2 source for `tag` from GitHub and keep only what the engine needs.

    Passive trees (TreeData/*) keep only their .lua data; images and the GUI programs are skipped. The Lua DLLs must match
    the known official files, otherwise the update is refused.
    """
    if not re.fullmatch(r'v\d+\.\d+\.\d+', tag):
        raise EngineError('PoB2 버전 이름이 올바르지 않아요.')
    url = f'https://codeload.github.com/{REPO}/zip/refs/tags/{tag}'
    tmp = Path(tempfile.mkdtemp(prefix='poe2coach-pob-'))
    try:
        archive = tmp / 'pob.zip'
        req = urllib.request.Request(url, headers={'User-Agent': 'POE2-Coach'})
        with urllib.request.urlopen(req, timeout=60) as r, open(archive, 'wb') as f:
            total = 0
            while True:
                chunk = r.read(1 << 20)
                if not chunk:
                    break
                total += len(chunk)
                if total > 1_500_000_000:
                    raise EngineError('내려받는 파일이 너무 커요.')
                f.write(chunk)
                if progress:
                    progress(total)
        stage = tmp / 'stage'
        with zipfile.ZipFile(archive) as z:
            for info in z.infolist():
                parts = Path(info.filename).parts
                if len(parts) < 2 or info.is_dir():
                    continue
                rel = Path(*parts[1:])
                if '..' in rel.parts or rel.is_absolute():
                    continue
                if not keep_file(rel):
                    continue
                target = stage / rel
                target.parent.mkdir(parents=True, exist_ok=True)
                with z.open(info) as src, open(target, 'wb') as out:
                    shutil.copyfileobj(src, out)
        for name, hashes in KNOWN_DLLS.items():
            path = stage / 'runtime' / name
            if path.is_file() and sha256(path) not in hashes:
                raise EngineError(f'{name}가 확인된 공식 파일과 달라요. 새 PoB2의 Lua가 바뀌었을 수 있어서 업데이트를 멈췄어요.')
        (stage / 'POE2COACH_VERSION.txt').write_text(tag, encoding='utf-8')
        engine = Engine(stage, luajit=Path(os.environ['POE2COACH_LUAJIT']) if os.environ.get('POE2COACH_LUAJIT') else None)
        engine.check() if os.name == 'nt' or engine.luajit else None
        if dest.exists():
            old = dest.with_name(dest.name + '.old')
            shutil.rmtree(old, ignore_errors=True)
            dest.rename(old)
        shutil.move(str(stage), str(dest))
        return tag
    finally:
        shutil.rmtree(tmp, ignore_errors=True)
