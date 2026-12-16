"""Export a plan as the game's own Build Planner file (*.build, GGG format v1, experimental).

The game shows the planned passives in its passive tree and the gem hints in the gem window,
which is the official, fully allowed way to see a plan inside the game.
Docs: https://www.pathofexile.com/developer/docs/game#buildplanner
"""
from __future__ import annotations

import json
import re
from pathlib import Path

ID = re.compile(r'^[A-Za-z0-9_]+$')
GEM = re.compile(r'^Metadata/Items/Gems?/(Skill|Support)Gem[A-Za-z0-9_]+$')


def ascendancy_id(tree, ascendancy):
    """The game's internal ascendancy id (e.g. 'Ranger1') for a PoB name like 'Deadeye'.
    The game refuses the whole file for an id it does not know ("Unrecognised ascendancy 'Deadeye'"),
    so an unknown name is left out rather than written."""
    if not ascendancy:
        return None
    want = str(ascendancy).strip().lower()
    for c in getattr(tree, 'raw_classes', None) or []:
        for a in c.get('ascendancies') or []:
            if want in (str(a.get('id') or '').lower(), str(a.get('name') or '').lower()):
                return a.get('id') or None
    return None


def make(name, tree, allocated, next_steps, groups=(), level_range=None, ascendancy=None):
    """allocated / next_steps: node keys of `tree`; groups: build.pob_code.SkillGroup list."""
    if not name or not name.strip():
        raise ValueError('빌드 이름을 입력하세요.')
    # the game's planner list showed "???" for our Korean name (its list font may lack Hangul): keep the name
    # and author in plain ASCII, like the game's own exports; Korean stays in the per-node hints only
    ascii_name = re.sub(r'[^\x20-\x7e]+', ' ', name).strip()
    ascii_name = re.sub(r'\s{2,}', ' ', ascii_name).strip(' -') or 'POE2 Coach plan'
    out = {'name': ascii_name[:120], 'author': 'POE2 Coach'}
    asc = ascendancy_id(tree, ascendancy)
    if asc:
        out['ascendancy'] = asc
    passives = []
    used = set()
    for is_next, keys in ((False, allocated), (True, next_steps)):
        for i, key in enumerate(dict.fromkeys(str(k) for k in keys), 1):
            node = tree.nodes.get(key)
            if not node or not node.ident or not ID.match(node.ident) or node.ident in used:
                continue
            used.add(node.ident)
            if is_next:
                entry = {'id': node.ident, 'additional_text': f'<yellow>{{추천 순서 {i}}}</yellow> {node.label}'}
                if level_range:
                    entry['level_interval'] = list(level_range)
                passives.append(entry)
            else:
                passives.append({'id': node.ident})     # same shape as the game's own export
    if passives:
        out['passives'] = passives
    skills = []
    for g in groups:
        actives = [x for x in g.gems if not x.support and x.enabled and GEM.match(x.gem_id or '')]
        supports = [x for x in g.gems if x.support and x.enabled and GEM.match(x.gem_id or '')]
        for a in actives[:1]:
            entry = {'id': a.gem_id}
            if supports:
                entry['support_skills'] = [{'id': s.gem_id, 'additional_text': s.name} for s in supports]
            skills.append(entry)
    if skills:
        out['skills'] = skills
    if 'passives' not in out and 'skills' not in out:
        raise ValueError('내보낼 패시브나 젬이 없어요.')
    return out


OLD_AUTHOR = 'POE2 코치'      # exports before 1.0.44: Korean name + 'Deadeye'-style ascendancy -> the game lists them as ???
BACKUP = 'coach_old_exports'


def is_broken_old_export(d) -> bool:
    """Our own pre-1.0.44 export in the old shape the game refuses: author 'POE2 코치', plain-string passives or an
    ascendancy written as a display name (no class+number id like 'Ranger1'). Anything else is left alone."""
    if not isinstance(d, dict) or d.get('author') != OLD_AUTHOR:
        return False
    asc = d.get('ascendancy')
    bad_asc = bool(asc) and not re.match(r'^[A-Za-z]+\d+[a-z]?$', str(asc))
    string_passives = any(isinstance(x, str) for x in d.get('passives') or [])
    return bad_asc or string_passives


def move_old_exports(folder: Path) -> list:
    """Move (never delete) our broken old exports into a backup sub-folder, byte for byte."""
    moved = []
    for p in folder.glob('*.build'):
        try:
            d = json.loads(p.read_text(encoding='utf-8-sig'))
        except (OSError, ValueError):
            continue
        if not is_broken_old_export(d):
            continue
        if _backup(folder, p) is not None:
            moved.append(p.name)
    return moved


def _backup(folder: Path, p: Path):
    """Move p into the backup sub-folder byte for byte, never over another backup. Returns the new path or None."""
    dest_dir = folder / BACKUP
    try:
        dest_dir.mkdir(exist_ok=True)
        dest = dest_dir / p.name
        n = 1
        while dest.exists():
            dest = dest_dir / f'{p.stem} ({n}){p.suffix}'
            n += 1
        p.replace(dest)
        return dest
    except OSError:
        return None


def write(build: dict, folder: Path) -> Path:
    folder.mkdir(parents=True, exist_ok=True)
    safe = re.sub(r'[^\w가-힣 -]', '_', build['name'])[:60] or 'poe2coach'
    path = folder / f'{safe}.build'
    n = 1
    while path.exists() and not _ours(path):
        path = folder / f'{safe} ({n}).build'          # never overwrite someone else's file of the same name
        n += 1
    tmp = path.with_suffix('.build.tmp')
    tmp.write_text(json.dumps(build, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
    backup = None
    if path.exists():                                   # our own earlier export of the same name: keep a copy
        backup = _backup(folder, path)                  # (the player may have edited it) before replacing it
        if backup is None:                              # could not back it up: leave it and save next to it
            n = 1
            while path.exists():
                path = folder / f'{safe} ({n}).build'
                n += 1
    try:
        tmp.replace(path)                               # written in full before anything else is touched
    except OSError:
        if backup is not None:
            try:
                backup.replace(path)                    # put the old file back where it was
            except OSError:
                print(f'[export] could not restore {path.name}; the old file is in {BACKUP}/', flush=True)
        raise
    moved = move_old_exports(folder)
    if moved:
        print(f'[export] moved {len(moved)} old coach export(s) the game could not read to {BACKUP}/', flush=True)
    print(f'[export] wrote {path.name}: {len(build.get("passives") or [])} passives, '
          f'{len(build.get("skills") or [])} skills, ascendancy {build.get("ascendancy")}', flush=True)
    return path


def _ours(path: Path) -> bool:
    try:
        return json.loads(path.read_text(encoding='utf-8-sig')).get('author') == 'POE2 Coach'
    except (OSError, ValueError, AttributeError):
        return False
