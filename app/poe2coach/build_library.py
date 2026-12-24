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

class ReadResult(list):
    """[(container, file name, bytes)] plus what was left out: .skipped = [(name, why)]."""
    def __init__(self):
        super().__init__()
        self.skipped = []


def read_files(path: Path) -> ReadResult:
    """Every .build inside a ZIP (nested ZIPs/folders too), a folder or a .build file. Limits (file count, file size,
    total bytes read incl. inner ZIPs) are never passed silently: what's left out is listed in .skipped."""
    out, total = ReadResult(), [0]

    def take(n, name):
        if total[0] + n > MAX_TOTAL:
            out.skipped.append((name, '전체 크기 한도'))
            return False
        total[0] += n
        return True

    def add(container, name, raw):
        if len(out) >= MAX_FILES:
            out.skipped.append((name, '파일 수 한도'))
        elif len(raw) > MAX_FILE:
            out.skipped.append((name, '파일이 너무 커요'))
        else:
            out.append((container, Path(name).name, raw))

    def walk_zip(zf, container, depth):
        for info in zf.infolist():
            if info.is_dir():
                continue
            name = info.filename
            low = name.lower()
            parent = str(Path(name).parent)
            where = container if parent in ('', '.') else f'{container}/{parent}' if container else parent
            if low.endswith('.build'):
                if info.file_size > MAX_FILE:
                    out.skipped.append((name, '파일이 너무 커요'))
                elif take(info.file_size, name):
                    add(where, name, zf.read(info))
            elif low.endswith('.zip'):
                if depth >= MAX_DEPTH:
                    out.skipped.append((name, 'ZIP이 너무 깊게 들어 있어요'))
                    continue
                if not take(info.file_size, name):
                    continue
                try:
                    inner = zipfile.ZipFile(io.BytesIO(zf.read(info)))
                except (zipfile.BadZipFile, OSError):
                    out.skipped.append((name, '깨진 ZIP'))
                    continue
                walk_zip(inner, Path(name).stem, depth + 1)
            else:
                out.skipped.append((name, '.build가 아니에요'))

    path = Path(path)
    if path.suffix.lower() == '.zip':
        with zipfile.ZipFile(path) as zf:
            walk_zip(zf, '', 1)
    elif path.suffix.lower() == '.build':
        raw = path.read_bytes() if path.stat().st_size <= MAX_FILE else b''
        if raw:
            add(path.parent.name, path.name, raw)
        else:
            out.skipped.append((path.name, '파일이 너무 커요'))
    elif path.is_dir():
        for p in sorted(path.rglob('*')):
            if not p.is_file():
                continue
            if p.suffix.lower() in ('.zip', '.build'):
                sub = read_files(p)
                out.skipped += sub.skipped
                for c, n, raw in sub:
                    add(c or p.parent.name, n, raw)
            else:
                out.skipped.append((p.name, '.build가 아니에요'))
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
    """items = [(container, file name, bytes)] -> {guide id: {'added': n, 'same': n}} plus key '_bad' (unreadable).
    Files are added to what the guide already has (same content = kept once, same name + other content = both
    kept); nothing already on the PC is removed (review 2eb6521). A file that matched no guide joins the guide most
    of its folder matched only when its author is that guide's; otherwise it goes to an 'other_<folder>' guide."""
    import hashlib
    listed = {g['id']: g for g in guides()}
    rows, bad = [], 0
    for container, name, raw in items:
        m = _meta(raw)
        if m:
            rows.append([container, name, raw, m, match(m, list(listed.values()))])
        else:
            bad += 1
    by_box = {}
    for r in rows:
        if r[4]:
            by_box.setdefault(r[0], {}).setdefault(r[4], 0)
            by_box[r[0]][r[4]] += 1
    for r in rows:
        if not r[4]:
            votes = by_box.get(r[0]) or {}
            best = max(votes, key=votes.get) if votes else None
            authors = [_norm(a) for a in (listed.get(best) or {}).get('authors', [])]
            if best and _norm(r[3]['author']) in authors and (not r[3]['asc'] or r[3]['asc'] in listed[best].get('asc', [r[3]['asc']])):
                r[4] = best
            else:
                r[4] = 'other_' + _slug(r[0] or r[3]['author'] or 'files')
    groups = {}
    for container, name, raw, m, gid in rows:
        groups.setdefault(gid, []).append((name, raw, m, container))
    idx = index()
    report = {}
    for gid, files in groups.items():
        dest = folder() / gid
        dest.mkdir(parents=True, exist_ok=True)
        have = {hashlib.sha1(p.read_bytes()).hexdigest(): p.name for p in dest.glob('*.build')}
        names = {p.name.lower() for p in dest.glob('*.build')}
        added = same = 0
        for name, raw, _m, _c in files:
            h = hashlib.sha1(raw).hexdigest()
            if h in have:
                same += 1
                continue
            fn = re.sub(r'[\\/:*?"<>|]+', '_', name) or 'stage.build'
            stem, k = fn[:-6] if fn.lower().endswith('.build') else fn, 2
            while fn.lower() in names:
                fn = f'{stem} ({k}).build'
                k += 1
            tmp = dest / (fn + '.part')
            tmp.write_bytes(raw)                       # write then rename: a failed write leaves no half file
            tmp.replace(dest / fn)
            names.add(fn.lower())
            have[h] = fn
            added += 1
        first = files[0][2]
        old = idx.get(gid, {})
        idx[gid] = {'files': sorted(p.name for p in dest.glob('*.build')), 'imported': time.strftime('%Y-%m-%d'),
                    'title': old.get('title') or (files[0][3] or first['author'] or gid),
                    'author': old.get('author') or first['author'], 'asc': old.get('asc') or first['asc'],
                    'saved_id': old.get('saved_id'),
                    # stages added after the guide was opened: the card asks before making a widened copy
                    'new_files': (old.get('new_files', 0) + added) if old.get('saved_id') else 0}
        report[gid] = {'added': added, 'same': same}
    _save_index(idx)
    if bad:
        report['_bad'] = bad
    return report


def summary(report: dict, skipped=()) -> str:
    """One line for the window: added / already there / unreadable / left out, and how many guides."""
    gids = [k for k in report if not k.startswith('_')]
    added = sum(report[k]['added'] for k in gids)
    same = sum(report[k]['same'] for k in gids)
    parts = [f'새로 넣은 .build {added}개 (가이드 {len(gids)}개)']
    if same:
        parts.append(f'이미 있던 것 {same}개')
    if report.get('_bad'):
        parts.append(f'읽지 못한 파일 {report["_bad"]}개')
    builds_left = [n for n, why in skipped if why != '.build가 아니에요']
    if builds_left:
        parts.append(f'한도·오류로 뺀 것 {len(builds_left)}개')
    return ' · '.join(parts)


def import_path(path) -> dict:
    return import_files(read_files(Path(path)))


def import_paths(paths) -> tuple:
    """Several picked files at once go in as one import. -> (report, skipped)."""
    items, skipped = [], []
    for p in paths:
        try:
            got = read_files(Path(p))
        except (OSError, zipfile.BadZipFile, ValueError):
            skipped.append((Path(p).name, '읽지 못한 ZIP/파일'))   # one bad pick never stops the others
            continue
        items += list(got)
        skipped += got.skipped
    return import_files(items), skipped


def take_inbox() -> dict:
    """Files dropped into the inbox are imported. A source that gave at least one guide file and nothing unreadable
    moves to inbox_done (kept, never deleted); anything else stays in the inbox (review 2eb6521)."""
    done = folder() / 'inbox_done'
    total = {}
    for p in sorted(inbox().iterdir()):
        if not (p.suffix.lower() in ('.zip', '.build') or p.is_dir()):
            continue
        try:
            got = read_files(p)
            rep = import_files(list(got))
        except (OSError, zipfile.BadZipFile, ValueError):
            continue
        gids = [k for k in rep if not k.startswith('_')]
        for k in gids:
            t = total.setdefault(k, {'added': 0, 'same': 0})
            t['added'] += rep[k]['added']
            t['same'] += rep[k]['same']
        if gids and not rep.get('_bad') and not [n for n, why in got.skipped if why != '.build가 아니에요']:
            done.mkdir(parents=True, exist_ok=True)
            target = done / p.name
            k = 2
            while target.exists():
                target = done / f'{p.stem} ({k}){p.suffix}'
                k += 1
            try:
                p.replace(target)
            except OSError:
                pass
    return total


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
        d[gid]['new_files'] = 0
        _save_index(d)


def clear_new(gid):
    d = index()
    if gid in d:
        d[gid]['new_files'] = 0
        _save_index(d)


def entries() -> list:
    """Listed guides + imported ones that matched nothing, each with 'have' (number of files on this PC)."""
    idx = index()
    out = []
    for g in guides():
        v = idx.get(g['id'], {})
        out.append(dict(g, have=len(v.get('files', [])), saved_id=v.get('saved_id'), new_files=v.get('new_files', 0)))
    for gid, v in idx.items():
        if gid.startswith('other_'):
            out.append({'id': gid, 'title_kr': v.get('title') or gid, 'authors': [v.get('author', '')],
                        'asc': [v.get('asc')] if v.get('asc') else [], 'group': '가져온 다른 가이드',
                        'have': len(v.get('files', [])), 'saved_id': v.get('saved_id'),
                        'new_files': v.get('new_files', 0), 'stages': []})
    return out


# ------------------------------------------------------------------ the player's private sync (sync.py)
GID_RE = re.compile(r'[0-9A-Za-z_가-힣]+')


def sync_records() -> dict:
    """This PC's guide files for the player's own PRIVATE sync repo (never the public one): one record per file,
    keyed by content, plus one per guide with its card info. {'lib/<gid>/<sha1>': {...}, 'libinfo/<gid>': {...}}"""
    import base64
    import hashlib
    out = {}
    for gid, v in index().items():
        if not GID_RE.fullmatch(gid or ''):
            continue
        files = files_of(gid)
        if not files:
            continue
        out[f'libinfo/{gid}'] = {k: v.get(k) for k in ('title', 'author', 'asc', 'saved_id')}
        for name, raw in files:
            rec = {'name': name}
            try:
                rec['text'] = raw.decode('utf-8')
            except UnicodeDecodeError:
                rec['b64'] = base64.b64encode(raw).decode('ascii')
            out[f'lib/{gid}/{hashlib.sha1(raw).hexdigest()[:20]}'] = rec
    return out


def add_synced(gid, rec) -> bool:
    """One guide file that came from the other PC. Same content already here = nothing. Returns True if written."""
    import base64
    import hashlib
    if not GID_RE.fullmatch(gid or '') or not isinstance(rec, dict):
        return False
    if isinstance(rec.get('text'), str):
        raw = rec['text'].encode('utf-8')
    elif isinstance(rec.get('b64'), str):
        try:
            raw = base64.b64decode(rec['b64'])
        except ValueError:
            return False
    else:
        return False
    if len(raw) > MAX_FILE or not _meta(raw):
        return False
    dest = folder() / gid
    dest.mkdir(parents=True, exist_ok=True)
    h = hashlib.sha1(raw).hexdigest()
    if any(hashlib.sha1(p.read_bytes()).hexdigest() == h for p in dest.glob('*.build')):
        return False
    fn = re.sub(r'[\\/:*?"<>|]+', '_', str(rec.get('name') or 'stage.build'))
    if not fn.lower().endswith('.build'):
        fn += '.build'
    names = {p.name.lower() for p in dest.glob('*.build')}
    stem, k = fn[:-6], 2
    while fn.lower() in names:
        fn = f'{stem} ({k}).build'
        k += 1
    tmp = dest / (fn + '.part')
    tmp.write_bytes(raw)
    tmp.replace(dest / fn)
    idx = index()
    old = idx.get(gid, {})
    m = _meta(raw)
    idx[gid] = dict(old, files=sorted(p.name for p in dest.glob('*.build')),
                    imported=old.get('imported') or time.strftime('%Y-%m-%d'),
                    title=old.get('title') or gid, author=old.get('author') or m['author'],
                    asc=old.get('asc') or m['asc'], saved_id=old.get('saved_id'),
                    new_files=(old.get('new_files', 0) + 1) if old.get('saved_id') else 0)
    _save_index(idx)
    return True


def add_synced_info(gid, info):
    """Card info of a guide from the other PC: fills what this PC lacks; the saved build only if it is here too."""
    if not GID_RE.fullmatch(gid or '') or not isinstance(info, dict):
        return
    idx = index()
    if gid not in idx:
        return                                     # files first (they come in the same batch, see sync.apply)
    cur = idx[gid]
    for k in ('title', 'author', 'asc'):
        if info.get(k) and not cur.get(k):
            cur[k] = info[k]
    sid = info.get('saved_id')
    if sid and not cur.get('saved_id'):
        from . import builds_store
        if any(i.get('id') == sid for i in builds_store.index().get('items', [])):
            cur['saved_id'] = sid
    _save_index(idx)

