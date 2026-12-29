"""집 PC와 회사 PC가 같은 장비·빌드·레벨·트리를 보게: the user's own PRIVATE GitHub repo holds one packed file.

User ask 2026-12-22: "집에서 계정 아이템 레벨등 등록하면 이게 깃허브에 저장되면서, 회사에서 켜도 확인가능하게".

- Where: <their private repo>/coach_sync.json.gz (the public poe2-coach repo is never used for this). A public repo
  is refused.
- Key: a fine-grained GitHub key for that one repo, "Contents: read and write" only, kept on each PC with
  win/secret.py (Windows-locked). Never in settings, logs, the synced file or the repo.
- What: my gear, saved builds (+ which one is in use), my passive tree reads, craft targets, atlas plan /
  progress, temple, guide ticks, map + loot log, and a few build settings (level, league...). Not window size,
  hotkeys or any PC-only setting.
- Merge (both PCs may have changed, or been offline): three-way per record against what both last agreed on
  (the "base"). Changed on one side -> that side wins. Changed on both sides -> nothing is overwritten: this PC
  keeps its own, the other PC's version is kept as a conflict for the player to pick (shown in the app).
- Network only: one GET (+ one PUT when something changed) per sync. No screen, clipboard or game reading.
"""
from __future__ import annotations

import base64
import gzip
import hashlib
import json
import re
import time
import urllib.error
import urllib.request

from . import paths

REMOTE_FILE = 'coach_sync.json.gz'
API = 'https://api.github.com'
VERSION = 1
SETTINGS_KEYS = ('char_level', 'last_build_code', 'use_my_gear', 'build_is_mine', 'tips_done_by', 'craft_owned',
                 'craft_budget', 'passive_goal', 'league', 'league_auto', 'trade_profile', 'client_log_name')
WHOLE_FILES = ('atlas_progress.json', 'temple.json', 'atlas_plan.json', 'guide_done.json', 'characters.json',
               'skill_weapon_sets.json')
REPO_RE = re.compile(r'^[A-Za-z0-9-]{1,39}/[A-Za-z0-9._-]{1,100}$')


class SyncError(Exception):
    pass


# ------------------------------------------------------------------ local config (never synced)
def _conf_path():
    return paths.user_dir() / 'sync.json'


def config() -> dict:
    try:
        d = json.loads(_conf_path().read_text(encoding='utf-8'))
        return d if isinstance(d, dict) else {}
    except (OSError, ValueError):
        return {}


def save_config(d: dict):
    p = _conf_path()
    tmp = p.with_suffix('.tmp')
    tmp.write_text(json.dumps(d, ensure_ascii=False, indent=1), encoding='utf-8')
    tmp.replace(p)


def ready() -> bool:
    from .win import secret
    c = config()
    return bool(c.get('repo') and c.get('on') and secret.load())


SYNC_NAME = 'poe2-coach-sync'


def default_repo() -> str:
    """The private repo the connect window suggests: the coach's own GitHub owner + "poe2-coach-sync" (the name
    the "만들기" button creates), so the work PC only needs its key pasted (user 2026-12-28)."""
    from .update import REPO
    return REPO.split('/')[0] + '/' + SYNC_NAME


def clean_repo(text: str) -> str:
    """'https://github.com/me/poe2-coach-sync(.git)' or 'me/poe2-coach-sync' -> 'me/poe2-coach-sync'."""
    t = (text or '').strip().rstrip('/')
    t = re.sub(r'^(https?://)?(www\.)?github\.com/', '', t)
    t = re.sub(r'\.git$', '', t)
    return t if REPO_RE.match(t) else ''


# ------------------------------------------------------------------ records on this PC
def _read_json(name, default):
    try:
        return json.loads((paths.user_dir() / name).read_text(encoding='utf-8'))
    except (OSError, ValueError):
        return default


def _write_json(name, data):
    p = paths.user_dir() / name
    p.parent.mkdir(parents=True, exist_ok=True)
    tmp = p.with_name(p.name + '.tmp')
    tmp.write_text(json.dumps(data, ensure_ascii=False, indent=1), encoding='utf-8')
    tmp.replace(p)


def _h(v) -> str:
    return hashlib.sha1(json.dumps(v, ensure_ascii=False, sort_keys=True).encode('utf-8')).hexdigest()[:16]


def collect(settings=None) -> dict:
    """Everything that follows the player from PC to PC, as {record key: value}."""
    from . import gear_store, builds_store
    out = {}
    first = gear_store.first_owner()
    for slot, v in gear_store.load(gear_store.DEFAULT).items():    # the first character's gear only
        out[f'gear/{slot}'] = dict(v, owner=first) if first else v   # whose gear it is travels along
    if first:
        out['meta/gear_owner'] = first                     # also says whose gear a removal belongs to
    out['meta/cgear'] = '1'                               # this coach sends cgear: its gear/ copy is only a mirror
    for key in gear_store.owners_with_gear():              # EVERY character's gear, by whose it is (home 12-28:
        for slot, v in gear_store.load_for(key).items():   # the Monk's wand never left the home PC)
            out[f'cgear/{key}/{slot}'] = v
    from . import my_gems                                  # my own gems, per character (2.7.7)
    for key in my_gems.owners():
        for en, v in my_gems.load(key).items():
            out[f'cgem/{key}/{en}'] = v
    for slot, text in (_read_json('item_window.json', {}) or {}).items():
        out[f'win/{slot}'] = text
    idx = builds_store.index()
    for it in idx['items']:
        data = _read_json(f'builds/{it["id"]}.json', None)
        if data is not None:
            out[f'build/{it["id"]}'] = {'meta': it, 'data': data}
    if idx.get('current'):
        out['build_current'] = idx['current']
    tree = _read_json('my_tree.json', {})
    for cls, e in (tree.get('classes') or {}).items():
        out[f'tree/{cls}'] = e
    for k, v in tree.items():
        if k != 'classes':
            out[f'treefile/{k}'] = v
    for base, v in (_read_json('craft_targets.json', {}) or {}).items():
        out[f'craft/{base}'] = v
    for name in WHOLE_FILES:
        v = _read_json(name, None)
        if v is not None:
            out[f'file/{name}'] = v
    loot = _read_json('loot.json', {})
    for m in loot.get('maps') or []:
        if isinstance(m, dict) and 'id' in m:
            out[f'map/{m["id"]}'] = m
    for e in loot.get('loot') or []:
        if isinstance(e, dict):
            out[f'loot/{_h(e)}'] = e
    try:                                   # guide .build files: only ever into the player's own private repo
        from . import build_library
        out.update(build_library.sync_records())
    except OSError:
        pass
    if settings is not None:
        for k in SETTINGS_KEYS:
            if hasattr(settings, k):
                out[f'set/{k}'] = getattr(settings, k)
    return out


_UNCHECKED = object()


def apply(changes: dict, settings=None, remote_owner=_UNCHECKED):
    """Write records that came from the other PC ({key: value, or None = removed there}). remote_owner = the
    other PC's first character (None = an older coach that doesn't say): gear changes, removals included, are
    applied only when it is this PC's first character too (review 26c1c71). A player's explicit pick in the
    conflict list passes nothing and is applied as picked."""
    from . import gear_store, builds_store
    groups = {}
    for k, v in changes.items():
        groups.setdefault(k.split('/', 1)[0], {})[k.split('/', 1)[-1]] = v
    if 'cgem' in groups:                        # 'Class/Asc/<gem>' -> that character's own gem file
        from . import my_gems
        per = {}
        for rest, v in groups['cgem'].items():
            key, _, en = rest.rpartition('/')
            if key and en:
                per.setdefault(key, {})[en] = v
        for key, gems in per.items():
            d = my_gems.load(key)
            for en, v in gems.items():
                if v is None:
                    d.pop(en, None)
                else:
                    d[en] = v
            my_gems.save(d, key)
    if 'cgear' in groups:                       # 'Class/Asc/Slot' -> that character's own gear file
        per = {}
        for rest, v in groups['cgear'].items():
            key, _, slot = rest.rpartition('/')
            if key and slot:
                per.setdefault(key, {})[slot] = v
        if gear_store.first_owner() is None and len(per) > 1:
            per = {}                    # whose gear.json is it? unknown here: hold rather than mix characters
            print('[sync] gear of several characters held: no gear owner on this PC yet', flush=True)
        for key, slots in per.items():
            d = gear_store.load_for(key)
            for slot, v in slots.items():
                if v is None:
                    d.pop(slot, None)
                else:
                    d[slot] = v
            gear_store.save_for(key, d)
    if 'gear' in groups:
        d = gear_store.load(gear_store.DEFAULT)
        first = gear_store.first_owner()
        other = [v for v in groups['gear'].values() if isinstance(v, dict) and v.get('owner') and first
                 and v['owner'] != first]
        if remote_owner is not _UNCHECKED and first and remote_owner != first:
            other = other or ['owner unknown or different']
        if not other:                  # the other PC's first character is another one: leave this PC's gear alone
            for slot, v in groups['gear'].items():
                if v is None:
                    d.pop(slot, None)
                else:
                    d[slot] = {k: x for k, x in v.items() if k != 'owner'}
            gear_store._save(d, gear_store.DEFAULT)
    if 'win' in groups:
        d = _read_json('item_window.json', {}) or {}
        for slot, v in groups['win'].items():
            if v is None:
                d.pop(slot, None)
            else:
                d[slot] = v
        _write_json('item_window.json', d)
    if 'build' in groups or 'build_current' in groups:
        idx = builds_store.index()
        items = {i['id']: i for i in idx['items']}
        for bid, v in (groups.get('build') or {}).items():
            if not re.fullmatch(r'[0-9a-f]{12}', bid):
                continue
            if v is None:
                items.pop(bid, None)
                try:
                    (builds_store.folder() / f'{bid}.json').unlink()
                except OSError:
                    pass
            else:
                builds_store._write(builds_store.folder() / f'{bid}.json', v['data'])
                items[bid] = v['meta']
        idx['items'] = sorted(items.values(), key=lambda i: -(i.get('saved') or 0))
        if 'build_current' in groups:
            cur = groups['build_current'].get('build_current')
            idx['current'] = cur if cur in items else idx.get('current')
        builds_store._save_index(idx)
    if 'tree' in groups or 'treefile' in groups:
        tree = _read_json('my_tree.json', {}) or {}
        tree.setdefault('classes', {})
        for cls, v in (groups.get('tree') or {}).items():
            if v is None:
                tree['classes'].pop(cls, None)
            else:
                tree['classes'][cls] = v
        for k, v in (groups.get('treefile') or {}).items():
            if v is None:
                tree.pop(k, None)
            else:
                tree[k] = v
        _write_json('my_tree.json', tree)
    if 'lib' in groups or 'libinfo' in groups:
        from . import build_library                 # files never deleted by the other PC: added only
        for rest, v in (groups.get('lib') or {}).items():
            if v is not None:
                build_library.add_synced(rest.split('/', 1)[0], v)
        for gid, v in (groups.get('libinfo') or {}).items():
            if v is not None:
                build_library.add_synced_info(gid, v)
    if 'craft' in groups:
        d = _read_json('craft_targets.json', {}) or {}
        for base, v in groups['craft'].items():
            if v is None:
                d.pop(base, None)
            else:
                d[base] = v
        _write_json('craft_targets.json', d)
    for name, v in (groups.get('file') or {}).items():
        if name in WHOLE_FILES:
            if v is None:
                try:
                    (paths.user_dir() / name).unlink()
                except OSError:
                    pass
            else:
                _write_json(name, v)
    if 'map' in groups or 'loot' in groups:
        loot = _read_json('loot.json', {}) or {}
        maps = {str(m.get('id')): m for m in loot.get('maps') or [] if isinstance(m, dict)}
        for mid, v in (groups.get('map') or {}).items():
            if v is None:
                maps.pop(mid, None)
            else:
                maps[mid] = v
        entries = {_h(e): e for e in loot.get('loot') or [] if isinstance(e, dict)}
        for key, v in (groups.get('loot') or {}).items():
            if v is None:
                entries.pop(key, None)
            else:
                entries[key] = v
        loot['maps'] = sorted(maps.values(), key=lambda m: m.get('start') or 0)
        loot['loot'] = sorted(entries.values(), key=lambda e: e.get('t') or 0)
        _write_json('loot.json', loot)
    if settings is not None and 'set' in groups:
        for k, v in groups['set'].items():
            if k in SETTINGS_KEYS and v is not None:
                setattr(settings, k, v)
        try:
            settings.save()
        except Exception:
            pass


# ------------------------------------------------------------------ three-way merge
def merge(base: dict, local: dict, remote: dict):
    """base = {key: hash} both PCs last agreed on. Returns (to_push: records for the remote file,
    to_apply: {key: value|None} for this PC, conflicts: [key])."""
    out = dict(remote)
    to_apply, conflicts = {}, []
    for k in set(local) | set(remote) | set(base):
        hl = _h(local[k]) if k in local else None
        hr = _h(remote[k]) if k in remote else None
        hb = base.get(k)
        if hl == hr:
            continue
        if hl == hb:                                  # only the other PC changed it
            to_apply[k] = remote.get(k)
        elif hr == hb:                                # only this PC changed it
            if k in local:
                out[k] = local[k]
            else:
                out.pop(k, None)
        elif k.startswith(('loot/', 'map/')) and hl is not None and hr is None and hb is None:
            out[k] = local[k]                         # log lines are only ever added: no conflict
        elif k.startswith('loot/') and hr is not None and hl is None and hb is None:
            to_apply[k] = remote[k]
        elif k.startswith('libinfo/') and hl is not None:
            out[k] = local[k]                         # card info: this PC's own wins, never a question
        else:
            conflicts.append(k)                       # both changed: keep both, the player picks
    return out, to_apply, sorted(conflicts)


# ------------------------------------------------------------------ GitHub
def _req(method, url, token, body=None, accept='application/vnd.github+json'):
    data = json.dumps(body).encode('utf-8') if body is not None else None
    r = urllib.request.Request(url, data=data, method=method, headers={
        'Authorization': f'Bearer {token}', 'Accept': accept, 'X-GitHub-Api-Version': '2022-11-28',
        'User-Agent': 'POE2Coach'})
    try:
        with urllib.request.urlopen(r, timeout=20) as resp:
            return resp.status, resp.read()
    except urllib.error.HTTPError as e:
        return e.code, e.read()
    except (urllib.error.URLError, OSError) as e:
        raise SyncError(f'인터넷 연결이 안 돼요 ({type(e).__name__})') from None


def check_repo(repo: str, token: str, write=True) -> dict:
    """The repo exists, is PRIVATE and this key may write to it (write=False: the work PC only reads, so a
    read-only key is enough; review 8084027)."""
    st, raw = _req('GET', f'{API}/repos/{repo}', token)
    if st == 401:
        raise SyncError('열쇠(토큰)가 맞지 않거나 기한이 지났어요')
    if st == 404:
        raise SyncError('저장소를 못 찾았어요 (이름 확인, 또는 열쇠에 이 저장소를 골랐는지 확인)')
    if st != 200:
        raise SyncError(f'GitHub 응답 {st}')
    d = json.loads(raw)
    if not d.get('private'):
        raise SyncError('공개 저장소예요. 장비·캐릭터 정보가 보이니까 "Private" 저장소만 써요')
    if write and not (d.get('permissions') or {}).get('push', True):
        raise SyncError('이 열쇠로는 저장소에 쓸 수 없어요 (Contents: Read and write 필요)')
    return d


def fetch(repo, token):
    """(records, sha, doc) of the remote file; ({}, None, {}) when it does not exist yet."""
    st, raw = _req('GET', f'{API}/repos/{repo}/contents/{REMOTE_FILE}', token)
    if st == 404:
        return {}, None, {}
    if st == 401:
        raise SyncError('열쇠(토큰)가 맞지 않거나 기한이 지났어요')
    if st != 200:
        raise SyncError(f'GitHub 응답 {st}')
    meta = json.loads(raw)
    body = base64.b64decode(meta.get('content') or '') if meta.get('content') else b''
    if not body:                                   # bigger than 1 MB: ask for the raw bytes
        st, body = _req('GET', f'{API}/repos/{repo}/contents/{REMOTE_FILE}', token,
                        accept='application/vnd.github.raw')
        if st != 200:
            raise SyncError(f'GitHub 응답 {st}')
    try:
        doc = json.loads(gzip.decompress(body).decode('utf-8'))
    except (OSError, ValueError):
        raise SyncError('저장소의 동기화 파일을 못 읽었어요') from None
    if doc.get('v', 0) > VERSION:
        raise SyncError('다른 PC의 코치가 더 새 버전이에요. 이 PC도 업데이트해 주세요')
    return doc.get('records') or {}, meta.get('sha'), doc


def put(repo, token, records, sha, device):
    doc = {'v': VERSION, 'at': int(time.time()), 'by': device, 'records': records}
    body = gzip.compress(json.dumps(doc, ensure_ascii=False, separators=(',', ':')).encode('utf-8'))
    req = {'message': f'sync from {device}', 'content': base64.b64encode(body).decode('ascii')}
    if sha:
        req['sha'] = sha
    st, raw = _req('PUT', f'{API}/repos/{repo}/contents/{REMOTE_FILE}', token, req)
    if st in (409, 422):
        return None                                 # the other PC wrote in between: fetch and merge again
    if st not in (200, 201):
        raise SyncError(f'GitHub 저장 실패 ({st})')
    return json.loads(raw)['content']['sha']


# ------------------------------------------------------------------ one sync
def run(settings=None, now=None) -> dict:
    """Pull, merge, apply what the other PC changed, push what this PC changed. Returns a summary."""
    from .win import secret
    c = config()
    token = secret.load()
    repo = c.get('repo')
    if not (repo and token):
        raise SyncError('아직 연결 안 했어요')
    device = c.get('device') or '이 PC'
    try:                                               # every sync, not only at setup (review 64455cb): a repo
        check_repo(repo, token, write=not receive_only(c))   # made public later / lost access: sends nothing
    except SyncError as exc:
        if '공개 저장소' in str(exc):
            c.update(on=False, last_error=str(exc) + ' · 같이 쓰기를 껐어요. 저장소를 Private로 되돌린 뒤 다시 연결해 주세요')
            save_config(c)
        raise
    if receive_only(c):
        return _receive(c, token, settings, now)
    aligned = False                                    # the home side never takes the owner from the other PC
    for _try in range(3):
        remote, sha, doc = fetch(repo, token)
        local = collect(settings)
        base = c.get('base') or {}
        out, to_apply, conflicts = merge(base, local, remote)
        mirror = ('gear/', 'meta/') if remote.get('meta/cgear') and remote.get('meta/gear_owner') else ('meta/',)
        # both sides send each character's gear as cgear/; the old first-owner gear/ copy would only clash
        # with it (and may name another owner), so each PC's gear/ just mirrors itself (review 8084027)
        for k in [k for k in set(to_apply) | set(conflicts) | set(out) | set(local) if k.startswith(mirror)]:
            to_apply.pop(k, None)
            if k in local:
                out[k] = local[k]
            else:
                out.pop(k, None)
        conflicts = [k for k in conflicts if not k.startswith(mirror)]
        if to_apply:
            apply(to_apply, settings, remote_owner=remote.get('meta/gear_owner'))
        changed_remote = _h(out) != _h(remote)
        new_sha = sha
        if changed_remote or sha is None:
            new_sha = put(repo, token, out, sha, device)
            if new_sha is None:
                continue
        agreed = {k: _h(v) for k, v in out.items()}
        for k in conflicts:                            # still undecided: stay apart until the player picks
            if k in base:
                agreed[k] = base[k]
            else:
                agreed.pop(k, None)
        box = {k: {'remote': remote.get(k), 'by': doc.get('by') or '다른 PC', 'at': doc.get('at')}
               for k in conflicts}
        c.update(base=agreed, last=int(now or time.time()), sha=new_sha, conflicts=box, last_error='',
                 other=doc.get('by') or '', other_at=doc.get('at'))
        save_config(c)
        got = sorted(to_apply) + (['cgear/(주인 맞춤)'] if aligned and not any(k.startswith('cgear/') for k in to_apply)
                                  else [])
        return {'got': got, 'aligned': aligned, 'sent': changed_remote, 'conflicts': conflicts, 'other': doc.get('by')}
    raise SyncError('다른 PC와 동시에 저장하는 중이에요. 잠시 뒤 다시 해 주세요')


def receive_only(c=None) -> bool:
    """The work PC only looks (user 2026-12-28 "회사pc에서는 확인만 하고 건들지 않게"): it takes what home saved and
    never sends, so it never asks "both changed". Planning at work stays on the work PC."""
    c = c if c is not None else config()
    return (c.get('device') == '회사') and c.get('receive_only', True)


def _receive(c, token, settings=None, now=None):
    """Home wins: every record home has that differs here is taken (this PC's old value kept in a backup
    file first); records only this PC has stay; a record home had before (last time) and no longer has goes."""
    remote, sha, doc = fetch(c['repo'], token)
    aligned = align_first_owner(remote.get('meta/gear_owner'))
    local = collect(settings)
    seen = c.get('received') or {}
    to_apply = {k: v for k, v in remote.items() if k not in local or _h(local[k]) != _h(v)}
    if remote.get('meta/cgear') and remote.get('meta/gear_owner'):   # gear comes as cgear/ (review 8084027)
        to_apply = {k: v for k, v in to_apply.items() if not k.startswith('gear/')}
    to_apply = {k: v for k, v in to_apply.items() if not k.startswith('meta/')}
    for k in seen:
        if k not in remote and k in local and _h(local[k]) == seen[k]:
            to_apply[k] = None                         # home removed it, and this PC never changed it
    old = {k: local[k] for k in to_apply if k in local}
    if old:
        backups = _read_json('sync_work_backup.json', []) or []
        backups.append({'at': int(now or time.time()), 'records': old})
        _write_json('sync_work_backup.json', backups[-10:])
    if to_apply:
        apply(to_apply, settings, remote_owner=remote.get('meta/gear_owner'))   # gear only onto the same owner
    c.update(received={k: _h(v) for k, v in remote.items()}, conflicts={}, sha=sha, last=int(now or time.time()),
             last_error='', other=doc.get('by') or '', other_at=doc.get('at'))
    save_config(c)
    got = sorted(to_apply) + (['cgear/(주인 맞춤)'] if aligned else [])
    return {'got': got, 'aligned': aligned, 'sent': False, 'conflicts': [], 'other': doc.get('by'), 'received': True}


def align_first_owner(remote_first) -> bool:
    """Both PCs once had ONE gear.json (before 2.1.6); each PC then gave it to the first character it saw. When
    the other PC says that gear belongs to another character than here (home 12-28: the work PC gave the old
    Ranger gear to the Monk, so the Monk showed a bow), this PC follows the other one, but only when that
    character has no gear file of its own here. Nothing is deleted: a copy of gear.json is kept."""
    from . import gear_store
    local_first = gear_store.first_owner()
    if remote_first and not local_first:
        # a fresh profile (new work PC): take home's owner BEFORE any gear is written, so each character's
        # gear gets its own file (review 8084027: else every character would write into gear.json)
        gear_store.set_first_owner(remote_first)
        print(f'[sync] gear owner set from the other PC: {remote_first}', flush=True)
        return True
    if not remote_first or not local_first or remote_first == local_first:
        return False
    if gear_store.file_for(remote_first).exists() and gear_store.file_for(remote_first).name != gear_store.DEFAULT:
        return False                                   # that character already has its own gear here: unclear
    import shutil
    from . import paths
    src = paths.user_dir() / gear_store.DEFAULT
    if src.exists():
        try:
            shutil.copyfile(src, paths.user_dir() / f'gear.before-owner-fix-{int(time.time())}.json')
        except OSError:
            return False
    gear_store.claim_default(remote_first)
    print(f'[sync] old gear.json owner {local_first} -> {remote_first} (same as the other PC)', flush=True)
    return True


def twin(key: str):
    """'gear/Weapon 1' and 'cgear/<first owner>/Weapon 1' are the same item: one choice decides both."""
    from . import gear_store
    first = gear_store.first_owner()
    if not first:
        return None
    if key.startswith('gear/'):
        return f'cgear/{first}/{key[5:]}'
    if key.startswith(f'cgear/{first}/'):
        return 'gear/' + key[len(f'cgear/{first}/'):]
    return None


def _keep_loser(key, value):
    """The side that was NOT picked is kept in sync_conflict_backup.json (last 50), so a wrong pick can be undone."""
    if value is None:
        return
    d = _read_json('sync_conflict_backup.json', []) or []
    d.append({'key': key, 'value': value, 'at': int(time.time())})
    _write_json('sync_conflict_backup.json', d[-50:])


def resolve(key: str, use: str, settings=None, _twin=True):
    """The player picked a side of a conflict: 'mine' (this PC's goes up next sync) or 'theirs' (take it now).
    The other side is kept in sync_conflict_backup.json; the gear/cgear twin of the same item follows the pick."""
    other = twin(key) if _twin else None
    if other and other in ((config().get('conflicts')) or {}):
        resolve(other, use, settings, _twin=False)     # same item under its other name
    c = config()
    box = c.get('conflicts') or {}
    item = box.pop(key, None)
    if item is None:
        return
    mine = collect(settings).get(key)
    _keep_loser(key, mine if use == 'theirs' else item.get('remote'))
    base = c.get('base') or {}
    remote = item.get('remote')
    if use == 'theirs':
        apply({key: remote}, settings)
        base[key] = _h(remote) if remote is not None else None
    else:
        if remote is None:
            base.pop(key, None)
        else:
            base[key] = _h(remote)                    # "the other side is old" -> this PC's value wins next time
    base = {k: v for k, v in base.items() if v is not None}
    c.update(conflicts=box, base=base)
    save_config(c)


def fingerprint(settings=None) -> str:
    """Changes on this PC since the last sync? (cheap: no network)"""
    return _h(collect(settings))


GROUP_KR = {'cgear': '장비', 'cgem': '내 젬', 'lib': '빌드 라이브러리', 'libinfo': '빌드 라이브러리', 'win': '아이템 창', 'gear': '장비', 'build': '빌드', 'build_current': '쓰는 빌드', 'tree': '패시브 트리', 'treefile': '패시브 트리',
            'craft': '제작 목표', 'file': '아틀라스·사원·가이드', 'map': '맵 기록', 'loot': '획득 기록', 'set': '설정'}


def label(key: str) -> str:
    """Korean name of a record for the conflict box: '장비 · Helmet'."""
    g, _, rest = key.partition('/')
    if g == 'cgear':                                   # '장비 · 몽크 · 무기 1'
        from .build import pob_code
        from . import builds_store
        who, _, slot = rest.rpartition('/')
        cls, _, asc = who.partition('/')
        name = builds_store.asc_kr(asc) if asc else builds_store.CLASS_KR.get(cls, cls)
        return f'장비 · {name} · {pob_code.SLOT_KO.get(slot, slot)}'
    if g == 'cgem':                                    # '내 젬 · 몽크 · Ice Shot'
        from . import builds_store, datastore
        who, _, en = rest.rpartition('/')
        cls, _, asc = who.partition('/')
        name = builds_store.asc_kr(asc) if asc else builds_store.CLASS_KR.get(cls, cls)
        return f'내 젬 · {name} · {datastore.gem_names_now().get(en, en)}'
    if g in ('gear', 'win'):
        from .build import pob_code
        return f'{GROUP_KR[g]} · {pob_code.SLOT_KO.get(rest, rest)}'
    if g == 'build':
        return '빌드'
    if g == 'set':
        return {'char_level': '캐릭터 레벨', 'last_build_code': '불러온 빌드', 'league': '리그'}.get(rest, '설정')
    return GROUP_KR.get(g, g)
