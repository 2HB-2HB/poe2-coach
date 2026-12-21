"""Updates from GitHub Releases.

How it works:
  * on launch (in the background, never blocking the window) the app asks GitHub for the latest release
    of REPO and reads its `update.json` asset,
  * if that version is newer, the user is asked first; nothing is downloaded without a yes,
  * the download is checked against the size and SHA-256 written in update.json,
  * if the release uses the same runtime/engine as this install ("base"), only the small app zip is used:
    it is unpacked to <install>/app.new and POE2Coach.exe swaps it in on the next start,
  * otherwise the full installer is downloaded and run silently; it closes nothing itself, the app exits first.

The repository is public, so no token is needed or stored. Offline or any error = quietly no update.
"""
from __future__ import annotations

import hashlib
import json
import os
import shutil
import subprocess
import sys
import urllib.request
import zipfile
from dataclasses import dataclass
from pathlib import Path

from . import VERSION, paths

REPO = '2HB-2HB/poe2-coach'
API_LATEST = f'https://api.github.com/repos/{REPO}/releases/latest'
UA = f'POE2Coach-updater/{VERSION}'
TIMEOUT = 8
ALLOWED_HOSTS = ('https://github.com/', 'https://objects.githubusercontent.com/',
                 'https://release-assets.githubusercontent.com/', 'https://api.github.com/')


def parse_version(text) -> tuple:
    """'v1.0.10' -> (1, 0, 10). Anything unreadable -> ()."""
    text = str(text or '').strip().lstrip('vV')
    parts = []
    for bit in text.split('.'):
        digits = ''.join(ch for ch in bit if ch.isdigit())
        if not digits:
            return ()
        parts.append(int(digits))
    return tuple(parts)


def is_newer(remote, local=VERSION) -> bool:
    r, l = parse_version(remote), parse_version(local)
    return bool(r) and bool(l) and r > l


def install_root() -> Path | None:
    """The installed folder (has POE2Coach.exe, runtime and app), or None when running from source."""
    root = paths.PACKAGE.parent.parent
    if (root / 'POE2Coach.exe').is_file() and (root / 'runtime').is_dir() and (root / 'app').is_dir():
        return root
    return None


def installed_base(root: Path | None = None) -> str:
    root = root or install_root()
    try:
        return json.loads((root / 'base.json').read_text(encoding='utf-8')).get('id', '')
    except (OSError, ValueError, AttributeError, TypeError):
        return ''


@dataclass
class Asset:
    name: str
    url: str
    size: int
    sha256: str


@dataclass
class Offer:
    version: str
    notes: str
    base: str
    app_zip: Asset | None
    installer: Asset | None
    page: str = ''
    history: list = None          # [{version, notes}] newest first (manifests from 1.0.75 on)

    def notes_since(self, local=None) -> str:
        """Changes of every version newer than this app (skipped ones too), newest first."""
        local = local or VERSION
        parts = [f"[{h['version']}]\n{str(h.get('notes') or '').strip()}" for h in (self.history or [])
                 if isinstance(h, dict) and h.get('version') and is_newer(h['version'], local)
                 and not is_newer(h['version'], self.version)]
        return '\n\n'.join(parts) if parts else self.notes

    def method(self, base_here: str) -> str:
        """'app' (small download) when the runtime/engine is the same, else 'installer'."""
        if self.app_zip and base_here and base_here == self.base:
            return 'app'
        return 'installer' if self.installer else ''

    def download_size(self, base_here: str) -> int:
        a = self.app_zip if self.method(base_here) == 'app' else self.installer
        return a.size if a else 0


def _get(url, timeout=TIMEOUT) -> bytes:
    req = urllib.request.Request(url, headers={'User-Agent': UA, 'Accept': 'application/vnd.github+json'})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return r.read(2_000_000)


def _asset(entry, urls) -> Asset | None:
    if not entry:
        return None
    name = str(entry.get('name', ''))
    url = urls.get(name, '')
    sha = str(entry.get('sha256', '')).lower()
    if not url or len(sha) != 64:
        return None
    return Asset(name, url, int(entry.get('size', 0)), sha)


def check(fetch=_get) -> Offer | None:
    """The latest release if it is newer than this app, else None. Raises on network errors."""
    rel = json.loads(fetch(API_LATEST))
    if rel.get('draft') or rel.get('prerelease'):
        return None
    urls = {a.get('name'): a.get('browser_download_url', '') for a in rel.get('assets', [])}
    if 'update.json' not in urls:
        return None
    man = json.loads(fetch(urls['update.json']))
    version = str(man.get('version') or rel.get('tag_name', ''))
    if not is_newer(version):
        return None
    hist = man.get('history') if isinstance(man.get('history'), list) else None
    return Offer(version, str(man.get('notes') or rel.get('body') or ''), str(man.get('base', '')),
                 _asset(man.get('app_zip'), urls), _asset(man.get('installer'), urls), str(rel.get('html_url', '')),
                 hist)


def download(asset: Asset, dest: Path, progress=None, opener=urllib.request.urlopen) -> Path:
    """Download to dest, checking size and SHA-256. progress(done, total) is called from this thread."""
    if not asset.url.startswith(ALLOWED_HOSTS):
        raise ValueError('업데이트 주소가 GitHub가 아니라서 받지 않았어요.')
    req = urllib.request.Request(asset.url, headers={'User-Agent': UA})
    h = hashlib.sha256()
    done = 0
    tmp = dest.with_name(dest.name + '.part')
    with opener(req, timeout=30) as r, open(tmp, 'wb') as f:
        while True:
            chunk = r.read(256 * 1024)
            if not chunk:
                break
            f.write(chunk)
            h.update(chunk)
            done += len(chunk)
            if asset.size and done > asset.size:
                break
            if progress:
                progress(done, asset.size)
    if (asset.size and done != asset.size) or h.hexdigest() != asset.sha256:
        tmp.unlink(missing_ok=True)
        raise ValueError('받은 파일이 깨졌어요 (크기/SHA-256 불일치). 다음에 다시 시도할게요.')
    tmp.replace(dest)
    return dest


def stage_app_zip(zip_path: Path, root: Path) -> Path:
    """Unpack the app zip into <root>/app.new and mark it ready; POE2Coach.exe swaps it in on start."""
    new = root / 'app.new'
    if new.exists():
        shutil.rmtree(new, ignore_errors=True)
    new.mkdir()
    base = new.resolve()
    try:
        with zipfile.ZipFile(zip_path) as z:
            for info in z.infolist():
                name = info.filename.replace('\\', '/')
                if name.startswith('app/'):
                    name = name[4:]
                if not name or name.endswith('/'):
                    continue
                target = (new / name).resolve()
                if base not in target.parents:
                    raise ValueError(f'업데이트 파일 안에 이상한 경로가 있어요: {info.filename}')
                target.parent.mkdir(parents=True, exist_ok=True)
                with z.open(info) as src, open(target, 'wb') as out:
                    shutil.copyfileobj(src, out)
    except Exception:
        shutil.rmtree(new, ignore_errors=True)
        raise
    if not (new / 'run_coach.pyw').is_file() or not (new / 'poe2coach' / '__init__.py').is_file():
        shutil.rmtree(new, ignore_errors=True)
        raise ValueError('업데이트 파일에 앱이 들어 있지 않아요.')
    (new / '.ready').write_text('ok', encoding='utf-8')
    return new


RESTART_HELPER = (
    "import ctypes,sys,time\n"
    "pid,exe,root=int(sys.argv[1]),sys.argv[2],sys.argv[3]\n"
    "k=ctypes.windll.kernel32\n"
    "h=k.OpenProcess(0x00100000,0,pid)\n"          # SYNCHRONIZE
    "if h:\n"
    "    k.WaitForSingleObject(h,90000)\n"
    "    k.CloseHandle(h)\n"
    "time.sleep(0.7)\n"
    "r=ctypes.windll.shell32.ShellExecuteW(None,'open',exe,None,root,1)\n"
)


def restart(root: Path):
    """Start POE2Coach.exe again (it applies app.new); the caller closes this window right after.

    POE2Coach.exe can only swap the app folder once this process is gone (Windows keeps the folder busy while
    our loaded files, e.g. Pillow's .pyd, are open). So a tiny helper run by the bundled Python, outside the app
    folder and without importing it, waits for this process to exit and only then starts POE2Coach.exe. Being our
    child it has the same rights (admin stays admin). Seen 2026-12-18: started straight away, the swap timed out
    and 1.0.70 kept coming back."""
    flags = 0x00000008 | 0x00000200 if sys.platform == 'win32' else 0   # DETACHED_PROCESS | NEW_PROCESS_GROUP
    from .win import single
    exe = root / 'POE2Coach.exe'
    env = single.restart_env()                          # the new coach also waits for this one to finish quitting
    if sys.platform == 'win32':
        py = Path(sys.executable)
        if py.is_file():
            try:
                subprocess.Popen([str(py), '-I', '-c', RESTART_HELPER, str(os.getpid()), str(exe), str(root)],
                                 cwd=str(root), creationflags=flags, close_fds=True, env=env)
                print(f'[app] update: restart helper waits for p{os.getpid()} to exit', flush=True)
                return
            except OSError as exc:
                print(f'[app] update: restart helper failed: {exc}', flush=True)
        import ctypes
        os.environ.update(env)
        r = ctypes.windll.shell32.ShellExecuteW(None, 'open', str(exe), None, str(root), 1)
        if int(r) > 32:
            return
    subprocess.Popen([str(exe)], cwd=str(root), creationflags=flags, close_fds=True, env=env)


def run_installer(exe: Path, root: Path):
    """Run the downloaded installer silently into the same folder; it restarts the app when done."""
    flags = 0x00000008 | 0x00000200 if sys.platform == 'win32' else 0
    # NSIS: /S silent, /D=<dir> must be last and unquoted.
    from .win import single
    subprocess.Popen([str(exe), '/S', '/UPDATE', f'/D={root}'], cwd=str(exe.parent),
                     creationflags=flags, close_fds=True, env=single.restart_env())


def cleanup(root: Path | None = None):
    """Remove leftovers of a finished update (old app folder, downloaded installers)."""
    root = root or install_root()
    if root:
        shutil.rmtree(root / 'app.old', ignore_errors=True)
        for p in root.glob('app.old.*'):             # set aside by POE2Coach.exe when it could not delete one
            shutil.rmtree(p, ignore_errors=True)
    folder = download_dir()
    for p in folder.glob('*'):
        try:
            p.unlink()
        except OSError:
            pass


def download_dir() -> Path:
    p = paths.user_dir() / 'updates'
    p.mkdir(parents=True, exist_ok=True)
    return p


if __name__ == '__main__':          # python -m poe2coach.update : print what would happen
    o = check()
    print('최신' if not o else f'{o.version} ({o.method(installed_base())})')
    sys.exit(0)
