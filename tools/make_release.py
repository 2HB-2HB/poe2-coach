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


# Windows OCR called straight from the bundled Python (no PowerShell per read; user 2026-12-25). PyWinRT (MIT),
# pure-Python projections + one runtime .pyd; typing_extensions (PSF) is imported by the runtime.
WINRT_WHEELS = (
    ('https://files.pythonhosted.org/packages/ac/70/4dd97c9ca1d59c2f5d96d73969b60add9985ffb940fa0299f20f04fe952f/winrt_runtime-4.2.1-cp312-cp312-win_amd64.whl',
     'c4c82b8aace86435f833059d583679e5dfb55260328609ddb8a8ba26bd79036c'),
    ('https://files.pythonhosted.org/packages/8a/51/7dd0e3d60150f4f3c5d05b1a3ec708af092526d730f5242f445cbe127a12/winrt_windows_media_ocr-4!10.0.28000.3231-py3-none-any.whl',
     'a67c8587f9537f81a6f32e96bf2d16c4fe4905a975f3ebe49f18ac72e60f1766'),
    ('https://files.pythonhosted.org/packages/f2/3c/da3bb992d8c4c17697c9a6884fab8fcad947e4ee9c294b02f500771a4077/winrt_windows_graphics_imaging-4!10.0.28000.3231-py3-none-any.whl',
     '302b8568c3b0a390754a5bc2c9d98f41173014833330d858da354181cf6ec0dd'),
    ('https://files.pythonhosted.org/packages/33/88/1d966bf8ad4a6065896713d8be4698d41411ca4db9c10566e9e7d3483fc0/winrt_windows_globalization-4!10.0.28000.3231-py3-none-any.whl',
     '7d88ababfc80f19bb12010b4713bbe828f23962601d45f7b7d5fea88894b10bc'),
    ('https://files.pythonhosted.org/packages/0d/b3/28db333a97719943051dfd3fab36867ef63ba960b3ee39170d60d99bc502/winrt_windows_storage_streams-4!10.0.28000.3231-py3-none-any.whl',
     'b6ac387a83520ee3c4f27ee728612c108751fcbeaa1af7cddc75e786ec8fe7c3'),
    ('https://files.pythonhosted.org/packages/6e/f9/05a17b5add977507d97d6ef48094268f9616743faafef00927f57249e6b4/winrt_windows_foundation-4!10.0.28000.3231-py3-none-any.whl',
     '6ea26d3eba0a2ca7652f7aabb86d4d6887506a5ea2daad9c5784ee0359d4097d'),
    ('https://files.pythonhosted.org/packages/d3/9f/457101c97918b7569fc202e776a2ec82b678d2c06f06b48d6dc2b57fb68a/winrt_windows_foundation_collections-4!10.0.28000.3231-py3-none-any.whl',
     'a4bf6ec4f714c7feb00edb2bb3bd04231828eb81ae7a21ae50c19e3ad703f5a7'),
    ('https://files.pythonhosted.org/packages/18/67/36e9267722cc04a6b9f15c7f3441c2363321a3ea07da7ae0c0707beb2a9c/typing_extensions-4.15.0-py3-none-any.whl',
     'f0fa19c6845758ab08074a0cfa8b7aecb71c999ca73d62883bc25cc018c4e548'),
)


def add_winrt(app_dir: Path, licenses: Path, cache: Path):
    import urllib.parse
    import urllib.request
    vendor = app_dir / 'vendor'
    for url, digest in WINRT_WHEELS:
        whl = cache / urllib.parse.unquote(url.rsplit('/', 1)[1])
        if not whl.exists() or sha256(whl) != digest:
            with urllib.request.urlopen(url, timeout=120) as r:
                whl.write_bytes(r.read())
        if sha256(whl) != digest:
            raise SystemExit(f'{whl.name} sha256 mismatch')
        with zipfile.ZipFile(whl) as z:
            for name in z.namelist():
                if name.endswith('/'):
                    continue
                if '.dist-info/' in name:
                    if name.endswith(('licenses/LICENSE', 'LICENSE')):
                        (licenses / (name.split('-', 1)[0] + '-LICENSE.txt')).write_bytes(z.read(name))
                    continue
                if name.endswith('.pyi') or '__pyinstaller' in name:
                    continue
                dest = vendor / name
                dest.parent.mkdir(parents=True, exist_ok=True)
                dest.write_bytes(z.read(name))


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
    add_winrt(stage / 'app', stage / 'LICENSES', out)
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
