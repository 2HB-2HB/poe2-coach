"""Build a release: installer, small app-update zip and update.json (what the app's updater reads).

Usage (Linux or Windows, needs makensis; on Linux also x86_64-w64-mingw32-gcc for the launcher):
    python tools/make_release.py --base dist/POE2Coach-base-<id>.zip --out dist

The "base" zip holds the big parts that are not in git and rarely change:
    base.json            {"id": "..."}  same id = updates only need the app zip
    runtime/             bundled Python + Tcl/Tk (conda-forge)
    pob2/                official Path of Building 2 (MIT) used as the calculation engine
    tree-1.0.0.json      official passive tree export
It is published once as a pre-release asset (tag base-<id>) so any machine can rebuild.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import re
import shutil
import subprocess
import sys
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def version() -> str:
    text = (ROOT / 'app' / 'poe2coach' / '__init__.py').read_text(encoding='utf-8')
    return re.search(r"VERSION\s*=\s*'([^']+)'", text).group(1)


def notes_for(ver: str) -> str:
    log = ROOT / 'CHANGELOG.md'
    if not log.is_file():
        return ''
    text = log.read_text(encoding='utf-8')
    m = re.search(rf'^## {re.escape(ver)}\b.*?$(.*?)(?=^## |\Z)', text, re.M | re.S)
    return m.group(1).strip() if m else ''


def history(limit: int = 40) -> list:
    """[{version, notes}] newest first, from CHANGELOG.md: the app shows every version newer than itself."""
    log = ROOT / 'CHANGELOG.md'
    if not log.is_file():
        return []
    text = log.read_text(encoding='utf-8')
    out = []
    for m in re.finditer(r'^## (\S+)[^\n]*\n(.*?)(?=^## |\Z)', text, re.M | re.S):
        out.append({'version': m.group(1), 'notes': m.group(2).strip()})
    return out[:limit]


def sha256(p: Path) -> str:
    h = hashlib.sha256()
    with open(p, 'rb') as f:
        for chunk in iter(lambda: f.read(1 << 20), b''):
            h.update(chunk)
    return h.hexdigest()


def unpack_base(base: Path, work: Path) -> Path:
    if base.is_dir():
        return base
    dest = work / 'base'
    if dest.exists():
        shutil.rmtree(dest)
    with zipfile.ZipFile(base) as z:
        z.extractall(dest)
    kids = [p for p in dest.iterdir()]
    return kids[0] if len(kids) == 1 and kids[0].is_dir() else dest


def build_launcher(out: Path, given: Path | None):
    if given:
        shutil.copy2(given, out)
        return
    src = ROOT / 'launcher'
    res = out.parent / 'launcher_res.o'
    subprocess.run(['x86_64-w64-mingw32-windres', str(src / 'launcher.rc'), '-O', 'coff', '-o', str(res)],
                   check=True, cwd=src)
    subprocess.run(['x86_64-w64-mingw32-gcc', '-O2', '-municode', '-mwindows', str(src / 'launcher.c'), str(res),
                    '-lshell32', '-o', str(out)], check=True)
    res.unlink()


# Pillow draws the passive tree as one picture (ui/tree_raster.py). Pinned wheel, checked by sha256, shipped
# inside app/vendor so it also reaches old installs through the small app update. Only the core modules.
PILLOW_WHEEL = ('https://files.pythonhosted.org/packages/8c/ce/e7dfc873bdd9828f3b6e5c2bbb74e47a98ec23cc5c74fc4e54462f0d9204/'
                'pillow-11.3.0-cp312-cp312-win_amd64.whl')
PILLOW_SHA256 = 'a6444696fce635783440b7f7a9fc24b3ad10a9ea3f0ab66c5905be1c19ccf17d'
PILLOW_SKIP = ('_avif', '_imagingft', '_imagingcms')   # _webp kept: market icons + items_big are WebP


def add_pillow(app_dir: Path, licenses: Path, cache: Path):
    import urllib.request
    whl = cache / PILLOW_WHEEL.rsplit('/', 1)[1]
    if not whl.exists() or sha256(whl) != PILLOW_SHA256:
        with urllib.request.urlopen(PILLOW_WHEEL, timeout=120) as r:
            whl.write_bytes(r.read())
    if sha256(whl) != PILLOW_SHA256:
        raise SystemExit('Pillow wheel sha256 mismatch')
    vendor = app_dir / 'vendor'
    with zipfile.ZipFile(whl) as z:
        for name in z.namelist():
            if name.startswith('PIL/') and not name.endswith('/'):
                if any(name[4:].startswith(x + '.') for x in PILLOW_SKIP):
                    continue
                dest = vendor / name
                dest.parent.mkdir(parents=True, exist_ok=True)
                dest.write_bytes(z.read(name))
            elif name.endswith('licenses/LICENSE'):
                (licenses / 'Pillow-LICENSE.txt').write_bytes(z.read(name))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--base', required=True, type=Path, help='base zip or unpacked folder')
    ap.add_argument('--out', default=ROOT / 'dist', type=Path)
    ap.add_argument('--launcher', type=Path, help='prebuilt POE2Coach.exe (else built with mingw)')
    a = ap.parse_args()
    ver = version()
    out = a.out.resolve()
    out.mkdir(parents=True, exist_ok=True)
    base = unpack_base(a.base.resolve(), out)
    base_id = json.loads((base / 'base.json').read_text(encoding='utf-8'))['id']

    stage = out / 'stage' / 'POE2Coach'
    if stage.exists():
        shutil.rmtree(stage)
    stage.mkdir(parents=True)
    skip = shutil.ignore_patterns('__pycache__', '*.pyc', '.ready')
    shutil.copytree(ROOT / 'app', stage / 'app', ignore=skip)
    shutil.copy2(base / 'tree-1.0.0.json', stage / 'app' / 'poe2coach' / 'data' / 'tree-1.0.0.json')
    shutil.copytree(base / 'runtime', stage / 'runtime')
    shutil.copytree(base / 'pob2', stage / 'pob2')
    shutil.copy2(base / 'base.json', stage / 'base.json')
    shutil.copytree(ROOT / 'LICENSES', stage / 'LICENSES')
    add_pillow(stage / 'app', stage / 'LICENSES', out)
    shutil.copy2(ROOT / 'docs' / '사용법.txt', stage / '사용법.txt')
    shutil.copy2(ROOT / 'installer' / 'debug_run.bat', stage / 'debug_run.bat')
    build_launcher(stage / 'POE2Coach.exe', a.launcher)

    app_zip = out / f'POE2Coach-app-{ver}.zip'
    with zipfile.ZipFile(app_zip, 'w', zipfile.ZIP_DEFLATED, compresslevel=9) as z:
        for p in sorted((stage / 'app').rglob('*')):
            if p.is_file():
                z.write(p, 'app/' + p.relative_to(stage / 'app').as_posix())

    setup = out / f'POE2Coach-Setup-{ver}.exe'
    subprocess.run(['makensis', '-V2', f'-DVERSION={ver}', f'-DSRC={stage}', f'-DOUTFILE={setup}',
                    str(ROOT / 'installer' / 'poe2coach.nsi')], check=True)

    manifest = {
        'version': ver,
        'base': base_id,
        'notes': notes_for(ver),
        'history': history(),
        'app_zip': {'name': app_zip.name, 'size': app_zip.stat().st_size, 'sha256': sha256(app_zip)},
        'installer': {'name': setup.name, 'size': setup.stat().st_size, 'sha256': sha256(setup)},
    }
    (out / 'update.json').write_text(json.dumps(manifest, ensure_ascii=False, indent=1), encoding='utf-8')
    sums = ''.join(f"{manifest[k]['sha256']}  {manifest[k]['name']}\n" for k in ('installer', 'app_zip'))
    (out / 'SHA256SUMS.txt').write_text(sums, encoding='utf-8')
    print(json.dumps(manifest, ensure_ascii=False, indent=1))


if __name__ == '__main__':
    sys.exit(main())
