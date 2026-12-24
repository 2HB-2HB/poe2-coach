"""빌드 라이브러리: guide list (links only, data/build_library.json) + the player's own copies of those guides'
.build exports, kept on this PC only (user_dir/build_library/<guide id>/*.build).

The original .build files are third-party work with no known permission to share, so they are never shipped in
the repo or the release (review 1b3ed54, Mobalytics terms). They come in through:
  - "ZIP·.build 불러오기" (one ZIP may hold more ZIPs or folders, one per guide), or
  - files dropped into user_dir/build_library/inbox/ (picked up the next time the library is opened).
Each file is matched to a listed guide by author + ascendancy + stage name; whatever doesn't match becomes its
own "가져온 다른 가이드" entry named after its ZIP/folder."""
from __future__ import annotations

import io
import json
import re
import shutil
import time
import zipfile
from pathlib import Path

from .paths import DATA, user_dir

MAX_FILE = 2_000_000            # same cap as build.game_build
MAX_TOTAL = 60_000_000
MAX_FILES = 600
MAX_DEPTH = 3


def folder() -> Path:
    p = user_dir() / 'build_library'
    p.mkdir(parents=True, exist_ok=True)
    return p


def inbox() -> Path:
    p = folder() / 'inbox'
    p.mkdir(parents=True, exist_ok=True)
    return p


def guides() -> list:
    """The listed guides (data/build_library.json): links and facts only, no guide content."""
    try:
        return json.loads((DATA / 'build_library.json').read_text(encoding='utf-8'))['guides']
    except (OSError, ValueError, KeyError, AttributeError):
        return []


def _norm(text) -> str:
    return re.sub(r'[\s\-–—_:·.,&()\[\]]+', '', str(text or '').lower())


# ------------------------------------------------------------------ reading what came in

def read_files(path: Path) -> list:
    """[(container, file name, bytes)] for every .build inside a ZIP (nested ZIPs/folders too) or a .build file."""
    out, total = [], [0]

    def add(container, name, raw):
        if len(out) >= MAX_FILES or len(raw) > MAX_FILE or total[0] + len(raw) > MAX_TOTAL:
            return
        total[0] += len(raw)
        out.append((container, Path(name).name, raw))

    def walk_zip(zf, container, depth):
        for info in zf.infolist():
            if info.is_dir() or info.file_size > MAX_TOTAL:
                continue
            name = info.filename
            low = name.lower()
            parent = str(Path(name).parent)
            where = container if parent in ('', '.') else f'{container}/{parent}' if container else parent
            if low.endswith('.build') and info.file_size <= MAX_FILE:
                add(where, name, zf.read(info))
            elif low.endswith('.zip') and depth < MAX_DEPTH:
                try:
                    inner = zipfile.ZipFile(io.BytesIO(zf.read(info)))
                except (zipfile.BadZipFile, OSError):
                    continue
                walk_zip(inner, Path(name).stem, depth + 1)

    path = Path(path)
    if path.suffix.lower() == '.zip':
        with zipfile.ZipFile(path) as zf:
            walk_zip(zf, '', 1)
    elif path.suffix.lower() == '.build' and path.stat().st_size <= MAX_FILE:
        add(path.parent.name, path.name, path.read_bytes())
    elif path.is_dir():
        for p in sorted(path.rglob('*')):
            if p.suffix.lower() in ('.zip', '.build') and p.is_file():
                for c, n, raw in read_files(p):
                    add(c or p.parent.name, n, raw)
    return out


def _meta(raw: bytes):
    try:
        d = json.loads(raw.decode('utf-8-sig'))
    except (UnicodeDecodeError, ValueError):
        return None
    if not isinstance(d, dict) or not ('passives' in d or 'skills' in d):
        return None
    return {'name': str(d.get('name') or ''), 'author': str(d.get('author') or ''),
            'asc': str(d.get('ascendancy') or ''), 'link': str(d.get('link') or '')}


def match(meta: dict, listed=None):
    """Guide id for one .build, or None. Link first, then author + ascendancy + stage name, then author +
    ascendancy when only one listed guide fits."""
    listed = guides() if listed is None else listed
    link = meta.get('link', '').lower()
    for g in listed:
        slug = g.get('url', '').rstrip('/').rsplit('/', 1)[-1].lower()
        if link and slug and slug in link:
            return g['id']
    author, asc, name = _norm(meta.get('author')), meta.get('asc', ''), _norm(meta.get('name'))
    fits = [g for g in listed if author and author in [_norm(a) for a in g.get('authors', [])]
            and (not g.get('asc') or asc in g['asc'] or not asc)]
    by_stage = [g for g in fits if name and name in [_norm(s) for s in g.get('stages', [])]]
    if len(by_stage) == 1:
        return by_stage[0]['id']
    if len(fits) == 1 and not by_stage:
        return fits[0]['id']
    return None


def _slug(text) -> str:
    s = re.sub(r'[^0-9A-Za-z가-힣]+', '_', str(text or '')).strip('_')[:40]
    return s or 'guide'


def import_files(items) -> dict:
    """items = [(container, file name, bytes)] -> {guide id: number of files}. Files of one container that didn't
    match go with the guide most of that container matched; the rest make an 'other_<container>' guide."""
    listed = guides()
    rows = []
    for container, name, raw in items:
        m = _meta(raw)
        if m:
            rows.append([container, name, raw, m, match(m, listed)])
    by_box = {}
    for r in rows:
        if r[4]:
            by_box.setdefault(r[0], {}).setdefault(r[4], 0)
            by_box[r[0]][r[4]] += 1
    for r in rows:
        if not r[4]:
            votes = by_box.get(r[0])
            r[4] = max(votes, key=votes.get) if votes else 'other_' + _slug(r[0] or r[3]['author'] or 'files')
    groups = {}
    for container, name, raw, m, gid in rows:
        groups.setdefault(gid, []).append((name, raw, m, container))
    idx = index()
    for gid, files in groups.items():
        dest = folder() / gid
        if dest.exists():
            shutil.rmtree(dest, ignore_errors=True)
        dest.mkdir(parents=True, exist_ok=True)
        used = set()
        for name, raw, _m, _c in files:
            fn = re.sub(r'[\\/:*?"<>|]+', '_', name) or 'stage.build'
            while fn.lower() in used:
                fn = '_' + fn
            used.add(fn.lower())
            (dest / fn).write_bytes(raw)
        first = files[0][2]
        idx[gid] = {'files': sorted(used), 'imported': time.strftime('%Y-%m-%d'),
                    'title': idx.get(gid, {}).get('title') or (files[0][3] or first['author'] or gid),
                    'author': first['author'], 'asc': first['asc'], 'saved_id': None}
    _save_index(idx)
    return {gid: len(f) for gid, f in groups.items()}


def import_path(path) -> dict:
    return import_files(read_files(Path(path)))


def take_inbox() -> dict:
    """Files dropped into the inbox folder are imported, then removed from it."""
    got = {}
    for p in sorted(inbox().iterdir()):
        if p.suffix.lower() in ('.zip', '.build') or p.is_dir():
            try:
                for k, v in import_path(p).items():
                    got[k] = got.get(k, 0) + v
            except (OSError, zipfile.BadZipFile, ValueError):
                continue
            try:
                shutil.rmtree(p) if p.is_dir() else p.unlink()
            except OSError:
                pass
    return got


# ------------------------------------------------------------------ what's on this PC

def index() -> dict:
    try:
        d = json.loads((folder() / 'index.json').read_text(encoding='utf-8'))
        return d if isinstance(d, dict) else {}
    except (OSError, ValueError):
        return {}


def _save_index(d):
    p = folder() / 'index.json'
    tmp = p.with_suffix('.tmp')
    tmp.write_text(json.dumps(d, ensure_ascii=False, indent=1), encoding='utf-8')
    tmp.replace(p)


def files_of(gid) -> list:
    """[(file name, bytes)] of one guide on this PC."""
    d = folder() / gid
    if not re.fullmatch(r'[0-9A-Za-z_가-힣]+', gid or '') or not d.is_dir():
        return []
    return [(p.name, p.read_bytes()) for p in sorted(d.glob('*.build'))]


def set_saved(gid, saved_id):
    d = index()
    if gid in d:
        d[gid]['saved_id'] = saved_id
        _save_index(d)


def entries() -> list:
    """Listed guides + imported ones that matched nothing, each with 'have' (number of files on this PC)."""
    idx = index()
    out = []
    for g in guides():
        out.append(dict(g, have=len(idx.get(g['id'], {}).get('files', [])), saved_id=idx.get(g['id'], {}).get('saved_id')))
    for gid, v in idx.items():
        if gid.startswith('other_'):
            out.append({'id': gid, 'title_kr': v.get('title') or gid, 'authors': [v.get('author', '')],
                        'asc': [v.get('asc')] if v.get('asc') else [], 'group': '가져온 다른 가이드',
                        'have': len(v.get('files', [])), 'saved_id': v.get('saved_id'), 'stages': []})
    return out
